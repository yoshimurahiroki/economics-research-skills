#!/usr/bin/env python3
"""Regression checks for make-check input-dependent pass receipts."""
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_cache as cache
import promotion


class ClosureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.addCleanup(patch.stopall)
        patch.object(cache, 'ROOT', self.root).start()
        patch.object(cache, 'STORE', self.root / '.cache/steps').start()
        patch.object(cache, 'external_inputs', return_value=set()).start()
        patch.dict(os.environ, {'CHECK_PY': 'python3', 'CHECK_FULL': '', 'CHECK_RUN': 'first'}).start()
        patch.dict(cache.STEPS, {'sample': ('{PY} harness/tests/test_sample.py', 'closure', 'harness/tests')}).start()
        patch.dict(cache.EXTRA, {'sample': ('harness/tests', 'fixtures')}).start()
        self.write('pixi.lock', 'locked\n')
        self.write('pyproject.toml', '[project]\n')
        self.write('harness/tests/test_sample.py', 'import helper as alias, other\nfrom package import shared\n')
        self.write('skills/example/scripts/helper.py', 'from nested import function\n')
        self.write('skills/example/scripts/other.py', 'VALUE = 1\n')
        self.write('skills/example/scripts/package/shared.py', 'VALUE = 1\n')
        self.write('skills/example/scripts/nested.py', 'def function(): return 1\n')
        self.write('fixtures/example.csv', 'x\n1\n')
        self.write('unrelated.md', 'unrelated\n')

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def fp(self, name='sample'):
        return cache.Inputs().fingerprint(name)

    def test_imports_and_unrelated_edits(self):
        first = self.fp()
        self.write('unrelated.md', 'changed\n')
        self.assertEqual(first, self.fp())
        for path in ('skills/example/scripts/helper.py', 'skills/example/scripts/other.py',
                     'skills/example/scripts/package/shared.py', 'skills/example/scripts/nested.py'):
            old = self.fp()
            (self.root / path).write_text('VALUE = 2\n')
            self.assertNotEqual(old, self.fp(), path)
            # Restore the transitive import before the next check.
            if path.endswith('/helper.py'):
                self.write(path, 'from nested import function\n')

    def test_fixture_and_discovery_add_remove(self):
        base = self.fp()
        self.write('fixtures/example.csv', 'x\n2\n')
        self.assertNotEqual(base, self.fp())
        base = self.fp()
        test = self.write('harness/tests/test_added.py', 'import other\n')
        self.assertNotEqual(base, self.fp())
        test.unlink()
        self.assertEqual(base, self.fp())
        (self.root / 'fixtures/example.csv').unlink()
        self.assertNotEqual(base, self.fp())

    def test_environment_command_and_lock(self):
        base = self.fp()
        with patch.dict(os.environ, {'CHECK_PY': 'different python'}):
            self.assertNotEqual(base, self.fp())
        with patch.dict(os.environ, {'CHECK_DENO': 'other-deno'}):
            self.assertNotEqual(base, self.fp())
        self.write('pixi.lock', 'changed\n')
        self.assertNotEqual(base, self.fp())
        base = self.fp()
        with patch.dict(cache.STEPS, {'sample': ('{PY} -I harness/tests/test_sample.py', 'closure', 'harness/tests')}):
            self.assertNotEqual(base, self.fp())

    def test_receipt_and_full_mode(self):
        inputs = cache.Inputs()
        fp = inputs.fingerprint('sample')
        cache.save('sample', fp, 2.0, inputs)
        self.assertTrue(cache.passed('sample', self.fp()))
        with patch.dict(os.environ, {'CHECK_FULL': '1', 'CHECK_RUN': 'second'}):
            self.assertFalse(cache.passed('sample', self.fp()))
        with patch.dict(os.environ, {'CHECK_FULL': '1', 'CHECK_RUN': 'first'}):
            self.assertTrue(cache.passed('sample', self.fp()))
        self.write('fixtures/example.csv', 'changed')
        self.assertFalse(cache.passed('sample', self.fp()))

    def test_unknown_dependency_falls_back_to_tree(self):
        self.write('harness/tests/test_sample.py', 'not valid python !!!')
        base = self.fp()
        self.write('unrelated.md', 'different')
        self.assertNotEqual(base, self.fp())
        self.assertTrue(cache.affected('sample', {'unrelated.md'}, cache.Inputs()))

    def test_plan_reads_no_receipts_and_includes_removed_input(self):
        inputs = cache.Inputs()
        cache.save('sample', inputs.fingerprint('sample'), 1.0, inputs)
        (self.root / 'skills/example/scripts/other.py').unlink()
        self.assertTrue(cache.affected('sample', {'skills/example/scripts/other.py'}, cache.Inputs()))
        self.assertFalse(cache.affected('sample', {'unrelated.md'}, cache.Inputs()))
        receipt = cache.STORE / 'sample.json'
        original = receipt.read_bytes()
        with patch.dict(cache.STEPS, {'sample': cache.STEPS['sample']}, clear=True), redirect_stdout(io.StringIO()) as out:
            cache.plan({'unrelated.md'})
        self.assertIn('reuse sample', out.getvalue())
        self.assertEqual(original, receipt.read_bytes())

    def test_failed_or_changed_stage_never_saves(self):
        with patch.dict(cache.STEPS, {'sample': cache.STEPS['sample']}, clear=True):
            with patch.object(cache, 'run', return_value=('sample', 7, 1.0, 'first failure\n')), \
                    redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cache.run_misses(), 7)
                self.assertFalse(cache.record('sample'))
            # The first failure prints its own log, with the line the promotion counter parses.
            self.assertIn('check_cache: running sample: python3 harness/tests/test_sample.py', out.getvalue())
            self.assertIn('first failure', out.getvalue())

            def change(name):
                self.write('fixtures/example.csv', 'changed during execution')
                return name, 0, 1.0, ''
            with patch.object(cache, 'run', side_effect=change):
                self.assertEqual(cache.run_misses(), 1)
                self.assertFalse(cache.record('sample'))
            with patch.object(cache, 'run', return_value=('sample', 0, 1.0, '')) as runner:
                self.assertEqual(cache.run_misses(), 0)
                self.assertTrue(cache.passed('sample', self.fp()))
                self.assertEqual(cache.run_misses(), 0)
                self.assertEqual(runner.call_count, 1)
            with patch.dict(os.environ, {'CHECK_FULL': '1', 'CHECK_RUN': 'new'}), \
                    patch.object(cache, 'run', return_value=('sample', 7, 1.0, 'again\n')):
                self.assertEqual(cache.run_misses(), 7)
                self.assertFalse(cache.record('sample'))

    def test_first_failure_stops_the_queue(self):
        steps = {name: ('{PY} ' + name, 'tree', None) for name in ('one', 'two', 'three')}
        started = []

        def fail_first(name):
            started.append(name)
            return name, 5, 1.0, name + ' log\n'
        with patch.dict(cache.STEPS, steps, clear=True), patch.object(cache, 'run', side_effect=fail_first), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cache.run_misses(workers=1), 5)
        self.assertEqual(len(started), 1)
        self.assertEqual(out.getvalue().count(' log'), 1)

    def test_external_file_change(self):
        external = self.write('.cache/model.json', 'old')
        with patch.object(cache, 'external_inputs', return_value={external}):
            base = self.fp()
            external.write_text('new')
            self.assertNotEqual(base, self.fp())

    def test_json_glob_and_unrelated_code(self):
        first = self.fp('json')
        self.write('registry/value.json', '{}')
        second = self.fp('json')
        self.assertNotEqual(first, second)
        self.write('registry/subdirectory/not-selected.json', '{}')
        self.assertEqual(second, self.fp('json'))
        self.write('harness/tests/test_sample.py', 'different source')
        self.assertEqual(second, self.fp('json'))

    def test_directory_strings_are_not_expanded_and_prose_rules_are_skipped(self):
        self.write('harness/tests/test_sample.py',
                   "ROOTS = ('fixtures', 'runtime/WRITING.md', 'notes/data.csv')\n")
        self.write('runtime/WRITING.md', 'rule\n')
        self.write('notes/data.csv', 'x\n')
        with patch.dict(cache.EXTRA, {'sample': ('harness/tests',)}):
            base = self.fp()
            self.write('fixtures/example.csv', 'changed\n')
            self.assertEqual(base, self.fp())
            self.write('notes/data.csv', 'y\n')
            self.assertNotEqual(base, self.fp())
            base = self.fp()
            self.write('runtime/WRITING.md', 'new rule\n')
            self.assertNotEqual(base, self.fp())
            with patch.object(cache, 'PROSE_FREE', {'sample'}):
                base = self.fp()
                self.write('runtime/WRITING.md', 'newer rule\n')
                self.assertEqual(base, self.fp())
                self.write('notes/data.csv', 'z\n')
                self.assertNotEqual(base, self.fp())

    def test_changed_files_enter_the_fingerprint(self):
        self.write('harness/tests/test_sample.py', 'VALUE = 1\n')
        with patch.object(cache, 'CHANGED', {'sample'}), \
                patch.object(cache.Inputs, 'changed', return_value={self.root / 'unrelated.md'}):
            base = self.fp()
            self.write('unrelated.md', 'edited\n')
            self.assertNotEqual(base, self.fp())


