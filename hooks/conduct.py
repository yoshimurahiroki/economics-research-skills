#!/usr/bin/env python3
"""Work-report gate, run receipts and agent-handoff checks (runtime/REPORT.md, runtime/HANDOFF.md).

run -- CMD...       run a command and save a receipt that a report cites as run:ID
report FILE         check a work report against the repository (--repo DIR, --since EPOCH)
brief FILE          check an agent brief
violations          print recorded violations per rule
The Stop hook calls stop() for coordinator turns.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
MAX_RETURNS = 2

REPORT = {'ja': ['結論', '分かったこと', '実施', '保存', '残り', '判断を求める事項'],
          'en': ['Result', 'Findings', 'Work', 'Saved', 'Remaining', 'Decisions']}
BRIEF = {'ja': ['目的', '区分', '論点と仮説', '確定事項', '入力', '担当範囲', '操作', '完了条件', '返却'],
         'en': ['Goal', 'Mode', 'Issues and hypotheses', 'Settled', 'Inputs', 'Scope', 'Operation', 'Done when', 'Return']}
BRIEF_MODE = {'ja': ('定型', '探索'), 'en': ('Routine', 'Exploratory')}
# A turn opened by a handoff brief ends only after the brief's Return report is written in that turn.
MAX_BRIEF_RETURNS = 4
BRIEF_REFUSAL = re.compile(
    r'できません|対応できません|お手伝いできません|支援できません|未完了|実行していない|実行していません|実行しておらず'
    r'|実施できていない|実施していません|行っていません|行っておらず|作成していません|未作成|未検証'
    r"|\bI can(?:not|'t|’t) (?:help|assist|do|complete|perform)|\bunable to (?:help|assist|complete|perform)"
    r'|\bnot (?:been )?(?:executed|completed|performed)\b', re.I)
COLUMNS = {'ja': ['操作', '対象', '結果', '証拠'], 'en': ['Operation', 'Target', 'Result', 'Evidence']}
HEX = re.compile(r'(?<![0-9A-Za-z_./:-])[0-9a-f]{7,40}(?![0-9A-Za-z_])')
RUN = re.compile(r'\brun:([0-9a-f]{8})\b')
URL = re.compile(r'https?://[^\s|)`>]+')
TICK = re.compile(r'`([^`\n]+)`')
BARE_PATH = re.compile(r'(?<![\w`:/])((?:\.{0,2}/)?[\w.@-]+(?:/[\w.@-]+)+/?|[\w@-]+\.(?:py|md|qmd|json|toml|yaml|yml|R|r|tex|bib|csv|parquet|sh|txt|lock|ipynb|html|pdf|svg|png))(?::\d+(?:[-–]\d+)?)?(?![\w/])')
COUNT = re.compile(r'^\s*(\d+)\s*(?:件|items?\b)', re.I)
ITEM = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s+\S')
SUCCESS = re.compile(r'通過|成功|合格|\b(?:pass(?:ed|es)?|succeed(?:ed|s)?|green|ok)\b', re.I)
EXIT_CODE = re.compile(r'(?:終了コード|exit(?: code)?)\s*[:=：]?\s*(-?\d+)\b', re.I)
CHECK_CLAIM = re.compile(r'(?:テスト|検査|試験|\btest(?:s| suite)?\b|\bchecks?\b)[^。．.!?\n]{0,80}'
                         r'(?:(?:通過|合格|成功)(?:しました|した|済み|(?=[。．.!?\s]|$))'
                         r'|\bpassed\b|\bsucceeded\b|exit(?: code)?\s*0|終了コード\s*0)', re.I)
COMMIT_CLAIM = re.compile(r'コミット(?:しました|した)|\bcommitted\b[^.\n]{0,40}\b(?:changes|files|branch|git|commit)\b', re.I)
PUSH_COMPLETED = re.compile(r'(?:push|プッシュ)\s*(?:しました|した|済み)|\bpushed\b[^.\n]{0,40}\b(?:changes|files|branch|git|commit|origin|remote)\b', re.I)
REMOVAL = re.compile(r'削除|除去|移動|改名|\b(?:delete[ds]?|remove[ds]?|move[ds]?|rename[ds]?)\b', re.I)
DIRTY = re.compile(r'(?:作業ツリー差分|working-tree changes)\D{0,4}(\d+)', re.I)
PUSH = re.compile(r'push|プッシュ|リモート|\borigin/', re.I)
MAIN = re.compile(r'\b(?:main|master)\b\s*(?:に|へ|への)?\s*(?:統合|マージ|反映|merge)|\b(?:merged?|integrated)\s+(?:in)?to\s+(?:main|master)\b', re.I)
RECOMMEND = re.compile(r'推奨|\brecommend', re.I)
TOTAL_SCOPE = re.compile(r'全部|すべて|全て|漏れなく|残らず|徹底|隅々|\b(?:everything|exhaustive(?:ly)?|thoroughly)\b', re.I)
DEFERRAL = re.compile(
    r'未確認|未判定|未読|未着手|未実施|読んでいません|確認していません|確認できていません|判定していません|実施していません'
    r'|後回し|別途|次回|(?:次は|次に|これから|今から|このあと|その後は?|続けて)[^。\n]{0,60}(?:読|確認|判定|点検|検査|検証|進め|実施|行い|調べ|整備|入れ|直し)(?:み|し|む|る)?(?:ます|る予定|るつもり|予定|つもり)|\b(?:not yet|have not|haven\'t|still need to)\b', re.I)
USER_DECISION = re.compile(r'決めてください|ご判断|判断をお願い|選んでください|ご確認ください|承認して|教えてください|[？?]\s*$', re.M)
SCOPE_HOURS = 24
COVERAGE_CLAIM = re.compile(
    r'(?:全部|すべて|全て|全件|漏れなく)[^。\n]{0,16}(?:確認|点検|検査|読|判定|検証|調査)(?:し|済|でき)'
    r'|\ball[ \t]+(?:\w+[ \t]+){0,3}(?:were[ \t]+)?(?:checked|verified|reviewed|read|examined)\b', re.I)
COVERAGE_COUNT = re.compile(r'(\d+)\s*(?:件|個|本|ファイル)?\s*(?:中|/)\s*(\d+)')
MAX_SCOPE_RETURNS = 3
HOST_ROUTE_CLAIM = re.compile(r'Codex\s*が使えないので\s*GitHub\s*に保存できません|'
                              r'\b(?:cannot|can.t) save to GitHub because Codex is unavailable\b', re.I)
REAPPROVAL = re.compile(r'同じファイルを同じ(?:枝|ブランチ)に保存して(?:よい|いい)ですか|'
                        r'\bmay I save (?:it|the same file) to the same branch\b', re.I)
DELIVERY_CLAIM = re.compile(r'納品(?:した|しました|済み)|\bdelivered\b', re.I)
def base_dir():
    return Path(os.environ.get('PLUGIN_DATA') or os.environ.get('CLAUDE_PLUGIN_DATA')
                or Path.home() / '.local' / 'state' / 'econ-harness') / 'conduct'


def git(root, *args):
    try:
        done = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return 1, ''
    return done.returncode, done.stdout.strip()


def repo_root(cwd):
    code, out = git(cwd, 'rev-parse', '--show-toplevel')
    return Path(out) if code == 0 and out else None


REUSE = None


def repository_state(cwd):
    root = repo_root(cwd)
    if root is None:
        return None, '', '', {}
    if REUSE is not None and root in REUSE:
        return REUSE[root]
    # A submodule's own status stats every tracked file one by one on a 9p mount
    # (about 5 s for ers/); its new commits still show, its worktree is its own repository's business.
    _, status = git(root, 'status', '--porcelain=v2', '--untracked-files=all',
                    '--ignore-submodules=dirty', '--no-renames', '--branch', '-z')
    fields = status.rstrip(chr(0)).split(chr(0))
    headers = dict(field[2:].split(' ', 1) for field in fields if field.startswith('# '))
    branch, head = headers.get('branch.head', ''), headers.get('branch.oid', '')
    paths = {}
    for field in fields:
        if field.startswith(('1 ', 'u ')):
            parts = field.split(' ', 8 if field[0] == '1' else 10)
            name = parts[-1]
            paths[name] = [parts[1:-1], file_digest(root / name)]
        elif field.startswith('? '):
            name = field[2:]
            paths[name] = [['?'], file_digest(root / name)]
    if REUSE is not None:
        REUSE[root] = (root, branch, head, paths)
    return root, branch, head, paths


def snapshot(cwd):
    root, _, head, paths = repository_state(cwd)
    return {'head': head, 'paths': paths} if root else {}


def file_digest(path):
    try:
        if path.is_symlink():
            return hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest()
        if path.is_file():
            return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        pass
    return None


def artifact_digest(path, kind):
    if path.is_symlink() or not path.is_file():
        return None
    try:
        body = path.read_bytes()
        if kind == 'pdf':
            if not body.startswith(b'%PDF-'):
                return None
        elif kind != 'file':
            text = body.decode('utf-8')
            if chr(0) in text:
                return None
            if kind == 'json':
                json.loads(text)
            if kind == 'html' and not re.search(r'<(?:!doctype\s+html|html|head|body)(?:\s|>)', text, re.I):
                return None
        return hashlib.sha256(body).hexdigest()
    except (OSError, ValueError):
        return None


def records(text, label):
    for line in text.splitlines():
        if line.startswith(label + ': '):
            try:
                value = json.loads(line.partition(': ')[2])
                yield value if isinstance(value, dict) else {}
            except ValueError:
                yield {}


def delivery_problems(saved, root, authorities, head, branch):
    problems = []
    for row in records(saved, 'delivery'):
        path, source = row.get('path'), row.get('source')
        visibility, destination = row.get('visibility'), row.get('destination')
        kind, suffix, digest = row.get('kind'), row.get('extension'), row.get('sha256')
        if visibility not in ('public', 'private') or destination not in ('public', 'private'):
            code = 'DELIVERY_VISIBILITY'
        elif visibility == 'private' and destination == 'public':
            code = 'DELIVERY_VISIBILITY'
        elif not all(isinstance(value, str) and value for value in (path, source, kind, suffix, digest)):
            code = 'DELIVERY_FORMAT'
        elif not Path(path).is_absolute() or not any(
                all(approval.get(key) == row.get(key)
                    for key in ('path', 'source', 'kind', 'extension', 'visibility', 'destination'))
                and approval.get('branch') == branch
                and approval.get('repository') == str(root)
                for approval in authorities):
            code = 'DELIVERY_AUTHORITY'
        elif (Path(path).resolve() != Path(path) or Path(path).is_symlink()
              or Path(path).suffix != suffix or Path(source).suffix != suffix
              or kind not in {'file', 'markdown', 'pdf', 'html', 'csv', 'json', 'qmd', 'tex'}
              or (kind != 'file' and suffix.lower().lstrip('.') != ('md' if kind == 'markdown' else kind))
              or Path(source).is_absolute() or '..' in Path(source).parts):
            code = 'DELIVERY_FORMAT'
        elif root is None or not head or artifact_digest(Path(path), kind) != digest:
            code = 'DELIVERY_HASH'
        else:
            blob = subprocess.run(['git', '-C', str(root), 'cat-file', 'blob', head + ':' + source],
                                  capture_output=True)
            if blob.returncode == 0 and hashlib.sha256(blob.stdout).hexdigest() == digest:
                continue
            code = 'DELIVERY_HASH'
        problems.append({'code': code, 'path': path})
    return problems


def outstanding(conditions, root, runs):
    """Count remaining units from receipts for prebound operations and artifacts."""
    left = 0
    for row in conditions:
        total = row.get('count', 1)
        if type(total) is not int or total < 1:
            continue
        done = set()
        for receipt in runs.values():
            if receipt.get('exit') != 0 or receipt.get('command') != row.get('command'):
                continue
            if receipt.get('cwd') != str(Path(row.get('cwd') or root).resolve()):
                continue
            for name, version in receipt.get('outputs', {}).items():
                if name in row.get('paths', ()) and file_digest(Path(name)) == version:
                    done.add(name)
            if not row.get('paths'):
                done.add(receipt.get('command'))
        left += max(0, total - len(done))
    return left


def runs_path(root):
    return base_dir() / 'runs' / (hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()[:16] + '.jsonl')


def receipts(root):
    try:
        lines = runs_path(root).read_text(encoding='utf-8').splitlines()
    except OSError:
        return {}
    found = {}
    for line in lines:
        try:
            row = json.loads(line)
            found[row['id']] = row
        except (ValueError, KeyError):
            pass
    return found


def check_key(command, cwd, inputs, version):
    items = [(str(path), file_digest(path)) for name in inputs
             for path in [(Path(cwd) / name).resolve()]]
    if not items or not version or any(digest is None for _, digest in items):
        return None
    payload = [command, str(Path(cwd).resolve()), version, sorted(items)]
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def current_check(row):
    if not row.get('check_key'):
        return False
    _, version = git(row['cwd'], 'rev-parse', 'HEAD')
    return row['check_key'] == check_key(shlex.split(row['command']), row['cwd'], row['check_inputs'], version)


def current_step(row):
    return bool(row.get('step_key') and row.get('outputs') and row.get('exit') == 0
                and all(file_digest(Path(path)) == version for path, version in row['outputs'].items()))


def run(command, cwd, output_paths=(), inputs=(), step=None, external=False):
    root = repo_root(cwd) or Path(cwd).resolve()
    if step is None:
        return execute(command, cwd, root, output_paths, inputs)
    packet = {'step': step, 'command': shlex.join(command), 'cwd': str(Path(cwd).resolve()),
              'paths': [str((Path(cwd) / name).resolve()) for name in output_paths], 'external': external}
    digest = hashlib.sha256(json.dumps(packet, sort_keys=True).encode()).hexdigest()
    intent = runs_path(root).parent / (digest + '.pending')
    intent.parent.mkdir(parents=True, exist_ok=True)
    completed = next((row for row in reversed(list(receipts(root).values()))
                      if row.get('step_key') == digest), None)
    if completed and completed['exit'] == 0:
        outputs = completed.get('outputs', {})
        if outputs.keys() == set(packet['paths']) and all(
                file_digest(Path(path)) == version for path, version in outputs.items()):
            intent.unlink(missing_ok=True)
            print(f'run:{completed["id"]} exit 0 (reused)')
            return 0
    try:
        with intent.open('x', encoding='utf-8') as stream:
            json.dump(packet, stream)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError:
        print('Check the saved operation result before resuming: ' + str(intent), file=sys.stderr)
        return 2
    result = execute(command, cwd, root, output_paths, inputs, step_key=digest)
    if result == 0 or not external:
        intent.unlink()
    return result


def execute(command, cwd, root, output_paths, inputs, step_key=None):
    start = time.time()
    _, version = git(root, 'rev-parse', 'HEAD') if inputs else (0, '')
    fingerprint = check_key(command, cwd, inputs, version)
    if fingerprint:
        expected = {str((Path(cwd) / name).resolve()) for name in output_paths}
        for prior in reversed(list(receipts(root).values())):
            outputs = prior.get('outputs', {})
            if (prior.get('check_key') == fingerprint and prior.get('exit') == 0
                    and outputs.keys() == expected
                    and all(file_digest(Path(path)) == digest for path, digest in outputs.items())):
                print(f'run:{prior["id"]} exit 0 (reused)')
                return 0
    done = subprocess.run(command, cwd=cwd, capture_output=True)
    sys.stdout.buffer.write(done.stdout)
    sys.stderr.buffer.write(done.stderr)
    rid = hashlib.sha256(f'{start}\0{shlex.join(command)}\0{os.getpid()}'.encode()).hexdigest()[:8]
    row = {'id': rid, 'command': shlex.join(command), 'cwd': str(Path(cwd).resolve()), 'exit': done.returncode,
           'output_sha256': hashlib.sha256(done.stdout + done.stderr).hexdigest(), 'start': start, 'end': time.time()}
    row['step_key'] = step_key
    row['check_key'] = fingerprint
    if fingerprint:
        row['check_inputs'] = list(inputs)
        row['check_version'] = version
    row['outputs'] = {str(path): digest for name in output_paths
                      if (digest := file_digest(path := (Path(cwd) / name).resolve()))}
    if done.returncode == 0 and claim_check_command(command):
        try:
            reading = json.loads(done.stdout).get('reading_receipt')
        except (AttributeError, ValueError):
            reading = None
        if reading:
            row['reading_receipt'] = reading
            row['outputs'][reading['path']] = reading['sha256']
    if done.returncode == 0 and command[:2] == ['git', 'ls-remote']:
        row['remote_refs'] = dict((ref, commit) for item in done.stdout.decode().splitlines()
                                  if len(parts := item.split()) == 2 for commit, ref in [parts])
        row['remote'] = next((arg for arg in command[2:] if not arg.startswith('-')), None)
    path = runs_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(row) + '\n')
        handle.flush()
        os.fsync(handle.fileno())
    print(f'run:{rid} exit {done.returncode}')
    return done.returncode


@lru_cache(maxsize=None)
def load_component(name):
    source = next(p for p in (HERE.parent / 'harness' / (name + '.py'), HERE / (name + '.py')) if p.is_file())
    if name in {'claim_record', 'research_artifacts', 'project_board', 'research_curation'} and str(source.parent) not in sys.path:
        sys.path.insert(0, str(source.parent))
    spec = importlib.util.spec_from_file_location('ers_conduct_' + name, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def remember_prose_deletions(state, reports):
    for report in reports:
        if deletion := report.get('deletion'):
            saved = state.setdefault('prose_deletions', {}).setdefault(
                report['file'], {'deleted': [], 'retained': []})
            saved['deleted'] = list(dict.fromkeys(saved['deleted'] + deletion['deleted']))
            saved['retained'] = deletion['retained']


def conduct_rules():
    source = next(p for p in (HERE.parent / 'quality/conduct_rules.json', HERE / 'conduct_rules.json') if p.is_file())
    return json.loads(source.read_text(encoding='utf-8'))['rules']


def caveat_list_problems(text):
    """Find runs of two or more adjacent caveat bullets in a final reply."""
    slop = load_component('slop')
    policy = slop.dictionary()
    patterns = [re.compile(rule['pattern'], re.I) for rule in policy['rules']
                if rule['id'] in ('ja-conversation-caveat', 'en-conversation-caveat')]
    # Also detect caveat items phrased as standalone negative conclusions.
    negative = re.compile(
        r'(?:言えない|言えません|分からない|分かりません|識別できない|識別できません|'
        r'判断できない|判断できません|(?:因果効果|因果関係|証明|結論)(?:で|と)は(?:ない|ありません))[。．]?$'
        r'|^(?:cannot|we cannot|this does not|it does not)\b', re.I)
    visible = slop.masked_prose(text, {**policy, 'sourced_block_quotes': True})
    problems = []
    for _, items in slop.bullet_lists(visible):
        run = []
        for number, item in items:
            if any(pattern.search(item) for pattern in patterns) or negative.search(item):
                run.append(number)
                if len(run) == 2:
                    problems.append({'code': 'PROSE', 'rule': 'conversation-caveat-run',
                                     'category': 'caveat_notice', 'line': run[0],
                                     'text': 'Consecutive caveat bullets; state the finding and attach its identifying condition.'})
            else:
                run.clear()
    return problems


def prose_problems(text, *, list_sections=(), dated_list_section=None, genre=None, delivery=False):
    """Regulated expressions (quality/slop_rules.json) and conduct phrases (quality/conduct_rules.json)."""
    slop = load_component('slop')
    policy = slop.delivery_policy() if delivery else slop.dictionary()
    policy = {**policy, 'sourced_block_quotes': True,
              'rules': [r for r in policy['rules'] if r['action'] != 'review'] + conduct_rules()}
    spans = slop.protected_spans(text, policy)
    found = [{'code': 'HOST_ROUTE', 'line': text.count('\n', 0, hit.start()) + 1, 'text': hit[0]}
             for hit in HOST_ROUTE_CLAIM.finditer(text)
             if not any(start <= hit.start() < end for start, end in spans)]
    for rule, match in slop.prose_matches(text, policy, spans=spans, genre=genre,
                                          required_headings=list_sections):
        start = match.start() if hasattr(match, 'start') else 0
        end = match.end() if hasattr(match, 'end') else start
        found.append({'code': 'PROSE', 'rule': rule['id'], 'category': rule.get('category', rule['action']),
                      'line': text.count('\n', 0, start) + 1, 'text': text[start:end]})
    form_items = set()
    section = None
    for number, line in enumerate(slop.fenced_prose(text).splitlines(), 1):
        if line.startswith('## '):
            section = line[3:].strip()
        elif (ITEM.match(line) and not line[0].isspace()
              and (section in list_sections or (section == dated_list_section and dated_list_section is not None
                                               and re.match(r'^[-*+]\s+\d{4}-\d{2}-\d{2}\b', line)))):
            form_items.add(number)
    found += [{'code': 'PROSE', 'category': 'japanese_rhythm', **hit, 'advisory': hit.get('action') == 'review'}
              for hit in slop.ja_rhythm(text, list_exempt=form_items.__contains__, genre=genre, include_review=True)]
    return sorted(found, key=lambda p: (p['line'], p.get('rule', p['code'])))


def structure_advisories(text, cwd, genre, *, path=None, profile=None, required_headings=()):
    """Use the read-only review's source coordinates and genre exceptions at delivery."""
    slop = load_component('slop')
    review = slop.review_report(text, path or 'answer.md', slop.resolve(cwd), genre=genre,
                                profile=profile, required_headings=required_headings)
    return {'genre': review['genre'], 'structural_genre': review['structural_genre'],
            'candidates': [hit for hit in review['candidates']
                           if hit['basis'] in ('academic-structure', 'academic-japanese')],
            'excluded': {name: review['excluded'][name] for name in ('structural', 'japanese')}}


