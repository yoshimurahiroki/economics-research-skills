"""Series tickets and brief generation for the delegation CLI."""

import csv
import importlib.util
import os
import io
import json
from pathlib import Path, PurePosixPath
import re
from itertools import combinations

# A ticket needs the owner (files), the done-when command (tests) and the dependencies; outputs, stage and
# title are optional. COLUMNS is the full header; the inputs live in the series brief.
FORM_READER = f'python3 {Path(__file__).resolve().parent / "doc_section.py"} runtime/REPORT.md Form'
COLUMNS = ('package', 'stage', 'title', 'files', 'tests', 'depends')
REQUIRED_COLUMNS = ('package', 'files', 'tests', 'depends')
OPTIONAL_COLUMNS = ('stage', 'title', 'outputs')
NEW_COLUMNS = ('package', 'files', 'outputs', 'tests', 'depends')
STATE_COLUMNS = ('package', 'state', 'pid', 'attempt', 'exit', 'started', 'ended', 'reason')
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]*')


def split_list(value):
    return [item.strip() for item in value.split(';') if item.strip()]


def relative_paths(row, column):
    paths = []
    for value in split_list(row.get(column, '')):
        path = PurePosixPath(value)
        if path.is_absolute() or '..' in path.parts or '\\' in value or not path.parts:
            raise ValueError(f"{row['package']}: use ERS-relative file paths: {value}")
        paths.append(path)
    return paths


def owned_paths(row):
    return relative_paths(row, 'files')


def output_paths(row):
    """Declared outputs inside the worktree; the series report is always declared as well."""
    return relative_paths(row, 'outputs')


def covers(owner, path):
    return owner == path or owner in path.parents


def ordered(rows, left, right):
    """True when one package depends, directly or through others, on the other."""
    def reaches(source, target, seen=()):
        for dependency in split_list(rows[source]['depends']):
            if dependency == target or (dependency not in seen and reaches(dependency, target, (*seen, dependency))):
                return True
        return False
    return reaches(left, right) or reaches(right, left)


def load_packages(directory):
    """Read and validate a complete series before a package is selected."""
    table = Path(directory) / 'packages.tsv'
    raw = table.read_bytes()
    if b'\r' in raw:
        raise ValueError(f'{table}: use LF line endings (CRLF found)')
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8')), delimiter='\t', strict=True)
    header = tuple(reader.fieldnames or ())
    unknown = [name for name in header if name not in REQUIRED_COLUMNS + OPTIONAL_COLUMNS]
    missing = [name for name in REQUIRED_COLUMNS if name not in header]
    if unknown or missing or len(set(header)) != len(header):
        raise ValueError(f'{table}: required columns {", ".join(REQUIRED_COLUMNS)}; '
                         f'optional {", ".join(OPTIONAL_COLUMNS)}')
    rows = {}
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f'{table}:{reader.line_num}: expected {len(header)} fields')
        row = {key: value.strip() for key, value in row.items()}
        package = row['package']
        if not IDENTIFIER.fullmatch(package) or package in rows:
            raise ValueError(f'{table}:{reader.line_num}: invalid or duplicate package {package!r}')
        row.setdefault('stage', '1')
        row.setdefault('outputs', '')
        row['title'] = row.get('title') or package
        row['stage'] = row['stage'] or '1'
        if not row['tests']:
            raise ValueError(f'{package}: tests is empty; name the acceptance command')
        owners = owned_paths(row)
        for output in output_paths(row):
            if not any(covers(owner, output) for owner in owners):
                raise ValueError(f'{package}: output {output} lies outside the owned paths')
        rows[package] = row
    for package, row in rows.items():
        for dependency in split_list(row['depends']):
            if dependency not in rows:
                raise ValueError(f'{package}: unknown dependency {dependency}')
    visited, active = set(), set()

    def visit(package):
        if package in active:
            raise ValueError(f'{package}: circular dependency')
        if package not in visited:
            active.add(package)
            for dependency in split_list(rows[package]['depends']):
                visit(dependency)
            active.remove(package)
            visited.add(package)

    for package in rows:
        visit(package)
    # Two packages may own the same path only when one runs after the other.
    for left, right in combinations(rows, 2):
        for a in owned_paths(rows[left]):
            for b in owned_paths(rows[right]):
                if (covers(a, b) or covers(b, a)) and not ordered(rows, left, right):
                    raise ValueError(f'{left} ({a}) overlaps {right} ({b}); declare a dependency between them')
    return rows


