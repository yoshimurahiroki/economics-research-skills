#!/usr/bin/env python3
"""Reuse successful make-check steps when their command, inputs and environment agree.

The Makefile invokes the same stage definitions for the parallel warm-up and the
ordered, output-visible fallback. A stage with a tree-wide reader retains tree
scope; closure stages declare dynamic input roots and follow local imports.
"""
import ast
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / '.cache/make-check/steps'
SKIP_DIRS = {'.git', '.cache', '.pixi', '__pycache__', '.agents', 'work', 'node_modules',
             '.ruff_cache', '.quarto', 'rv'}
PY = '{PY}'
HOOK_TEST = ('env -u ERS_HARNESS_ROLE {PY} -I -c '
             '\'import sys,runpy; sys.path.insert(0,"."); runpy.run_path("hooks/test_check.py", run_name="__main__")\'')
# name: (command, scope, entry script or discovery directory)
STEPS = {
    'export': ('{PY} scripts/export_project.py --check', 'tree', None),
    'hook-tests': (HOOK_TEST, 'tree', None),
    'conduct-tests': ('env -u ERS_HARNESS_ROLE {PY} -I hooks/test_conduct.py', 'closure', 'hooks/test_conduct.py'),
    # Discovery includes future test files and their fixtures.
    'academic-tests': ("{PY} -m unittest discover -s harness/tests -p 'test_*.py'", 'closure', 'harness/tests'),
    'explore': ('{PY} harness/research_task.py explore --check', 'closure', 'harness/research_task.py'),
    'board': ('{PY} harness/project_board.py check', 'closure', 'harness/project_board.py'),
    'json': ('{PY} -c \'import json; from pathlib import Path; [json.loads(path.read_text()) for directory in ("registry", "quality") for path in sorted(Path(directory).glob("*.json"))]\'', 'closure', None),
    'regulated-prose': ('{PY} harness/regulated_prose.py --check', 'tree', None),
    'japanese': ('python3 harness/japanese_check.py', 'tree', None),
    'claim-record': ('{PY} harness/check_claim_record.py', 'closure', 'harness/check_claim_record.py'),
    'data-intake': ('{PY} harness/check_data_intake.py', 'closure', 'harness/check_data_intake.py'),
    'figures': ('{PY} harness/check_figures.py', 'closure', 'harness/check_figures.py'),
    'dashboard': ('{PY} harness/check_dashboard.py', 'closure', 'harness/check_dashboard.py'),
    'empirical-analysis': ('{PY} harness/check_empirical_analysis.py', 'closure', 'harness/check_empirical_analysis.py'),
    'empirical-study': ('{PY} harness/check_empirical_study.py', 'closure', 'harness/check_empirical_study.py'),
    'formulation': ('{PY} harness/check_formulation.py', 'tree', None),
    'publication': ('{PY} harness/check_research_publication.py', 'closure', 'harness/check_research_publication.py'),
    'publication-curation': ('{PY} harness/check_research_publication.py --curation', 'closure', 'harness/check_research_publication.py'),
    'replication': ('{PY} harness/check_replication_and_tasks.py', 'tree', None),
    'task-board': ('{PY} harness/research_task.py board --check', 'closure', 'harness/research_task.py'),
    'promotion-test': ('{PY} harness/tests/test_promotion.py', 'tree', None),
    'exemplars': ('{PY} skills/econ-writing/scripts/test_exemplars.py', 'closure', 'skills/econ-writing/scripts/test_exemplars.py'),
    'templates': ('{PY} -I skills/econ-design/templates/test_simulate_model.py', 'closure', 'skills/econ-design/templates/test_simulate_model.py'),
}
SHARDS = 8
SHARD_CODE = ('import sys,runpy,unittest; sys.path.insert(0,"."); ns=runpy.run_path("hooks/test_check.py", run_name="shard"); '
              'names=[(c,n) for c in ("HookTests","FinishTests","OutletTests") for n in sorted(unittest.defaultTestLoader.getTestCaseNames(ns[c])) if n!="test_registered_operation_condition_reads"]; '
              'suite=unittest.TestSuite(); [suite.addTest(ns[c](n)) for i,(c,n) in enumerate(names) if i%{K}=={J}]; '
              'r=unittest.TextTestRunner(verbosity=0).run(suite); sys.exit(0 if r.wasSuccessful() else 1)')