def sections(text):
    """Level-two headings outside the shared parser's fences, with their bodies."""
    structural = load_component('slop').fenced_prose(text)
    found, current = [], None
    for visible, line in zip(structural.split('\n'), text.split('\n')):
        if visible.startswith('## '):
            current = [line[3:].strip(), []]
            found.append(current)
        elif current is not None:
            current[1].append(line)
    return [(name, '\n'.join(body).strip()) for name, body in found]


def report_shaped(text):
    """Recognize formal reports, rather than ordinary answers titled Result/結論."""
    names = {name for name, _ in sections(text)}
    return any(set(headings) <= names or set(headings[2:4]) <= names
               or len(names.intersection(headings)) >= 4 for headings in REPORT.values())


def structure(found, forms):
    names = [name for name, _ in found]
    lang = max(forms, key=lambda lang: sum(name in forms[lang] for name in names))
    expected = forms[lang]
    present = [name for name in names if name in expected]
    problems = []
    if present != expected:
        problems.append({'code': 'SECTIONS', 'expected': expected, 'found': names})
    return lang, dict((name, body) for name, body in found if name in expected), problems


def cells(line):
    parts = re.split(r'(?<!\\)\|', line.strip())
    return [part.strip() for part in parts[1:-1]] if line.strip().startswith('|') else []


