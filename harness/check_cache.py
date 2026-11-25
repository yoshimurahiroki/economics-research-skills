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
    'explore': ('{PY} harness/research_task.py explore --check', 'tree', None),
    'board': ('{PY} harness/project_board.py check', 'tree', None),
    'slopmine': ('{PY} harness/slopmine.py check', 'tree', None),
    'regulated-prose': ('{PY} harness/regulated_prose.py --check', 'tree', None),
    'calques': ('{PY} harness/regulated_prose.py --check-calques', 'tree', None),
    'japanese': ('python3 harness/japanese_check.py', 'tree', None),
    'trace': ('{PY} harness/trace.py check', 'tree', None),
    'claim-record': ('{PY} harness/check_claim_record.py', 'tree', None),
    'data-intake': ('{PY} harness/check_data_intake.py', 'closure', 'harness/check_data_intake.py'),
    'figures': ('{PY} harness/check_figures.py', 'closure', 'harness/check_figures.py'),
    'dashboard': ('{PY} harness/check_dashboard.py', 'closure', 'harness/check_dashboard.py'),
    'empirical-analysis': ('{PY} harness/check_empirical_analysis.py', 'closure', 'harness/check_empirical_analysis.py'),
    'empirical-study': ('{PY} harness/check_empirical_study.py', 'closure', 'harness/check_empirical_study.py'),
    'formulation': ('{PY} harness/check_formulation.py', 'closure', 'harness/check_formulation.py'),
    'publication': ('{PY} harness/check_research_publication.py', 'closure', 'harness/check_research_publication.py'),
    'curation': ('{PY} harness/research_curation.py check --root "$CURATION_PROJECT"', 'tree', None),
    'publication-curation': ('{PY} harness/check_research_publication.py --curation', 'closure', 'harness/check_research_publication.py'),
    'replication': ('{PY} harness/check_replication_and_tasks.py', 'closure', 'harness/check_replication_and_tasks.py'),
    'task-board': ('{PY} harness/research_task.py board --check', 'tree', None),
    'notices': ('{PY} harness/notices_check.py', 'closure', 'harness/notices_check.py'),
}
SHARDS = 8
SHARD_CODE = ('import sys,runpy,unittest; sys.path.insert(0,"."); ns=runpy.run_path("hooks/test_check.py", run_name="shard"); '
              'names=[(c,n) for c in ("HookTests","FinishTests","OutletTests") for n in sorted(unittest.defaultTestLoader.getTestCaseNames(ns[c]))]; '
              'suite=unittest.TestSuite(); [suite.addTest(ns[c](n)) for i,(c,n) in enumerate(names) if i%{K}=={J}]; '
              'r=unittest.TextTestRunner(verbosity=0).run(suite); sys.exit(0 if r.wasSuccessful() else 1)')
SHARD_STEPS = {f'hook-tests-{j}': ('env -u ERS_HARNESS_ROLE {PY} -I -c \'' + SHARD_CODE.format(K=SHARDS, J=j) + '\'', 'tree', None)
               for j in range(SHARDS)}
ALL = {**STEPS, **SHARD_STEPS}
MODULE = re.compile(r'^\s*(?:from|import)\s+([A-Za-z_][\w.]*)', re.M)
BROAD = {'skills', 'docs', 'runtime', 'registry', 'quality', 'hooks', 'scripts', 'harness', 'tex', 'profiles', 'references'}
SHARED_PROSE = {'harness/slop.py', 'quality/slop_rules.json', 'quality/lexicon_whitelist.json', 'quality/japanese_paths.txt'}
LITERAL = re.compile(r'''["']([A-Za-z0-9_./-]{3,})["']''')


def files_under(path):
    if path.is_file():
        yield path
        return
    for base, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            yield Path(base) / name


def tree_files():
    return list(files_under(ROOT))


def closure_files(script):
    seen, queue = set(), [ROOT / script]
    while queue:
        item = queue.pop()
        if item in seen or not item.exists():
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
        for token in LITERAL.findall(text):
            if token.startswith('/') or '..' in token or token in BROAD:
                continue
            for base in (ROOT, ROOT / 'harness'):
                path = base / token
                if path.exists() and str(path.relative_to(ROOT)) not in SHARED_PROSE and ROOT in path.resolve().parents and not (set(path.relative_to(ROOT).parts) & SKIP_DIRS):
                    if path.is_dir() and item != ROOT / script:
                        continue
                    for found in files_under(path):
                        if found not in seen:
                            queue.append(found)
    return sorted(seen)


def fingerprint(name):
    command, scope, script = ALL[name]
    digest = hashlib.sha256(f'{name}\n{command}\n{sys.version_info[:2]}\n'.encode())
    paths = tree_files() if scope == 'tree' else closure_files(script)
    paths = sorted(set(paths) | {ROOT / 'pixi.lock', ROOT / 'Makefile'})
    for path in paths:
        if path.is_file():
            digest.update(str(path.relative_to(ROOT)).encode() + b'\0')
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def record(name):
    path = STORE / f'{name}.json'
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def passed(name, fp):
    if os.environ.get('CHECK_FULL') == '1':
        return False
    row = record(name)
    return bool(row.get('ok')) and row.get('fp') == fp


def save(name, fp, seconds):
    STORE.mkdir(parents=True, exist_ok=True)
    (STORE / f'{name}.json').write_text(json.dumps({'ok': True, 'fp': fp, 'seconds': round(seconds, 1)}))


def run(name, python):
    command = ALL[name][0].replace(PY, python)
    started = time.time()
    done = subprocess.run(['bash', '-c', command], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return name, done.returncode, time.time() - started


def warm():
    python = os.environ.get('CHECK_PY') or 'python3'
    names = [name for name in STEPS if name != 'hook-tests'] + list(SHARD_STEPS)
    fps = {name: fingerprint(name) for name in names + ['hook-tests']}
    todo = [name for name in names if not passed(name, fps[name])]
    skipped = [name for name in names if name not in todo]
    started = time.time()
    results = []
    if todo:
        with ThreadPoolExecutor(max_workers=min(len(todo), os.cpu_count() or 4)) as pool:
            for name, code, seconds in pool.map(lambda n: run(n, python), todo):
                results.append((name, code, seconds))
                if code == 0:
                    save(name, fps[name], seconds)
    failed = [name for name, code, _ in results if code]
    if not any(name in failed for name in SHARD_STEPS):
        save('hook-tests', fps['hook-tests'], sum(sec for name, _, sec in results if name in SHARD_STEPS))
    print(f'check_cache: {len(skipped)} steps reused, {len(todo)} run in parallel in {time.time() - started:.0f}s'
          + (f', failed: {", ".join(failed)}' if failed else ''))
    for name, code, seconds in sorted(results, key=lambda row: -row[2])[:5]:
        print(f'  {seconds:5.0f}s  {name}  {"ok" if code == 0 else "FAILED"}')
    return 0


def main(argv):
    if len(argv) >= 2 and argv[1] == 'warm':
        return warm()
    if len(argv) == 3 and argv[1] == 'hit':
        return 0 if passed(argv[2], fingerprint(argv[2])) else 1
    if len(argv) == 3 and argv[1] == 'save':
        save(argv[2], fingerprint(argv[2]), 0)
        return 0
    print('usage: check_cache.py warm | hit NAME | save NAME', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
