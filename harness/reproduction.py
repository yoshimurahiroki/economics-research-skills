#!/usr/bin/env python3
"""Build and verify an explicitly selected, current research reproduction package.

Build config: manifest, optional profile, tasks (stage -> completed task ID),
outputs (stage -> output -> comparison), allow_inputs (exact input paths),
allow_env (environment names), interpreters (stage -> executable), and optional
helpers (research.py, state.py, local_checks.py -> source paths). Comparisons
are {"method":"sha256"} or {"method":"numeric-json", "path":[keys],
"unit_path":[keys], "rtol":number, "atol":number}. All required inputs and
environment names must be approved. `verify` checks the inventory; `environment`
reports selected runtime closures and resource bounds; `restore` creates an isolated
Python environment from pinned inputs and recorded versions; `reproduce` replays
into a temporary project or a new persistent `--output` directory. `--python`
selects the restored interpreter and `--workers` budgets concurrent DAG stages.
For coauthor review, `writing-build` selects a registered manuscript revision
and an explicit paragraph and source scope. `verify` checks writing bundles
with the same inventory; `restore --root` receives a verified copy under work/.
"""
import argparse
import csv
import json
import math
import os
import re
import shlex
from pathlib import Path
import shutil
import stat
import sys
import tempfile

sys.dont_write_bytecode = True

import research
import state

HELPERS = ('research.py', 'state.py', 'local_checks.py', 'reproduction.py')
LEARNING_HELPERS = ('experience.py', 'native_check.py', 'requirements_check.py', 'policy_assets.py', 'argument.py')
WRITING_MAX_FILES = 1024
WRITING_MAX_TOTAL = 200 * 1024 * 1024
WRITING_MAX_FILE = state.gate.MAX_BYTES
WRITING_FORMATS = {'markdown': 'md', 'quarto': 'qmd', 'latex': 'tex'}
WRITING_ATTACHMENT_KINDS = {'source', 'figure', 'table', 'appendix'}
WRITING_RECEIVED = 'work/writing-received'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(root, name):
    return state.gate.regular_bytes(root / state.relative(root, name))


def dump(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()


REPLICATION_STATUSES = {'value', 'unreported', 'undefined', 'positive_infinity', 'negative_infinity'}


def replication_rows(path, value_column, *, reference=False):
    metadata = {'key', 'statistic', 'unit', 'sample_id'}
    if reference:
        metadata.add('source_result')
    rows = {}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        require(metadata | {'status', value_column} <= set(fields) and len(fields) == len(set(fields)),
                f'{path}: invalid replication header')
        for row in reader:
            require(None not in row and all(value is not None for value in row.values())
                    and all(row[name].strip() for name in metadata), f'{path}:{reader.line_num}: incomplete replication row')
            key = row['key']
            require(key not in rows, f'{path}:{reader.line_num}: duplicate replication key {key}')
            rows[key] = row
    return rows


def replication_value_matches(expected, actual, status, rule):
    if status != 'value':
        return expected == actual == ''
    if rule['kind'] == 'category':
        return bool(expected.strip()) and expected == actual
    if rule['kind'] == 'integer':
        return (all(re.fullmatch(r'[+-]?[0-9]+', value) for value in (expected, actual))
                and int(expected) == int(actual))
    try:
        reference, observed = float(expected), float(actual)
    except ValueError:
        return False
    if not (math.isfinite(reference) and math.isfinite(observed)):
        return False
    # Scale near the float limit, where the difference or the tolerance overflows to inf.
    scale = max(abs(reference), abs(observed), 1.0)
    return abs(observed / scale - reference / scale) <= rule['atol'] / scale + rule['rtol'] * (abs(reference) / scale)


def compare_replication(config_path):
    """Compare frozen reference rows with output from an independent implementation."""
    config = json.loads(config_path.read_bytes())
    require(isinstance(config, dict) and set(config) == {'answer', 'independent_result', 'statistics'},
            'Comparison requires answer, independent_result and statistics')
    rules = config['statistics']
    require(isinstance(rules, dict) and rules, 'Declare comparison rules by statistic')
    for name, rule in rules.items():
        require(name.strip() and isinstance(rule, dict), 'Invalid statistic rule: ' + name)
        if rule.get('kind') in ('integer', 'category'):
            require(set(rule) == {'kind'}, 'Exact comparison takes a kind: ' + name)
        else:
            require(set(rule) == {'kind', 'rtol', 'atol'} and rule['kind'] == 'float'
                    and all(type(rule[key]) in (int, float) and math.isfinite(rule[key]) and rule[key] >= 0
                            for key in ('rtol', 'atol')), 'Invalid floating-point tolerance: ' + name)
    for field in ('answer', 'independent_result'):
        require(isinstance(config[field], str) and config[field].strip(), 'Declare a CSV path: ' + field)
    expected = replication_rows(config_path.parent / config['answer'], 'reference_value', reference=True)
    actual = replication_rows(config_path.parent / config['independent_result'], 'replicated_value')
    require(expected, 'The answer CSV requires at least one reference key')
    rows = []
    counts = dict.fromkeys(('within_tolerance', 'missing_key', 'comparison_failure'), 0)
    for key in sorted(expected.keys() | actual.keys()):
        reference, independent = expected.get(key), actual.get(key)
        differences = []
        if reference is None or independent is None:
            status = 'missing_key'
            differences.append('answer' if reference is None else 'independent_result')
        else:
            differences = [field for field in ('statistic', 'unit', 'sample_id', 'status')
                           if reference[field] != independent[field]]
            if reference['status'] not in REPLICATION_STATUSES and 'status' not in differences:
                differences.append('status')
            rule = rules.get(reference['statistic'])
            if rule is None:
                differences.append('comparison_rule')
            elif not differences and not replication_value_matches(
                    reference['reference_value'], independent['replicated_value'], reference['status'], rule):
                differences.append('value')
            status = 'comparison_failure' if differences else 'within_tolerance'
        counts[status] += 1
        rows.append({'key': key, 'outcome': status, 'differences': differences,
                     'answer': reference, 'independent_result': independent})
    return {'counts': counts, 'rows': rows}


def _environment_record(record):
    """Load legacy environment values as hashes without rewriting saved evidence."""
    if record is None:
        return None
    result = dict(record)
    if 'environment' in result:
        hashes = research.environment_hashes(result.pop('environment'))
        recorded = {k: v for k, v in result.get('environment_sha256', hashes).items() if k != 'PATH'}
        require(recorded == hashes, 'Recorded environment hashes differ')
        result['environment_sha256'] = hashes
    elif 'environment_sha256' in result:
        # Records saved before PATH left the fingerprint carry its hash; the program hashes decide.
        result['environment_sha256'] = {k: v for k, v in result['environment_sha256'].items() if k != 'PATH'}
    if 'companions' in result:
        result['companions'] = [_environment_record(companion) for companion in result['companions']]
    return result


def package_inventory(root):
    hashes, executables = {}, []
    for directory, dirs, files in os.walk(root, followlinks=False):
        for name in dirs:
            require(not (Path(directory) / name).is_symlink(), 'Symlink in package')
        for name in files:
            path = Path(directory) / name
            rel = path.relative_to(root).as_posix()
            state.relative(root, rel)
            if rel == 'inventory.json':
                continue
            hashes[rel] = state.gate.file_snapshot(path).sha256
            if path.stat().st_mode & stat.S_IXUSR:
                executables.append(rel)
    return {'files': hashes, 'executables': sorted(executables)}


def verify(package):
    package = package.absolute()
    require(package.is_dir() and not any(p.is_symlink() for p in (package, *package.parents)), 'Invalid package directory')
    record = state.gate.parse_json(read(package, 'inventory.json'))
    require(isinstance(record, dict), 'Invalid package inventory')
    if record.get('kind') == 'writing':
        paths, directories = _writing_preflight(package)
        require(set(record) == {'kind', 'schema_version', 'files', 'executables'}
                and type(record['schema_version']) is int and record['schema_version'] == 1
                and isinstance(record['files'], dict) and record['executables'] == [],
                'Invalid writing bundle inventory')
        require(set(record['files']) | {'inventory.json'} == paths and
                all(state.gate.hexhash(value) for value in record['files'].values()),
                'Writing bundle inventory paths or hashes differ')
    else:
        require('kind' not in record and not os.path.lexists(package / 'writing.json'),
                'Unsupported package kind or missing writing inventory kind')
    actual = package_inventory(package)
    require(actual['files'] == record['files'], 'Package inventory differs from current files')
    if 'executables' in record:
        require(actual['executables'] == record['executables'], 'Package executable bits differ from inventory')
    if record.get('kind') == 'writing':
        _verify_writing_manifest(package, record, directories)
    return record


def _writing_root(value):
    path = Path(value).absolute()
    require(path.is_dir() and not any(p.is_symlink() for p in (path, *path.parents)),
            'Invalid writing project root')
    return path.resolve(strict=True)


def _writing_file(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'Writing bundle requires regular, unlinked files')
    require(info.st_size <= WRITING_MAX_FILE, 'Writing bundle file exceeds byte limit')
    return info


def _writing_preflight(package):
    """Inspect entry types, names and declared sizes before any inventory hash."""
    paths, directories, total = set(), set(), 0
    for directory, dirs, files in os.walk(package, followlinks=False):
        for name in dirs:
            path = Path(directory) / name
            rel = path.relative_to(package).as_posix()
            require(stat.S_ISDIR(path.lstat().st_mode) and rel == 'attachments',
                    'Unexpected writing bundle directory or link')
            directories.add(rel)
        for name in files:
            path = Path(directory) / name
            rel = state.gate.safe_relative(path.relative_to(package).as_posix())
            info = _writing_file(path)
            require(not info.st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH),
                    'Executable writing bundle file is not allowed')
            paths.add(rel)
            total += info.st_size
            require(len(paths) <= WRITING_MAX_FILES and total <= WRITING_MAX_TOTAL,
                    'Writing bundle entry or byte limit exceeded')
    return paths, directories