def occupied(directory):
    if directory.exists() or directory.is_symlink():
        return True
    # The flat layout used package IDs such as R1-prompt.md in the parent.
    pattern = re.compile(re.escape(directory.name) + r'[0-9]+(?:[a-z])?-prompt\.md')
    return directory.parent.is_dir() and any(pattern.fullmatch(path.name) for path in directory.parent.iterdir())


def new_series(directory):
    directory = Path(directory).absolute()
    if not IDENTIFIER.fullmatch(directory.name):
        raise ValueError(f'invalid series name: {directory.name}')
    if occupied(directory):
        number = 2
        while occupied(directory.with_name(f'{directory.name}-{number}')):
            number += 1
        raise ValueError(f'{directory} already used; available: {directory.name}-{number}')
    directory.mkdir(parents=True)
    for name in ('impl', 'reports', 'status'):
        (directory / name).mkdir()
    (directory / 'packages.tsv').write_text('\t'.join(NEW_COLUMNS) + '\n', encoding='utf-8')
    return directory


def find_repo(directory):
    """Locate the ERS worktree associated with this series, not the CLI checkout.

    ERS_DELEGATE_REPO names it explicitly; a series outside the ERS tree otherwise found the
    nearest ancestor `ers/`, which was an older branch than the hooks used (2026-11-30)."""
    configured = os.environ.get('ERS_DELEGATE_REPO')
    if configured:
        candidate = Path(configured).resolve()
        if (candidate / 'hooks/conduct.py').is_file() and (candidate / 'runtime/HANDOFF.md').is_file():
            return candidate
        raise ValueError(f'ERS_DELEGATE_REPO is not an ERS worktree: {candidate}')
    directory = Path(directory).resolve()
    for ancestor in (directory, *directory.parents):
        for candidate in (ancestor / 'ers', ancestor):
            if (candidate / 'hooks/conduct.py').is_file() and (candidate / 'runtime/HANDOFF.md').is_file():
                return candidate
    raise ValueError(f'ERS worktree not found for {directory}; supply --repo')


