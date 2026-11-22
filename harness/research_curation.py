#!/usr/bin/env python3
"""Project and check research materials from their canonical sources."""

import argparse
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
from research_task import board_purpose, board_sections, board_title, markdown_table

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
        successor = successors[doc.header['id']]
        seen = {doc.header['id']}
        while successor.header['status'] == 'superseded':
            key = successor.header['id']
            if key in seen or key not in successors:
                raise ValueError(f'No live replacement for {doc.path}')
            seen.add(key)
            successor = successors[key]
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
    return '参照先なし'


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
            continue
        if archived:
            issues.append(('3.1', 1, 'archive/ の資料には superseded を指定してください'))
            continue
        if doc.header['status'] != 'current':
            continue
        issues.extend(reference_issues(doc, decisions, results, by_id))
        for key, pinned in doc.header['depends_on'].items():
            version = dependency_version(root, key, decisions, results, by_id)
            if version != pinned:
                issues.append(('3.3', 1, f'{key} は {pinned} から {version} に変わりました'))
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


def context(root, summary, docs, decisions, results):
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


def refresh(root, *, schedule=False, run_pending=False, force=False, now=None):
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
        if schedule:
            saved['growth'] = growth(root)
        if state.content_hash(saved) != before:
            state.save(store, saved)
        if any(doc.header.get('status') == 'superseded' and not doc.path.startswith('archive/') for doc in docs):
            archive(root, docs)
            docs = list(materials(root, config))
        problems = inspect(root, docs, decisions, results)
        summary = project_summary(root, config)
        context(root, summary, [doc for doc in docs if doc.path not in problems], decisions, results)
        log = decision_table(decisions)
        publish(root, 'decisions.md', '# 決定\n\n' + log)
        if (root / board.RECORDS).is_file():
            board.update(root, now=started.isoformat(), material_decisions=log, maintenance=maintenance_rows(saved))
        index(root, started, summary, docs, decisions, results, problems, feedback, saved.get('completed'))
        if not (force or run_pending and pending):
            return docs, problems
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
    docs, problems = refresh(root, schedule=event == 'SessionStart')
    if event == 'UserPromptSubmit' and read(root / STORE, {}).get('pending'):
        try:
            docs, problems = refresh(root, run_pending=True)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            return f'整理の作業が待機中です。make curate: {exc}\n' + material_context(root, docs, problems)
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
    parser.add_argument('operation', choices=('check', 'curate'))
    parser.add_argument('--root', type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if args.operation == 'curate':
            refresh(root, force=True)
            print(f'Curator report: {root / REPORT}')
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