def _attachment_path(ident):
    require(isinstance(ident, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,120}(?:\.[A-Za-z0-9]{1,12})?', ident),
            'Invalid writing attachment ID')
    return 'attachments/' + ident


def _attachment_rows(rows, sources, *, packaged):
    require(isinstance(rows, list) and len(rows) <= WRITING_MAX_FILES - 4,
            'Invalid or excessive writing attachment selection')
    seen, paths = set(), set()
    for row in rows:
        require(isinstance(row, dict) and set(row) == {'id', 'kind', 'source_id', 'path', 'sha256'},
                'Writing attachment fields differ')
        path = _attachment_path(row['id'])
        key = row['id'].casefold()
        require(key not in seen, 'Duplicate writing attachment ID')
        seen.add(key)
        require(isinstance(row['kind'], str) and row['kind'] in WRITING_ATTACHMENT_KINDS
                and isinstance(row['source_id'], str) and row['source_id'] in sources
                and state.gate.hexhash(row['sha256']), 'Unapproved writing attachment or source')
        selected = state.gate.safe_relative(row['path'])
        require(selected not in paths, 'Duplicate writing attachment path')
        paths.add(selected)
        if packaged:
            require(selected == path, 'Writing attachment path differs from its ID')
        else:
            parts = selected.split('/')
            folded = [part.casefold() for part in parts]
            require(len(parts) >= 2 and parts[0] in ('work', 'data')
                    and not any(part.startswith('.') or part.endswith('.lock') for part in folded)
                    and not set(folded[1:]) & {'writing', 'writing-received', 'private-config', 'secrets'}
                    and folded[-1] != 'paragraph-state.json'
                    and not (folded[0] == 'work' and folded[1] == 'ops'),
                    'Writing attachment is outside admitted data/work paths')
        yield row, path


def _check_attachment_contents(snapshot):
    """Do not publish a renamed full writing checkpoint or a received bundle record."""
    if not snapshot[:min(4096, snapshot.size)].lstrip().startswith(b'{'):
        return
    try:
        value = state.gate.parse_json(snapshot[:snapshot.size])
    except ValueError:
        return
    if isinstance(value, dict):
        run = value.get('state')
        require(not (isinstance(run, dict) and {'paragraphs', 'blueprint', 'sources'} <= set(run)
                     or {'paragraphs', 'blueprint', 'sources'} <= set(value)
                     or value.get('source_origin') in ('shared', 'received')),
                'Writing checkpoints and bundle records are not admitted attachments')


def _writing_manifest(package):
    record = state.gate.parse_json(read(package, 'writing.json'))
    require(isinstance(record, dict) and isinstance(record.get('format'), str)
            and record['format'] in WRITING_FORMATS, 'Invalid writing manuscript format')
    manuscript = 'manuscript.' + WRITING_FORMATS[record['format']]
    return record, manuscript


def _verify_writing_manifest(package, inventory, directories):
    import paragraph
    record, manuscript = _writing_manifest(package)
    body = read(package, manuscript).decode('utf-8')
    paragraph.validate_writing_bundle_record(record, body)
    attachments = state.gate.parse_json(read(package, 'attachments.json'))
    expected = {'writing.json', manuscript, 'attachments.json'}
    for row, path in _attachment_rows(attachments, record['sources'], packaged=True):
        require(inventory['files'].get(path) == row['sha256'], 'Writing attachment hash differs')
        snapshot = state.gate.file_snapshot(package / path)
        require(snapshot.sha256 == row['sha256'], 'Writing attachment changed during verification')
        _check_attachment_contents(snapshot)
        expected.add(path)
    require(set(inventory['files']) == expected and directories == ({'attachments'} if attachments else set()),
            'Writing bundle contains undeclared files or directories')


def build_writing_bundle(root, config, target):
    """Build an approved single-revision review bundle, never a full checkpoint."""
    import paragraph
    root, target = _writing_root(root), Path(target).absolute()
    require(target.parent.is_dir() and not any(p.is_symlink() for p in (target, *target.parents))
            and not target.exists(), 'Invalid or existing writing bundle destination')
    fields = {
        'document_id', 'revision', 'unit_revision', 'paragraph_ids', 'allow_sources',
        'author_id', 'authority', 'reuse', 'attachments'}
    require(isinstance(config, dict) and fields <= set(config) <= fields | {'reviewer_comment_ids'},
            'Writing bundle selection fields differ')
    if 'reviewer_comment_ids' in config:
        comments = config['reviewer_comment_ids']
        require(isinstance(comments, list) and all(isinstance(comment, str) for comment in comments),
                'Select reviewer comments as an explicit ID list')
    docid = config['document_id']
    require(isinstance(docid, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,200}', docid),
            'Invalid writing document ID')
    index = paragraph._private_path(root, paragraph.WRITING_INDEX)
    with paragraph._index_lock(index):
        entry, run = paragraph._registered_document(root, docid)
        require(type(config['revision']) is int and 0 < config['revision'] <= entry['revision'],
                'Writing bundle revision is not registered')
        record, body = run.writing_bundle_record(**{key: value for key, value in config.items()
                                                   if key not in ('document_id', 'attachments')})
        paragraph.validate_writing_bundle_record(record, body)
        require(record['document_id'] == docid and record['revision'] == config['revision'],
                'Writing bundle revision selection differs')
        attachments, snapshots = [], {}
        total = 0
        for row, path in _attachment_rows(config['attachments'], record['sources'], packaged=False):
            source = root / state.relative(root, row['path'])
            info = _writing_file(source)
            require(not info.st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH),
                    'Executable source is not a writing attachment')
            total += info.st_size
            require(total <= WRITING_MAX_TOTAL, 'Writing bundle byte limit exceeded')
            snapshot = state.gate.file_snapshot(source)
            require(snapshot.sha256 == row['sha256'] and snapshot.size == info.st_size,
                    'Writing attachment changed or is not the approved version')
            _check_attachment_contents(snapshot)
            snapshots[path] = snapshot
            attachments.append({**row, 'path': path})
        payload = {'writing.json': dump(record), 'attachments.json': dump(attachments),
                   'manuscript.' + WRITING_FORMATS[record['format']]: body.encode('utf-8')}
        require(all(len(raw) <= WRITING_MAX_FILE for raw in payload.values())
                and total + sum(map(len, payload.values())) <= WRITING_MAX_TOTAL,
                'Writing bundle byte limit exceeded')
        staging = Path(tempfile.mkdtemp(prefix='.' + target.name + '-', dir=target.parent))
        try:
            for name, raw in payload.items():
                (staging / name).write_bytes(raw)
            for name, snapshot in snapshots.items():
                path = staging / name
                path.parent.mkdir(exist_ok=True)
                with path.open('xb') as handle:
                    state.gate.write_content(handle, snapshot)
            _writing_preflight(staging)
            inventory = {'kind': 'writing', 'schema_version': 1, **package_inventory(staging)}
            (staging / 'inventory.json').write_bytes(dump(inventory))
            verify(staging)
            require(all(state.gate.file_snapshot(snapshot.path).sha256 == snapshot.sha256
                        for snapshot in snapshots.values()), 'Writing attachment changed during copy')
            state.gate.atomic_publish(staging, target)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
    return {'package': str(target), 'kind': 'writing', 'document_id': docid,
            'revision': record['revision'], 'files': len(inventory['files']) + 1}


