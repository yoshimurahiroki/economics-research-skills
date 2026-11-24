#!/usr/bin/env python3
"""Count recurring conduct, check, command and procedure records for the project board."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

from state import locked, relative, save
from outlet import STORE as OUTLET_STORE


STORE = '.agents/state/promotion.json'
MAKE_FAILURES = '.cache/make-check/promotion-failures.jsonl'
THRESHOLD = 3
FOLLOW_UP = 20
HERE = Path(__file__).resolve().parent
RULES = 'conduct'
CHECKS = 'make check'
COMMANDS = 'run receipt'
EXPERIENCE = 'experience'
OUTLETS = '要注意点一覧'
ID = re.compile(r'(?:run:)?[a-f0-9]{8,64}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}|[A-Z]{1,4}-?\d+[a-z]?')
ID_OPTIONS = {'-p', '--pid', '--session', '--session-id', '--task-id', '--id'}


def read(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return default


def json_lines(path):
    try:
        with path.open(encoding='utf-8') as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue  # An append can be in progress.
                if isinstance(row, dict):
                    yield row
    except FileNotFoundError:
        return


def append(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=True) + '\n')


def words(value):
    try:
        return shlex.split(value)
    except ValueError:
        return value.split()


def normal_command(argv):
    normalized = []
    for index, arg in enumerate(argv):
        option, sep, value = arg.partition('=')
        if not sep or not option.startswith('-'):
            option, sep, value = '', '', arg
        if index == 0 and '/' in value:
            value = Path(value).name
        elif ID.fullmatch(value) or (value.isdecimal() and (
                option in ID_OPTIONS or index and argv[index - 1] in ID_OPTIONS)):
            value = '<id>'
        elif '/' in value and not value.startswith('-'):
            parts = Path(value).parts
            if (not Path(value).is_absolute() and parts[0] in {'hooks', 'harness', 'scripts'}
                    and len(parts) == 2 and Path(value).suffix in {'.py', '.sh'}):
                value = '/'.join(parts)
            else:
                value = '<path>'
        rendered = value if value in {'<id>', '<path>'} else shlex.quote(value)
        normalized.append(option + sep + rendered)
    return ' '.join(normalized)


def when(value):
    if isinstance(value, (int, float)):
        return value
    if value:
        return datetime.fromisoformat(value).timestamp()
    return None


def date(value):
    return datetime.fromtimestamp(value, timezone.utc).date().isoformat() if value is not None else None


def inside(root, cwd):
    return bool(cwd) and Path(cwd).resolve().is_relative_to(root)


def session_for(at, sessions):
    if at is None:
        return None
    owners = [key for key, spans in sessions.items() if any(start <= at <= end for start, end in spans)]
    return owners[0] if len(owners) == 1 else None


def sources(root, conduct, sessions, returned):
    for index, row in enumerate(json_lines(conduct.base_dir() / 'violations.jsonl')):
        if inside(root, row.get('cwd')) and (key := row.get('rule') or row.get('code')):
            at = when(row.get('time'))
            example = row.get('text') or row.get('span') or key
            yield RULES, key, f'violation:{index + 1}', at, row.get('session_id'), brief(example)
    for row in returned:
        yield RULES, row['key'], row['id'], row['at'], row['session'], row['example']
    for session, turns in read(root / OUTLET_STORE, {}).items():
        seen_categories = set()
        for at, counts in sorted(turns.items(), key=lambda row: float(row[0])):
            for category, count in counts.items():
                if count > 0 and category not in seen_categories:
                    yield OUTLETS, category, f'outlet:{session}', float(at), session, category
                    seen_categories.add(category)

    repo = conduct.repo_root(root) or root
    receipts = list(conduct.receipts(repo).values())
    failures = defaultdict(list)
    for row in receipts:
        if inside(root, row.get('cwd')) and (cwd := row['cwd']) not in failures:
            failures[cwd] = list(json_lines(Path(cwd) / MAKE_FAILURES))
    for row in receipts:
        if not inside(root, row.get('cwd')):
            continue
        argv = words(row['command'])
        at = when(row.get('start'))
        session = row.get('session_id') or session_for(at, sessions)
        ref = 'run:' + row['id']
        if argv:
            yield COMMANDS, normal_command(argv), ref, at, session, brief(row['command'])
        if row['exit'] and argv and Path(argv[0]).name == 'make' and 'check' in argv[1:]:
            details = row
            if not row.get('check_name') and at is not None:
                matches = [failure for failure in failures[row['cwd']]
                           if at <= failure['start'] <= failure['end'] <= row.get('end', at)]
                details = matches[0] if len(matches) == 1 else row
            if name := details.get('check_name'):
                yield CHECKS, name, ref, at, session, brief(details.get('first_failing_line') or name)

    store_dir = root / '.agents/state'
    seen = set()
    for path in sorted(store_dir.glob('*.json')):
        if path.name in {Path(STORE).name, Path(OUTLET_STORE).name}:
            continue
        for task_id, task in read(path, {}).get('tasks', {}).items():
            output = task.get('outputs', {}).get('experience:procedure', {})
            procedure = output.get('value', {})
            if procedure.get('kind') != 'successful_procedure' or task.get('status') != 'completed':
                continue
            identity = task_id, output.get('version')
            if identity in seen:
                continue
            seen.add(identity)
            steps = [normal_command(step.get('argv') or words(step.get('instruction', '')))
                     for step in procedure.get('steps', [])]
            if steps:
                yield EXPERIENCE, ' / '.join(steps), task_id, when(task.get('updated')), task.get('session_id'), brief(
                    ' / '.join(shlex.join(step['argv']) if 'argv' in step else step['instruction']
                               for step in procedure['steps']))


def brief(value):
    return ' '.join(str(value).split())[:240]


def first_sessions(sessions, since):
    starts = sorted((min(start for start, _ in spans), key) for key, spans in sessions.items())
    return [key for start, key in starts if start >= since][:FOLLOW_UP]


def count_entries(root, conduct, saved):
    grouped = defaultdict(list)
    sessions = saved['sessions']
    seen = set()
    events = sorted(sources(root, conduct, sessions, saved['returned']),
                    key=lambda row: (row[3] is None, row[3] or 0, row[0], row[1], row[2]))
    for source, key, ref, at, session, example in events:
        session = session or session_for(at, sessions)
        if source == COMMANDS and not session:
            continue
        unit = source, key, session if source == COMMANDS else ref
        if unit not in seen:
            grouped[source, key].append({'ref': ref, 'at': at, 'date': date(at),
                                         'session': session, 'example': example})
            seen.add(unit)
    entries = {}
    for (source, key), occurrences in sorted(grouped.items()):
        identity = 'FX-' + hashlib.sha256(f'{source}\0{key}'.encode()).hexdigest()[:12]
        n = len(occurrences)
        status = 'task' if n >= THRESHOLD else 'candidate' if n == THRESHOLD - 1 else 'observed'
        entry = entries[identity] = {'key': key, 'source': source, 'count': n, 'status': status,
                                     'occurrences': occurrences}
        if fix := saved['fixes'].get(identity):
            window = first_sessions(sessions, fix['at'])
            recurrences = sum(row['session'] in window for row in occurrences)
            entry['follow_up'] = {'path': fix['path'], 'sessions': window, 'recurrences': recurrences}
            if status == 'task' and len(window) == FOLLOW_UP and recurrences < THRESHOLD and (
                    root / fix['path']).resolve().is_relative_to(root) and (root / fix['path']).is_file():
                entry['status'] = 'closed'
    return entries


def count(root, conduct, *, report=None, fix=None):
    root = root.resolve()
    path = root / relative(root, STORE, exists=False)
    with locked(path):
        old = read(path, {})
        saved = {'sessions': {}, 'returned': [], 'fixes': {}, 'entries': {}, **old}
        if report:
            session, start, end, rejected = report
            spans = saved['sessions'].setdefault(session, [])
            if spans and start == spans[-1][0]:
                spans[-1][1] = max(spans[-1][1], end)
            else:
                spans.append([start, end])
            for key, attempt in rejected.items():
                identity = hashlib.sha256(f'{session}\0{start}\0{key}\0{attempt}'.encode()).hexdigest()[:16]
                if all(row['id'] != identity for row in saved['returned']):
                    saved['returned'].append({'id': identity, 'key': key, 'at': end,
                                              'session': session, 'example': f'{key} ({attempt})'})
        if fix:
            identity, artifact = fix
            if saved['entries'].get(identity, {}).get('status') != 'task':
                raise ValueError('The promotion task must be open: ' + identity)
            name = relative(root, artifact)
            if not (root / name).is_file():
                raise ValueError('The check or skill must be a file: ' + name)
            saved['fixes'][identity] = {'path': name, 'at': time.time()}
        saved['entries'] = count_entries(root, conduct, saved)
        if saved != old:
            save(path, saved)
    if (root / 'project-board.md').is_file() and any(
            row['status'] in {'task', 'closed'} for row in saved['entries'].values()):
        from project_board import update
        update(root)
    return saved['entries']


def stop(cwd, conduct, session, start, rejected):
    location = Path(cwd).resolve()
    repo = conduct.repo_root(location)
    for path in (location, *location.parents):
        if path == repo or (path / 'project-board.md').is_file():
            count(path, conduct, report=(session, start, time.time(), rejected) if session and start else None)
            return


def make_check(script):
    """Run the check recipe and keep the failing command and its first output line."""
    started = time.time()
    fixture = HERE / 'tests/test_promotion.py'
    fixtures = subprocess.run([sys.executable, str(fixture)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    sys.stdout.buffer.write(fixtures.stdout)
    if fixtures.returncode:
        Path('.cache/make-check').mkdir(parents=True, exist_ok=True)
        Path('.cache/make-check/result').write_text(f'make check: failed (exit {fixtures.returncode})\n')
        failure = next((line for line in fixtures.stdout.decode(errors='replace').splitlines() if line.strip()), '')
        append(Path(MAKE_FAILURES), {'start': started, 'end': time.time(),
                                    'check_name': str(fixture.relative_to(HERE.parent)), 'first_failing_line': failure})
        return fixtures.returncode
    marker = f'+ers-promotion-{os.getpid()}:'
    recipe = f'PS4={shlex.quote(marker)}; set -x; {script}'
    failing_command, first_line = '', ''
    with subprocess.Popen(['bash', '-c', recipe], stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as run:
        for line in run.stdout:
            text = line.decode(errors='replace').rstrip()
            trace = text.lstrip('+')
            if trace.startswith(marker.lstrip('+')):
                command = trace.removeprefix(marker.lstrip('+'))
                if re.fullmatch(r'result=[1-9][0-9]*', command):
                    name = next((word for word in words(failing_command) if word.endswith('.py')), failing_command)
                    append(Path(MAKE_FAILURES), {'start': started, 'end': time.time(),
                                                'check_name': name, 'first_failing_line': first_line or failing_command})
                failing_command, first_line = command, ''
            else:
                sys.stdout.buffer.write(line)
                if not first_line and text.strip():
                    first_line = brief(text)
        return run.wait()


def main():
    if sys.argv[1:2] == ['-c']:
        return make_check(sys.argv[2])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('count', 'record-fix'))
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--fix', nargs=2, metavar=('TASK_ID', 'PATH'))
    args = parser.parse_args()
    if bool(args.fix) != (args.operation == 'record-fix'):
        parser.error('Supply --fix TASK_ID PATH with record-fix')
    path = HERE.parent / 'hooks/conduct.py'
    spec = importlib.util.spec_from_file_location('ers_promotion_conduct', path)
    conduct = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conduct)
    try:
        entries = count(args.root, conduct, fix=args.fix)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps({'entries': len(entries), 'path': STORE}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
