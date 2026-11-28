#!/usr/bin/env python3
"""Reuse successful make-check steps when their command, inputs and environment agree.

All stages that miss the cache run in one parallel queue. The first failure
prints its captured log and stops the queue from starting further stages. A stage with a
tree-wide reader retains tree scope; closure stages declare input roots and follow
imports and file-path strings from their entry script. Directory-valued strings
are never expanded, and prose-rule documents do not enter the closure of PROSE_FREE stages.
"""
import ast
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / '.cache/make-check/steps'
SKIP_DIRS = {'.git', '.cache', '.pixi', '__pycache__', '.agents', 'work', 'node_modules',
             '.ruff_cache', '.quarto', 'rv'}
# LaTeX build intermediates (see `make clean`) are not inputs.
SKIP_SUFFIXES = ('.aux', '.blg', '.log', '.out', '.toc', '.synctex.gz', '.run.xml', '.fdb_latexmk', '.fls')
PY = '{PY}'
# hooks/test_check.py runs all of its tests once; -I keeps the script directory off sys.path.
HOOK_TEST = ('env -u ERS_HARNESS_ROLE {PY} -I -c '
             '\'import sys,runpy; sys.path.insert(0,"."); runpy.run_path("hooks/test_check.py", run_name="__main__")\'')
# name: (command, scope, entry script or discovery directory)
STEPS = {
    'export': ('{PY} scripts/export_project.py --check && {PY} skills/econ-knowledge/scripts/knowledge.py check && {PY} hooks/events.py check', 'tree', None),
    'json': ('{PY} -c \'import json; from pathlib import Path; [json.loads(path.read_text()) for directory in ("registry", "quality") for path in sorted(Path(directory).glob("*.json"))]\'', 'closure', None),
    'templates': ('{PY} -I skills/econ-design/templates/test_simulate_model.py', 'closure', 'skills/econ-design/templates/test_simulate_model.py'),
    'regulated-prose': ('{PY} harness/regulated_prose.py --check', 'closure', 'harness/regulated_prose.py'),
    'hook-tests': (HOOK_TEST + ' && env -u ERS_HARNESS_ROLE {PY} -I hooks/test_entry_delivery.py', 'tree', None),
    'conduct-tests': ('env -u ERS_HARNESS_ROLE {PY} -I hooks/test_conduct.py', 'closure', 'hooks/test_conduct.py'),
    # Discovery includes future test files and their fixtures.
    'academic-tests': ("{PY} -m unittest discover -s harness/tests -p 'test_*.py'", 'closure', 'harness/tests'),
    'research-board': ('{PY} harness/research_task.py explore --check && {PY} harness/research_task.py board --check '
                       '&& {PY} harness/project_board.py check', 'closure', 'harness/research_task.py'),
    'claim-record': ('{PY} harness/check_claim_record.py', 'closure', 'harness/check_claim_record.py'),
    'formulation': ('{PY} harness/check_formulation.py', 'tree', None),
    'replication': ('{PY} harness/check_replication_and_tasks.py', 'closure', 'harness/check_replication_and_tasks.py'),
    'research-smoke': ('{PY} harness/check_research_smoke.py', 'closure', 'harness/check_research_smoke.py'),
    'exemplars': ('{PY} skills/econ-writing/scripts/test_exemplars.py', 'closure', 'skills/econ-writing/scripts/test_exemplars.py'),
}
DATA = 'skills/econ-data/templates'
MODELS = 'skills/econ-writing/references/models'
PROJECT = DATA + '/research-project.json'
# Stages whose inputs come from the research-project manifest (stage id -> manifest profiles).
# research-smoke declares its roots in EXTRA and has no entry.
PROFILES = {}
# Numeric pipeline code. Prose-rule modules (paragraph, claim_record, genre structures) enter
# only through the import graph; prose-rule documents never enter these closures.
RESEARCH_INPUTS = ('harness/research.py', 'harness/experience.py', 'harness/local_checks.py', 'harness/state.py',
                   'harness/research_artifacts.py')