def _received_receipt(package):
    inventory_raw = read(package, 'inventory.json')
    inventory = verify(package)
    require(inventory.get('kind') == 'writing' and state.gate.parse_json(inventory_raw) == inventory,
            'Received input is not a stable writing bundle')
    record, _ = _writing_manifest(package)
    receipt = {key: record[key] for key in ('document_id', 'revision', 'revision_sha256',
                                            'author_id', 'authority', 'reuse')}
    receipt.update(source_origin='received', inventory_sha256=state.gate.sha(inventory_raw),
                   verification='verified')
    return receipt, inventory, inventory_raw


def verify_received_writing_bundle(path):
    """Check the local provenance as well as the unchanged received inventory."""
    path = _writing_root(path)
    require({p.name for p in path.iterdir()} == {'bundle', 'receipt.json'},
            'Received writing record layout differs')
    _writing_file(path / 'receipt.json')
    receipt = state.gate.parse_json(read(path, 'receipt.json'))
    actual, _, _ = _received_receipt(path / 'bundle')
    require(receipt == actual, 'Received writing provenance differs')
    return receipt


def restore_writing_bundle(package, root):
    """Stage, verify and receive a bundle without modifying the original record."""
    import paragraph
    root, package = _writing_root(root), Path(package).absolute()
    require(not any(p.name.casefold() == 'writing-received' and p.parent.name.casefold() == 'work'
                    for p in (package, *package.parents)),
            'A local received writing record is not a new sharing authorization')
    receipt, inventory, inventory_raw = _received_receipt(package)
    docid = receipt['document_id']
    require(isinstance(docid, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,200}', docid),
            'Invalid received document ID')
    index = paragraph._private_path(root, paragraph.WRITING_INDEX)
    target = paragraph._private_path(root, f'{WRITING_RECEIVED}/{docid}')
    with paragraph._index_lock(index):
        require(not any(row['document_id'].casefold() == docid.casefold() for row in paragraph.list_documents(root)),
                'Received document ID collides with a registered document')
        own_dir = index.parent
        require(not any(path.name.casefold() == docid.casefold() for path in own_dir.iterdir()),
                'Received document ID collides with a local writing record')
        target.parent.mkdir(parents=True, exist_ok=True)
        require(not any(path.name.casefold() == docid.casefold() for path in target.parent.iterdir()),
                'Received document ID already exists')
        staging = Path(tempfile.mkdtemp(prefix='.' + docid + '-', dir=target.parent))
        try:
            bundle = staging / 'bundle'
            bundle.mkdir()
            (bundle / 'inventory.json').write_bytes(inventory_raw)
            total = len(inventory_raw)
            for name, digest in inventory['files'].items():
                source = package / state.relative(package, name)
                info = _writing_file(source)
                total += info.st_size
                require(total <= WRITING_MAX_TOTAL, 'Received writing bundle byte limit exceeded')
                snapshot = state.gate.file_snapshot(source)
                require(snapshot.sha256 == digest and snapshot.size == info.st_size,
                        'Writing bundle changed during receipt')
                dest = bundle / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open('xb') as handle:
                    state.gate.write_content(handle, snapshot)
            (staging / 'receipt.json').write_bytes(dump(receipt))
            require(verify_received_writing_bundle(staging) == receipt, 'Received writing record verification differs')
            require(verify(package) == inventory and read(package, 'inventory.json') == inventory_raw,
                    'Writing bundle changed during receipt')
            state.gate.atomic_publish(staging, target)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
    return {'path': str(target), **receipt}


def with_interpreter(stage, executable, recorded=None):
    """Replace the language interpreter while retaining its wrapper and options."""
    changed = dict(stage)
    changed['argv'] = list(stage['argv'])
    if 'runtime' not in stage:
        changed['argv'][0] = str(executable)
        return changed
    runtime = dict(stage['runtime'])
    prefix = list(runtime['probe_argv'])
    position = 0
    if runtime['language'] == 'python':
        identity = (recorded or {}).get('observed', {}).get('executable', {})
        paths = {identity.get('path'), identity.get('resolved_path')}
        source_prefix = (recorded or {}).get('probe_argv', prefix)
        require(len(source_prefix) == len(prefix), 'Runtime prefix differs from its recorded invocation: ' + stage['id'])
        positions = []
        for index, argument in enumerate(source_prefix):
            if argument.startswith('-') or '=' in argument or (index and source_prefix[index - 1] in {'-W', '-X', '--check-hash-based-pycs'}):
                continue
            if (argument in paths
                    or re.fullmatch(r'(?:python|pypy)(?:\d+(?:\.\d+)*)?(?:\.exe)?', Path(argument).name)
                    or Path(argument).is_absolute() and Path(argument).is_file()
                    and str(Path(argument).resolve()) in paths):
                positions.append(index)
        require(positions, 'Python interpreter must be explicit in runtime.probe_argv: ' + stage['id'])
        position = positions[-1]
    prefix[position] = str(executable)
    changed['argv'][:len(prefix)] = prefix
    runtime['probe_argv'] = prefix
    changed['runtime'] = runtime
    return changed


def require_runtime_packages(recorded, actual, stage_id):
    if recorded is None:
        return
    require(recorded['language'] == actual['language'], 'Selected runtime language differs: ' + stage_id)
    wanted = recorded['observed'].get('packages', {})
    found = actual['observed'].get('packages', {})
    require(set(found) == set(wanted) and all(
        found[name].get('version') == info['version'] and found[name].get('uuid') == info.get('uuid')
        for name, info in wanted.items()), 'Selected runtime dependency closure differs: ' + stage_id)
    companions = recorded.get('companions', [])
    actual_companions = actual.get('companions', [])
    require(len(companions) == len(actual_companions), 'Selected runtime companions differ: ' + stage_id)
    for index, (expected, observed) in enumerate(zip(companions, actual_companions)):
        require_runtime_packages(expected, observed, stage_id + ':companion:' + str(index))


