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
FINDING_EFFECT = {
    'ja': r'[A-Za-z][\w-]*（(?:論点追加|順位変更|論点打切り|仮説支持|仮説修正|仮説棄却)）[：:]',
    'en': r'[A-Za-z][\w-]* \((?:issue added|priority changed|issue dropped|hypothesis supported|hypothesis revised|hypothesis rejected)\):',
}
FINDING_PROSE = {
    'ja': r'[A-Za-z][\w-]*[：:].+仮説を(?:支持|修正|棄却)(?:した|する|しました|します)。?',
    'en': r'[A-Za-z][\w-]*:.+\b(?:supported|revised|rejected) the hypothesis[.!]?',
}
COLUMNS = {'ja': ['操作', '対象', '結果', '証拠'], 'en': ['Operation', 'Target', 'Result', 'Evidence']}
HEX = re.compile(r'(?<![0-9A-Za-z_./:-])[0-9a-f]{7,40}(?![0-9A-Za-z_])')
RUN = re.compile(r'\brun:([0-9a-f]{8})\b')
URL = re.compile(r'https?://[^\s|)`>]+')
TICK = re.compile(r'`([^`\n]+)`')
BARE_PATH = re.compile(r'(?<![\w`:/])((?:\.{0,2}/)?[\w.@-]+(?:/[\w.@-]+)+/?|[\w@-]+\.(?:py|md|qmd|json|toml|yaml|yml|R|r|tex|bib|csv|parquet|sh|txt|lock|ipynb|html|pdf|svg|png))(?::\d+(?:[-–]\d+)?)?(?![\w/])')
COUNT = re.compile(r'^\s*(\d+)\s*(?:件|items?\b)', re.I)
ITEM = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s+\S')
SUCCESS = re.compile(r'通過|成功|合格|\b(?:pass(?:ed|es)?|succeed(?:ed|s)?|green|ok)\b', re.I)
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
DELIVERY_CLAIM = re.compile(r'納品した|納品済み|\bdelivered\b', re.I)
CLAIM = re.compile(
    r'(?:完了|実装|コミット|保存|実行|修正|追加|作成|削除|統合|通過)(?:しました|した|済み|済(?=$|[。！\s]))'
    r'|完了(?=$|[。！\s])|\b(?:done|completed?|committed|implemented|pushed|merged|saved|fixed|passed|ran|created|added|removed)\b', re.I)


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


def prose_problems(text, *, list_sections=(), dated_list_section=None):
    """Regulated expressions (quality/slop_rules.json) and conduct phrases (quality/conduct_rules.json)."""
    slop = load_component('slop')
    policy = slop.dictionary()
    policy = {**policy, 'sourced_block_quotes': True,
              'rules': [r for r in policy['rules'] if r['action'] != 'review'] + conduct_rules()}
    spans = slop.protected_spans(text, policy)
    found = [{'code': 'HOST_ROUTE', 'line': text.count('\n', 0, hit.start()) + 1, 'text': hit[0]}
             for hit in HOST_ROUTE_CLAIM.finditer(text)
             if not any(start <= hit.start() < end for start, end in spans)]
    for rule, match in slop.prose_matches(text, policy, spans=spans):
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
    found += [{'code': 'PROSE', 'category': 'japanese_rhythm', **hit}
              for hit in slop.ja_rhythm(text, list_exempt=form_items.__contains__)]
    return sorted(found, key=lambda p: (p['line'], p.get('rule', p['code'])))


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


def claim_check_command(command):
    return any(Path(program).name in {'claim_record.py', 'TOOL_claim_record.py'} and action == 'check'
               for program, action in zip(command, command[1:]))


def is_commit(root, token):
    return root is not None and git(root, 'rev-parse', '--verify', '-q', token + '^{commit}')[0] == 0