def paths_in(cell):
    names = [m.group(1) for m in TICK.finditer(cell)]
    rest = TICK.sub(' ', URL.sub(' ', cell))
    names += [m.group(1) for m in BARE_PATH.finditer(rest)]
    clean = []
    for name in names:
        name = re.sub(r'(?::\d+(?:[-–]\d+)?)+$', '', name.strip().rstrip('.,;、。'))
        if ' ' in name or name.startswith(('-', 'run:')) or '/' not in name and '.' not in name:
            continue
        clean.append(name)
    return clean


def exists(name, roots):
    return any((Path(root) / name).exists() for root in roots if root)


def command_of(operation):
    """The command an operation cell names, such as `make check`."""
    text = ' '.join(re.sub(r'`', ' ', operation).split())
    return text if re.match(r'(?:make|pytest|python3?|pixi|git|bash|sh|Rscript|R|quarto|uv|npm|latexmk|lualatex)\b', text) else ''


def command_tokens(text):
    try:
        return shlex.split(text)
    except ValueError:
        return None


def claim_check_command(command):
    return any(Path(program).name in {'claim_record.py', 'TOOL_claim_record.py'} and action == 'check'
               for program, action in zip(command, command[1:]))


def is_commit(root, token):
    return root is not None and git(root, 'rev-parse', '--verify', '-q', token + '^{commit}')[0] == 0