def selected(root, store, config):
    require(set(config) <= {'manifest', 'profile', 'tasks', 'outputs', 'allow_inputs', 'allow_env', 'interpreters', 'helpers', 'documentation'}, 'Unknown config field')
    for key in ('manifest', 'tasks', 'outputs', 'allow_inputs', 'allow_env', 'interpreters'):
        require(key in config, 'Missing config field: ' + key)
    manifest = research.read_json(root / state.relative(root, config['manifest']))
    profile = config.get('profile')
    stages = research.validate(root, manifest, profile)
    by_id = {s['id']: s for s in stages}
    require(isinstance(config['tasks'], dict) and isinstance(config['outputs'], dict) and isinstance(config['interpreters'], dict), 'Invalid selection maps')
    require(set(config['tasks']) <= set(by_id) and set(config['outputs']) <= set(config['tasks']) and set(config['interpreters']) <= set(config['tasks']), 'Unknown selected stage')
    for key in ('allow_inputs', 'allow_env'):
        require(isinstance(config[key], list) and all(isinstance(x, str) and x for x in config[key]) and len(set(config[key])) == len(config[key]), 'Invalid ' + key)
    failure_candidates = {ref['stage'] for stage in stages if 'select' in stage
                          and research.protocol(root, stage)['on_failure'] == 'exclude'
                          for ref in stage['select']['candidates'].values()}
    all_env = {name for s in stages for name in [*s.get('env', {}), *s.get('inherit_env', [])]}
    require(all_env <= set(config['allow_env']), 'Unapproved environment names: ' + ', '.join(sorted(all_env - set(config['allow_env']))))
    helpers = config.get('helpers', {name: 'harness/' + name for name in HELPERS if name != 'reproduction.py'})
    require(isinstance(helpers, dict) and set(helpers) == set(HELPERS) - {'reproduction.py'} and all(isinstance(v, str) for v in helpers.values()), 'Helpers require the three runner source paths')
    for name, module in [('research.py', research), ('state.py', state), ('local_checks.py', state.gate)]:
        require(state.gate.file_snapshot(root / state.relative(root, helpers[name])).sha256 == state.digest(Path(module.__file__)), 'Selected helper differs from current runner: ' + name)
    tasks = research.load(root, store)
    mapped = config['tasks']
    require(bool(config['outputs']), 'Select at least one comparison output')
    input_paths = {item for stage in stages for item in stage['inputs']}
    recorded = {}
    for stage in stages:
        sid = stage['id']
        if sid not in mapped:
            w = stage.get('when')
            require(w and w['stage'] in mapped, 'Each non-skipped stage needs an explicit completed task: ' + sid)
            selector = tasks[mapped[w['stage']]]['outputs']['research:outputs']['value'][w['output']]
            require(state.output_current(root, tasks, mapped[w['stage']], selector), 'Selector output is stale')
            require(research.read_json(root / selector)['selected'] != w['equals'], 'Selected conditional stage needs its completed task')
            continue
        task_id = mapped[sid]
        require(task_id in tasks, 'Selected task does not exist: ' + sid)
        task = tasks[task_id]
        dependencies = {(dep, name): root / tasks[mapped[dep]]['outputs']['research:outputs']['value'][name]
                        for dep, names in stage['depends'].items() if dep in mapped
                        and tasks[mapped[dep]]['status'] != 'failed' for name in names}
        adopted = stage
        stage = research.execution_stage(root, stage, dependencies)
        if 'runtime' in stage:
            adopted['runtime'] = stage['runtime']
        failed = task['status'] == 'failed'
        require(task['status'] == 'completed' or (failed and sid in failure_candidates), 'Task must be completed or an excluded failed candidate: ' + sid)
        require(state.output_current(root, tasks, task_id, 'research:signature') and
                (failed or state.output_current(root, tasks, task_id, 'research:outputs')), 'Stage receipts are stale: ' + sid)
        signature = task['outputs']['research:signature']['value']
        require(signature['stage'] == {k: v for k, v in stage.items() if k != 'learn'} and signature.get('profile') == profile, 'Stage signature differs: ' + sid)
        require(signature['runner_sha256'] == state.digest(Path(research.__file__)) and signature['state_sha256'] == state.digest(Path(state.__file__)) and signature['state_io_sha256'] == state.digest(Path(state.gate.__file__)), 'Runner changed since execution')
        require(not state.input_changes(root, task) and not state.context_changes(root, task) and state.constraints_current(root, tasks, task) and state.consumed_current(root, tasks, task), 'Task dependencies or context are stale: ' + sid)
        mapping = {} if failed else task['outputs']['research:outputs']['value']
        require(failed or set(mapping) == set(stage['outputs']), 'Output identities differ: ' + sid)
        for name, path in mapping.items():
            require(state.output_current(root, tasks, task_id, path), 'Output is stale: ' + sid + ':' + name)
            require(task['outputs'][path].get('definition_versions', {}).get('stage') == state.content_hash(signature), 'Output stage identity differs: ' + sid + ':' + name)
        expected = set()
        for dep, names in stage['depends'].items():
            require(dep in mapped, 'Consumed producer must be selected: ' + dep)
            producer = tasks[mapped[dep]]
            for name in names:
                output = 'research:execution' if producer['status'] == 'failed' else producer['outputs']['research:outputs']['value'][name]
                expected.add((mapped[dep], output, producer['outputs'][output]['version']))
        actual = {(r['producer_id'], r['output_id'], r['content_version']) for r in task['consumes']}
        require(expected == actual, 'Consumed result identities differ: ' + sid)
        require(set(stage['inputs']) <= set(task['consumed_inputs']), 'Untracked stage input: ' + sid)
        input_paths.update(task['consumed_inputs'])
        input_paths.update(task['read_dependencies'])
        execution = task['outputs']['research:execution']['value']
        require(state.output_current(root, tasks, task_id, 'research:execution') and type(execution.get('returncode')) is int
                and (failed or execution['returncode'] == 0), 'Execution receipt is stale: ' + sid)
        environment = research.execution_environment(root, stage)
        worker_environment = signature.get('worker_environment', {})
        environment.update(worker_environment)
        require(research.environment_hashes(environment) == _environment_record(signature)['environment_sha256'],
                'Stage environment changed: ' + sid)
        exe = signature.get('executable')
        if exe:
            require(Path(exe['path']).resolve() == Path(exe['resolved_path']) and Path(exe['resolved_path']).is_file() and state.digest(Path(exe['resolved_path'])) == exe['sha256'], 'Executed interpreter changed: ' + sid)
        executables = {name: research.resolve_executable(name, environment) for name in stage.get('executables', [])}
        require(executables == signature.get('executables', {}), 'Declared executable changed: ' + sid)
        if 'runtime' in stage:
            require(research.probe_runtime(root, stage, environment, exe)
                    == _environment_record(signature.get('runtime')) == _environment_record(execution.get('runtime')),
                    'Runtime changed: ' + sid)
        if worker_environment:
            # Preserve effective thread defaults even when replay uses the serial runner.
            adopted['env'] = {**adopted.get('env', {}), **worker_environment}
        context_hashes = []
        ancestor = task
        while ancestor:
            context_hashes.append(state.context_id(ancestor))
            parent = ancestor.get('parent')
            ancestor = tasks[parent] if parent else None
        learning = None
        if 'learn' in stage:
            require(not failed, 'Failed candidate cannot have a completed learning capture')
            capture_id, metadata, _ = research.learning_capture(root, stage, task_id, mapping)
            input_paths.add(metadata['path'])
            require(capture_id in tasks and tasks[capture_id]['parent'] == task_id
                    and state.completion_current(root, tasks, capture_id), 'Learning capture is stale: ' + sid)
            learning = {'task': capture_id, 'procedure_sha256': tasks[capture_id]['outputs']['experience:procedure']['version']}
        recorded[sid] = {'task': task_id, 'outputs': mapping, 'signature': signature, 'execution': execution,
                         'context_hashes': context_hashes, 'failed': failed, 'learning': learning}
    missing = input_paths - set(config['allow_inputs'])
    require(not missing, 'Required input acquisition/approval required: ' + ', '.join(sorted(missing)))
    require(all(isinstance(v, str) and v for v in config['interpreters'].values()), 'Invalid interpreter')
    for sid, comparisons in config['outputs'].items():
        require(isinstance(comparisons, dict) and comparisons, 'Select output comparisons')
        for name, spec in comparisons.items():
            require(name in by_id[sid]['outputs'] and isinstance(spec, dict), 'Unknown output comparison')
            if spec.get('method') == 'sha256':
                require(set(spec) == {'method'}, 'Invalid SHA-256 comparison')
            elif spec.get('method') == 'numeric-json':
                require(set(spec) == {'method', 'path', 'unit_path', 'rtol', 'atol'} and all(isinstance(spec[k], list) and spec[k] and all(isinstance(x, str) for x in spec[k]) for k in ('path', 'unit_path')) and all(type(spec[k]) in (int, float) and math.isfinite(spec[k]) and spec[k] >= 0 for k in ('rtol', 'atol')), 'Invalid numeric comparison')
            else:
                raise ValueError('Unknown comparison method')
    return manifest, stages, recorded, input_paths