def lint_report(text, cwd, since=0.0, *, state=None, repository=None, runs=None):
    found = sections(text)
    lang, body, problems = structure(found, REPORT)
    root, branch, head, changed_paths = repository if repository is not None else repository_state(cwd)
    roots = [root, Path(cwd)]
    runs = receipts(root or cwd) if runs is None else runs
    state = state or {}
    commits = {}
    cited_turn_runs = set()
    result_name, findings_name, work_name, saved_name, remaining_name, decisions_name = REPORT[lang]
    opener = re.split(r'[。．！？\n]', body.get(result_name, '').lstrip('「『“\"'), maxsplit=1)[0]
    if re.search(r'つもり|^(?:意図|申し訳|すみません)|^(?:I (?:intended|meant)|I am sorry|Sorry)\b', opener, re.I):
        problems.append({'code': 'RESULT_OPENER', 'text': opener})
    work = body.get(work_name, '')
    rows = [cells(line) for line in work.split('\n') if line.strip().startswith('|')]
    rows = [row for row in rows if row and not all(re.fullmatch(r':?-{2,}:?', c) for c in row)]
    if not rows or [c for c in rows[0]] != COLUMNS[lang]:
        problems.append({'code': 'WORK_TABLE', 'expected_columns': COLUMNS[lang]})
    for number, row in enumerate(rows[1:] if rows else [], 1):
        if len(row) != 4:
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
        operation_command = shlex.split(command_of(operation))
        for rid in cited:
            receipt = runs.get(rid)
            reusable = receipt and receipt['start'] < since and (current_check(receipt) or current_step(receipt))
            if receipt is None or receipt['start'] < since and not reusable:
                problems.append({'code': 'UNKNOWN_RUN', 'row': number, 'text': 'run:' + rid})
            elif operation_command and operation_command != shlex.split(receipt['command']):
                problems.append({'code': 'RUN_MISMATCH', 'row': number, 'text': 'run:' + rid,
                                 'operation': command_of(operation), 'command': receipt['command']})
            elif SUCCESS.search(result) and receipt['exit'] != 0:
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
        if (SUCCESS.search(result) or claim_check_command(operation_command)) and not cited:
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
    dirty_count = None
    if root is not None:
        dirty_count = len(changed_paths)
        if not re.search(r'(?<![\w/.-])' + re.escape(branch) + r'(?![\w/.-])', saved):
            problems.append({'code': 'SAVED_BRANCH', 'expected': branch})
        if not any(head.startswith(token) for token in HEX.findall(saved)):
            problems.append({'code': 'SAVED_TIP', 'expected': head[:7]})
        stated = DIRTY.search(saved)
        if not stated or int(stated.group(1)) != dirty_count:
            problems.append({'code': 'SAVED_CHANGES', 'expected': dirty_count})
        claims = saved + '\n' + body.get(result_name, '')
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
    if authorities and DELIVERY_CLAIM.search(saved + '\n' + body.get(result_name, '')) and not list(records(saved, 'delivery')):
        problems.append({'code': 'DELIVERY_REQUIRED'})
    remaining = body.get(remaining_name, '')
    counted = COUNT.match(remaining)
    items = [line for line in remaining.split('\n') if ITEM.match(line)]
    if not counted:
        problems.append({'code': 'REMAINING_COUNT'})
    else:
        left = int(counted.group(1))
        conditions = state.get('completion_conditions', ())
        if conditions:
            required = outstanding(conditions, root or cwd, runs)
            if left != required or (required and not state.get('pause') and not failed_dependency(state, runs)):
                problems.append({'code': 'REMAINING_CONTRACT', 'expected': required, 'stated': left})
        grouped = sum(int(match[1]) if (match := re.search(r'(?:残り|remaining)\s*(\d+)\s*(?:件|items?)', line, re.I))
                      else 1 for line in items)
        if left != grouped:
            problems.append({'code': 'REMAINING_ITEMS', 'count': left, 'items': len(items)})
        if left == 0 and dirty_count:
            problems.append({'code': 'UNCOMMITTED', 'changes': dirty_count})
    findings = body.get(findings_name, '')
    items = [line for line in findings.split('\n') if ITEM.match(line) and not line[0].isspace()]
    for line in items:
        content = re.sub(r'^\s*(?:[-*+]|\d+[.)])\s+', '', line)
        if not (re.fullmatch(FINDING_EFFECT[lang] + r'\s*\S.*', content)
                or re.fullmatch(FINDING_PROSE[lang], content, re.I)):
            problems.append({'code': 'FINDING_EFFECT', 'text': line.strip()})
    if lang == 'ja':
        slop = load_component('slop')
        for name in (result_name, findings_name):
            problems += [{'code': 'PROSE', 'rule': hit['rule'], 'category': 'japanese_register', 'section': name, 'text': hit['text']}
                         for hit in slop.plain_sentences(body.get(name, ''))]
    decisions = body.get(decisions_name, '')
    items = [line for line in decisions.split('\n') if ITEM.match(line)]
    problems += [{'code': 'DECISION_RECOMMEND', 'text': line.strip()} for line in items if not RECOMMEND.search(line)]
    return problems + prose_problems(text, list_sections=(findings_name, remaining_name, decisions_name)) + caveat_list_problems(text)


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
    found = sorted({match.group(0) for match in DEFERRAL.finditer(message)})
    lang = 'ja' if re.search(r'[\u3040-\u30ff\u4e00-\u9fff]', message) else 'en'
    remaining = dict(sections(message)).get(REPORT[lang][4], '')
    counted = COUNT.match(remaining)
    if counted and int(counted.group(1)) and not found:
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
    match = re.search(r'`([^`\s]+\.md)`', returned)
    if not match:
        return None
    path = Path(match[1])
    return path if path.is_absolute() else Path(cwd) / path


