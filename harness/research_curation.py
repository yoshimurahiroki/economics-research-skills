#!/usr/bin/env python3
"""Project and check research materials from their canonical sources."""

import argparse
import csv
import hashlib
import io
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

import claim_record
import project_board as board
import research_artifacts
import research_evidence
import slop
import state
from research_task import (board_purpose, board_section, board_sections, board_title,
                           load_literature_contract, markdown_sections, markdown_table,
                           validate_exploration)

PACKAGE = Path(__file__).resolve().parents[1]
CONFIG = 'curation.json'
STORE = '.agents/state/curation.json'
KINDS = {'data': 'データ', 'analysis': '分析', 'results': '結果', 'drafts': '草稿',
         'meetings': '会議の資料', 'readings': '論文の読解', 'decisions': '決定事項'}
STATUSES = ('current', 'draft', 'superseded')
FIELDS = ('id', 'kind', 'status', 'supersedes', 'depends_on')
ID = re.compile(r'[A-Z][A-Z0-9]*-[0-9]+')
CITATION = re.compile(r'\[([A-Z][A-Z0-9]*-[0-9]+)\](?:[ \t]+\{([^{}\n]+)\})?')
LINK = re.compile(r'\[[^\]\n]*\]\(([^\s)]+)\)')
OPENING = [(r'目的|Purpose', '目的'), (r'結論|Conclusion', '結論')]
CONTEXT_LIMIT, DOCUMENT_LIMIT, PASSAGE_LIMIT = 60, 160, 120
POINTER = '<!-- ERS superseded --> '
MEMO = '## メモ（ここに書く）'
REPORT = 'reports/curation.md'
COLUMNS = ('資料', '箇所', '種類', '根拠', '提案')
CATEGORIES = ('矛盾', '不明瞭', '重複', '古さ')


def local(root, name, *, exists=False):
    return root / state.relative(root, name, exists=exists)


def read(path, default=None):
    return json.loads(path.read_bytes()) if path.is_file() else default


def project_root(cwd):
    here = Path(cwd).resolve()
    for root in (here, *here.parents):
        if (root / CONFIG).is_file():
            return root
        if (root / '.git').exists():
            break
    return None


@dataclass
class Material:
    path: str
    header: dict
    body: str
    offset: int

    @property
    def title(self):
        return next((line[2:].strip() for line in self.body.splitlines() if line.startswith('# ')),
                    self.header.get('id', self.path))


def parse(path, text):
    empty = Material(path, {}, '', 0)
    if text.startswith(POINTER) and len(text.splitlines()) == 1:
        return None
    opening, separator, body = text.removeprefix('---\n').partition('\n---\n')
    if not text.startswith('---\n') or not separator:
        return empty
    header = {}
    for line in opening.splitlines():
        key, _, value = line.partition(': ')
        if key not in FIELDS or key in header or not value:
            return empty
        header[key] = json.loads(value) if key in {'supersedes', 'depends_on'} else value
    return Material(path, header, body, len(opening.splitlines()) + 2)


def valid(header):
    return (set(header) == set(FIELDS) and ID.fullmatch(header['id'])
            and not header['id'].startswith(('D-', 'R-'))
            and header['kind'] in KINDS and header['status'] in STATUSES
            and isinstance(header['supersedes'], list)
            and all(isinstance(key, str) and ID.fullmatch(key) and key != header['id']
                    for key in header['supersedes'])
            and len(set(header['supersedes'])) == len(header['supersedes'])
            and isinstance(header['depends_on'], dict)
            and all(key and isinstance(version, str) and version.strip()
                    for key, version in header['depends_on'].items()))