def write_readme(package, config, stages, records, metadata):
    """Document the selected execution and author-supplied data declarations."""
    doc = config.get('documentation', {})
    require(isinstance(doc, dict), 'documentation must be an object')
    allowed = {'title', 'overview', 'data_availability', 'rights', 'code_license', 'data_sources',
               'hardware', 'runtime', 'randomness', 'exhibits', 'references', 'formats', 'font'}
    require(not set(doc) - allowed, 'Unknown documentation field')
    formats = doc.get('formats', ['md'])
    require(isinstance(formats, list) and formats and set(formats) <= {'md', 'pdf'}, 'README formats are md and pdf')
    for key in ('data_sources', 'exhibits', 'references'):
        require(isinstance(doc.get(key, []), list), 'documentation.' + key + ' must be a list')
    def inline(value):
        return str(value).replace('\n', ' ').replace('|', r'\|')
    lines = ['# ' + str(doc.get('title', 'Research reproduction package')), '', '## Overview', '',
             str(doc.get('overview', 'This package contains the explicitly selected completed execution, its approved inputs and saved comparison outputs.')),
             '', 'Code identity: `inventory.json`.' + (' Git revision: `' + metadata['git_revision'] + '`.' if metadata.get('git_revision') else ''),
             'Manifest: `project/manifest.json`. Exact input/output identities and execution returns: `metadata.json`.', '']
    for key, heading in [('data_availability', 'Data availability and provenance'), ('rights', 'Data access and redistribution rights'),
                         ('code_license', 'Code license')]:
        if doc.get(key):
            lines += ['## ' + heading, '', str(doc[key]), '']
    if doc.get('data_sources'):
        lines += ['## Data sources and analysis definitions', '']
        for row in doc['data_sources']:
            require(isinstance(row, dict) and row.get('name'), 'A data source requires its name')
            lines += ['### ' + str(row['name']), '']
            for key, label in [('source', 'Source / persistent identifier'), ('version', 'Data version'), ('access', 'Access procedure and cost'),
                               ('license', 'Data license'), ('observation_unit', 'Observation unit'), ('period', 'Period'),
                               ('variables', 'Variables / codebook'), ('sample', 'Sample construction and exclusions'),
                               ('weights', 'Weights and denominator'), ('citation', 'Data citation')]:
                if key in row:
                    lines += ['- **' + label + ':** ' + inline(row[key])]
            for path in row.get('files', []):
                # Inclusion follows the original approved copy map, not a prose assertion.
                destinations = metadata['source_map'].get(path, [])
                lines += ['- `' + inline(path) + '`: ' + (', '.join('`' + p + '`' for p in destinations) if destinations else 'Access through the stated source procedure.')]
            lines.append('')
    lines += ['## Computational requirements', '', 'Recorded interpreters and package versions are stored in `metadata.json`. The `environment` command below displays the selected runtime requirements.', '']
    for key, label in [('hardware', 'Hardware'), ('runtime', 'Execution time and storage'), ('randomness', 'Random seeds and streams')]:
        if doc.get(key):
            lines += ['**' + label + ':** ' + str(doc[key]), '']
    for stage in stages:
        if stage['id'] not in records:
            continue
        runtime = records[stage['id']]['signature'].get('runtime') or {}
        if runtime:
            lines += ['### ' + stage['id'], '']
            for selected_runtime in [runtime, *runtime.get('companions', [])]:
                observed = selected_runtime['observed']
                lines += ['**' + inline(selected_runtime['language']) + ' version:** ' + inline(observed['version']) + '.', '']
                for name, value in sorted(observed.get('packages', {}).items()):
                    lines += ['- `' + inline(name) + '`: ' + inline(value['version'])]
                lines.append('')
    lines += ['## Instructions to replicators', '',
              'Run these commands from the package directory. `verify` reads the selected files. `reproduce` executes the packaged research stages in a new project directory.', '',
              '```sh', 'python project/harness/reproduction.py verify .',
              'python project/harness/reproduction.py environment .',
              'python project/harness/reproduction.py reproduce . --output ../reproduced-project', '```', '',
              'For a recorded Python package closure, restore the isolated environment first:', '',
              '```sh', 'python project/harness/reproduction.py restore . \\',
              '  --python /path/to/python --output ../reproduction-env',
              'python project/harness/reproduction.py reproduce . \\',
              '  --python ../reproduction-env/bin/python --output ../reproduced-project', '```', '',
              'Use `--workers N` to run independent stages concurrently within the available CPU and memory budget. '
              'Use `--memory-per-worker-mb M` for their default memory requirement.', '',
              'R and Julia stages use the selected project environment files included below.', '',
              '## Programs, dependencies and saved results', '']
    for stage in stages:
        sid = stage['id']
        if sid not in records:
            continue
        record = records[sid]
        argv = record['execution'].get('argv')
        command = shlex.join(argv) if isinstance(argv, list) else 'Saved template rendering stage'
        lines += ['### ' + sid, '', '**Producer task:** `' + record['task'] + '`.', '',
                  '**Execution:**', '', '```sh', command, '```', '',
                  '**Inputs:** ' + ', '.join('`' + p + '`' for p in record['signature']['stage']['inputs']) + '.', '',
                  '**Consumed outputs:** `' + inline(json.dumps(stage['depends'], ensure_ascii=False)) + '`.', '']
        for name, result in metadata['expected'].get(sid, {}).items():
            lines += ['- [' + name + '](' + result['path'] + '): `' + inline(json.dumps(result['comparison'], ensure_ascii=False)) + '`.']
        lines.append('')
    if doc.get('exhibits'):
        lines += ['## Paper and appendix exhibit correspondence', '']
        for row in doc['exhibits']:
            require(isinstance(row, dict) and all(row.get(k) for k in ('label', 'stage', 'output')), 'An exhibit requires label, stage and output')
            require(row['output'] in metadata['expected'].get(row['stage'], {}), 'Exhibit must select an included saved output')
            path = metadata['expected'][row['stage']][row['output']]['path']
            lines += ['### ' + inline(row['label']), '',
                      '- Saved output: [' + inline(row['stage'] + ':' + row['output']) + '](' + path + ')']
            for key in ('result_id', 'specification', 'sample', 'status'):
                if row.get(key):
                    lines += ['- ' + key.replace('_', ' ').capitalize() + ': `' + inline(row[key]) + '`']
            lines.append('')
        lines.append('')
    included = sorted(set(config['allow_inputs']) & set(metadata['source_map']))
    lines += ['## Included input files', '', *('- `' + p + '`' for p in included), '',
              '## References', '',
              '- [AEA Data and Code Availability Policy, February 2026](https://www.aeaweb.org/journals/data/data-code-policy)',
              '- [Social Science Data Editors README template](https://social-science-data-editors.github.io/template_README/)',
              '- [TIER Protocol 4.0](https://www.projecttier.org/tier-protocol/protocol-4-0/)',
              '- [showyourwork: script-to-figure correspondence](https://show-your.work/en/latest/latex/)',
              *('- ' + str(item) for item in doc.get('references', [])), '']
    (package / 'README.md').write_text('\n'.join(lines), encoding='utf-8')
    if 'pdf' in formats:
        header = package / '.readme-layout.tex'
        header.write_text(r'\usepackage{fvextra}' + '\n' +
                          r'\DefineVerbatimEnvironment{verbatim}{Verbatim}{breaklines,breakanywhere,fontsize=\small}' + '\n', encoding='utf-8')
        command = ['pandoc', 'README.md', '--from=gfm', '--no-highlight', '--pdf-engine=xelatex',
                   '--include-in-header=' + header.name, '-V', 'geometry:margin=25mm',
                   '-V', 'fontsize:10pt', '-o', 'README.pdf']
        if doc.get('font'):
            command += ['-V', 'mainfont:' + str(doc['font'])]
        try:
            result = research.run_process(command, cwd=package)
        finally:
            header.unlink()
        require(result.returncode == 0 and (package / 'README.pdf').is_file(), 'README PDF rendering failed: ' + result.stderr)