def load_conduct(repo):
    location = repo / 'hooks/conduct.py'
    spec = importlib.util.spec_from_file_location('delegate_conduct', location)
    if spec is None or spec.loader is None:
        raise ValueError(f'cannot load {location}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def render_brief(directory, package, repo=None):
    """Render a worker prompt. Only Inputs and Done when are required of the author; the owner, outputs
    and dependencies come from the ticket."""
    directory = Path(directory).resolve()
    rows = load_packages(directory)
    if package not in rows:
        raise ValueError(f'unknown package: {package}')
    row = rows[package]
    repo = Path(repo).resolve() if repo is not None else find_repo(directory)
    conduct = load_conduct(repo)
    plan = directory / f'{package}.md'
    common = directory / 'common.md'
    sources = ([common] if common.is_file() else []) + [plan]
    bodies = {}
    known = set().union(*map(set, conduct.BRIEF.values()))
    for source in sources:
        seen = set()
        for name, body in conduct.sections(source.read_text(encoding='utf-8')):
            if name in known:
                if name in seen:
                    raise ValueError(f'{source}: duplicate section {name}')
                seen.add(name)
                bodies[name] = body
    language = next((lang for lang, names in conduct.BRIEF.items()
                     if names[4] in bodies or names[7] in bodies), None)
    if language is None:
        raise ValueError(f'{plan}: supply Inputs and Done when (or their Japanese counterparts)')
    names = conduct.BRIEF[language]
    goal, _, _, _, inputs, scope, operation, done, returned = names
    missing = [name for name in (inputs, done) if not bodies.get(name)]
    if missing:
        raise ValueError(f'{plan}: missing sections: {", ".join(missing)}')
    if set(bodies) - set(names):
        raise ValueError(f'{plan}: use one brief language')
    impl = directory / 'impl' / package
    progress = directory / f'{package}-progress.md'
    report = directory / 'reports' / f'{package}.md'
    tests = row['tests']
    dependencies = split_list(row['depends'])
    outputs = [repo / path for path in output_paths(row)] + [report]
    paths = [repo / path for path in owned_paths(row)] + [impl, progress, report]
    bodies[scope] = '\n'.join(f'- `{path}`' for path in paths)
    bodies[inputs] += '\n\n' + '\n'.join(f'- `{source}`' for source in sources)
    if dependencies:
        bodies[inputs] += '\n' + '\n'.join(
            f'- `{directory / "reports" / (dep + ".md")}`' for dep in dependencies)
    heading = row['title'] if row['title'] != package else ''
    label = f'{package}：{heading}' if language == 'ja' else f'{package}: {heading}'
    bodies[goal] = (bodies[goal] + '\n\n' if bodies.get(goal) else '') + label.rstrip(' ：:')
    listed = '\n'.join(f'- `{path}`' for path in outputs)
    if language == 'ja':
        steps = [
            f'`{repo}` で `{tests}` を実行し、出力を `{impl / "tests.log"}` に保存する。',
            f'マイルストーンごとに `- HH:MM | いまやっていること | 分かったこと | 次に分かること` の形の1行を `{progress}` の末尾に書く。時刻は環境のタイムゾーンに従う。',
            f'報告を `{report}` に書く。']
        bodies[done] += f'\n- 作業票のテストが終了コード0で終わり、次の成果物がある。\n{listed}'
        return_path = f'`{report}`、`runtime/REPORT.md` の形式。形式の節だけを `{FORM_READER}` で読む。'
    else:
        steps = [
            f'Run `{tests}` in `{repo}` and save the output to `{impl / "tests.log"}`.',
            f'Append milestone progress to `{progress}` using the environment time zone.',
            f'Write the report to `{report}`.']
        bodies[done] += f'\n- The ticket test exits 0 and these outputs exist.\n{listed}'
        return_path = f'`{report}`, in the form of `runtime/REPORT.md`. Read only its form with `{FORM_READER}`.'
    previous = re.findall(r'^([0-9]+)\. ', bodies.get(operation, ''), re.M)
    start = int(previous[-1]) + 1 if previous else 1
    bodies[operation] = (bodies.get(operation, '') + '\n' if bodies.get(operation) else '') + '\n'.join(
        f'{i}. {step}' for i, step in enumerate(steps, start))
    bodies[returned] = return_path + ('\n' + bodies[returned] if bodies.get(returned) else '')
    return '\n\n'.join(f'## {name}\n{bodies[name]}' for name in names if bodies.get(name)) + '\n'


def brief(directory, package, repo=None):
    """Write the prompt only when it renders completely."""
    directory = Path(directory).resolve()
    repo = Path(repo).resolve() if repo is not None else find_repo(directory)
    text = render_brief(directory, package, repo)
    target = directory / f'{package}-prompt.md'
    for path in (directory / 'impl' / package, directory / 'reports', directory / 'status'):
        path.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')
    print(target, flush=True)
    return 0


def status(directory):
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError(f'series directory not found: {directory}')
    print('\t'.join(STATE_COLUMNS))
    for path in sorted((directory / 'status').glob('*.json')):
        record = json.loads(path.read_text(encoding='utf-8'))
        print('\t'.join('' if record[key] is None else str(record[key]) for key in STATE_COLUMNS))