class AcademicStepTests(unittest.TestCase):
    """The generated academic:* stages over the real tree."""
    ROOT = Path(__file__).resolve().parents[2]
    # Reached by test_academic_benchmark.py only; test_workspace_archive.py never reaches it.
    # The path is assembled so that this file's own closure does not name the module.
    MODULE = 'native' + '_baseline'
    ONE = ('academic:academic_benchmark', f'harness/{MODULE}.py')
    OTHER = 'academic:workspace_archive'

    def test_generated_names_cover_every_test_module(self):
        stems = sorted(path.stem.removeprefix('test_') for path in (self.ROOT / 'harness/tests').glob('test_*.py'))
        self.assertTrue(stems)
        self.assertEqual(stems, sorted(name.removeprefix('academic:') for name in cache.STEPS
                                       if name.startswith('academic:')))
        self.assertNotIn('academic-tests', cache.STEPS)
        for stem in stems:
            command, scope, entry = cache.STEPS['academic:' + stem]
            self.assertEqual((scope, entry), ('closure', f'harness/tests/test_{stem}.py'))
            self.assertTrue(command.endswith(f"-p 'test_{stem}.py'"), command)
            self.assertIn('academic:' + stem, cache.EXTRA)
        for broad in ('harness/tests', 'hooks', 'scripts'):
            self.assertNotIn(broad, cache.ACADEMIC_EXTRA)

    def test_module_change_affects_only_its_importing_step(self):
        name, module = self.ONE
        inputs = cache.Inputs()
        self.assertIn(self.ROOT / module, inputs.paths(name))
        self.assertNotIn(self.ROOT / module, inputs.paths(self.OTHER))
        self.assertNotIn(name, inputs.tree_scopes)
        self.assertTrue(cache.affected(name, {module}, inputs))
        self.assertFalse(cache.affected(self.OTHER, {module}, inputs))

    def test_fixture_change_affects_all_academic_steps(self):
        inputs = cache.Inputs()
        for name in (n for n in cache.STEPS if n.startswith('academic:')):
            self.assertTrue(cache.affected(name, {'harness/tests/fixtures/any.json'}, inputs), name)

    def test_plan_lists_generated_names(self):
        with redirect_stdout(io.StringIO()) as out:
            cache.plan({self.ONE[1]})
        lines = [line for line in out.getvalue().splitlines() if ' academic:' in line]
        self.assertEqual(len(lines), sum(name.startswith('academic:') for name in cache.STEPS))
        self.assertEqual([line.split()[1] for line in lines if line.startswith('run')], [self.ONE[0]])

    def test_worker_cap(self):
        with patch.dict(os.environ, {'CHECK_WORKERS': ''}):
            self.assertEqual(cache.worker_count(80, 64), 8)
            self.assertEqual(cache.worker_count(80, 3), 3)
            self.assertEqual(cache.worker_count(2, 64), 2)
            self.assertLessEqual(cache.worker_count(80), 8)
        with patch.dict(os.environ, {'CHECK_WORKERS': '12'}):
            self.assertEqual(cache.worker_count(80, 4), 12)
            self.assertEqual(cache.worker_count(5), 5)
        self.assertNotIn('CHECK_WORKERS', cache.ENV_KEYS)


class PromotionKeyTests(unittest.TestCase):
    def test_distinct_scripts_do_not_share_a_key(self):
        keys = {promotion.normal_command(['python3', f'/work/run{n}/{name}'])
                for n, name in enumerate(('derive_supply.py', 'simulate_merger.py', 'plot_prices.py'))}
        self.assertEqual(len(keys), 3)
        again = promotion.normal_command(['python3', '/elsewhere/derive_supply.py'])
        self.assertEqual(again, promotion.normal_command(['python3', '/work/run0/derive_supply.py']))
        self.assertEqual(promotion.normal_command(['python3', 'harness/estimate.py', '--data', '/x/panel.csv']),
                         'python3 harness/estimate.py --data <path>')


if __name__ == '__main__':
    unittest.main()