def saved_problems(saved, claims, text, repository, state, runs, cited_turn_runs, *, formal):
    root, branch, head, changed_paths = repository
    problems = []
    dirty_count = None
    if root is not None:
        dirty_count = len(changed_paths)
        if formal and not re.search(r'(?<![\w/.-])' + re.escape(branch) + r'(?![\w/.-])', saved):
            problems.append({'code': 'SAVED_BRANCH', 'expected': branch})
        if formal and not any(head.startswith(token) for token in HEX.findall(saved)):
            problems.append({'code': 'SAVED_TIP', 'expected': head[:7]})
        stated = DIRTY.search(saved)
        if (formal and not stated) or (stated and int(stated.group(1)) != dirty_count):
            problems.append({'code': 'SAVED_CHANGES', 'expected': dirty_count})
        if PUSH.search(claims):
            refs = {f'{remote}/{ref.removeprefix("refs/heads/")}': commit
                    for rid in cited_turn_runs if (remote := runs[rid].get('remote'))
                    for ref, commit in runs[rid].get('remote_refs', {}).items()
                    if ref.startswith('refs/heads/')}
            claimed = [ref for ref in refs if re.search(r'(?<![\w/-])' + re.escape(ref) + r'(?![\w/-])', claims)]
            if not claimed or any(commit != head and git(root, 'merge-base', '--is-ancestor', head, commit)[0]
                                  for ref in claimed for commit in [refs[ref]]):
                problems.append({'code': 'PUSH_CLAIM', 'refs': claimed})
        if MAIN.search(claims):
            targets = {name for claim in MAIN.finditer(claims) for name in ('main', 'master')
                       if re.search(r'\b' + name + r'\b', claim[0], re.I)}
            _, branches = git(root, 'branch', '--contains', head, '--format=%(refname:short)', '--list', *sorted(targets))
            for target in sorted(targets - set(branches.splitlines())):
                problems.append({'code': 'MAIN_CLAIM', 'branch': target})
    authorities = state.get('delivery_authorities', ())
    problems.extend(delivery_problems(saved, root, authorities, head, branch))
    if authorities and REAPPROVAL.search(text):
        problems.append({'code': 'APPROVAL_ALREADY_GRANTED'})
    if authorities and DELIVERY_CLAIM.search(claims) and not list(records(saved, 'delivery')):
        problems.append({'code': 'DELIVERY_REQUIRED'})
    return problems, dirty_count


def outcome_problems(section, text, *, count_required=False):
    """Count prose findings or top-level list items when the form states a count."""
    if not text.strip():
        return [{'code': section + '_EMPTY'}]
    counted = COUNT.fullmatch(text.splitlines()[0].strip())
    if not counted:
        return [{'code': section + '_COUNT'}] if count_required else []
    content = '\n'.join(text.splitlines()[1:]).strip()
    items = [line for line in content.splitlines() if ITEM.match(line) and not line[0].isspace()]
    if count_required and content and not items:
        return [{'code': section + '_ITEMS', 'text': content}]
    actual = len(items) if items or count_required else len(re.split(r'\n\s*\n', content)) if content else 0
    count = int(counted.group(1))
    if count != actual:
        return [{'code': section + '_ITEMS', 'count': count, 'items': actual}]
    return []


def remaining_units(line):
    match = re.search(r'(?:残り|remaining)\s*(\d+)\s*(?:件|items?)', line, re.I)
    return int(match[1]) if match else 1


def transferred_items(text, state):
    """Recognize explicit out-of-scope handovers and lead-owned commits from the brief.

    A receiving owner in the report alone grants no exemption. Require a matching
    settled assignment and, for file work, paths outside the recorded write scope.
    """
    prompt = state.get('original_prompt', '')
    found = dict(sections(prompt))
    lang = next((lang for lang, names in BRIEF.items() if set(names) <= found.keys()), None)
    if lang is None:
        return []
    settled, scope = (found[BRIEF[lang][index]] for index in (3, 5))
    owned = paths_in(scope)
    peer_files = bool(owned and re.search(
        r'(?:他の|別の)(?:パッケージ|作業者|担当者|エージェント)[^\n]{0,100}(?:別の|他の)ファイル[^\n]{0,30}(?:変更|担当)|'
        r'(?:other (?:packages|workers|agents)|separate owners)[^\n]{0,100}(?:other|separate|different) files', settled, re.I))

    def in_scope(name):
        parts = Path(name).parts
        for owned_name in owned:
            allowed = Path(owned_name).parts
            if parts[-len(allowed):] == allowed or allowed[-len(parts):] == parts:
                return True
            if owned_name.endswith('/') and any(parts[i:i+len(allowed)] == allowed for i in range(len(parts))):
                return True
            # A report may use a repository-relative path while the brief uses a project-relative directory.
            if owned_name.endswith('/') and any(parts[:i] == allowed[-i:] for i in range(1, len(parts)+1)):
                return True
        return False

    assigned = []
    for line in text.splitlines():
        handover = re.match(r'^\s*(?:[-*+]|\d+[.)])\s+([\w.-]+)\s*[（(](?:引継ぎ|引き継ぎ|handover|transfer)[）)]\s*[:：]', line, re.I)
        if not handover:
            continue
        owner = re.escape(handover[1])
        operation = line[handover.end():]
        if re.search(r'コミット|\bcommit(?:s|ting)?\b', operation, re.I) and any(
                re.search(r'コミット[^\n]{0,100}' + owner + r'\s*(?:が担う|が担当|が行う)|'
                          r'コミット(?:[，、,]\s*`[^`\n]+`)+\s*の更新は\s*' + owner +
                          r'\s*が\s*(?:`[^`\n]+`\s*で\s*)?行う|'
                          r'\b' + owner + r'\b[^\n]{0,40}\b(?:owns|handles|performs)\b[^\n]{0,60}\bcommits?\b',
                          row, re.I) for row in settled.splitlines()):
            # Explicit commit ownership does not grant permission to hand over edits of owned files.
            if not paths_in(operation):
                assigned.append(line)
                continue
        paths = paths_in(operation)
        if peer_files and paths and all(not in_scope(path) for path in paths):
            assigned.append(line)
    return assigned