SHARD_STEPS = {f'hook-tests-{j}': ('env -u ERS_HARNESS_ROLE {PY} -I -c \'' + SHARD_CODE.format(K=SHARDS, J=j) + '\'', 'tree', None)
               for j in range(SHARDS)}
# Registry reads can select any registered resource.
REGISTRY_READS = ('env -u ERS_HARNESS_ROLE {PY} -I -c \'import sys,runpy,unittest; sys.path.insert(0,"."); ns=runpy.run_path("hooks/test_check.py", run_name="shard"); '
                  'r=unittest.TextTestRunner(verbosity=0).run(ns["HookTests"]("test_registered_operation_condition_reads")); sys.exit(0 if r.wasSuccessful() else 1)\'', 'tree', None)
ALL = {**STEPS, **SHARD_STEPS, 'registry-reads': REGISTRY_READS}
# Stages that use the research-project manifest also execute inputs selected by
# the manifest (including R, JavaScript, data and templates). Stage-specific
# fixture roots cover other dynamically joined paths.
DATA = 'skills/econ-data/templates'
MODELS = 'skills/econ-writing/references/models'
PROJECT = DATA + '/research-project.json'
PROFILES = {
    'data-intake': ('intake',),
    'empirical-analysis': ('empirical-analysis', 'store-month', 'exploration'),
    'empirical-study': ('district-study',),
    'dashboard': ('dashboard', 'dashboard-inputs'),
    'publication': ('publication',),
    'publication-curation': ('publication',),
}
RESEARCH_INPUTS = ('harness/research.py', 'harness/experience.py', 'harness/research_meetings.py', 'harness/local_checks.py', 'harness/state.py',
                   'harness/research_evidence.py', 'harness/research_artifacts.py')
# These roots cover paths assembled at runtime (fixtures, schema siblings,
# registry-selected documents, dynamically loaded code). Tree stages have no
# claim to a narrower dependency boundary.
EXTRA = {
    'academic-tests': ('harness/tests', 'harness/*.schema.json', 'hooks', 'scripts', 'registry', 'quality',
                       'skills/econ-knowledge/references',
                       'runtime', 'docs', 'references', 'profiles', 'tex', 'AGENTS.md',
                       'CLAUDE.md', 'CODEX.md', 'README.md', 'Makefile', 'plugin.json'),
    'conduct-tests': ('harness/tests/fixtures', 'harness/tests/regulated_probes.json', 'runtime',
                      'harness/slop.py', 'harness/claim_record.py', 'harness/project_board.py'),
    'claim-record': ('harness/tests/fixtures', MODELS, 'skills/econ-literature/references', 'runtime'),
    'explore': ('skills/project-work', 'runtime', 'registry', 'quality'),
    'board': ('skills/project-work', 'runtime', 'registry', 'quality'),
    'task-board': ('skills/project-work', 'runtime', 'registry', 'quality'),
    'data-intake': (*RESEARCH_INPUTS, DATA + '/intake', 'registry'),
    'figures': (*RESEARCH_INPUTS, MODELS + '/figure-tables', 'tex', 'scripts/build_latex.py'),
    'dashboard': (*RESEARCH_INPUTS, DATA + '/dashboard', MODELS + '/figure-tables', 'tex'),
    'empirical-analysis': (*RESEARCH_INPUTS,),
    'empirical-study': (*RESEARCH_INPUTS,),
    'publication': (*RESEARCH_INPUTS, MODELS + '/research-publication', 'tex', 'scripts/build_latex.py'),
    'publication-curation': (*RESEARCH_INPUTS, MODELS + '/research-publication', 'tex', 'scripts/build_latex.py'),
    'exemplars': ('skills/econ-writing/scripts/exemplars.py', 'harness/slop.py', 'quality/slop_rules.json'),
    'templates': ('skills/econ-design/templates',),
    'json': ('registry/*.json', 'quality/*.json'),
}
SLOW = {'data-intake', 'figures', 'dashboard', 'empirical-analysis', 'empirical-study',
        'publication', 'publication-curation', 'registry-reads'}