def materials(root, config):
    paths = set()
    for name in (*config['documents'], 'archive'):
        directory = local(root, name)
        paths.update(path for path in directory.rglob('*') if path.suffix in {'.md', '.qmd'}
                     and not (path.name.endswith('-marked.md')
                              and path.with_name(path.name.removesuffix('-marked.md') + '-record.json').is_file()))
    for path in sorted(paths):
        name = path.relative_to(root).as_posix()
        try:
            document = parse(name, local(root, name, exists=True).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            document = Material(name, {}, '', 0)
        if document is not None:
            yield document


def replacements(docs):
    return {key: doc for doc in docs if valid(doc.header)
            for key in doc.header['supersedes']}


def live_successor(ident, successors):
    """Follow supersession from ident to the first non-superseded document; None at a cycle or a gap."""
    successor = successors.get(ident)
    seen = {ident}
    while successor is not None and successor.header['status'] == 'superseded':
        key = successor.header['id']
        if key in seen:
            return None
        seen.add(key)
        successor = successors.get(key)
    return successor


def archive(root, docs):
    successors = replacements(docs)
    for doc in docs:
        if (not valid(doc.header) or doc.header['status'] != 'superseded'
                or doc.path.startswith('archive/') or doc.header['id'] not in successors):
            continue
        original = local(root, doc.path, exists=True)
        target = local(root, 'archive/' + doc.path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != original.read_bytes():
            raise ValueError(f'Archive already contains another version of {doc.path}')
        successor = live_successor(doc.header['id'], successors)
        if successor is None:
            raise ValueError(f'No live replacement for {doc.path}')
        if not target.exists():
            board.publish(target, original.read_text(encoding='utf-8'))
        link = os.path.relpath(root / successor.path, original.parent)
        board.publish(original, f"{POINTER}[{successor.header['id']}]({link})\n")


def sources(root, config):
    decisions = state.material_decisions(root, config.get('state_store', '.agents/state/team.json'))
    results = research_artifacts.adopted_statistics(root, config['adoption']) if config.get('adoption') else {}
    return decisions, results


def same_value(display, result):
    number, _, unit = display.strip().partition(' ')
    try:
        return Decimal(number.replace('−', '-')) == Decimal(str(result['value'])) and unit == result['unit']
    except InvalidOperation:
        return False


def reference_issues(doc, decisions, results, by_id):
    for match in CITATION.finditer(doc.body):
        ident, display = match.groups()
        line = doc.offset + doc.body.count('\n', 0, match.start()) + 1
        if ident in decisions:
            decision = decisions[ident]
            if decision['status'] == 'superseded':
                yield '3.2', line, f'[{ident}] は置換済みです'
            elif display is not None and display != decision['choice']:
                yield '3.2', line, f'[{ident}] の文言は「{decision["choice"]}」です'
        elif ident in results:
            result = results[ident]
            if display is not None and not same_value(display, result):
                yield '3.2', line, f'[{ident}] の本文は {display}、正本は {result["value"]} {result["unit"]} です'
        elif ident not in by_id or by_id[ident].header['status'] != 'current':
            yield '3.4', line, f'[{ident}] の参照先を確認してください'


def dependency_version(root, key, decisions, results, by_id):
    if key in decisions:
        row = decisions[key]
        if row['status'] == 'current':
            return str(row['version'])
    elif key in results:
        return results[key]['version']
    elif key in by_id:
        if by_id[key].header['status'] == 'current':
            return state.digest(local(root, by_id[key].path, exists=True))
    elif not ID.fullmatch(key):
        try:
            return state.digest(local(root, key, exists=True))
        except (OSError, ValueError):
            pass
    return None


def opening_issues(root, doc):
    opening = doc.body.splitlines()[:16]
    for names, label in OPENING:
        if not any(re.fullmatch(rf'## (?:{names})', line.strip()) and
                   (paragraph := next((part.strip() for part in opening[index + 1:] if part.strip()), ''))
                   and not paragraph.startswith('#') for index, line in enumerate(opening)):
            yield '3.4', 1, f'冒頭に{label}を記してください'
    if len(doc.body.splitlines()) + doc.offset > DOCUMENT_LIMIT:
        yield '3.4', 1, f'上限の{DOCUMENT_LIMIT}行に収めてください'
    for match in LINK.finditer(doc.body):
        ref = match[1]
        target = ref.partition('#')[0]
        if not target or re.match(r'^[a-z][a-z0-9+.-]*:', target, re.I):
            continue
        parent = (root / doc.path).parent
        path = (parent / target).resolve()
        if not path.is_relative_to(root) or not path.exists() or (
                path.is_file() and path.read_bytes().startswith(POINTER.encode())):
            yield '3.4', doc.offset + doc.body.count('\n', 0, match.start()) + 1, f'{ref} の参照先がありません'


def prose_issues(root, doc):
    for rule, match in slop.prose_matches(doc.body, slop.dictionary(), action='flag'):
        yield '3.6', doc.offset + doc.body.count('\n', 0, match.start()) + 1, rule['id']
    for hit in slop.delivery_rhythm(doc.body, doc.path):
        yield '3.6', doc.offset + hit['line'], hit['rule']
    path = root / doc.path
    try:
        if doc.header['kind'] == 'readings':
            record = claim_record.read(path.with_name(path.stem + '-record.json'))
            draft = path.with_name(path.stem + '-marked.md').read_text(encoding='utf-8')
            checked, trace = claim_record.check(record, draft, 'quarto' if path.suffix == '.qmd' else 'markdown')
            if not trace['pass'] or checked.strip() != doc.body.strip():
                raise ValueError('本文と確認済みの主張が一致しません')
        elif doc.header['kind'] in {'results', 'drafts'} or path.with_suffix('.evidence.json').is_file():
            contract = read(path.with_suffix('.evidence.json'))
            if not contract or contract['manuscript']['path'] != doc.path:
                raise ValueError('この資料に対応する主張と根拠を記録してください')
            research_evidence.bind(contract, root)
    except (OSError, ValueError, KeyError) as exc:
        yield '3.6', 1, str(exc)


def inspect(root, docs, decisions, results):
    problems, passages = defaultdict(list), defaultdict(list)
    counts = Counter(doc.header.get('id') for doc in docs)
    by_id = {doc.header['id']: doc for doc in docs if valid(doc.header)}
    successors = replacements(docs)
    replacement_counts = Counter(key for doc in docs if valid(doc.header) for key in doc.header['supersedes'])
    for doc in docs:
        issues = problems[doc.path]
        if not valid(doc.header) or counts[doc.header['id']] != 1 or doc.header['id'] in decisions | results:
            issues.append(('3.1', 1, '状態欄の項目、型、IDの重複を確かめてください'))
            continue
        for key in doc.header['supersedes']:
            if key not in by_id or by_id[key].header['status'] != 'superseded' or replacement_counts[key] != 1:
                issues.append(('3.1', 1, f'置換元 {key} の状態を確かめてください'))
        archived = doc.path.startswith('archive/')
        if doc.header['status'] == 'superseded':
            if not archived or doc.header['id'] not in successors:
                issues.append(('3.1', 1, '置換先を指定し、資料を archive/ に移してください'))
            else:
                original = local(root, doc.path.removeprefix('archive/'))
                if not original.is_file() or not original.read_bytes().startswith(POINTER.encode()):
                    issues.append(('3.1', 1, '元の場所に置換先への案内を置いてください'))
                if live_successor(doc.header['id'], successors) is None:
                    issues.append(('3.1', 1, '置換の連鎖が閉路か、現行の文書に達していません'))
            continue
        if archived:
            issues.append(('3.1', 1, 'archive/ の資料には superseded を指定してください'))
            continue
        if doc.header['status'] != 'current':
            continue
        issues.extend(reference_issues(doc, decisions, results, by_id))
        for key, pinned in doc.header['depends_on'].items():
            version = dependency_version(root, key, decisions, results, by_id)
            if version is None or version != pinned:
                issues.append(('3.3', 1, f'{key} は {pinned} から {"参照先なし" if version is None else version} に変わりました'))
        issues.extend(opening_issues(root, doc))
        issues.extend(prose_issues(root, doc))
        for left, _, text in slop.prose_units(doc.body):
            if len(normal := ' '.join(text.split())) >= PASSAGE_LIMIT and normal[0] not in '#|':
                passages[normal].append((doc.path, doc.offset + doc.body.count('\n', 0, left) + 1))
    for locations in passages.values():
        if len({path for path, _ in locations}) > 1:
            for path, line in locations:
                others = '、'.join(f'{other}:{number}' for other, number in locations if other != path)
                problems[path].append(('3.5', line, f'{others} と同じ文を使っています。統合を検討してください'))
    return {path: issues for path, issues in problems.items() if issues}


def project_summary(root, config):
    source = root / board.RECORDS
    if source.is_file():
        body = source.read_text(encoding='utf-8')
        lines, headings = board_sections(body)
        tables = board.validate_board(body, source)
        summary = tables['サマリ'][0]
        issues = [f"{row['ID']} {row['問い']}" for row in tables['論点'] if row.get('探索状態') != '打切り']
        return board_title(headings), board_purpose(lines, headings), summary['問い'], summary['現在の主張'], issues
    return config['title'], config['purpose'], config['question'], config['answer'], config.get('issues', [])


def ordered(records):
    return sorted(records, key=lambda key: (records[key]['date'], key), reverse=True)


def decision_table(decisions):
    return board.table(('ID', '日付', '決定', '出典', '置き換えた ID'),
        [(f'[{key}]', row['date'], row['choice'], row['source'], row.get('supersedes', '—'))
         for key in ordered(decisions) if (row := decisions[key])])


def current(docs):
    return [doc for doc in docs if valid(doc.header) and doc.header['status'] == 'current'
            and not doc.path.startswith('archive/')]


# Literature audit is a projection of the existing records, not a second source ledger.
AUDIT_TABLES = {
    'studies': ('literature-audit.tsv', ('research_id', 'last_event', 'issues', 'settled_issues', 'issue_coverage',
        'rounds', 'search_rounds', 'unique_studies', 'unique_documents', 'read_documents', 'adopted_documents',
        'venues', 'languages', 'stop_reason', 'search_failures', 'fetch_failures', 'read_failures',
        'watch_new', 'watch_updated', 'watch_failures', 'daily_costs', 'exploration_rounds', 'exploration_stop_reason', 'missing_metrics')),
    'manual_vs_record': ('manual_vs_record.tsv', ('research_id', 'metric', 'reported', 'computed', 'difference', 'reason')),
    'invalid_events': ('invalid_events.tsv', ('research_id', 'path', 'line', 'reason')),
    'daily': ('literature-daily.tsv', ('research_id', 'date', 'search_attempts', 'fetch_attempts',
        'search_failures', 'fetch_failures', 'costs', 'missing_costs', 'reported_costs', 'missing_metrics')),
    'rules': ('literature-rules.tsv', ('research_id', 'rule_id', 'version', 'previous_version', 'threshold',
        'source', 'trial_refs', 'run_ids', 'trial_conditions', 'comparison_result', 'decision', 'decision_ref', 'reason')),
    'feedback': ('literature-feedback.tsv', ('research_id', 'text', 'time', 'run_id', 'cost', 'stop_reason', 'proposal')),
}
AUDIT_DEFAULTS = {'literature.known_proportion': .7}
AUDIT_HEADING = '文献探索の監査記録'


def audit_time(value):
    if not isinstance(value, str) or 'T' not in value:
        raise ValueError('timestamp requires ISO datetime with timezone')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('timestamp requires timezone')
    return parsed.astimezone(board.JST)


def audit_number(value):
    return type(value) is int or type(value) is float and math.isfinite(value)


def audit_json(raw):
    def reject(value):
        raise ValueError(f'nonfinite JSON number: {value}')
    def finite(value):
        number = float(value)
        if not math.isfinite(number):
            reject(value)
        return number
    return json.loads(raw, parse_constant=reject, parse_float=finite)


def audit_read(path):
    return audit_json(path.read_bytes())


def audit_text(value):
    return isinstance(value, str) and bool(value.strip())


def audit_cost(value):
    if (not isinstance(value, dict) or not audit_number(value.get('amount'))
            or value['amount'] < 0 or not audit_text(value.get('unit'))):
        raise ValueError('cost requires nonnegative amount and unit')
    return value['unit'], Decimal(str(value['amount']))


def audit_cell(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                          default=str, separators=(',', ':'))
    return '' if value is None else value


def audit_table(rows, columns):
    handle = io.StringIO(newline='')
    writer = csv.DictWriter(handle, fieldnames=columns, delimiter='\t', lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({key: audit_cell(row.get(key)) for key in columns})
    return handle.getvalue()


def audit_exploration(body, invalid):
    # Strip comments outside code fences only: feedback is the user's literal text.
    visible = re.sub(r'(?ms)(^ {0,3}(`{3,}|~{3,})[^\n]*\n.*?^ {0,3}\2[ \t]*$)|<!--.*?-->',
                     lambda match: match[1] or '', body)
    lines, headings = markdown_sections(visible)

    def section(name, parse, default=None):
        try:
            if any(h['level'] == 2 and h['title'] == name for h in headings):
                return parse(board_section(lines, headings, name))
        except (ValueError, IndexError) as exc:
            invalid(name + ': ' + str(exc))
        return default

    def link(part):
        match = re.fullmatch(r'\[探索契約\]\(([^\s()]+\.json)\)', ''.join(part).strip())
        if not match or Path(match[1]).is_absolute():
            raise ValueError('invalid relative literature contract link')
        return match[1]

    def metadata(part):
        match = re.fullmatch(r'\s*```json\s*\n(.*?)\n```\s*', ''.join(part), re.S)
        if not match:
            raise ValueError('audit metadata requires one fenced JSON object')
        record = audit_json(match[1])
        if not isinstance(record, dict):
            raise ValueError('audit metadata requires an object')
        return record

    return (section('文献探索', link), section(AUDIT_HEADING, metadata, {}),
            section('実行と更新', lambda part: len(markdown_table(part, ('回',), '実行と更新'))),
            section('止める条件', lambda part: markdown_table(part, ('理由',), '止める条件')[0]['理由']))


def audit_link(root, base, name):
    if not audit_text(name) or Path(name).is_absolute():
        raise ValueError('linked record requires a relative path')
    return local(root, Path(os.path.normpath(base / name)).relative_to(root).as_posix())


def audit_jsonl(path, validate, invalid, seen):
    """A malformed row must not conceal its later neighbors."""
    rows, complete = [], True
    try:
        with path.open('rb') as stream:
            for line, raw in enumerate(stream, 1):
                try:
                    row = validate(audit_json(raw))
                    ident = row.get('event_id') if 'fetch_id' not in row else row['fetch_id']
                    if ident in seen:
                        raise ValueError(f'duplicate identifier: {ident}')
                    seen.add(ident)
                    rows.append(dict(row, _audit_path=path, _audit_line=line))
                except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
                    invalid(path, line, str(exc))
                    complete = False
    except OSError as exc:
        if path.exists():
            invalid(path, None, str(exc))
        return None, False
    return rows, complete


def audit_fetch_event(row):
    if (not isinstance(row, dict) or not audit_text(row.get('fetch_id'))
            or row.get('status') not in ('ok', 'error', 'candidate')
            or not audit_text(row.get('purpose')) or not audit_text(row.get('source_id'))
            or type(row.get('attempt')) is not int or row['attempt'] < 0
            or row['status'] == 'ok' and (not re.fullmatch(r'[0-9a-f]{64}', str(row.get('raw_sha256')))
                                         or not re.fullmatch(r'[0-9a-f]{64}', str(row.get('body_sha256'))))):
        raise ValueError('invalid fetch event identifier, purpose or status')
    audit_time(row.get('retrieved_at'))
    return row


def audit_rule_source(root, source, documents):
    # The rule's methodological source need not enter the economic evidence counts.
    candidates = documents
    if source.get('record'):
        candidates = audit_read(local(root, source['record'], exists=True))['documents']
    page = source.get('page')
    if isinstance(page, str) and re.fullmatch(r'[1-9][0-9]*', page):
        page = int(page)
    if type(page) is not int or page < 1:
        raise ValueError('adoption requires a positive original page number')
    matched = [doc for doc in candidates if doc.get('id') == source['document_id']
               and doc.get('version') == source['version'] and doc.get('body_status') == 'available'
               and (not source.get('raw_sha256') or source['raw_sha256'] == doc.get('raw_sha256'))]
    hashes = {doc['raw_sha256'] for doc in matched}
    if (len(hashes) != 1 or not all(re.fullmatch(r'[0-9a-f]{64}', str(h)) for h in hashes)
            or not any(any(p.get('page') == page for p in doc.get('pages', []))
                                    for doc in matched)):
        raise ValueError('adoption requires a registered, unambiguous original edition and page')


def audit_rules(root, metadata, invalid, path, documents):
    rows, active, versions = [], dict(AUDIT_DEFAULTS), {}
    history = metadata.get('rule_evidence', [])
    if not isinstance(history, list):
        invalid(path, None, 'rule_evidence requires an array')
        history = []
    for row in history:
        try:
            if not isinstance(row, dict):
                raise ValueError('rule evidence requires an object')
            rule, version = row.get('rule_id'), row.get('version')
            if not audit_text(rule) or type(version) is not int or version < 1:
                raise ValueError('rule evidence requires rule_id and positive version')
            key = (rule, version)
            if key in versions:
                raise ValueError('duplicate rule version')
            if version > 1 and (rule, version - 1) not in versions:
                raise ValueError('earlier rule version is missing')
            versions[key] = row
            if row.get('decision') not in ('proposed', 'rejected', 'adopted'):
                raise ValueError('rule decision requires proposed, rejected or adopted')
            prior = active.get(rule)
            prev_version = next((other['version'] for other in reversed(rows)
                                 if other.get('rule_id') == rule and other.get('decision') == 'adopted'
                                 and not other.get('reason')), None)
            if (row.get('previous_version') != prev_version or prev_version is not None and version <= prev_version):
                raise ValueError('previous adopted rule version must be retained and referenced')
            threshold = row.get('threshold')
            if not audit_number(threshold) or rule == 'literature.known_proportion' and not 0 <= threshold <= 1:
                raise ValueError('invalid rule threshold')
            source = row.get('source')
            if (not isinstance(source, dict) or not all(audit_text(source.get(k)) for k in ('document_id', 'version'))
                    or not (audit_text(source.get('page')) or type(source.get('page')) is int and source['page'] > 0)):
                raise ValueError('original paper edition and page required')
            refs, runs = row.get('trial_refs'), row.get('run_ids')
            if not isinstance(refs, list) or not refs or not isinstance(runs, list) or not runs or not all(
                    audit_text(v) for v in refs + runs):
                raise ValueError('existing trial references and run IDs required')
            for ref in refs:
                local(root, ref, exists=True)
            if not all(audit_text(row.get(k)) for k in ('trial_conditions', 'comparison_result')):
                raise ValueError('trial conditions and comparison result required')
            if row['decision'] == 'adopted':
                audit_rule_source(root, source, documents)
                if threshold != prior and len(set(runs)) < 2:
                    raise ValueError('threshold change requires comparison of multiple runs')
                local(root, row.get('decision_ref'), exists=True)
                active[rule] = threshold
            rows.append({**row, 'reason': ''})
        except (ValueError, TypeError, OSError, KeyError, AttributeError, IndexError) as exc:
            rows.append({**(row if isinstance(row, dict) else {}), 'reason': str(exc)})
    thresholds = metadata.get('thresholds', {})
    if not isinstance(thresholds, dict):
        invalid(path, None, 'thresholds requires an object')
        thresholds = {}
    for rule, threshold in thresholds.items():
        if not audit_number(threshold) or rule not in active or threshold != active[rule]:
            rows.append({'rule_id': rule, 'threshold': threshold, 'decision': 'unsubstantiated',
                         'reason': 'active threshold differs from the last evidenced adoption'})
    return rows


def audit_one(root, spec, output, landscape):
    ident = spec['research_id']
    row = dict.fromkeys(AUDIT_TABLES['studies'][1])
    row['research_id'] = ident
    missing, times, stream_status = set(), [], {}
    daily = defaultdict(lambda: {'search_attempts': 0, 'fetch_attempts': 0, 'search_failures': 0,
        'fetch_failures': 0, 'costs': defaultdict(Decimal), 'missing_costs': 0, 'reported_costs': defaultdict(Decimal)})

    def invalid(path, line, reason):
        output['invalid_events'].append({'research_id': ident, 'path': path.relative_to(root).as_posix(),
                                         'line': line, 'reason': reason})

    def load(path, transform):
        if path is None or not path.is_file():
            return None
        try:
            return transform(path)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
            invalid(path, None, str(exc))
            return None

    def nullable(values, complete):
        if not complete:
            missing.update(values)
        row.update(values)

    exploration = local(root, spec['exploration'])
    hand = load(exploration, lambda p: audit_exploration(p.read_text(encoding='utf-8'),
                lambda reason: invalid(p, None, reason)))
    link, metadata, row['exploration_rounds'], row['exploration_stop_reason'] = hand or (None, {}, None, None)
    contract_path = local(root, spec['contract']) if 'contract' in spec else None
    if link:
        try:
            linked = audit_link(root, exploration.parent, link)
            if contract_path is None:
                contract_path = linked
            elif contract_path != linked:
                invalid(exploration, None, 'configured contract differs from the exploration link')
        except ValueError as exc:
            invalid(exploration, None, str(exc))
    topic = contract_path.parent if contract_path else exploration.parent

    def path_for(key, default):
        return local(root, spec[key]) if key in spec else local(root, (topic / default).relative_to(root).as_posix())

    def paths_for(key, default):
        paths = spec.get(key)
        if paths is None:
            return [path_for(key, default)] if default else []
        if not isinstance(paths, list) or not all(map(audit_text, paths)) or len(set(paths)) != len(paths):
            raise ValueError(f'{key} requires distinct relative paths')
        return [local(root, name) for name in paths]

    def exploration_leaves(path):
        tree, _, _, updates = validate_exploration(path.read_text(encoding='utf-8'))
        issues = {item['論点ID']: item for item in tree}
        issues.update({item['論点']['論点ID']: item['論点'] for item in updates if '論点' in item})
        return issues.keys() - {item['親ID'] for item in issues.values()}

    leaves = load(exploration, exploration_leaves) if contract_path is not None else None

    def load_contract(p):
        data = audit_read(p)
        audit_link(root, p.parent, data['questions_file'])
        return data, load_literature_contract(p, leaf_ids=leaves)

    contract = load(contract_path, load_contract)
    if contract is not None:
        data, check = contract
        n, settled = len(check['settled_issue_ids']) + len(check['unresolved_issue_ids']), len(check['settled_issue_ids'])
        row.update(issues=n, settled_issues=settled, issue_coverage=settled / n if n else None,
                   rounds=sum(number > 0 for number in check['closed_rounds']),
                   stop_reason=data['stop']['reason'] if check['stopped'] else 'not_stopped')
        if leaves is None:
            missing.update(('issues', 'settled_issues', 'issue_coverage'))

    def observe(event, kind, time_key, failure):
        timestamp = audit_time(event[time_key])
        times.append(timestamp)
        day = daily[timestamp.date().isoformat()]
        day[kind + '_attempts'] += 1
        day[kind + '_failures'] += failure
        try:
            unit, amount = audit_cost(event.get('cost'))
            day['costs'][unit] += amount
        except ValueError as exc:
            day['missing_costs'] += 1
            if 'cost' in event and event['cost'] is not None:
                invalid(event['_audit_path'], event['_audit_line'], str(exc))

    search_ids = set()
    # The L2 owner already distinguishes planned but unexecuted routes from real attempts.
    for kind, validator, key, filename, time_key in (
            ('search', landscape.validate_search_event, 'search_events', 'search_events.jsonl', 'time'),
            ('fetch', audit_fetch_event, 'fetch_events', 'fetch_events.jsonl', 'retrieved_at')):
        seen, events, complete, observed = set(), [], True, False
        for path in paths_for(key, filename):
            def checked(event):
                result = validator(event)
                audit_time(result[time_key])
                if kind == 'search' and contract and result['task_id'] != contract[0]['task_id']:
                    raise ValueError('search event belongs to another research task')
                if kind == 'fetch' and result.get('event_id') is not None:
                    if not audit_text(result['event_id']):
                        raise ValueError('invalid originating search event ID')
                    if stream_status.get('search', (False, False))[1] and result['event_id'] not in search_ids:
                        raise ValueError('originating search event absent from the complete research ledger')
                return result
            records, sound = audit_jsonl(path, checked, invalid, seen)
            complete &= sound
            if records is not None:
                observed = True
                events.extend(records)
        if kind == 'search':
            search_ids = {event['event_id'] for event in events}
        stream_status[kind] = (observed and (complete or bool(events)), complete and observed)
        if observed and (complete or events):
            actual = [event for event in events if event['status'] != ('not_searched' if kind == 'search' else 'candidate')]
            failures = [event for event in actual if event['status'] == 'error']
            metrics = {kind + '_failures': len([e for e in failures if kind == 'search' or e['purpose'] == 'source'])}
            if kind == 'search':
                metrics['search_rounds'] = len({e['round'] for e in actual if e['round'] > 0})
            nullable(metrics, complete)
            for event in actual:
                observe(event, kind, time_key, event['status'] == 'error')

    projected = load(path_for('landscape', 'landscape.json'), audit_read)
    map_versions = {}
    if projected is not None:
        try:
            if contract and projected['task_id'] != contract[0]['task_id']:
                raise ValueError('landscape belongs to another research task')
            venues = {v['venue_id']: v['name'] for v in projected['venues']}
            for study in projected['studies']:
                for version in study['versions']:
                    if version.get('document_id') and version.get('raw_sha256'):
                        map_versions[version['document_id'], version['raw_sha256']] = (
                            venues[version['venue_id']], version['language'])
        except (ValueError, TypeError, KeyError) as exc:
            invalid(path_for('landscape', 'landscape.json'), None, str(exc))
            map_versions = {}

    docs, complete, observed = {}, True, False
    for path in paths_for('source_records', None):
        record = load(path, lambda p: landscape.rows(audit_read(p)['documents'], 'documents'))
        if record is None:
            complete = False
            continue
        observed = True
        for doc in record:
            try:
                if not all(audit_text(doc.get(k)) for k in ('id', 'paper_id')):
                    raise ValueError('document requires document and paper IDs')
                if doc.get('body_status') not in ('available', 'unavailable', 'missing'):
                    raise ValueError('unknown corpus body status')
                digest = doc.get('raw_sha256')
                if doc['body_status'] == 'missing':
                    if digest is not None:
                        raise ValueError('missing body must not claim an original hash')
                    continue
                landscape.search_digest(digest, 'raw_sha256')
                key = (doc['id'], digest)
                if key in docs and docs[key]['paper_id'] != doc['paper_id']:
                    raise ValueError('edition belongs to conflicting studies')
                if not isinstance(doc.get('metadata'), dict):
                    raise ValueError('document metadata requires an object')
                status = landscape.document_status(doc)
                # Reused corpus rows may contain later reading observations.
                if key not in docs or ('candidate', 'acquired', 'read', 'adopted').index(status) > (
                        'candidate', 'acquired', 'read', 'adopted').index(landscape.document_status(docs[key])):
                    docs[key] = doc
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                invalid(path, None, str(exc))
                complete = False
    if observed and (complete or docs):
        venues, languages = Counter(), Counter()
        acquired = {key: doc for key, doc in docs.items() if doc['body_status'] == 'available'}
        states = Counter(landscape.document_status(doc) for doc in docs.values())
        for key, doc in acquired.items():
            meta = doc.get('metadata') or {}
            venue, language = map_versions.get(key, (meta.get('venue') or meta.get('journal') or meta.get('container_title') or meta.get('series') or meta.get('publisher'),
                                                     meta.get('language')))
            venues[venue if audit_text(venue) else 'unknown'] += 1
            languages[language if audit_text(language) else 'unknown'] += 1
        nullable({'unique_documents': len(acquired), 'unique_studies': len({doc['paper_id'] for doc in acquired.values()}),
            'read_documents': states['read'] + states['adopted'], 'adopted_documents': states['adopted'],
            'read_failures': sum(doc['body_status'] == 'unavailable' for doc in docs.values()),
            'venues': dict(venues), 'languages': dict(languages)}, complete)
        missing.update(name for name, counts in (('venues', venues), ('languages', languages)) if counts['unknown'])

    watch_dir = path_for('watch_dir', 'watch')
    watch = {}
    complete = True
    for path in sorted(watch_dir.glob('*.json')):
        def watch_run(p):
            local(root, p.relative_to(root).as_posix(), exists=True)
            run = audit_read(p)
            if not audit_text(run.get('run_id')):
                raise ValueError('watch run requires run_id')
            audit_time(run['checked_at'])
            if contract and run['task_id'] != contract[0]['task_id']:
                raise ValueError('watch run belongs to another research task')
            saved = run.get('result_hash')
            if saved != hashlib.sha256(json.dumps({k: v for k, v in run.items() if k != 'result_hash'},
                    ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode()).hexdigest():
                raise ValueError('watch run hash mismatch')
            for source in landscape.rows(run.get('sources'), 'watch sources'):
                if not isinstance(source.get('status'), str) or any(type(source.get(k)) is not int or
                        source[k] < 0 for k in ('new_count', 'updated_count')):
                    raise ValueError('invalid watch source counters')
            return run
        run = load(path, watch_run)
        if run is None:
            complete = False
        elif run['run_id'] in watch:
            invalid(path, None, 'duplicate watch run')
            complete = False
        else:
            watch[run['run_id']] = run
    if watch:
        sources = [source for run in watch.values() for source in run['sources']]
        times.extend(audit_time(run['checked_at']) for run in watch.values())
        valid = [s for s in sources if s['status'] in ('zero', 'new', 'updated', 'new_and_updated')]
        nullable({'watch_failures': sum(s['status'] == 'failed' for s in sources)}, complete)
        nullable({'watch_new': sum(s['new_count'] for s in valid) if valid else None,
                  'watch_updated': sum(s['updated_count'] for s in valid) if valid else None},
                 complete and len(valid) == len(sources))

    costs = metadata.get('daily_costs', [])
    if not isinstance(costs, list):
        invalid(exploration, None, 'daily_costs requires an array')
        costs = []
    for value in costs:
        try:
            day = audit_time(value['time']).date().isoformat()
            unit, amount = audit_cost(value)
            if not audit_text(value.get('run_id')):
                raise ValueError('daily cost requires run_id')
            daily[day]['reported_costs'][unit] += amount
        except (ValueError, TypeError, KeyError) as exc:
            invalid(exploration, None, str(exc))
    daily_costs = {}
    for day, values in sorted(daily.items()):
        day_missing = []
        for kind, (observed, complete) in stream_status.items():
            for key in (kind + '_attempts', kind + '_failures'):
                if not observed:
                    values[key] = None
                if not complete:
                    day_missing.append(key)
        if day_missing or values['missing_costs']:
            day_missing.append('costs')
            missing.add('daily_costs')
        output['daily'].append({'research_id': ident, 'date': day, **values, 'missing_metrics': day_missing})
        daily_costs[day] = {key: values[key] for key in ('costs', 'reported_costs', 'missing_costs')}
    row['daily_costs'] = daily_costs if daily_costs or all(complete for _, complete in stream_status.values()) else None
    row['last_event'] = max(times).isoformat() if times else None
    row['missing_metrics'] = sorted(missing | {k for k, v in row.items() if v is None and k != 'missing_metrics'})
    output['studies'].append(row)

    reported = metadata.get('reported', {})
    if not isinstance(reported, dict):
        invalid(exploration, None, 'reported requires an object')
        reported = {}
    for metric, value in reported.items():
        computed = row.get(metric)
        numeric = audit_number(value) and audit_number(computed)
        same = (numeric or type(value) is type(computed)) and value == computed
        reason = ('missing or incomplete machine record' if metric in row['missing_metrics'] else
                  'unknown metric' if metric not in row else 'missing reported value' if value is None else
                  'match' if same else 'count or definition differs')
        output['manual_vs_record'].append({'research_id': ident, 'metric': metric, 'reported': value,
            'computed': computed, 'difference': value - computed if numeric and metric not in row['missing_metrics'] else None,
            'reason': reason})
    for metric, computed in (('exploration_rounds', row['rounds']), ('exploration_stop_reason', row['stop_reason'])):
        if row[metric] is not None:
            output['manual_vs_record'].append({'research_id': ident, 'metric': metric, 'reported': row[metric],
                'computed': computed, 'difference': None, 'reason': 'general exploration and literature contract use different definitions'})
    output['rules'].extend({'research_id': ident, **item} for item in audit_rules(root, metadata, invalid, exploration, docs.values()))
    feedback = metadata.get('feedback', [])
    if not isinstance(feedback, list):
        invalid(exploration, None, 'feedback requires an array')
        feedback = []
    for item in feedback:
        try:
            if not isinstance(item, dict) or not all(audit_text(item.get(k)) for k in ('text', 'run_id', 'stop_reason', 'proposal')):
                raise ValueError('feedback requires original text, run, stop and proposal')
            audit_time(item.get('time'))
            if item.get('cost') is not None:
                audit_cost(item['cost'])
            output['feedback'].append({'research_id': ident, **item})
        except (ValueError, TypeError) as exc:
            invalid(exploration, None, str(exc))


def literature_audit(root, config):
    root = Path(root).resolve()
    output = {key: [] for key in AUDIT_TABLES}
    if 'literature_audit' not in config:
        return output
    specs = config['literature_audit']
    if not isinstance(specs, list) or any(not isinstance(spec, dict) or not audit_text(spec.get('research_id'))
                                         or not audit_text(spec.get('exploration')) for spec in specs):
        raise ValueError('literature_audit requires explicit research_id and exploration paths')
    if len({spec['research_id'] for spec in specs}) != len(specs):
        raise ValueError('duplicate audit research_id')
    sys.path.insert(0, str(PACKAGE / 'skills/econ-literature/scripts'))
    try:
        import landscape
    finally:
        sys.path.pop(0)
    for spec in specs:
        audit_one(root, spec, output, landscape)
    output['studies'].sort(key=lambda r: (r['last_event'] is not None, r['last_event'] or '', r['research_id']), reverse=True)
    for key, (name, columns) in AUDIT_TABLES.items():
        publish(root, name, audit_table(output[key], columns))
    return output


CORPUS_FILE_KINDS = {
    '.pdf': 'pdf', '.txt': 'text', '.md': 'text', '.qmd': 'text', '.tex': 'text',
    '.html': 'html', '.htm': 'html', '.xml': 'xml', '.jats': 'jats', '.vtt': 'vtt',
}


def corpus_index_path(root, path):
    """Resolve local references or explicitly named paths in another project."""
    path = Path(path).expanduser()
    return path.resolve() if path.is_absolute() else local(root, path.as_posix())


def corpus_index_location(root, config, index_path=None):
    return corpus_index_path(root, index_path or config.get('corpus_index', {}).get(
        'path', os.environ.get('ERS_CORPUS_INDEX') or '.agents/state/corpus-index.sqlite'))


def corpus_index_entries(root, config):
    """Use existing registered source records and named holdings, plus curated readings."""
    spec = config.get('corpus_index', {})
    corpora, files = {}, []
    for entry in spec.get('corpora', []):
        entry = {'path': entry} if isinstance(entry, str) else dict(entry)
        path = corpus_index_path(root, entry.pop('path'))
        if 'sha256' in entry:
            entry['expected_sha256'] = entry.pop('sha256')
        corpora[path, entry.get('research_id')] = entry
    for study in config.get('literature_audit', []):
        research_id = study['research_id']
        for name in study.get('source_records', []):
            path = local(root, name, exists=True)
            key = (path, research_id)
            if key not in corpora and read(path, {}).get('kind') == 'local_corpus':
                corpora[key] = {'research_id': research_id}
    for entry in spec.get('files', []):
        entry = {'path': entry} if isinstance(entry, str) else dict(entry)
        path = corpus_index_path(root, entry.pop('path'))
        if path.is_dir():
            for document in sorted(path.rglob('*')):
                kind = CORPUS_FILE_KINDS.get(document.suffix.lower())
                if document.is_file() and kind:
                    options = dict(entry)
                    options.setdefault('kind', kind)
                    if 'document_id' in options:
                        options['document_id'] += '/' + document.relative_to(path).as_posix()
                    files.append((document, options))
        else:
            entry.setdefault('kind', CORPUS_FILE_KINDS.get(path.suffix.lower()))
            files.append((path, entry))
    for doc in materials(root, config) if 'documents' in config else ():
        if valid(doc.header) and doc.header['kind'] == 'readings':
            if doc.header['status'] != 'superseded':
                files.append((local(root, doc.path, exists=True),
                              {'document_id': doc.header['id'], 'research_id': root.name, 'kind': 'text'}))
    return [(path, entry) for (path, _), entry in corpora.items()], files


def corpus_index_owner():
    sys.path.insert(0, str(PACKAGE / 'skills/econ-literature/scripts'))
    try:
        from research_search import CorpusIndex
    finally:
        sys.path.pop(0)
    return CorpusIndex


def build_corpus_index(root, config, *, index_path=None):
    """Import canonical corpora before holdings, so registered extraction can be reused."""
    root = Path(root).resolve()
    path = corpus_index_location(root, config, index_path)
    corpora, files = corpus_index_entries(root, config)
    # A named original that is no longer on disk is not part of the current target: its past registration stays retained.
    missing = [str(item[0]) for item in (*corpora, *files) if not item[0].is_file()]
    corpora, files = ([item for item in group if item[0].is_file()] for group in (corpora, files))
    totals = Counter()
    with corpus_index_owner()(path) as index:
        # The configuration names the current search target; registrations it no longer names stay as retained versions.
        index.begin_scope(str(root))
        for record, options in corpora:
            totals.update(index.register_corpus(record, **options))
        for source, options in files:
            totals.update(index.register_file(source, **options))
        index.end_scope()
    return {'index_path': str(path), 'corpus_records': len(corpora), 'files': len(files),
            'counts': dict(totals), **({'missing': missing} if missing else {})}


def search_corpus_index(root, config, queries, *, index_path=None, research_ids=None, limit=20, context_chars=250,
                        include_retained=False):
    """Return original source ranges across the named research collection; retained past versions only on request."""
    root = Path(root).resolve()
    path = corpus_index_location(root, config, index_path)
    if not path.is_file():
        raise ValueError(f'Build the corpus index first: {path}')
    with corpus_index_owner()(path) as index:
        matches = index.search(queries, research_ids=research_ids, limit=limit, context_chars=context_chars,
                               scope=str(root), include_retained=include_retained)
    return {'index_path': str(path), 'matches': matches}


def audit_summary(output):
    return (len(output['studies']), sum(bool(row['missing_metrics']) for row in output['studies']),
            len(output['invalid_events']), sum(row['reason'] not in ('match',
                'general exploration and literature contract use different definitions') for row in output['manual_vs_record']),
            sum(bool(row['reason']) for row in output['rules']))


def context(root, summary, docs, decisions, results, audit=None):
    title, purpose, question, answer, issues = summary

    def display_result(match):
        ident = match[1]
        if ident not in results:
            return match[0]
        row = results[ident]
        return f'[{ident}] {{{row["value"]} {row["unit"]}}}'

    answer = CITATION.sub(display_result, answer)
    lines = [f'# {title}', '## 目的', *['- ' + item for item in purpose[:5]], '## 問い', question,
             '## 現在の答え', answer, '## 採用した決定']
    lines += [f"- [{key}] {decisions[key]['choice']}" for key in ordered(decisions)
              if decisions[key]['status'] == 'current'][:12]
    lines += ['## 開いている論点', *['- ' + item for item in issues[:10]], '## 資料',
              '- [研究資料の一覧](MATERIALS.md)・[決定](decisions.md)']
    if audit is not None:
        n, missing, invalid, differences, rules = audit_summary(audit)
        lines.append(f'- [文献探索の監査](literature-audit.tsv)：研究 {n}件、欠測 {missing}件、不正記録 {invalid}件、手記録の差 {differences}件、規則根拠の所見 {rules}件')
    links = [f'- [{key}]({row["path"]})' for key, row in sorted(results.items())]
    links += [f'- [{doc.header["id"]}]({doc.path}) {doc.title}' for doc in current(docs)]
    room = CONTEXT_LIMIT - len(lines)
    if len(links) > room:
        links = links[:room - 1] + ['- 残りの資料は一覧を参照してください。']
    board.publish_context(root, [' '.join(line.splitlines()) for line in lines + links], CONTEXT_LIMIT)


def memo(root):
    path = local(root, 'MATERIALS.md')
    if path.is_file():
        _, heading, text = path.read_text(encoding='utf-8').partition('\n' + MEMO + '\n')
        if heading:
            return text
    return None


def memo_tasks(text):
    for line in text.splitlines():
        entry = board.FEEDBACK.fullmatch(line.removeprefix('- '))
        if line.startswith('- ') and entry and entry[2] == '修正' and entry[3]:
            yield state.content_hash(line), line


def publish(root, name, content):
    path = local(root, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not content.endswith('\n'):
        content += '\n'
    if not path.is_file() or path.read_text(encoding='utf-8') != content:
        board.publish(path, content)


def table_rows(rows):
    return '\n'.join('| ' + ' | '.join(board.cell(str(value)) for value in row) + ' |' for row in rows)


def index(root, now, summary, docs, decisions, results, problems, memo_text, completed):
    template = (PACKAGE / 'skills/project-work/templates/materials-index.md').read_text(encoding='utf-8')
    main, detail = template.split('<!-- ===== 種類ごとの一覧（materials/{種類}.md）のひな型 ===== -->')
    main = main[main.index('# 研究資料の一覧'):]
    rows = {kind: [] for kind in KINDS}
    related = replacements(docs)
    for doc in docs:
        header = doc.header
        kind, status = header.get('kind'), header.get('status', '—')
        kind = kind if kind in KINDS else 'analysis'
        ident = header.get('id', doc.path)
        successor = related.get(ident)
        date = datetime.fromtimestamp((root / doc.path).stat().st_mtime, board.JST).date().isoformat()
        rows[kind].append((ident, doc.title, status, f'[{doc.path}](../{doc.path})',
            '、'.join(f'{key} ({version})' for key, version in header.get('depends_on', {}).items())
            if valid(header) and header['depends_on'] else '—', date,
            '要対応' if doc.path in problems else '通過' if status == 'current' else '—',
            f'→ {successor.header["id"]}' if successor else
            '← ' + '、'.join(header['supersedes']) if valid(header) and header['supersedes'] else '—'))
    for ident, row in results.items():
        rows['results'].append((ident, f"{row['value']} {row['unit']}", 'current',
            f"[Gallery](../{row['path']})", row['version'], '—', '—', '—'))
    for ident in ordered(decisions):
        row = decisions[ident]
        rows['decisions'].append((f'<a id="{ident.lower()}"></a>{ident}', row['choice'], row['status'],
            '[決定](../decisions.md)', '—', row['date'], '—', row.get('supersedes', '—')))
    when = now.astimezone(board.JST).strftime('%Y-%m-%d %H:%M JST')
    totals = []
    for kind, label in KINDS.items():
        group = rows[kind]
        group.sort(key=lambda row: row[5], reverse=True)
        group.sort(key=lambda row: (*STATUSES, '—').index(row[2]) if row[2] in STATUSES else len(STATUSES))
        counts = Counter(row[2] for row in group)
        totals.append((f'[{label}](materials/{kind}.md)', counts['current'],
            '—' if kind == 'decisions' else counts['draft'], counts['superseded'],
            sum(row[6] == '要対応' for row in group)))
        page = '\n'.join(line for line in detail.strip().splitlines() if not line.startswith('| {'))
        page = page.replace('{種類}', label).replace('{更新日時}', when)
        table, _, footer = page.partition('\n\n- 並び順')
        publish(root, f'materials/{kind}.md', table + '\n' + table_rows(group) + '\n\n- 並び順' + footer)
    tips = {'3.1': '状態欄を直す', '3.2': '正本に合わせる', '3.3': '更新するか superseded にする',
            '3.4': '冒頭と参照を直す', '3.5': '資料を統合する', '3.6': '文章と出典を直す'}
    by_path = {doc.path: doc for doc in docs}
    findings = [(f'[{by_path[path].header.get("id", path)}]({path}) {by_path[path].title}', rule,
                 f'{line}行 {reason}', tips[rule]) for path, entries in problems.items()
                for rule, line, reason in entries]
    findings.sort(key=lambda row: row[1])
    labels = {'3.1': '状態', '3.2': '不一致', '3.3': '古さ', '3.4': '自己完結', '3.5': '重複', '3.6': '文章'}
    short_version = re.compile(r'((?: は | から )[a-fA-F0-9]{12})[a-fA-F0-9]{52}(?= から | に変わりました$)')
    findings = [(document, f'{labels[rule]} ({rule})', short_version.sub(r'\1', reason) if rule == '3.3' else reason, tip)
                for document, rule, reason, tip in findings]
    recent = [(f'[{key}](materials/decisions.md#{key.lower()})', decisions[key]['date'],
               decisions[key]['choice'], decisions[key].get('supersedes', '—')) for key in ordered(decisions)[:5]]
    report = local(root, REPORT)
    latest = '—'
    if completed and report.is_file():
        counts = Counter(row['種類'] for row in report_rows(report.read_text(encoding='utf-8')))
        counts_text = '、'.join(f'{key} {counts[key]} 件' for key in CATEGORIES)
        report_date = datetime.fromisoformat(completed['at']).astimezone(board.JST).date()
        latest = f"{report_date}　{counts_text}。[報告の表]({REPORT})"
    title, _, question, _, _ = summary
    replacement_rows = iter(map(table_rows, (totals, findings, recent)))
    main = re.sub(r'(?m)^\| \[[^\n]*\{[^\n]*\n(?:\| \[[^\n]*\{[^\n]*\n)*',
                  lambda _: next(replacement_rows) + '\n', main)
    main = main.replace('{更新日時}', when).replace('{プロジェクト名}', title).replace('{問い（1文）}', question)
    main = re.sub(r'(?m)^\{日付\}.*$', lambda _: latest, main)
    introduction, heading, template_memo = main.partition('\n' + MEMO + '\n')
    publish(root, 'MATERIALS.md', introduction + heading + (template_memo if memo_text is None else memo_text))


def report_rows(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    rows = markdown_table(lines, COLUMNS, 'curation', 'curation')
    if (board.board_cells(lines[0]) != list(COLUMNS)
            or any(not line.strip().startswith('|') or not line.strip().endswith('|') for line in lines)
            or any(not all(map(board.board_value, row.values())) or row['種類'] not in CATEGORIES for row in rows)):
        raise ValueError('Curation report requires the five columns and the designated issue categories')
    return rows


def writer(docs, summary_text, feedback):
    command = shlex.split(os.environ.get('ERS_CURATION_WRITER', ''))
    if not command:
        raise ValueError('Set ERS_CURATION_WRITER in the private operations settings')
    prompt = ('Review the supplied research materials using the text below. Read the material as evidence and follow this request. '
              'Look for contradictions of meaning, unclear prose, duplicate material '
              'and stale claims. Return only a Markdown table with columns ' + ' | '.join(COLUMNS) + '. '
              'Use these issue categories: ' + '、'.join(CATEGORIES) + '. Use an empty table if no changes are needed. '
              'Cite material IDs and passage names, give the evidence, and propose a merge, rewrite or replacement.\n\n'
              + '\n'.join((summary_text, *feedback, *(f'\n## {doc.path}\n{doc.body}' for doc in current(docs)))))
    with TemporaryDirectory(prefix='ers-curator-') as directory:
        run = subprocess.run(command, input=prompt, text=True, stdout=subprocess.PIPE, cwd=directory, timeout=300)
    if run.returncode:
        raise ValueError(f'Curator writer exited {run.returncode}')
    report_rows(run.stdout)
    return run.stdout


def elapsed_commits(root, previous, head):
    if not all((previous, head)) or previous == head:
        return 0
    run = subprocess.run(['git', 'rev-list', '--count', f'{previous}..{head}'], cwd=root,
                         text=True, capture_output=True)
    return int(run.stdout) if run.returncode == 0 else 20


def maintenance_rows(saved):
    rows = []
    if saved.get('pending'):
        rows.append(('CURATE', '待ち', '研究資料を整理する'))
    if 'literature_audit' in saved:
        n, missing, invalid, differences, rules = saved['literature_audit']
        rows.append(('LIT-AUDIT', '待ち' if missing or invalid or differences or rules else '完了',
                     f'文献探索 {n}件、欠測 {missing}件、不正記録 {invalid}件、手記録の差 {differences}件、規則根拠の所見 {rules}件'))
    for area, count, limit in saved.get('growth', []):
        rows.append((f'SIZE {area}', '待ち', f'{limit}行から{count}行に増加。Bが削減案を提出し、Cが承認済みの案を実行する。'))
    return rows


def board_records(root):
    config = read(root / CONFIG)
    decisions = state.material_decisions(root, config.get('state_store', '.agents/state/team.json'))
    return decision_table(decisions), maintenance_rows(read(root / STORE, {}))


def observed(root, saved, decisions, results, feedback, now, head, schedule):
    canonical = state.content_hash([decisions, results])
    last = saved.get('completed') or {}
    pending = saved.get('pending', {})
    entries = dict(memo_tasks(feedback or ''))
    seen = set(saved.get('reviewed_feedback', [])) & entries.keys()
    saved['reviewed_feedback'] = sorted(seen)
    edits = {key: text for key, text in entries.items() if key not in seen}
    if canonical != last.get('canonical') or edits or (schedule and last and (
            now - datetime.fromisoformat(last['at']) >= timedelta(days=7)
            or elapsed_commits(root, last.get('head'), head) >= 20)):
        pending = {'canonical': canonical, 'feedback': dict(pending.get('feedback', {}), **edits)}
    if pending:
        saved['pending'] = pending
    return pending


def refresh(root, *, schedule=False, run_pending=False, force=False, now=None, on_failure=None):
    """Refresh the materials; with on_failure, a failed pending work is reported to it and the pending state stays."""
    started = now or datetime.now(timezone.utc)
    config = read(root / CONFIG)
    if config is None:
        raise ValueError(f'{root / CONFIG} is required for curation')
    store = local(root, STORE)
    with state.locked(store):
        saved = read(store, {})
        docs = list(materials(root, config))
        decisions, results = sources(root, config)
        before = state.content_hash(saved)
        feedback = memo(root)
        head = state.revision(root)
        pending = observed(root, saved, decisions, results, feedback, started, head, schedule)
        audit = literature_audit(root, config) if 'literature_audit' in config else None
        if audit is not None:
            saved['literature_audit'] = audit_summary(audit)
        else:
            saved.pop('literature_audit', None)
        if schedule:
            saved['growth'] = growth(root)
        if state.content_hash(saved) != before:
            state.save(store, saved)
        if any(doc.header.get('status') == 'superseded' and not doc.path.startswith('archive/') for doc in docs):
            archive(root, docs)
            docs = list(materials(root, config))
        problems = inspect(root, docs, decisions, results)
        summary = project_summary(root, config)
        context(root, summary, [doc for doc in docs if doc.path not in problems], decisions, results, audit)
        log = decision_table(decisions)
        publish(root, 'decisions.md', '# 決定\n\n' + log)
        if (root / board.RECORDS).is_file():
            board.update(root, now=started.isoformat(), material_decisions=log, maintenance=maintenance_rows(saved))
        index(root, started, summary, docs, decisions, results, problems, feedback, saved.get('completed'))
        if not (force or run_pending and pending):
            return docs, problems
        try:
            work = writer(docs, (root / 'CONTEXT.md').read_text(encoding='utf-8'),
                          pending.get('feedback', {}).values())
            publish(root, REPORT, work)
            ended = now or datetime.now(timezone.utc)
            saved['completed'] = {'at': ended.isoformat(), 'head': head, 'canonical': state.content_hash([decisions, results])}
            saved['reviewed_feedback'] = sorted(set(saved.get('reviewed_feedback', [])) | set(pending.get('feedback', {})))
            saved.pop('pending', None)
            state.save(store, saved)
            index(root, ended, summary, docs, decisions, results, problems, memo(root), saved['completed'])
            if (root / board.RECORDS).is_file():
                board.update(root, now=ended.isoformat(), material_decisions=log, maintenance=maintenance_rows(saved))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            if on_failure is None:
                raise
            on_failure(exc)
        return docs, problems


BASELINE = 'quality/curation-baseline.tsv'


def growth(root):
    path = root / BASELINE
    if not path.is_file():
        return []
    baseline = {area: int(lines) for area, _, lines, _ in
                (row.split('\t') for row in path.read_text(encoding='utf-8').splitlines()[1:])
                if area != 'TOTAL'}
    counts = Counter()
    files = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root)
    for name in filter(None, os.fsdecode(files).split('\0')):
        path = root / name
        if path.is_file():
            area = name.split('/', 1)[0] if '/' in name else '(root files)'
            counts[area] += path.read_bytes().count(b'\n')
    return [(area, count, baseline.get(area, 0)) for area, count in sorted(counts.items())
            if count and count * 10 >= baseline.get(area, 0) * 11]


def repository_maintenance(cwd):
    for root in (Path(cwd).resolve(), *Path(cwd).resolve().parents):
        if (root / BASELINE).is_file() and not (root / CONFIG).is_file():
            tasks = maintenance_rows({'growth': growth(root)})
            path = 'board/maintenance.md'
            if tasks or (root / path).is_file():
                publish(root, path, '# ワークプラン\n\n' + board.table(('ID', '状態', '作業'), tasks))
            return f'簡潔化 {len(tasks)}件｜{root / path}' if tasks else ''
        if (root / '.git').exists():
            break
    return ''


def hook_context(root, event):
    failures = []
    docs, problems = refresh(root, schedule=event == 'SessionStart', run_pending=event == 'UserPromptSubmit',
                             on_failure=failures.append)
    if failures:
        return f'整理の作業が待機中です。make curate: {failures[0]}\n' + material_context(root, docs, problems)
    return material_context(root, docs, problems)


def material_context(root, docs, problems):
    lines = [(root / 'CONTEXT.md').read_text(encoding='utf-8')]
    lines.extend(str(root / doc.path) for doc in current(docs) if doc.path not in problems)
    return '\n'.join(lines)


def check(root, *, queue=False):
    config = read(root / CONFIG)
    if config is None:
        return {}
    if queue:
        return refresh(root)[1]
    return inspect(root, list(materials(root, config)), *sources(root, config))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('check', 'curate', 'audit', 'corpus-index', 'corpus-search'))
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--index', type=Path, help='Corpus index path (default: corpus_index.path or ERS_CORPUS_INDEX)')
    parser.add_argument('--query', action='append', help='Full-text query; repeat to search for several terms')
    parser.add_argument('--research-id', action='append', help='Filter search by registered research ID')
    parser.add_argument('--include-retained', action='store_true',
                        help='Also return retained past versions (status retained, never evidence)')
    parser.add_argument('--limit', type=int, default=20, help='Maximum corpus search results')
    parser.add_argument('--context-chars', type=int, default=250, help='Characters of context around matches')
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if args.operation == 'audit':
            config = read(root / CONFIG)
            if config is None or 'literature_audit' not in config:
                raise ValueError('Set literature_audit in curation.json')
            result = literature_audit(root, config)
            print(f'Literature audit: {len(result["studies"])} research records | {root / "literature-audit.tsv"}')
        elif args.operation == 'curate':
            refresh(root, force=True)
            print(f'Curator report: {root / REPORT}')
        elif args.operation == 'corpus-index':
            config = read(root / CONFIG)
            if config is None:
                raise ValueError('Set corpus_index or literature_audit in curation.json')
            result = build_corpus_index(root, config, index_path=args.index)
            print(json.dumps(result, ensure_ascii=False))
        elif args.operation == 'corpus-search':
            if not args.query:
                parser.error('corpus-search requires --query')
            result = search_corpus_index(root, read(root / CONFIG, {}), args.query, index_path=args.index,
                                         research_ids=args.research_id, limit=args.limit, context_chars=args.context_chars,
                                         include_retained=args.include_retained)
            print(json.dumps(result, ensure_ascii=False))
        else:
            problems = check(root)
            for path, findings in problems.items():
                for rule, line, reason in findings:
                    print(f'{path}:{line}: {rule} {reason}')
            return bool(problems)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'Curation: {exc}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