def build(root, store, config, target):
    root, target = root.resolve(), target.absolute()
    require(target.parent.is_dir() and not any(p.is_symlink() for p in (target, *target.parents)), 'Invalid destination')
    require(not target.exists() and not target.is_symlink(), 'Destination already exists')
    manifest, stages, records, inputs = selected(root, store, config)
    manifest_hash = state.gate.sha(read(root, config['manifest']))
    replay = {'pipeline': manifest['pipeline'], 'stages': [dict(s) for s in stages]}
    for index, stage in enumerate(replay['stages']):
        sid = stage['id']
        if sid in config['interpreters']:
            require('argv' in stage, 'Interpreter override requires argv')
            replay['stages'][index] = with_interpreter(stage, config['interpreters'][sid],
                                                     records[sid]['signature'].get('runtime'))
    source_map = {}
    temp = Path(tempfile.mkdtemp(prefix='.' + target.name + '-', dir=target.parent))
    try:
        def copy(source, dest):
            snapshot = state.gate.file_snapshot(root / state.relative(root, source))
            path = temp / state.relative(temp, dest, exists=False)
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                require(dest in source_map.get(source, []) and state.gate.file_snapshot(path).sha256 == snapshot.sha256,
                        'Conflicting package paths: ' + dest)
                return
            with path.open('xb') as output:
                state.gate.write_content(output, snapshot)
                if snapshot.path.stat().st_mode & stat.S_IXUSR:
                    path.chmod(path.stat().st_mode | stat.S_IXUSR)
            source_map.setdefault(source, []).append(dest)
        for name in sorted(inputs):
            copy(name, 'project/' + name)
        helpers = config.get('helpers', {name: 'harness/' + name for name in HELPERS if name != 'reproduction.py'})
        for name, source in helpers.items():
            copy(source, 'project/harness/' + name)
        helper_directory = Path(helpers['local_checks.py']).parent
        route_source = next((candidate for candidate in (
            helper_directory / 'TOOL_route_registry.py', helper_directory / 'route_registry.py',
            helper_directory.parent / 'scripts/route_registry.py') if (root / candidate).is_file()), None)
        require(route_source is not None, 'Local text helper requires its route registry parser')
        active_directory = Path(state.gate.__file__).resolve().parent
        active_route = next((candidate for candidate in (
            active_directory / 'TOOL_route_registry.py', active_directory / 'route_registry.py',
            active_directory.parent / 'scripts/route_registry.py') if candidate.is_file()), None)
        require(active_route is not None and state.digest(root / route_source) == state.digest(active_route),
                'Route registry helper differs from the active text parser')
        copy(route_source.as_posix(), 'project/scripts/route_registry.py')
        for name in ('research_evidence.py', 'paragraph.py'):
            source = str(Path(helpers['research.py']).with_name(name))
            module = __import__(name[:-3])
            require(state.digest(root / source) == state.digest(Path(module.__file__)), 'Runner helper differs: ' + name)
            copy(source, 'project/harness/' + name)
        if any('learn' in stage for stage in stages):
            for name in LEARNING_HELPERS:
                module = __import__(name[:-3])
                source = str(Path(helpers['research.py']).with_name(name))
                require(state.digest(root / source) == state.digest(Path(module.__file__)), 'Learning helper differs: ' + name)
                copy(source, 'project/harness/' + name)
            for name, alias in (('operations', 'OPERATIONS'), ('resources', 'RESOURCES'), ('placements', 'PLACEMENTS')):
                source = next((candidate for candidate in (
                    helper_directory.parent / 'registry' / (name + '.json'),
                    helper_directory / (alias + '.json'), Path('.agents/registry') / (name + '.json'))
                    if (root / candidate).is_file()), None)
                require(source is not None, 'Learning capture requires its ' + name + ' registry')
                copy(source.as_posix(), 'project/registry/' + name + '.json')
        tool_snapshot = state.gate.file_snapshot(Path(__file__))
        with (temp / 'project/harness/reproduction.py').open('xb') as output:
            state.gate.write_content(output, tool_snapshot)
        expected = {}
        provenance = {}
        for sid, rec in records.items():
            sig, execution = rec['signature'], rec['execution']
            provenance[sid] = {'task': rec['task'], 'stage_sha256': state.content_hash(sig['stage']),
                'outputs': rec['outputs'], 'producer': execution.get('producer'),
                'output_sha256': execution.get('prepared', {}).get('hashes', {}),
                'environment_sha256': _environment_record(sig)['environment_sha256'],
                'executable': sig.get('executable'), 'executables': sig.get('executables', {}),
                'runtime': _environment_record(sig.get('runtime')),
                'argv': execution.get('argv'), 'cwd': execution.get('cwd'), 'execution_returncode': execution.get('returncode'),
                'signature_sha256': state.content_hash(sig), 'execution_sha256': state.content_hash(execution),
                'governing_context_sha256': rec['context_hashes'], 'failed': rec['failed'], 'learning': rec['learning']}
            for name, spec in config['outputs'].get(sid, {}).items():
                source = rec['outputs'][name]
                dest = 'expected/' + sid + '/' + name
                if spec['method'] == 'numeric-json':
                    data = json.loads(read(root, source))
                    number = value_at(data, spec['path'])
                    unit = value_at(data, spec['unit_path'])
                    require(type(number) in (int, float) and math.isfinite(number) and isinstance(unit, str) and bool(unit), 'Expected statistic or unit is invalid')
                copy(source, dest)
                expected.setdefault(sid, {})[name] = {'path': dest, 'comparison': spec}
        (temp / 'project' / 'manifest.json').write_bytes(dump(replay))
        metadata = {'source_map': source_map, 'expected': expected, 'provenance': provenance,
                    'manifest_sha256': manifest_hash,
                    'profile': config.get('profile'), 'git_revision': state.revision(root),
                    'config_sha256': state.content_hash(config), 'parallel_stages': True}
        (temp / 'metadata.json').write_bytes(dump(metadata))
        write_readme(temp, config, stages, records, metadata)
        inventory = package_inventory(temp)
        (temp / 'inventory.json').write_bytes(dump(inventory))
        verify(temp)
        current = selected(root, store, config)
        require(current == (manifest, stages, records, inputs) and state.gate.sha(read(root, config['manifest'])) == manifest_hash, 'Selection changed during packaging')
        executable_paths = set(inventory['executables'])
        for source, destinations in source_map.items():
            path = root / state.relative(root, source)
            current_hash = state.gate.file_snapshot(path).sha256
            executable = bool(path.stat().st_mode & stat.S_IXUSR)
            require(all(current_hash == inventory['files'][dest] and executable == (dest in executable_paths)
                        for dest in destinations), 'Source changed during copy: ' + source)
        require(state.gate.file_snapshot(Path(__file__)).sha256 == tool_snapshot.sha256, 'Reproduction tool changed during copy')
        state.gate.atomic_publish(temp, target)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return {'package': str(target), 'files': len(inventory['files']) + 1}


def value_at(data, keys):
    for key in keys:
        data = data[key]
    return data


def available_resources(device, requested_workers, memory_per_worker_mb, minimum_memory_mb):
    return research.available_resources(device, requested_workers, memory_per_worker_mb, minimum_memory_mb)