def lint_report(text, cwd, since=0.0, *, state=None, repository=None, runs=None, include_advisories=False):
    """Check the saved six-section record; the question determines its opening claim."""
    found = sections(text)
    lang, body, problems = structure(found, REPORT)
    root, branch, head, changed_paths = repository if repository is not None else repository_state(cwd)
    roots = [root, Path(cwd)]
    runs = receipts(root or cwd) if runs is None else runs
    state = state or {}
    commits = {}
    cited_turn_runs = set()
    result_name, findings_name, work_name, saved_name, remaining_name, decisions_name = REPORT[lang]
    if not body.get(result_name, '').strip():
        problems.append({'code': 'RESULT_EMPTY'})
    opener = re.split(r'[。．！？\n]', body.get(result_name, '').lstrip('「『“\"'), maxsplit=1)[0]
    if re.search(r'つもり|^(?:意図|申し訳|すみません)|^(?:I (?:intended|meant)|I am sorry|Sorry)\b', opener, re.I):
        problems.append({'code': 'RESULT_OPENER', 'text': opener})
    work = body.get(work_name, '')
    rows = [cells(line) for line in work.split('\n') if line.strip().startswith('|')]
    rows = [row for row in rows if row and not all(re.fullmatch(r':?-{2,}:?', c) for c in row)]
    if not rows or [c for c in rows[0]] != COLUMNS[lang]:
        problems.append({'code': 'WORK_TABLE', 'expected_columns': COLUMNS[lang]})
    for number, row in enumerate(rows[1:] if rows else [], 1):
        if len(row) != 4 or not all(row):
            problems.append({'code': 'WORK_ROW', 'row': number, 'cells': row})
            continue
        operation, target, result, evidence = row
        removal = bool(REMOVAL.search(operation))
        verified = bool(URL.search(evidence))
        for token in HEX.findall(evidence):
            if token not in commits:
                commits[token] = head.startswith(token) or is_commit(root, token)
            if commits[token]:
                verified = True
            else:
                problems.append({'code': 'UNKNOWN_COMMIT', 'row': number, 'text': token})
        cited = RUN.findall(evidence)
        operation_command = command_tokens(command_of(operation))
        if operation_command is None:
            problems.append({'code': 'WORK_COMMAND_FORMAT', 'row': number, 'text': operation})
            continue
        for rid in cited:
            receipt = runs.get(rid)
            reusable = receipt and receipt['start'] < since and (current_check(receipt) or current_step(receipt))
            if receipt is None or receipt['start'] < since and not reusable:
                problems.append({'code': 'UNKNOWN_RUN', 'row': number, 'text': 'run:' + rid})
            elif operation_command and operation_command != shlex.split(receipt['command']):
                problems.append({'code': 'RUN_MISMATCH', 'row': number, 'text': 'run:' + rid,
                                 'operation': command_of(operation), 'command': receipt['command']})
            elif (SUCCESS.search(result) and receipt['exit'] != 0
                  or (exit_code := EXIT_CODE.search(result)) and int(exit_code[1]) != receipt['exit']):
                problems.append({'code': 'RUN_EXIT', 'row': number, 'text': 'run:' + rid, 'exit': receipt['exit']})
            elif command_of(operation) and target in (branch, '.', str(root), str(Path(cwd).resolve())) and receipt.get('cwd') != str(Path(cwd).resolve()):
                problems.append({'code': 'RUN_CWD', 'row': number, 'text': 'run:' + rid})
            else:
                verified = True
                cited_turn_runs.add(rid)
                if receipt['exit'] == 0 and claim_check_command(shlex.split(receipt['command'])):
                    reading = receipt.get('reading_receipt')
                    targets = {str((Path(receipt['cwd']) / name).resolve()) for name in paths_in(target)
                               if Path(name).suffix.lower() in {'.md', '.qmd', '.tex'}}
                    if (not reading or targets and reading['path'] not in targets
                            or load_component('claim_record').last_reading_receipt(reading['path']) != reading):
                        problems.append({'code': 'READING_RUN_RECEIPT', 'row': number, 'text': 'run:' + rid})
                for path, digest in receipt.get('outputs', {}).items():
                    if file_digest(Path(path)) != digest:
                        problems.append({'code': 'RUN_OUTPUT', 'row': number, 'path': path})
        if (SUCCESS.search(result) or operation_command or EXIT_CODE.search(result)) and not cited:
            problems.append({'code': 'RUN_REQUIRED', 'row': number, 'text': result})
        for cell in (target, evidence):
            for name in paths_in(cell):
                if exists(name, roots):
                    verified = verified or cell is evidence
                elif not removal:
                    problems.append({'code': 'MISSING_PATH', 'row': number, 'text': name})
        if not verified:
            problems.append({'code': 'NO_EVIDENCE', 'row': number, 'operation': operation})
    saved = body.get(saved_name, '')
    problems_saved, dirty_count = saved_problems(saved, saved + '\n' + body.get(result_name, ''), text,
                                                 (root, branch, head, changed_paths), state, runs,
                                                 cited_turn_runs, formal=True)
    problems.extend(problems_saved)
    remaining = body.get(remaining_name, '')
    counted = COUNT.match(remaining)
    items = [line for line in remaining.split('\n') if ITEM.match(line)]
    if not counted:
        problems.append({'code': 'REMAINING_COUNT'})
    else:
        left = int(counted.group(1))
        transfer_count = sum(remaining_units(line) for line in transferred_items(remaining, state))
        conditions = state.get('completion_conditions', ())
        if conditions:
            required = outstanding(conditions, root or cwd, runs)
            if left != required + transfer_count or (required and not state.get('pause') and not failed_dependency(state, runs)):
                problems.append({'code': 'REMAINING_CONTRACT', 'expected': required, 'stated': left})
        grouped = sum(remaining_units(line) for line in items)
        if left != grouped:
            problems.append({'code': 'REMAINING_ITEMS', 'count': left, 'items': len(items)})
        # A completed contribution can lead with its finding; the authorized
        # transfer is accounted for in Remaining, rather than repeated in Result.
        if left > transfer_count and not re.search(r'(?<!\d)' + str(left) + r'\s*(?:件|items?\b)', body.get(result_name, ''), re.I):
            problems.append({'code': 'REMAINING_RESULT', 'expected': left})
        # Saved counts the entire worktree. A report-only turn with a recorded
        # initial snapshot does not acquire the pre-existing changes as work.
        uncommitted = dirty_count
        initial = state.get('snapshot') or {}
        if dirty_count and 'paths' in initial:
            previous = initial['paths']
            uncommitted = sum(previous.get(name) != value for name, value in changed_paths.items())
        if left == 0 and uncommitted:
            problems.append({'code': 'UNCOMMITTED', 'changes': uncommitted})
    findings = body.get(findings_name, '')
    problems.extend(outcome_problems('FINDINGS', findings))
    if lang == 'ja':
        slop = load_component('slop')
        for name in (result_name, findings_name):
            problems += [{'code': 'PROSE', 'rule': hit['rule'], 'category': 'japanese_register', 'section': name, 'text': hit['text']}
                         for hit in slop.plain_sentences(body.get(name, ''))]
    decisions = body.get(decisions_name, '')
    problems.extend(outcome_problems('DECISIONS', decisions, count_required=True))
    items = [line for line in decisions.split('\n') if ITEM.match(line)]
    problems += [{'code': 'DECISION_RECOMMEND', 'text': line.strip()} for line in items if not RECOMMEND.search(line)]
    prose = prose_problems(text, genre='work_report', delivery=True,
                           list_sections=(findings_name, remaining_name, decisions_name))
    return problems + [p for p in prose if include_advisories or not p.get('advisory')] + caveat_list_problems(text)