# Closure stages whose results do not depend on prose-rule documents (runtime/, quality/, docs/,
# AGENTS.md, SKILL.md and similar). Such files named in a string are not followed.
PROSE_FREE = {'research-smoke', 'research-board', 'replication'}
PROSE_DIRS = ('runtime/', 'quality/', 'docs/', 'profiles/', MODELS + '/')
PROSE_NAMES = {'AGENTS.md', 'CLAUDE.md', 'CODEX.md', 'README.md', 'SKILL.md'}
# Stages that execute the standalone check CLIs of their imports, not the check bodies.
NO_FIXTURES = {'research-smoke', 'replication', 'exemplars'}
# Stages without the tool-dependent external inputs (fonts, Deno, browser, NLTK models).
LIGHT = {'json', 'templates'}
# Stages whose result depends on which files changed relative to HEAD.
CHANGED = {'regulated-prose'}
# These roots cover paths assembled at runtime (fixtures, schema siblings,
# registry-selected documents, dynamically loaded code). Tree stages have no
# claim to a narrower dependency boundary.
EXTRA = {
    'academic-tests': ('harness/tests', 'harness/*.schema.json', 'hooks', 'scripts', 'registry', 'quality',
                       'skills/econ-knowledge/references',
                       'runtime', 'docs', 'references', 'profiles', 'tex', 'AGENTS.md',
                       'CLAUDE.md', 'CODEX.md', 'README.md', 'Makefile', 'plugin.json'),
    'conduct-tests': ('harness/tests/fixtures', 'harness/tests/regulated_probes.json', 'hooks', 'registry', 'quality', 'runtime',
                      'harness/slop.py', 'harness/claim_record.py', 'harness/project_board.py'),
    'regulated-prose': ('harness/slop.py', 'quality/slop_rules.json', 'quality/lexicon_whitelist.json',
                        'quality/native_baseline.json', 'quality/prose_rules.md'),
    'claim-record': ('harness/tests/fixtures', 'registry/genre_structures.json', 'quality/slop_rules.json'),
    'research-board': ('harness/project_board.py', 'skills/project-work'),
    'replication': ('skills/econ-data/references/reproducible-workflow.md', DATA + '/replication-comparison.json',
                    'skills/project-work/templates', 'harness/reproduction.py', 'harness/research.py', 'harness/state.py',
                    'harness/local_checks.py', 'harness/research_evidence.py', 'harness/paragraph.py',
                    'scripts/route_registry.py'),
    'research-smoke': (*RESEARCH_INPUTS, DATA + '/data_audit.py', 'skills/econ-data/scripts',
                       'skills/econ-literature/scripts/research_sources.py'),
    'exemplars': ('skills/econ-writing/scripts/exemplars.py', 'harness/slop.py', 'quality/slop_rules.json'),
    'templates': ('skills/econ-design/templates',),
    'json': ('registry/*.json', 'quality/*.json'),
}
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
            if name not in SKIP_DIRS and not name.endswith(SKIP_SUFFIXES):
                yield Path(base) / name


def python_command():
    return os.environ.get('CHECK_PY') or 'pixi run --locked python'


def command_for(name):
    return STEPS[name][0].replace(PY, python_command())


def external_inputs(root, tools=True):
    """Files selected outside the source tree by the check commands.

    The Pixi manifest applies to every stage; fonts, Deno, the browser and NLTK models
    apply only to stages that can run tools."""
    paths = set()
    manifest = os.environ.get('CHECK_PIXI_MANIFEST')
    if manifest:
        path = Path(manifest).expanduser().resolve()
        paths.update((path, path.with_name('pixi.lock')))
    if not tools:
        return paths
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
        self.external_light = external_inputs(self.root, tools=False)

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
        # A directory named in a string is never expanded; declare it in EXTRA.
        for base in (self.root, source.parent):
            path = base / token
            if path in self.files:
                paths.add(path)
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

    def prose_rule(self, path):
        relative = path.relative_to(self.root).as_posix() if path.is_relative_to(self.root) else path.as_posix()
        return relative.startswith(PROSE_DIRS) or path.name in PROSE_NAMES

    def changed(self):
        """Files changed relative to HEAD (staged or not) plus untracked files."""
        names = set()
        try:
            for args in (('diff', '--name-only', '--relative', '--no-renames', '-z', 'HEAD', '--'),
                         ('ls-files', '--others', '--exclude-standard', '-z')):
                out = subprocess.check_output(['git', *args], cwd=self.root, stderr=subprocess.DEVNULL).decode()
                names.update(name for name in out.split('\0') if name)
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError('git changes unavailable') from error
        return {self.root / name for name in names} & self.files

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
        _, scope, entry = STEPS[name]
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
                if name in CHANGED:
                    found.update(self.changed())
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
                    imports, literals = self.dependencies(path, include_check_fixtures=name not in (*PROFILES, *NO_FIXTURES))
                    if name in PROSE_FREE:
                        literals = {path for path in literals if not self.prose_rule(path)}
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
        for path in sorted(self.paths(name) | (self.external_light if name in LIGHT else self.external)):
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