def environment(package, device='cpu', workers=1, memory_per_worker_mb=0, minimum_memory_mb=0, python=None,
                *, inspect_available=True):
    package = package.absolute()
    require(verify(package).get('kind') != 'writing', 'Writing bundles have no executable research environment')
    root = package/'project'; manifest = json.loads(read(root, 'manifest.json'))
    metadata = json.loads(read(package, 'metadata.json'))
    stages = research.validate(root, manifest)
    smallest_worker_mb = memory_per_worker_mb
    if metadata.get('parallel_stages'):
        require(type(memory_per_worker_mb) is int and memory_per_worker_mb >= 0, 'Memory requirements must be nonnegative MiB')
        # The smallest stage gives an upper bound on concurrency. The runner
        # allocates the actual CPU and memory totals for the ready stages.
        smallest_worker_mb = min((stage.get('resources', {}).get('memory_mb', memory_per_worker_mb)
                                  for stage in stages if 'argv' in stage), default=0)
    resources = available_resources(device, workers, smallest_worker_mb, minimum_memory_mb)
    resources['memory_per_worker_mb'] = memory_per_worker_mb
    runtimes = {}; requirements = {}; git_sources = {}; gpu_seen = False
    for stage in stages:
        if 'runtime' not in stage or stage['id'] not in metadata['provenance']:
            continue
        recorded = metadata['provenance'].get(stage['id'], {}).get('restore_runtime') or metadata['provenance'].get(stage['id'], {}).get('runtime')
        if python is not None and stage['runtime']['language'] == 'python':
            stage = with_interpreter(stage, python, recorded)
        runtime = stage['runtime']
        stage_env = research.execution_environment(root, stage)
        prefix = runtime['probe_argv']
        selected_executable = shutil.which(prefix[0], path=stage_env.get('PATH', os.defpath))
        script = stage['argv'][len(prefix)] if len(stage['argv']) > len(prefix) else ''
        pending = ([token for token in research.TOKEN.findall(script) if token.startswith('dep:')]
                   if runtime['language'] == 'python' else [])
        actual = None
        if inspect_available and selected_executable is not None and not pending:
            executable = research.runtime_file(selected_executable)
            actual = research.probe_runtime(root, stage, stage_env, executable)
        if python is not None and runtime['language'] == 'python':
            require(selected_executable is not None and shutil.which(str(python), path=stage_env.get('PATH', os.defpath)) is not None,
                    'Selected Python interpreter or wrapper is unavailable: '+str(python))
        require(actual is not None or recorded is not None, 'No recorded or available runtime: '+stage['id'])
        if actual is not None:
            require_runtime_packages(recorded, actual, stage['id'])
        if runtime['language'] == 'python':
            requirement_files = list(dict.fromkeys([
                *runtime.get('requirements', []),
                *(path for path in runtime.get('files', [])
                  if re.fullmatch(r'requirements(?:[-_.A-Za-z0-9]*)?\.txt', Path(path).name))]))
            sources = research.bind_runtime_requirements(
                root, {**runtime, 'requirements': requirement_files}, stage['inputs'])
            for name, pin in sources.items():
                source = {'name': name, 'url': pin['url'], 'commit': pin['commit_id']}
                require(name not in git_sources or git_sources[name] == source, 'Conflicting Git source pin: '+name)
                git_sources[name] = source
            requirements.update({path: state.gate.sha(read(root, path)) for path in requirement_files})
            if device == 'gpu' and 'jax' in {name.lower() for name in runtime.get('packages', {})}:
                require(selected_executable is not None, 'Requested GPU requires an available selected Python runtime')
                with tempfile.TemporaryDirectory(prefix='.research-probe-', dir=root) as directory:
                    proc = research.run_process([selected_executable, *prefix[1:], '-c', 'import json,jax; print(json.dumps([str(d) for d in jax.devices("gpu")]))'],
                                                cwd=directory, env=stage_env, complete_stdout=True)
                require(proc.returncode == 0, 'Requested GPU is unavailable: '+(proc.stderr.strip() or proc.stdout.strip()))
                devices = json.loads(proc.stdout)
                require(isinstance(devices, list) and devices, 'Requested GPU is unavailable')
                resources['gpu_devices'] = devices
                gpu_seen = True
        # Recorded provenance selects restore pins; available runtime evidence is reported separately.
        runtimes[stage['id']] = {'recorded': recorded, 'available': actual, 'pending_dependencies': pending}
    if device == 'gpu':
        require(gpu_seen, 'GPU requires a selected Python stage declaring the JAX runtime')
    return {'resources': resources, 'runtimes': runtimes,
            'python_requirements': [{'path': path, 'sha256': digest} for path, digest in sorted(requirements.items())],
            'python_git_sources': [git_sources[name] for name in sorted(git_sources)]}


