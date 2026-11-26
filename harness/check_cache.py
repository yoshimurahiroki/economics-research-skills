#!/usr/bin/env python3
"""Run the make-check steps once per input state: skip passed steps, run the rest in parallel.

`warm` runs every step whose input fingerprint has no recorded pass, in parallel, and records the passes.
`hit NAME` exits 0 when the step passed on its current inputs; `save NAME` records a pass.
Closure steps (the research-execution checks) leave out the shared prose lexicon (SHARED_PROSE): a lexicon edit
reuses their passes, since they use it only for a final gate on generated text. CHECK_FULL=1 ignores the record and
is the run before any push. The Makefile chain keeps every step, so a failing step reruns there
with its output and its name in the promotion record.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / '.cache/make-check/steps'
SKIP_DIRS = {'.git', '.cache', '.pixi', '__pycache__', '.agents', 'work', 'node_modules'}
PY = '{PY}'
HOOK_TEST = ('env -u ERS_HARNESS_ROLE {PY} -I -c '
             '\'import sys,runpy; sys.path.insert(0,"."); runpy.run_path("hooks/test_check.py", run_name="__main__")\'')
# name: (command, scope, script). scope `tree` hashes every project file; `closure` hashes the script,
# the local modules it imports, the files those modules name and the directories the script itself names.
STEPS = {
    'export': ('{PY} scripts/export_project.py --check', 'tree', None),
    'hook-tests': (HOOK_TEST, 'tree', None),
    'conduct-tests': ('env -u ERS_HARNESS_ROLE {PY} -I hooks/test_conduct.py', 'tree', None),
    # Academic discovery reaches the literature scripts, all manuscript/revision modules,
    # shared dictionaries and cross-suite fixtures. Hash the full tree, not a closure
    # that would omit the prose rules. The standalone promotion fixture remains separate.
    'academic-tests': ("{PY} -m unittest discover -s harness/tests -p 'test_*.py'", 'tree', None),
    'explore': ('{PY} harness/research_task.py explore --check', 'tree', None),
    'board': ('{PY} harness/project_board.py check', 'tree', None),
    'regulated-prose': ('{PY} harness/regulated_prose.py --check', 'tree', None),
    'japanese': ('python3 harness/japanese_check.py', 'tree', None),
    'claim-record': ('{PY} harness/check_claim_record.py', 'tree', None),
    'data-intake': ('{PY} harness/check_data_intake.py', 'closure', 'harness/check_data_intake.py'),
    'figures': ('{PY} harness/check_figures.py', 'closure', 'harness/check_figures.py'),
    'dashboard': ('{PY} harness/check_dashboard.py', 'closure', 'harness/check_dashboard.py'),
    'empirical-analysis': ('{PY} harness/check_empirical_analysis.py', 'closure', 'harness/check_empirical_analysis.py'),
    'empirical-study': ('{PY} harness/check_empirical_study.py', 'closure', 'harness/check_empirical_study.py'),
    'formulation': ('{PY} harness/check_formulation.py', 'closure', 'harness/check_formulation.py'),
    'publication': ('{PY} harness/check_research_publication.py', 'closure', 'harness/check_research_publication.py'),
    'publication-curation': ('{PY} harness/check_research_publication.py --curation', 'closure', 'harness/check_research_publication.py'),
    'replication': ('{PY} harness/check_replication_and_tasks.py', 'closure', 'harness/check_replication_and_tasks.py'),
    'task-board': ('{PY} harness/research_task.py board --check', 'tree', None),
    'promotion-test': ('{PY} harness/tests/test_promotion.py', 'closure', 'harness/tests/test_promotion.py'),
    'exemplars': ('{PY} skills/econ-writing/scripts/test_exemplars.py', 'closure', 'skills/econ-writing/scripts/test_exemplars.py'),
    'templates': ('{PY} -I skills/econ-design/templates/test_simulate_model.py', 'closure', 'skills/econ-design/templates/test_simulate_model.py'),
    'json': ('{PY} -c \'import json; from pathlib import Path; [json.loads(path.read_text()) for directory in ("registry", "quality") for path in sorted(Path(directory).glob("*.json"))]\'', 'tree', None),
}
SHARDS = 8
SHARD_CODE = ('import sys,runpy,unittest; sys.path.insert(0,"."); ns=runpy.run_path("hooks/test_check.py", run_name="shard"); '
              'names=[(c,n) for c in ("HookTests","FinishTests","OutletTests") for n in sorted(unittest.defaultTestLoader.getTestCaseNames(ns[c])) if n!="test_registered_operation_condition_reads"]; '
              'suite=unittest.TestSuite(); [suite.addTest(ns[c](n)) for i,(c,n) in enumerate(names) if i%{K}=={J}]; '
              'r=unittest.TextTestRunner(verbosity=0).run(suite); sys.exit(0 if r.wasSuccessful() else 1)')
SHARD_STEPS = {f'hook-tests-{j}': ('env -u ERS_HARNESS_ROLE {PY} -I -c \'' + SHARD_CODE.format(K=SHARDS, J=j) + '\'', 'tree', None)
               for j in range(SHARDS)}
# The 4240-pair registry read costs 40 s of the hook tests and reads no lexicon: its own step, tree scope without SHARED_PROSE.
REGISTRY_READS = ('env -u ERS_HARNESS_ROLE {PY} -I -c \'import sys,runpy,unittest; sys.path.insert(0,"."); ns=runpy.run_path("hooks/test_check.py", run_name="shard"); '
                  'r=unittest.TextTestRunner(verbosity=0).run(ns["HookTests"]("test_registered_operation_condition_reads")); sys.exit(0 if r.wasSuccessful() else 1)\'', 'treex', None)
ALL = {**STEPS, **SHARD_STEPS, 'registry-reads': REGISTRY_READS}
# Steps that never failed in the recorded history and cost most run after the cheap steps pass.
SLOW = {'data-intake', 'figures', 'dashboard', 'empirical-analysis', 'empirical-study', 'publication', 'publication-curation', 'registry-reads'}
MODULE = re.compile(r'^\s*(?:from|import)\s+([A-Za-z_][\w.]*)', re.M)
BROAD = {'skills', 'docs', 'runtime', 'registry', 'quality', 'hooks', 'scripts', 'harness', 'tex', 'profiles', 'references'}
SHARED_PROSE = {'harness/slop.py', 'quality/slop_rules.json', 'quality/lexicon_whitelist.json', 'quality/japanese_paths.txt',
                'harness/tests/regulated_probes.json',
                # The research-execution checks reach the hook only through static imports; hook-tests and
                # conduct-tests run it.
                'hooks/check.py', 'hooks/conduct.py', 'quality/conduct_rules.json', 'runtime/WRITING.md'}
# export_project.py names every shipped file as a string; the checks that import it do not read them.
NO_LITERALS = {'scripts/export_project.py'}
# Documents, entry files and CI config that generators name but the research checks never read.
UNREAD = ('docs/ai/', '.github/')
UNREAD_FILES = {'AGENTS.md', 'CLAUDE.md', 'CODEX.md', 'README.md'}
LITERAL = re.compile(r'''["']([A-Za-z0-9_./-]{3,})["']''')


def files_under(path):
    if path.is_file():
        yield path
        return
    for base, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            yield Path(base) / name


_tree = []


def tree_files():
    if not _tree:
        _tree.extend(files_under(ROOT))
    return list(_tree)


_literal_paths = {}
_closures = {}


def literal_paths(token):
    """Existing project paths that a quoted token names, resolved once per process."""
    if token not in _literal_paths:
        found = []
        if not (token.startswith('/') or '..' in token or token in BROAD):
            for base in (ROOT, ROOT / 'harness'):
                path = base / token
                if path.exists() and ROOT in path.resolve().parents and not (set(path.relative_to(ROOT).parts) & SKIP_DIRS):
                    if str(path.relative_to(ROOT)) not in SHARED_PROSE:
                        found.append(path)
        _literal_paths[token] = found
    return _literal_paths[token]


def closure_files(script):
    if script in _closures:
        return _closures[script]
    seen, queue = set(), [ROOT / script]
    while queue:
        item = queue.pop()
        relative = str(item.relative_to(ROOT)) if item.is_relative_to(ROOT) else ''
        if item in seen or not item.exists() or (relative.startswith(UNREAD) or relative in UNREAD_FILES) and item != ROOT / script:
            continue
        seen.add(item)
        if item.suffix != '.py':
            continue
        text = item.read_text(encoding='utf-8', errors='replace')
        for module in MODULE.findall(text):
            name = module.split('.')[-1]
            for candidate in (ROOT / 'harness' / f'{name}.py', ROOT / 'hooks' / f'{name}.py', ROOT / 'scripts' / f'{name}.py'):
                if candidate.exists() and str(candidate.relative_to(ROOT)) not in SHARED_PROSE:
                    queue.append(candidate)
        for token in set(LITERAL.findall(text)) if str(item.relative_to(ROOT)) not in NO_LITERALS else ():
            for path in literal_paths(token):
                if path.is_dir() and item != ROOT / script:
                    continue
                for found in files_under(path):
                    if found not in seen:
                        queue.append(found)
    _closures[script] = sorted(seen)
    return _closures[script]


HASHES = STORE.parent / 'filehash.json'
_memo = {}


_session = {}


def file_digest(path):
    """(relative name, sha256) of a file, reused while its size and mtime stay the same; None for a missing file."""
    if path in _session:
        return _session[path]
    if not _memo:
        try:
            _memo.update(json.loads(HASHES.read_text()))
        except (OSError, ValueError):
            pass
    key = os.path.relpath(path, ROOT)
    try:
        stat = os.stat(path)
    except OSError:
        _session[path] = None
        return None
    if not os.path.isfile(path):
        _session[path] = None
        return None
    stamp = [stat.st_size, stat.st_mtime_ns]
    row = _memo.get(key)
    if row and row[:2] == stamp:
        digest = row[2]
    else:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        _memo[key] = stamp + [digest]
    _session[path] = (key, digest)
    return _session[path]


def flush_hashes():
    try:
        HASHES.parent.mkdir(parents=True, exist_ok=True)
        HASHES.write_text(json.dumps(_memo))
    except OSError:
        pass


def fingerprint(name):
    command, scope, script = ALL[name]
    digest = hashlib.sha256(f'{name}\n{command}\n{sys.version_info[:2]}\n'.encode())
    if scope == 'tree':
        paths = tree_files()
    elif scope == 'treex':
        paths = tree_files()
    else:
        paths = closure_files(script)
    rows = {}
    for path in set(paths) | {ROOT / 'pixi.lock'}:
        row = file_digest(path)
        if row and not (scope == 'treex' and row[0] in SHARED_PROSE):
            rows[row[0]] = row[1]
    for key in sorted(rows):
        digest.update(key.encode() + b'\0' + rows[key].encode())
    return digest.hexdigest()


def record(name):
    path = STORE / f'{name}.json'
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def passed(name, fp):
    row = record(name)
    if os.environ.get('CHECK_FULL') == '1':
        # A full run accepts the passes recorded by the same make invocation (CHECK_RUN) and no earlier ones,
        # so the chain after the parallel warm-up does not run every step a second time.
        run = os.environ.get('CHECK_RUN')
        return bool(run) and row.get('run') == run and bool(row.get('ok')) and row.get('fp') == fp
    return bool(row.get('ok')) and row.get('fp') == fp


def save(name, fp, seconds):
    STORE.mkdir(parents=True, exist_ok=True)
    row = {'ok': True, 'fp': fp, 'seconds': round(seconds, 1), 'run': os.environ.get('CHECK_RUN')}
    (STORE / f'{name}.json').write_text(json.dumps(row))


def run(name, python):
    command = ALL[name][0].replace(PY, python)
    started = time.time()
    done = subprocess.run(['bash', '-c', command], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return name, done.returncode, time.time() - started


def warm():
    python = os.environ.get('CHECK_PY') or 'python3'
    names = [name for name in STEPS if name != 'hook-tests'] + list(SHARD_STEPS) + ['registry-reads']
    fps = {name: fingerprint(name) for name in names + ['hook-tests']}
    todo = [name for name in names if not passed(name, fps[name])]
    skipped = [name for name in names if name not in todo]
    started = time.time()
    results = []
    held = []
    for phase in ([n for n in todo if n not in SLOW], [n for n in todo if n in SLOW]):
        if any(code for _, code, _ in results):
            held += phase
            continue
        if phase:
            with ThreadPoolExecutor(max_workers=min(len(phase), os.cpu_count() or 4)) as pool:
                for name, code, seconds in pool.map(lambda n: run(n, python), phase):
                    results.append((name, code, seconds))
                    if code == 0:
                        save(name, fps[name], seconds)
    failed = [name for name, code, _ in results if code]
    shard_names = list(SHARD_STEPS) + ['registry-reads']
    if not any(name in failed or name in held for name in shard_names):
        save('hook-tests', fps['hook-tests'], sum(sec for name, _, sec in results if name in shard_names))
    print(f'check_cache: {len(skipped)} steps reused, {len(results)} run in parallel in {time.time() - started:.0f}s'
          + (f', failed: {", ".join(failed)}' if failed else '') + (f', held after the failure: {len(held)}' if held else ''))
    for name, code, seconds in sorted(results, key=lambda row: -row[2])[:5]:
        print(f'  {seconds:5.0f}s  {name}  {"ok" if code == 0 else "FAILED"}')
    return 0


def main(argv):
    if len(argv) >= 2 and argv[1] == 'warm':
        code = warm()
        flush_hashes()
        return code
    if len(argv) == 2 and argv[1] == 'hit-all':
        names = list(STEPS)
        code = 0 if all(passed(name, fingerprint(name)) for name in names) else 1
        flush_hashes()
        return code
    if len(argv) == 3 and argv[1] == 'hit':
        code = 0 if passed(argv[2], fingerprint(argv[2])) else 1
        flush_hashes()
        return code
    if len(argv) == 3 and argv[1] == 'save':
        save(argv[2], fingerprint(argv[2]), 0)
        flush_hashes()
        return 0
    print('usage: check_cache.py warm | hit NAME | hit-all | save NAME', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