def run(name):
    started = time.monotonic()
    done = subprocess.run(['bash', '-c', command_for(name)], cwd=ROOT, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT)
    return name, done.returncode, time.monotonic() - started, done.stdout.decode(errors='replace')


def run_misses(workers=None):
    """Run every stage that misses the cache in one queue, longest recorded time first.

    The first failure prints its log and stops the queue from starting more stages."""
    before = Inputs()
    fps = {name: before.fingerprint(name) for name in STEPS}
    todo = sorted((name for name in STEPS if not passed(name, fps[name])),
                  key=lambda name: -record(name).get('seconds', 1e9))
    if not todo:
        return 0
    print(f'check_cache: {len(STEPS) - len(todo)} stages reused; queue: {", ".join(todo)}', flush=True)
    stop = threading.Event()

    def work(name):
        if stop.is_set():
            return None
        result = run(name)
        if result[1]:
            stop.set()
        return result

    started = time.monotonic()
    results, failure = [], None
    with ThreadPoolExecutor(max_workers=min(len(todo), workers or os.cpu_count() or 4)) as pool:
        for future in as_completed([pool.submit(work, name) for name in todo]):
            result = future.result()
            if result is None:
                continue
            results.append(result)
            name, code, seconds, log = result
            if code and failure is None:
                failure = result
                print(f'check_cache: running {name}: {command_for(name)}', flush=True)
                print(log, end='' if log.endswith('\n') else '\n', flush=True)
            elif not code:
                print(f'check_cache: {name} passed in {seconds:.0f}s', flush=True)
    after = Inputs()
    changed = False
    for name, code, seconds, _ in results:
        if code:
            invalidate(name)
        elif fps[name] != after.fingerprint(name):
            invalidate(name)
            changed = True
        else:
            save(name, fps[name], seconds, after)
    if failure:
        print(f'check_cache: {failure[0]} failed; {len(todo) - len(results)} queued stages not started', flush=True)
        return failure[1]
    if changed or not all(passed(name, after.fingerprint(name)) for name in STEPS):
        print('check_cache: inputs changed during make check; retry make check', file=sys.stderr)
        return 1
    print(f'check_cache: {len(results)} stages run in {time.monotonic() - started:.0f}s')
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
    for name in STEPS:
        miss = affected(name, changed, inputs) if changed is not None else not passed(name, inputs.fingerprint(name))
        seconds = record(name).get('seconds', 0)
        if miss:
            total += seconds
        print(f'{"run" if miss else "reuse":5} {name:24} {seconds:7.1f}s  {len(inputs.paths(name))} inputs')
    print(f'Estimated sum of recorded run times: {total:.1f}s (parallel elapsed time differs)')
    return 0


def main(argv):
    args = argv[1:]
    if args == ['run']:
        return run_misses()
    if args == ['hit-all']:
        inputs = Inputs()
        return 0 if all(passed(name, inputs.fingerprint(name)) for name in STEPS) else 1
    if len(args) == 2 and args[0] == 'hit' and args[1] in STEPS:
        return 0 if passed(args[1], Inputs().fingerprint(args[1])) else 1
    if args == ['plan']:
        return plan()
    if len(args) >= 3 and args[:2] == ['plan', '--changed']:
        paths = {Path(path) for path in args[2:]}
        return plan({(path.relative_to(ROOT) if path.is_absolute() and path.is_relative_to(ROOT) else path).as_posix()
                     for path in paths})
    print('usage: check_cache.py run | hit NAME | hit-all | plan [--changed PATH ...]', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