WARM_NAMES = [name for name in STEPS if name != 'hook-tests'] + list(SHARD_STEPS) + ['registry-reads']
SHARD_NAMES = [*SHARD_STEPS, 'registry-reads']
# Path-like strings, including paths built by joining a directory and a filename.
PATH_TOKEN = re.compile(r'[A-Za-z0-9_./-]+\.[A-Za-z0-9_-]+')
# A directory named in an ordinary string (e.g. 'scripts') is not necessarily a
# read of that directory. Dynamic directory reads belong in EXTRA.
BROAD = SKIP_DIRS | {'harness', 'hooks', 'scripts', 'skills', 'docs', 'runtime', 'quality', 'registry',
                     'tex', 'profiles', 'references', 'templates', 'data'}
ENV_KEYS = ('CHECK_PIXI_MANIFEST', 'CHECK_NLTK_DATA', 'NLTK_DATA', 'CHECK_DENO', 'ERS_SLIDE_BROWSER',
            'ERS_DASHBOARD_FONT', 'ERS_DASHBOARD_FONT_LICENSE', 'ERS_DASHBOARD_REFERENCE',
            'ERS_DASHBOARD_CHECK_DIR', 'PATH', 'PYTHONPATH', 'LANG', 'LC_ALL', 'TZ', 'R_BUILD_MAKEVARS',
            'TEXINPUTS', 'BSTINPUTS', 'PIXI_PROJECT_ROOT', 'ERS_CLIENT', 'ERS_HARNESS_ROLE',
            'ERS_SLOP_DATA', 'ERS_EXEMPLARS', 'PLUGIN_DATA', 'ERS_SLOP_HAND_ONLY', 'R_LIBS', 'R_LIBS_USER')


def files_under(path):
    if path.is_file():
        yield path
        return
    for base, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            if name not in SKIP_DIRS:
                yield Path(base) / name


def python_command():
    return os.environ.get('CHECK_PY') or 'pixi run --locked python'


def command_for(name):
    return ALL[name][0].replace(PY, python_command())