def restore(package, target=None, python=None, *, root=None):
    if root is not None:
        require(target is None and python is None, 'Writing receipt requires only a project root')
        return restore_writing_bundle(package, root)
    require(target is not None and python is not None, 'Environment restore requires output and Python')
    package = package.absolute(); target = target.absolute()
    require(target.parent.is_dir() and not any(p.is_symlink() for p in (target, *target.parents)), 'Invalid environment destination')
    require(not target.exists(), 'Environment destination already exists')
    plan = environment(package, inspect_available=False)
    selected = [row['recorded'] or row['available'] for row in plan['runtimes'].values()
                if (row['recorded'] or row['available'])['language'] == 'python']
    require(selected, 'Package does not select a Python runtime')
    pins = {}
    for runtime in selected:
        for name, item in runtime['observed']['packages'].items():
            require(name not in pins or pins[name] == item['version'], 'Selected Python runtimes require conflicting '+name+' versions')
            pins[name] = item['version']
    target_python = target/('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
    commands = [[str(python), '-m', 'venv', str(target)], [str(target_python), '-m', 'pip', 'install']]
    for item in plan['python_requirements']:
        commands[1].extend(['-r', str(package/'project'/item['path'])])
    git_names = {source['name'] for source in plan['python_git_sources']}
    commands[1].extend(name+'=='+version for name, version in sorted(pins.items())
                       if re.sub(r'[-_.]+', '-', name).lower() not in git_names)
    target.mkdir()
    try:
        for command in (commands if plan['python_requirements'] or pins else commands[:1]):
            proc = research.run_process(command)
            require(proc.returncode == 0, 'Environment restore failed: '+(proc.stderr.strip() or proc.stdout.strip()))
        for source in plan['python_git_sources']:
            probe = research.run_process([str(target_python), '-c',
                'import importlib.metadata as m,sys; print(m.distribution(sys.argv[1]).read_text("direct_url.json") or "{}")',
                source['name']], complete_stdout=True)
            require(probe.returncode == 0, 'Installed Git source metadata unavailable: '+source['name'])
            direct = json.loads(probe.stdout)
            require(direct.get('vcs_info', {}).get('commit_id') == source['commit']
                    and direct.get('url', '').removesuffix('.git') == source['url'].removesuffix('.git'),
                    'Installed Git source differs from pinned commit: '+source['name'])
        restored = environment(package, python=target_python)
        observed = {sid: row['available'] for sid, row in restored['runtimes'].items()
                    if (row['recorded'] or row['available'])['language'] == 'python'}
        pending = {sid: row['pending_dependencies'] for sid, row in restored['runtimes'].items()
                   if row['pending_dependencies']}
        return {'environment': str(target), 'interpreter': str(target_python), 'requirements': plan['python_requirements'],
                'package_pins': pins, 'git_sources': plan['python_git_sources'], 'runtimes': observed,
                'pending_dependencies': pending}
    except BaseException:
        shutil.rmtree(target)
        raise


def reproduce(package, destination=None, python=None, device='cpu', workers=None, memory_per_worker_mb=0, minimum_memory_mb=0):
    package = package.absolute()
    plan = environment(package, device, 1 if workers is None else workers, memory_per_worker_mb, minimum_memory_mb, python)
    metadata = json.loads(read(package, 'metadata.json'))
    temp = None
    if destination is None:
        temp = tempfile.TemporaryDirectory(prefix='research-reproduction-')
        target = Path(temp.name)
    else:
        target = destination.absolute()
        require(target.parent.is_dir() and not any(p.is_symlink() for p in (target, *target.parents)), 'Invalid replay destination')
        require(not target.exists(), 'Replay destination already exists')
        target.mkdir()
    try:
        root = target/'project'
        shutil.copytree(package/'project', root)
        parallel_stages = metadata.get('parallel_stages', False)
        legacy_workers = workers is not None and not parallel_stages
        if python is not None or legacy_workers or device == 'gpu':
            replay_manifest = json.loads(read(root, 'manifest.json'))
            for index, stage in enumerate(replay_manifest['stages']):
                if python is not None and stage.get('runtime', {}).get('language') == 'python' and stage['id'] in plan['runtimes']:
                    recorded = plan['runtimes'].get(stage['id'], {}).get('recorded')
                    stage = with_interpreter(stage, python, recorded)
                    replay_manifest['stages'][index] = stage
                if legacy_workers and 'argv' in stage:
                    stage.setdefault('env', {}).update({key: str(plan['resources']['bounded_workers']) for key in
                        ('RESEARCH_WORKERS', 'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS')})
                if device == 'gpu' and stage.get('runtime', {}).get('language') == 'python' and 'jax' in stage['runtime'].get('packages', {}):
                    stage.setdefault('env', {})['JAX_PLATFORMS'] = 'gpu'
            (root/'manifest.json').write_bytes(dump(replay_manifest))
        command = [sys.executable, str(root/'harness/research.py'), '--root', str(root)]
        if parallel_stages and (workers is not None or memory_per_worker_mb or minimum_memory_mb):
            if workers is not None:
                command.extend(['--workers', str(workers)])
            command.extend(['--memory-per-worker-mb', str(memory_per_worker_mb),
                            '--minimum-memory-mb', str(minimum_memory_mb)])
        proc = research.run_process([*command, 'manifest.json'],
                                    stdout_limit=8 * 1024 * 1024, complete_stdout=True)
        require(proc.returncode == 0, 'Research runner failed: '+proc.stderr+proc.stdout)
        results = json.loads(proc.stdout)
        replay_tasks = research.load(root, '.agents/state/team.json')
        for sid, original in metadata['provenance'].items():
            runtime = plan['runtimes'].get(sid)
            if runtime is not None:
                actual = replay_tasks[results[sid]['task']]['outputs']['research:execution']['value']['runtime']
                require(actual is not None, 'Replayed runtime identity is absent: ' + sid)
                require_runtime_packages(runtime['recorded'], actual, sid)
            if original.get('failed'):
                require(results[sid]['status'] == 'failed' and
                        replay_tasks[results[sid]['task']]['outputs']['research:execution']['value']['returncode']
                        == original['execution_returncode'], 'Failed candidate return differs: '+sid)
            if original.get('learning'):
                require(results[sid].get('learning', {}).get('status') in ('captured', 'reused'), 'Learning capture did not complete: '+sid)
        compared = []
        for sid, outputs in metadata['expected'].items():
            require(results[sid]['status'] in ('executed', 'reused', 'recovered'), 'Stage did not complete: '+sid)
            for name, row in outputs.items():
                actual, expected = root/results[sid]['outputs'][name], package/row['path']
                spec = row['comparison']
                if spec['method'] == 'sha256':
                    require(state.digest(actual) == state.digest(expected), 'Output differs: '+sid+':'+name)
                else:
                    a, e = json.loads(actual.read_bytes()), json.loads(expected.read_bytes())
                    av, ev = value_at(a, spec['path']), value_at(e, spec['path'])
                    require(type(av) in (int, float) and type(ev) in (int, float) and math.isfinite(av) and math.isfinite(ev) and value_at(a, spec['unit_path']) == value_at(e, spec['unit_path']) and math.isclose(av, ev, rel_tol=spec['rtol'], abs_tol=spec['atol']), 'Statistic or unit differs: '+sid+':'+name)
                compared.append(sid+':'+name)
        result = {'compared': compared, 'resources': plan['resources']}
        if destination is not None:
            result.update({'project': str(root), 'stages': results})
            (target/'reproduction-result.json').write_bytes(dump(result))
        verify(package)
        return result
    finally:
        if temp is not None:
            temp.cleanup()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    compare = sub.add_parser('compare', help='Compare a masked-manuscript replication with its frozen answer CSV')
    compare.add_argument('config', type=Path)
    b = sub.add_parser('build')
    b.add_argument('--root', type=Path, required=True)
    b.add_argument('--store', default='.agents/state/team.json')
    b.add_argument('--config', required=True)
    b.add_argument('target', type=Path)
    writing_build = sub.add_parser('writing-build', help='Build a selectively disclosed writing bundle')
    writing_build.add_argument('--root', type=Path, required=True)
    writing_build.add_argument('--config', required=True)
    writing_build.add_argument('target', type=Path)
    v = sub.add_parser('verify'); v.add_argument('package', type=Path)
    r = sub.add_parser('reproduce'); r.add_argument('package', type=Path); r.add_argument('--output', type=Path)
    r.add_argument('--python', type=Path); r.add_argument('--device', choices=('cpu', 'gpu'), default='cpu')
    r.add_argument('--workers', type=int, help='Concurrent DAG stage budget (thread count in legacy packages)')
    r.add_argument('--memory-per-worker-mb', type=int, default=0)
    r.add_argument('--minimum-memory-mb', type=int, default=0)
    e = sub.add_parser('environment'); e.add_argument('package', type=Path)
    e.add_argument('--device', choices=('cpu', 'gpu'), default='cpu'); e.add_argument('--workers', type=int, default=1)
    e.add_argument('--memory-per-worker-mb', type=int, default=0); e.add_argument('--minimum-memory-mb', type=int, default=0)
    e.add_argument('--python', type=Path)
    restore_parser = sub.add_parser('restore'); restore_parser.add_argument('package', type=Path)
    restore_parser.add_argument('--python', type=Path); restore_parser.add_argument('--output', type=Path)
    restore_parser.add_argument('--root', type=Path, help='Receive a writing bundle into project work/')
    args = parser.parse_args()
    if args.command == 'compare':
        try:
            result = compare_replication(args.config)
        except (ValueError, OSError, csv.Error, OverflowError) as error:
            compare.error(str(error))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(bool(result['counts']['missing_key'] or result['counts']['comparison_failure']))
    if args.command == 'build':
        root = args.root.resolve()
        state.relative(root, args.store)
        config_path = Path(args.config)
        config = json.loads(state.gate.regular_bytes(config_path if config_path.is_absolute() else root / state.relative(root, args.config)))
        with state.locked(root / '.agents/state/.research-runner.json'):
            result = build(root, args.store, config, args.target)
    elif args.command == 'writing-build':
        root = _writing_root(args.root)
        config_path = Path(args.config)
        config = state.gate.parse_json(state.gate.regular_bytes(
            config_path if config_path.is_absolute() else root / state.relative(root, args.config)))
        result = build_writing_bundle(root, config, args.target)
    else:
        if args.command == 'verify':
            result = verify(args.package)
        elif args.command == 'reproduce':
            result = reproduce(args.package, args.output, args.python, args.device, args.workers,
                               args.memory_per_worker_mb, args.minimum_memory_mb)
        elif args.command == 'environment':
            result = environment(args.package, args.device, args.workers, args.memory_per_worker_mb, args.minimum_memory_mb, args.python)
        else:
            result = restore(args.package, args.output, args.python, root=args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        with research.interruption_signals():
            sys.exit(main())
    except KeyboardInterrupt as error:
        print(str(error) or 'Research reproduction interrupted', file=sys.stderr)
        sys.exit(128 + getattr(error, 'signum', 2))
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