def lint_reply(text, cwd, since, state, repository, runs, *, saved_report=''):
    """Apply the claims/evidence gate to a reply without imposing a work-report layout."""
    root, _, head, _ = repository
    slop = load_component('slop')
    visible = slop.fenced_prose(text)
    problems = []
    cited = set()
    eligible = {rid: row for rid, row in runs.items() if row.get('start', -1) >= since
                or current_check(row) or current_step(row)}
    saved_ids = set(RUN.findall(saved_report))

    for line in visible.splitlines():
        ids = RUN.findall(line)
        test_claim = CHECK_CLAIM.search(line)
        exit_code = EXIT_CODE.search(line)
        expected_exit = int(exit_code[1]) if exit_code else 0 if test_claim else None
        named_commands = [tokens for name in TICK.findall(line)
                          if (tokens := command_tokens(command_of(name)))]
        named_runs = [row for row in eligible.values() if row.get('command') and row['command'] in line]
        for rid in ids:
            row = eligible.get(rid)
            if row is None:
                problems.append({'code': 'UNKNOWN_RUN', 'text': 'run:' + rid})
                continue
            cited.add(rid)
            if named_commands and shlex.split(row['command']) not in named_commands:
                problems.append({'code': 'RUN_MISMATCH', 'text': 'run:' + rid, 'command': row['command']})
            elif named_runs and row not in named_runs:
                problems.append({'code': 'RUN_MISMATCH', 'text': 'run:' + rid, 'command': row['command']})
            if expected_exit is not None and row['exit'] != expected_exit:
                problems.append({'code': 'RUN_EXIT', 'text': 'run:' + rid, 'exit': row['exit']})
            if row['exit'] == 0 and claim_check_command(shlex.split(row['command'])):
                reading = row.get('reading_receipt')
                if not reading or load_component('claim_record').last_reading_receipt(reading['path']) != reading:
                    problems.append({'code': 'READING_RUN_RECEIPT', 'text': 'run:' + rid})
            for path, digest in row.get('outputs', {}).items():
                if file_digest(Path(path)) != digest:
                    problems.append({'code': 'RUN_OUTPUT', 'path': path})
        if expected_exit is not None and not ids and not state.get('question_prompt'):
            candidates = named_runs or [row for rid, row in eligible.items() if rid in saved_ids
                                  and re.search(r'\b(?:check|test|pytest|unittest)\b|(?:test_|check_)[\w.]', row['command'])]
            if not candidates:
                problems.append({'code': 'RUN_REQUIRED', 'text': line})
            elif not any(row['exit'] == expected_exit and all(file_digest(Path(path)) == digest
                                                               for path, digest in row.get('outputs', {}).items())
                         for row in candidates):
                problems.append({'code': 'RUN_EXIT', 'text': line, 'expected': expected_exit})
        if root and COMMIT_CLAIM.search(line):
            tokens = HEX.findall(line)
            if tokens and not any(is_commit(root, token) for token in tokens):
                problems.append({'code': 'SAVED_TIP', 'expected': head[:7]})
            elif not saved_report and state.get('snapshot', {}).get('head') == head:
                problems.append({'code': 'COMMIT_CLAIM', 'expected': 'a recorded commit of this turn'})
        for name in completed_paths(line):
            if not exists(name, (root, cwd)):
                problems.append({'code': 'MISSING_PATH', 'text': name})

    # Saved work reports carry the complete state and delivery records; the reply can cite them.
    claims = '\n'.join(line for line in visible.splitlines()
                       if PUSH_COMPLETED.search(line) or MAIN.search(line) or DELIVERY_CLAIM.search(line))
    saved = visible + '\n' + saved_report if saved_report else visible
    checked, _ = saved_problems(saved, claims, visible, repository, state, runs, cited | (saved_ids & eligible.keys()),
                                formal=False)
    problems.extend(checked)
    if conditions := state.get('completion_conditions'):
        required = outstanding(conditions, root or cwd, runs)
        stated = re.search(r'(?:残り|remaining)\s*(\d+)\s*(?:件|items?)', visible, re.I)
        if ((stated and int(stated[1]) != required)
                or required and not (state.get('pause') or failed_dependency(state, runs))
                or required and not stated and not saved_report):
            problems.append({'code': 'REMAINING_CONTRACT', 'expected': required,
                             'stated': int(stated[1]) if stated else None})
    # Reuse the existing conversational structure check rather than the report headings.
    prose = prose_problems(text, genre='conversation', delivery=True)
    return problems + prose + caveat_list_problems(text) + [
        {'code': 'PROSE', **hit} for hit in slop.reply_structure(text, state.get('prompt', state.get('original_prompt', '')))]


def completed_paths(line):
    """Check directly claimed outputs, not every path mentioned in a conversation."""
    links = list(re.finditer(r'\[([^\]\n]+)\]\((?:<([^>\n]+)>|([^\s)]+))\)', line))
    known = set(paths_in(line))
    for match in reversed(links):
        name = match[2] or match[3]
        if URL.match(name):
            continue
        name = re.sub(r':\d+$', '', name)
        # Replace the linked label with the actual destination for claim matching.
        line = line[:match.start()] + '`' + name + '`' + line[match.end():]
        known.add(name)
    for name in sorted(known):
        literal = r'`?' + re.escape(name) + r'(?::\d+)?`?'
        ja = r'(?:作成|保存|生成|修正|更新|追加|書き込)(?:しました|した|済み)'
        en = r'\b(?:created|saved|generated|wrote|updated|added|modified)\s+(?:the\s+)?'
        if (re.search(literal + r'\s*(?:を|に)\s*' + ja, line)
                or re.search(ja + r'\s*[:：]\s*' + literal, line)
                or re.search(en + literal, line, re.I)):
            yield name


GOAL_QUOTATION = re.compile(
    r'^\s*>\s*\S[^\n]*\n(?:\s*>[^\n]*\n)*(?:[ \t]*\n)?\s*(?:出典|Source)[:：]\s*\S', re.M)
QUESTION_END = re.compile(
    r'[？?]$|(?:ですか|ますか|でしょうか|だろうか|なのか|のか|[たるうくぐすつぬぶむい]か|だか|'
    r'(?:なぜ|どう|どれ|何|いくつ|どの|なんで|いかに|いつ|誰)[^。．！？\n]*か)[。．.]?$')


def question_only_goal(quotation):
    """Check the quoted request, rather than the lead's following explanation."""
    slop = load_component('slop')
    lines = [re.sub(r'^\s*>[ \t]*', '', line).strip()
             for line in quotation.splitlines() if line.lstrip().startswith('>')]
    # Inspect each quoted line and sentence. Blanks do not supply an action.
    statements = [sentence.rstrip('」』”’\"\'').strip()
                  for line in lines for _, _, sentence, _ in slop.sentence_spans(line)]
    return bool(statements) and all(QUESTION_END.search(statement) for statement in statements)


def lint_brief(text):
    found = sections(text)
    lang, body, problems = structure(found, BRIEF)
    goal, mode, issues, _, inputs, _, operation, done, returned = BRIEF[lang]
    quotation = GOAL_QUOTATION.search(body.get(goal, '') + '\n')
    if not quotation:
        problems.append({'code': 'GOAL_QUOTE', 'expected': 'the user request in a block quote followed by the source line in the matching brief language'})
    elif question_only_goal(quotation[0]):
        problems.append({'code': 'GOAL_QUESTION_ONLY',
                         'expected': 'quote the user instruction to perform the work, rather than a question alone'})
    routine, exploration = BRIEF_MODE[lang]
    mode_row = re.fullmatch(rf'(?:- )?({routine}|{exploration})[：:][ \t]*([^\s\n][^\n]*)', body.get(mode, ''))
    issue_text = body.get(issues, '')
    if not mode_row:
        problems.append({'code': 'BRIEF_MODE', 'expected': BRIEF_MODE[lang]})
    elif mode_row[1] == exploration:
        question, decision, hypothesis = (('論点', '決めること', '仮説') if lang == 'ja'
                                           else ('Question', 'Decision', 'Hypothesis'))
        labels = re.findall(r'^(?:- )?([^：:\n]+)[：:][ \t]*[^\s\n]', issue_text, re.M)
        if question not in labels or decision not in labels or hypothesis in labels:
            problems.append({'code': 'EXPLORATION_QUESTION'})
        if not any(ITEM.match(line) and re.search(r'\bresearch_task\.py\s+explore\s+[^\s`-][^\s`]*', line)
                   for line in body.get(done, '').splitlines()):
            problems.append({'code': 'EXPLORATION_CHECK'})
    elif not re.search(r'判定|decided by|accept', issue_text, re.I):
        problems.append({'code': 'HYPOTHESIS_TEST'})
    for name in (operation, done):
        if not any(ITEM.match(line) for line in body.get(name, '').split('\n')):
            problems.append({'code': 'LIST_REQUIRED', 'section': name})
    if 'REPORT.md' not in body.get(returned, ''):
        problems.append({'code': 'RETURN_FORM'})
    return problems + prose_problems(text, list_sections=(mode, issues, inputs, operation, done), dated_list_section=BRIEF[lang][3])