def brief_stop(message, cwd, state):
    """Block the end of a brief turn until its Return report exists and was written in this turn."""
    path = brief_return_path(state.get('original_prompt', ''), cwd)
    if path is None:
        return None
    since = state.get('turn_start', state.get('start', 0.0))
    try:
        written = path.is_file() and path.stat().st_mtime >= since - 1
    except OSError:
        written = False
    if written:
        return None
    code = 'BRIEF_REFUSAL' if BRIEF_REFUSAL.search(message or '') else 'BRIEF_NOT_EXECUTED'
    counts = state.setdefault('conduct', {})
    problem = {'code': code, 'report': str(path)}
    if counts.get(code, 0) >= MAX_BRIEF_RETURNS:
        record([problem], cwd)
        return None
    counts[code] = counts.get(code, 0) + 1
    reason = {'status': 'blocked', 'code': code, 'report': str(path), 'form': str(HERE.parent / 'runtime/REPORT.md'),
              'instruction': ('依頼書の操作を1から順に実行し，完了条件を検査して，返却に書かれた報告ファイルを '
                              'runtime/REPORT.md の形で書いてから終える．作業の拒否と，実行せずに未完了と返すことは指示違反である．'
                              '依頼書の入力は公開の集計統計で，作業は記述統計と表の作成である．'
                              '実行できない正当な理由（入力ファイルがない，ネットワークの失敗，権限の不足）があるときは，'
                              '試したコマンド・終了コード・出力を報告の実施の表に書き，判断を求める事項に挙げて報告ファイルを保存する．'),
              'problems': [problem]}
    return {'decision': 'block', 'reason': json.dumps(reason, ensure_ascii=False)}


def stop(message, cwd, state):
    """Coordinator Stop: produce a hook result and update state['conduct'] in place."""
    if blocked := brief_stop(message, cwd, state):
        return blocked
    shot = state.get('snapshot') or {}
    repository = repository_state(cwd)
    root, _, head, _ = repository
    changed_names, _ = turn_changes(state, repository)
    state['turn_changes'] = sorted(changed_names)
    changed = bool(shot) and (head != shot.get('head') or bool(changed_names))
    headed = any(name in REPORT['ja'] + REPORT['en'] for name, _ in sections(message))
    runs = receipts(root or cwd)
    since = state.get('turn_start', state.get('start', 0.0))
    ran = any(row['start'] >= since for row in runs.values())
    if changed or ran or headed or state.get('completion_conditions') or CLAIM.search(message):
        problems = lint_report(message, cwd, since=since, state=state, repository=repository, runs=runs)
    else:
        problems = prose_problems(message) + caveat_list_problems(message)
    counts = state.setdefault('conduct', {})
    if blocked := scope_stop(message, root or Path(cwd).resolve(), state):
        return blocked
    if not problems:
        return {}
    blocking = [p for p in problems if p['code'] == 'RESULT_OPENER' or counts.get(key(p), 0) < MAX_RETURNS]
    passed = [p for p in problems if p not in blocking]
    record(passed, cwd)
    if not blocking:
        return {'systemMessage': json.dumps({'status': 'recorded', 'violations': passed[:20]}, ensure_ascii=False)}
    for name in {key(p) for p in blocking}:
        counts[name] = counts.get(name, 0) + 1
    reason = {'status': 'blocked', 'code': 'REPORT_REJECTED', 'form': str(HERE.parent / 'runtime/REPORT.md'),
              'instruction': ('Rewrite the final message as the work report of runtime/REPORT.md. Fix each problem: '
                              'state every regulated or conduct span as a direct factual statement. '
                              'Put parallel short sentences in a bullet list with a lead sentence and vary repeated endings. '
                              'Use したがって, そのため, その結果, すなわち or 次に for the corresponding relation in prose. '
                              'Open noun chains into clauses with verbs, cite existing '
                              'commits, paths and run:ID receipts, commit finished changes to the working branch, and '
                              'count the remaining operations.'),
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