def external_inputs(root):
    """Files selected outside the source tree by the existing check commands."""
    paths = set()
    manifest = os.environ.get('CHECK_PIXI_MANIFEST')
    if manifest:
        path = Path(manifest).expanduser().resolve()
        paths.update((path, path.with_name('pixi.lock')))
    for var, default in (
        ('ERS_DASHBOARD_FONT', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'),
        ('ERS_DASHBOARD_FONT_LICENSE', '/usr/share/doc/fonts-noto-cjk/copyright'),
        ('CHECK_DENO', shutil.which('deno') or str(root / '.pixi/envs/default/bin/deno')),
        ('ERS_SLIDE_BROWSER', shutil.which('chromium') or shutil.which('google-chrome') or ''),
    ):
        value = os.environ.get(var) or default
        if value:
            paths.add(Path(shutil.which(value) or value).expanduser().resolve())
    for directory in (root / '.cache/nltk_data',
                      Path(os.environ.get('CHECK_NLTK_DATA') or root / '.cache/nltk_data'),
                      *(Path(p) for p in os.environ.get('NLTK_DATA', '').split(os.pathsep) if p)):
        for suffix in ('taggers/averaged_perceptron_tagger_eng', 'taggers/averaged_perceptron_tagger_eng.zip'):
            path = directory / suffix
            if path.exists():
                paths.update(files_under(path.resolve()))
    return paths


class Inputs:
    """One filesystem snapshot. A new snapshot is taken after execution."""

    def __init__(self, root=None):
        self.root = Path(root or ROOT).resolve()
        self.files = set(files_under(self.root))
        self.by_name = defaultdict(set)
        self.modules = defaultdict(set)
        self.directories = defaultdict(set)
        for path in self.files:
            self.by_name[path.name].add(path)
            for parent in path.parents:
                if parent == self.root:
                    break
                self.directories[parent].add(path)
            if path.suffix == '.py':
                self.modules[path.stem].add(path)
                if path.name == '__init__.py':
                    self.modules[path.parent.name].add(path)
        self.closures = {}
        self.tree_scopes = set()
        self.parsed = {}
        self.digests = {}
        self.external = external_inputs(self.root)

    def expand(self, token):
        if '*' in token:
            return set(self.root.glob(token)) & self.files
        path = self.root / token
        if path in self.directories:
            return set(self.directories[path])
        return {path} if path in self.files else set()

    def literal(self, token, source):
        if token.startswith('/') or token in BROAD or '..' in Path(token).parts:
            return set()
        paths = set()
        # Most fixture paths are rooted at the repo or at the current script.
        for base in (self.root, source.parent):
            path = base / token
            if path in self.files:
                paths.add(path)
            elif '/' in token and path in self.directories:
                paths.update(self.directories[path])
        if PATH_TOKEN.fullmatch(token):
            paths.update(path for path in self.by_name[Path(token).name]
                         if path.as_posix().endswith('/' + token))
        return paths

    def dependencies(self, path, include_check_fixtures=True):
        key = (path, include_check_fixtures)
        if key in self.parsed:
            return self.parsed[key]
        imports, literals = set(), set()
        # The cache regression uses a disposable root, not the real stages.
        if path.suffix == '.py' and path != self.root / 'harness/check_cache.py':
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            if not include_check_fixtures:
                # Standalone CLI fixtures; pipeline checks use their validators
                # and board updates, rather than executing these test bodies.
                fixtures = {'harness/research_task.py': {'check_exploration', 'check_board'},
                            'harness/project_board.py': {'check_example'}}
                omitted = fixtures.get(str(path.relative_to(self.root)), set())
                tree.body = [node for node in tree.body if not (isinstance(node, ast.FunctionDef)
                             and node.name in omitted)]
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [alias.name for alias in node.names]
                    if isinstance(node, ast.ImportFrom) and node.module:
                        names.append(node.module)
                    for name in names:
                        for part in name.split('.'):
                            imports.update(self.modules.get(part, ()))
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    value = node.value
                    if path == self.root / 'harness/research.py' and (
                            value == 'skills/econ-data/scripts' or
                            re.fullmatch(r'(?:research(?:_[a-z_]+)?|equity)\.py', value)):
                        # Dispatch names select a stage program from the project
                        # manifest. The selected program and its inputs are hashed.
                        continue
                    if value in ('skills/econ-data/scripts', 'skills/econ-data/templates') and path.name in (
                            'check_data_intake.py', 'check_empirical_analysis.py', 'check_empirical_study.py'):
                        # These are sys.path search roots. Manifest inputs and
                        # module discovery identify the files actually selected.
                        continue
                    if path == self.root / 'scripts/export_project.py':
                        # Closure stages import the text-rewriting helper.
                        # Export / replication execute the generator and use tree scope.
                        continue
                    if re.fullmatch(r'[A-Za-z0-9_./-]+', value) and ('/' in value or '.' in value or value in self.modules):
                        matched = self.literal(value, path)
                        if value.endswith('.py'):
                            imports.update(matched)
                        else:
                            literals.update(matched)
                elif isinstance(node, ast.Call) and (
                        isinstance(node.func, ast.Attribute) and node.func.attr in ('import_module', 'load_component') or
                        isinstance(node.func, ast.Name) and node.func.id in ('import_module', 'load_component')):
                    if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                        imports.update(self.modules.get(node.args[0].value, ()))
        self.parsed[key] = imports, literals
        return imports, literals

    def profile_inputs(self, name):
        project = self.root / PROJECT
        manifest = json.loads(project.read_text())
        ids = {stage for profile in PROFILES[name] for stage in manifest['profiles'][profile]['stages']}
        paths = {project}
        for stage in manifest['stages']:
            if stage['id'] in ids:
                for token in stage['inputs']:
                    path = self.root / token
                    if name == 'dashboard' and (token.startswith('.cache/nltk_data/') or
                                                token.startswith('analysis/dashboard/')) and not path.is_file():
                        # Dashboard supplies these from outside the checkout or from its fixture.
                        continue
                    if not path.is_file():
                        raise ValueError(f'Unknown project input: {token}')
                    paths.add(path)
        return paths

    def paths(self, name):
        if name in self.closures:
            return self.closures[name]
        _, scope, entry = ALL[name]
        if scope == 'tree' or name not in EXTRA:
            found = set(self.files)
            self.tree_scopes.add(name)
        else:
            try:
                found = set()
                for token in (*EXTRA[name], *([entry] if entry else [])):
                    found.update(self.expand(token))
                if entry and not self.expand(entry):
                    raise ValueError(f'Missing entry: {entry}')
                executable = self.expand(entry) if entry else set()
                if name in PROFILES:
                    profile = self.profile_inputs(name)
                    found.update(profile)
                    executable |= profile
                if name == 'academic-tests':
                    # Reader tests select registered resources by operation rather than file name.
                    registry = json.loads((self.root / 'registry/resources.json').read_text())['resources']
                    for resource in registry.values():
                        found.update(self.expand(resource['source_path']))
                if name == 'data-intake':
                    operations = json.loads((self.root / 'registry/operations.json').read_text())
                    resources = json.loads((self.root / 'registry/resources.json').read_text())['resources']
                    example = operations['conditions']['data_intake_normalization_and_codebook']['execution_example']
                    for key in ('resource', 'input_resource'):
                        found.add(self.root / resources[example[key]]['source_path'])
                # Declared Python roots are executable; broad asset directories
                # contain data and source text, so follow imports from entries instead.
                for token in EXTRA[name]:
                    if token.endswith('.py') or token.endswith('/scripts') or token == DATA:
                        executable |= self.expand(token)
                if name == 'academic-tests':
                    executable |= self.expand('harness/tests')
                seen = set()
                queue = list(executable)
                while queue:
                    path = queue.pop()
                    if path in seen:
                        continue
                    seen.add(path)
                    imports, literals = self.dependencies(path, include_check_fixtures=name not in (*PROFILES, 'figures', 'exemplars'))
                    found.update(imports | literals)
                    queue.extend(imports - seen)
                    # Named Python files (including dynamically executed scripts)
                    # are followed like imports. Directory assets remain inputs.
            except (OSError, ValueError, KeyError, SyntaxError, TypeError, UnicodeError):
                found = set(self.files)
                self.tree_scopes.add(name)
        found.update(self.root / path for path in ('pixi.lock', 'pyproject.toml', 'rproject.toml', 'rv.lock', 'harness/check_cache.py'))
        self.closures[name] = found
        return found

    def digest(self, path):
        if path not in self.digests:
            try:
                self.digests[path] = hashlib.sha256(path.read_bytes()).hexdigest()
            except FileNotFoundError:
                self.digests[path] = 'missing'
        return self.digests[path]

    def fingerprint(self, name):
        digest = hashlib.sha256(json.dumps([name, command_for(name), sys.version_info[:3],
                                            sys.platform, [(k, os.environ.get(k)) for k in ENV_KEYS]],
                                           ensure_ascii=False).encode())
        for path in sorted(self.paths(name) | self.external):
            key = str(path.relative_to(self.root)) if path.is_relative_to(self.root) else str(path)
            digest.update(key.encode() + b'\0' + self.digest(path).encode() + b'\0')
        return digest.hexdigest()


def record(name):
    try:
        row = json.loads((STORE / f'{name}.json').read_text())
        return row if isinstance(row, dict) else {}
    except (OSError, ValueError):
        return {}


def passed(name, fp):
    row = record(name)
    if os.environ.get('CHECK_FULL') == '1':
        run_id = os.environ.get('CHECK_RUN')
        if not run_id or row.get('run') != run_id:
            return False
    return bool(row.get('ok')) and row.get('fp') == fp


def save(name, fp, seconds, inputs):
    STORE.mkdir(parents=True, exist_ok=True)
    row = {'ok': True, 'fp': fp, 'seconds': round(seconds, 1), 'run': os.environ.get('CHECK_RUN'),
           'inputs': sorted(str(path.relative_to(inputs.root)) for path in inputs.paths(name))}
    # Concurrent cache readers see a complete receipt.
    with tempfile.NamedTemporaryFile(mode='w', dir=STORE, delete=False) as handle:
        json.dump(row, handle)
        temporary = Path(handle.name)
    os.replace(temporary, STORE / f'{name}.json')


def invalidate(name):
    (STORE / f'{name}.json').unlink(missing_ok=True)


def run(name, quiet=False):
    started = time.monotonic()
    output = subprocess.DEVNULL if quiet else None
    done = subprocess.run(['bash', '-c', command_for(name)], cwd=ROOT, stdout=output, stderr=output)
    return name, done.returncode, time.monotonic() - started


def warm():
    before = Inputs()
    fps = {name: before.fingerprint(name) for name in [*WARM_NAMES, 'hook-tests']}
    todo = [name for name in WARM_NAMES if not passed(name, fps[name])]
    started = time.monotonic()
    results = []
    held = []
    for phase in ([n for n in todo if n not in SLOW], [n for n in todo if n in SLOW]):
        if any(code for _, code, _ in results):
            held += phase
            continue
        if phase:
            with ThreadPoolExecutor(max_workers=min(len(phase), os.cpu_count() or 4)) as pool:
                results.extend(pool.map(lambda n: run(n, quiet=True), phase))
    after = Inputs() if results else before
    failed = []
    for name, code, seconds in results:
        if code or fps[name] != after.fingerprint(name):
            invalidate(name)
            failed.append(name)
        else:
            save(name, fps[name], seconds, after)
    if any(name in SHARD_NAMES for name in failed):
        invalidate('hook-tests')
    if all(passed(name, after.fingerprint(name)) for name in SHARD_NAMES):
        fp = after.fingerprint('hook-tests')
        if not passed('hook-tests', fp):
            save('hook-tests', fp, sum(record(name).get('seconds', 0) for name in SHARD_NAMES), after)
    print(f'check_cache: {len(WARM_NAMES) - len(todo)} steps reused, {len(results)} run in parallel in {time.monotonic() - started:.0f}s'
          + (f', failed or changed: {", ".join(failed)}' if failed else '')
          + (f', held after the failure: {len(held)}' if held else ''))
    for name, code, seconds in sorted(results, key=lambda row: -row[2])[:5]:
        print(f'  {seconds:5.0f}s  {name}  {"FAILED" if name in failed else "ok"}')
    return 0


def run_misses():
    before = Inputs()
    executed = False
    for name in STEPS:
        fp = before.fingerprint(name)
        if passed(name, fp):
            continue
        executed = True
        print(f'check_cache: running {name}: {command_for(name)}', flush=True)
        _, code, seconds = run(name)
        if code:
            invalidate(name)
            return code
        after = Inputs()
        if fp != after.fingerprint(name):
            invalidate(name)
            print(f'check_cache: {name} inputs changed during the check; retry make check', file=sys.stderr)
            return 1
        save(name, fp, seconds, after)
        before = after
    if not executed:
        return 0
    final = Inputs()
    if not all(passed(name, final.fingerprint(name)) for name in STEPS):
        print('check_cache: inputs changed during make check; retry make check', file=sys.stderr)
        return 1
    return 0


def affected(name, changed, inputs):
    paths = {str(path.relative_to(inputs.root)) for path in inputs.paths(name)}
    paths.update(record(name).get('inputs', []))  # Include deleted inputs of a previous receipt.
    if name in inputs.tree_scopes:
        return any(not set(Path(path).parts) & SKIP_DIRS for path in changed)
    return any(path in paths or any((pattern.endswith('/*.json') and Path(path).parent.as_posix() == pattern.removesuffix('/*.json')
                                   and Path(path).suffix == '.json') or
                                  path.startswith(pattern.rstrip('/') + '/') for pattern in EXTRA[name])
               for path in changed)


def plan(changed=None):
    inputs = Inputs()
    total = 0
    for name in WARM_NAMES:
        miss = affected(name, changed, inputs) if changed is not None else not passed(name, inputs.fingerprint(name))
        seconds = record(name).get('seconds', 0)
        if miss:
            total += seconds
        print(f'{"run" if miss else "reuse":5} {name:24} {seconds:7.1f}s  {len(inputs.paths(name))} inputs')
    print(f'Estimated sum of recorded run times: {total:.1f}s (parallel elapsed time differs)')
    return 0


def main(argv):
    args = argv[1:]
    if args == ['warm']:
        return warm()
    if args == ['run-misses']:
        return run_misses()
    if args == ['hit-all']:
        inputs = Inputs()
        return 0 if all(passed(name, inputs.fingerprint(name)) for name in STEPS) else 1
    if len(args) == 2 and args[0] == 'hit' and args[1] in ALL:
        return 0 if passed(args[1], Inputs().fingerprint(args[1])) else 1
    if args == ['plan']:
        return plan()
    if len(args) >= 3 and args[:2] == ['plan', '--changed']:
        paths = {Path(path) for path in args[2:]}
        return plan({(path.relative_to(ROOT) if path.is_absolute() and path.is_relative_to(ROOT) else path).as_posix()
                     for path in paths})
    print('usage: check_cache.py warm | run-misses | hit NAME | hit-all | plan [--changed PATH ...]', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