def record(problems, cwd):
    path = base_dir() / 'violations.jsonl'
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as handle:
            for problem in problems:
                handle.write(json.dumps({'time': time.time(), 'cwd': str(cwd), **problem}, ensure_ascii=False) + '\n')
    except OSError:
        pass


def key(problem):
    return problem.get('rule') or problem['code']


def failed_dependency(state, runs):
    return any(row.get('exit') != 0 and row.get('command') in state.get('dependencies', ())
               and row.get('start', 0) >= state.get('start', 0) for row in runs.values())



def turn_changes(state, repository):
    shot = state.get('snapshot') or {}
    root, _, head, paths = repository
    previous = shot.get('paths', {})
    changed = {name for name in previous.keys() | paths.keys() if previous.get(name) != paths.get(name)}
    committed = set()
    if root and shot.get('head') and head != shot['head']:
        _, names = git(root, 'diff', '--name-only', '--no-renames', '-z', shot['head'], head)
        committed = {name for name in names.split(chr(0)) if name}
    return changed | committed, committed


def progress_snapshot(prompt, cwd):
    paths = {(Path(cwd) / name).resolve()
             for name in re.findall(r'[^\s`<>"|、。()]+-progress\.md', prompt)}
    return {str(path): file_digest(path) for path in paths}


def turn_rule(cwd, state):
    repository = repository_state(cwd)
    root, _, _, paths = repository
    changed, committed = turn_changes(state, repository)
    if state.get('question_prompt'):
        previous = state.get('snapshot', {}).get('paths', {})
        tracked = committed | {name for name in changed
                               if any(name in row and row[name][0] != ['?'] for row in (previous, paths))}
        if tracked:
            return {'code': 'QUESTION_CHANGED_TRACKED_FILES', 'paths': sorted(tracked)}
    progress = {root / name: None for name in changed if root and name.endswith('-progress.md')}
    progress.update({Path(name): digest for name, digest in state.get('progress_files', {}).items()})
    for path, digest in progress.items():
        if path.is_file() and file_digest(path) != digest:
            try:
                load_component('project_board').check_progress(path)
            except ValueError as exc:
                return {'code': 'PROGRESS_REJECTED', 'text': str(exc)}
    return None


def scope_path():
    return base_dir() / 'scope.json'


def scope_read():
    try:
        return json.loads(scope_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def scope_write(rows):
    try:
        scope_path().parent.mkdir(parents=True, exist_ok=True)
        scope_path().write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass


def open_scope(project, prompt, *, pause=False, question=False):
    """A request for everything stays open for the project until the user stops it or it expires."""
    rows = scope_read()
    if pause:
        rows.pop(project, None)
    else:
        match = None if question else TOTAL_SCOPE.search(prompt)
        if not match:
            return
        sentences = re.split(r'(?<=[。．！？!?])|\n', prompt)
        quote = next((x.strip() for x in sentences if TOTAL_SCOPE.search(x)), match.group(0))
        rows[project] = {'request': quote[:160], 'at': time.time()}
    scope_write(rows)


def scope_problems(message, project, state):
    """While a request for everything is open, a final message may not report work as unread, unchecked or left for later."""
    rows = scope_read()
    row = next((rows[str(p)] for p in (Path(project), *Path(project).parents) if str(p) in rows), None)
    if not row or state.get('pause') or state.get('question_prompt') or time.time() - row['at'] > SCOPE_HOURS * 3600:
        return []
    body = dict(sections(message))
    lang = max(REPORT, key=lambda lang: sum(name in body for name in REPORT[lang]))
    remaining = body.get(REPORT[lang][4], '')
    transfers = transferred_items(remaining, state)
    visible = '\n'.join(line for line in message.splitlines() if line not in transfers)
    found = sorted({match.group(0) for match in DEFERRAL.finditer(visible)})
    counted = COUNT.match(remaining)
    if counted and int(counted.group(1)) > sum(remaining_units(line) for line in transfers) and not found:
        found = [f'残り{counted.group(1)}件']
    problems = [] if not found or USER_DECISION.search(message) else [
        {'code': 'TOTAL_SCOPE_OPEN', 'request': row['request'], 'found': found[:6]}]
    if COVERAGE_CLAIM.search(message) and not any(a == b for a, b in COVERAGE_COUNT.findall(message)):
        problems.append({'code': 'TOTAL_SCOPE_COVERAGE', 'request': row['request'],
                         'instruction': 'A claim that everything was checked states its count as N件中N件 (or N/N) '
                                        'with the items listed.'})
    return problems


def scope_stop(message, project, state):
    """Block a final message that leaves part of an open request for later; at most MAX_SCOPE_RETURNS times."""
    scope = scope_problems(message, project, state)
    counts = state.setdefault('conduct', {})
    if not scope or counts.get('TOTAL_SCOPE_OPEN', 0) >= MAX_SCOPE_RETURNS:
        return None
    counts['TOTAL_SCOPE_OPEN'] = counts.get('TOTAL_SCOPE_OPEN', 0) + 1
    reason = {'status': 'blocked', 'code': scope[0]['code'], 'problems': scope,
              'instruction': 'The request covers everything. Do the work the message reports as unread, unchecked '
                             'or left for later now, then report what was done. Stop only for a decision that '
                             'only the user can make, and state that decision as a question.'}
    return {'decision': 'block', 'reason': json.dumps(reason, ensure_ascii=False)}


def brief_return_path(prompt, cwd):
    """The report path named in the Return section of a handoff brief, or None for other prompts."""
    found = sections(prompt or '')
    names = {name for name, _ in found}
    lang = next((lang for lang, headings in BRIEF.items() if set(headings) <= names), None)
    if lang is None:
        return None
    returned = dict(found).get(BRIEF[lang][-1], '')
    names = [name for name in re.findall(r'`([^`\s]+\.md)`', returned)
             if not name.replace('\\', '/').endswith('runtime/REPORT.md')]
    if not names:
        return None
    path = Path(names[0])
    return path if path.is_absolute() else Path(cwd) / path


def formal_report_path(prompt, cwd, *, question=False):
    """Return an expressly requested work-report path, including a handoff Return."""
    if path := brief_return_path(prompt, cwd):
        return path
    if question and not report_request_question(prompt):
        return None
    for line in (prompt or '').splitlines():
        if not re.search(r'報告(?:書)?|\b(?:work|formal) report\b|runtime/REPORT\.md', line, re.I):
            continue
        if not re.search(r'書|保存|作成|提出|返却|形式|\b(?:write|save|create|return|deliver|format)\b', line, re.I):
            continue
        names = [name for name in paths_in(line) if name.endswith('.md')
                 and not name.endswith('runtime/REPORT.md')]
        if len(names) == 1:
            return Path(cwd) / names[0]
    return None


def report_request_question(prompt):
    """A request phrased as a question is distinct from a question about the form."""
    return bool(re.search(r'(?:書いて|保存して|作成して|返却して|提出して)(?:くれ|いただ|もら)|'
                          r'\b(?:could|can|would|will) you\b[^.\n]{0,100}\b(?:write|save|create|return|deliver|provide)\b',
                          prompt or '', re.I))


def formal_report_requested(prompt, cwd, *, question=False):
    """An explicit request for the formal work-report form is independent of role/tools."""
    if formal_report_path(prompt, cwd, question=question):
        return True
    if question and not report_request_question(prompt):
        return False
    return bool(re.search(r'\breport-form\.all\b|runtime/REPORT\.md.{0,24}(?:形式で|形式に従|形で|に従っ|format|form)|'
                          r'(?:形式は|form(?:at)? (?:in|of|specified in))\s*.{0,12}runtime/REPORT\.md|'
                          r'(?:正式な(?:作業|返却)?報告|作業報告書).{0,32}(?:作成|書|提出|返|してください)|'
                          r'(?:write|return|deliver|provide)\b[^.\n]{0,48}\b(?:formal work report|work report)\b',
                          prompt or '', re.I))


def requested_report_path(state, cwd):
    """Retain the handoff contract on later turns and allow explicit new requests."""
    initial = state.get('original_prompt', '')
    current = state.get('prompt', initial)
    return (brief_return_path(initial, cwd) or
            formal_report_path(current, cwd, question=state.get('question_prompt', False)) or
            (formal_report_path(initial, cwd) if current != initial else None))


def brief_stop(message, cwd, state, *, repository=None, runs=None):
    """Require a current, valid saved report when the request names a return path."""
    state.pop('validated_report_path', None)
    path = requested_report_path(state, cwd)
    if path is None:
        return None
    since = state.get('turn_start', state.get('start', 0.0))
    try:
        written = path.is_file() and path.stat().st_mtime >= since - 1
    except OSError:
        written = False
    problems = []
    if written:
        try:
            problems = lint_report(path.read_text(encoding='utf-8'), cwd, since=since, state=state,
                                   repository=repository, runs=runs)
        except (OSError, UnicodeError, ValueError) as error:
            problems = [{'code': 'REPORT_READ', 'text': str(error)}]
        if not problems:
            state['validated_report_path'] = str(path)
            return None
    code = ('BRIEF_REPORT_REJECTED' if written else 'BRIEF_REFUSAL' if BRIEF_REFUSAL.search(message or '')
            else 'BRIEF_NOT_EXECUTED')
    counts = state.setdefault('conduct', {})
    problem = {'code': code, 'report': str(path), 'problems': problems}
    if counts.get(code, 0) >= MAX_BRIEF_RETURNS:
        record([problem], cwd)
        return None
    counts[code] = counts.get(code, 0) + 1
    reason = {'status': 'blocked', 'code': code, 'report': str(path), 'form': str(HERE.parent / 'runtime/REPORT.md'),
              'instruction': ('Complete the requested operations and check their acceptance conditions. '
                              'Write or revise the named report using runtime/REPORT.md. Answer the original '
                              'question with its decisive evidence in the opening paragraph, and retain necessary '
                              'conditions. Record actual receipts, saved state and remaining work; identify a failed '
                              'operation by its command, recorded exit and evidence. Return the answer and evidence '
                              'with the report path in the conversation.'),
              'problems': problems or [problem]}
    return {'decision': 'block', 'reason': json.dumps(reason, ensure_ascii=False)}


def stop(message, cwd, state):
    """Coordinator Stop: produce a hook result and update state['conduct'] in place."""
    repository = repository_state(cwd)
    root = repository[0]
    changed_names, _ = turn_changes(state, repository)
    state['turn_changes'] = sorted(changed_names)
    runs = receipts(root or cwd)
    since = state.get('turn_start', state.get('start', 0.0))
    if blocked := brief_stop(message, cwd, state, repository=repository, runs=runs):
        return blocked
    saved_path = state.get('validated_report_path')
    saved_report = Path(saved_path).read_text(encoding='utf-8') if saved_path else ''
    original = state.get('original_prompt', '')
    formal = report_shaped(message) or not saved_report and (
        formal_report_requested(state.get('prompt', original), cwd, question=state.get('question_prompt', False)) or
        state.get('prompt', original) != original and formal_report_requested(original, cwd))
    if formal:
        problems = lint_report(message, cwd, since=since, state=state, repository=repository, runs=runs,
                               include_advisories=True)
    else:
        problems = lint_reply(message, cwd, since, state, repository, runs, saved_report=saved_report)
    counts = state.setdefault('conduct', {})
    if blocked := scope_stop(message + '\n' + saved_report, root or Path(cwd).resolve(), state):
        return blocked
    advisory = [p for p in problems if p.get('advisory')]
    problems = [p for p in problems if not p.get('advisory')]
    blocking = [p for p in problems if p['code'] == 'RESULT_OPENER' or counts.get(key(p), 0) < MAX_RETURNS]
    passed = [p for p in problems if p not in blocking]
    record(passed, cwd)
    if not blocking:
        if formal or saved_path:
            report_text = message if formal else saved_report
            names = {name for name, _ in sections(report_text)}
            headings = next((heading for heading in REPORT.values() if set(heading) <= names), ())
            advisory += structure_advisories(report_text, cwd, 'work_report', path=saved_path,
                                             required_headings=headings)['candidates']
        if not passed and not advisory:
            return {}
        return {'systemMessage': json.dumps({'status': 'recorded' if passed else 'review',
                                             'violations': passed[:20], 'advisories': advisory[:20]}, ensure_ascii=False)}
    for name in {key(p) for p in blocking}:
        counts[name] = counts.get(name, 0) + 1
    instruction = ('Answer the original question directly and explain the decisive evidence and its interpretation. '
                   'Check what facts a proposed deletion would lose; retain quantities, sources, comparisons and '
                   'conditions needed by the claim, and remove repetition and irrelevant assertions. Use lists only '
                   'when they help the reader compare parallel items. Correct the identified facts using existing '
                   'commits, paths and run:ID receipts, and complete any remaining required operations.')
    if formal:
        instruction += (' Put the central finding and decisive evidence in the opening paragraph. Keep the six '
                        'sections of runtime/REPORT.md, execution evidence in Work, and the actual saved state and remaining count.')
    reason = {'status': 'blocked', 'code': 'REPORT_REJECTED' if formal else 'REPLY_REJECTED',
              'form': str(HERE.parent / ('runtime/REPORT.md' if formal else 'runtime/WRITING.md')),
              'instruction': instruction,
              'run_command': 'python3 ' + shlex.quote(str(HERE / 'conduct.py')) + ' run -- CMD',
              'problems': blocking[:30]}
    return {'decision': 'block', 'reason': json.dumps(reason, ensure_ascii=False)}


def violations(least=1):
    counts = {}
    try:
        for line in (base_dir() / 'violations.jsonl').read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            counts[key(row)] = counts.get(key(row), 0) + 1
    except (OSError, ValueError):
        pass
    for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        if count >= least:
            print(f'{count}\t{name}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    child = sub.add_parser('run')
    child.add_argument('--output', action='append', default=[])
    child.add_argument('--input', action='append', default=[])
    child.add_argument('--step')
    child.add_argument('--external', action='store_true')
    child.add_argument('argv', nargs=argparse.REMAINDER)
    child = sub.add_parser('report')
    child.add_argument('file', type=Path)
    child.add_argument('--repo', default='.')
    child.add_argument('--since', type=float, default=0.0)
    child = sub.add_parser('brief')
    child.add_argument('file', type=Path)
    child = sub.add_parser('violations')
    child.add_argument('--min', type=int, default=1, help='print rules recorded at least this often (2 = encode now)')
    args = parser.parse_args(argv)
    if args.command == 'run':
        command = args.argv[1:] if args.argv[:1] == ['--'] else args.argv
        if not command:
            parser.error('run needs a command after --')
        if args.external and not args.step:
            parser.error('--external requires --step')
        return run(command, os.getcwd(), args.output, args.input, args.step, args.external)
    if args.command == 'violations':
        violations(args.min)
        return 0
    text = args.file.read_text(encoding='utf-8')
    problems = lint_report(text, args.repo, args.since) if args.command == 'report' else lint_brief(text)
    print(json.dumps({'status': 'blocked' if problems else 'ok', 'problems': problems}, ensure_ascii=False, indent=1))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
