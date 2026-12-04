"""Runner reuse and exit status for requested targets, directory publication, superseded dashboard results."""

import errno
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))
import reproduction
import research_dashboard


def stage(sid, script, **fields):
    return {'id': sid, 'inputs': [script], 'depends': {}, 'outputs': {'result': sid + '.txt'},
            'argv': [sys.executable, '{root}/' + script, '{out:result}'], **fields}


class RunnerTargets(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        (self.root / 'estimate.py').write_text('import sys\nfrom pathlib import Path\nPath(sys.argv[1]).write_text("8.0\\n")\n')
        (self.root / 'broken.py').write_text('raise SystemExit(3)\n')
        self.manifest = {'pipeline': 'targets', 'stages': [stage('estimate', 'estimate.py', inherit_env=['PATH'])]}

    def tearDown(self):
        self.directory.cleanup()

    def execute(self, *args, path=None):
        (self.root / 'research.json').write_text(json.dumps(self.manifest))
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
        if path is not None:
            env['PATH'] = path + os.pathsep + env['PATH']
        proc = subprocess.run([sys.executable, str(HARNESS / 'research.py'), '--root', str(self.root),
                               *args, 'research.json'], capture_output=True, text=True, env=env)
        return proc, json.loads(proc.stdout) if proc.stdout else {}

    def test_path_entry_keeps_the_stage_current(self):
        proc, first = self.execute('--require-output', 'estimate:result')
        self.assertEqual((proc.returncode, first['estimate']['status']), (0, 'executed'), proc.stderr)
        empty = self.root / 'empty'
        empty.mkdir()
        proc, second = self.execute('--require-output', 'estimate:result', path=str(empty))
        self.assertEqual((proc.returncode, second['estimate']['status']), (0, 'reused'), proc.stderr)
        self.assertEqual(first['estimate']['task'], second['estimate']['task'])

    def test_unrelated_failure_leaves_the_requested_result_successful(self):
        self.manifest['stages'].append(stage('unrelated', 'broken.py'))
        proc, result = self.execute('--require-output', 'estimate:result')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn('unrelated', result)
        proc, result = self.execute()
        self.assertEqual((proc.returncode, result['unrelated']['status']), (1, 'failed'))

    def test_failed_ancestor_fails_the_requested_result(self):
        self.manifest['stages'] = [stage('base', 'broken.py'),
                                   stage('estimate', 'estimate.py', depends={'base': ['result']})]
        proc, result = self.execute('--require-output', 'estimate:result')
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(result['base']['status'], 'failed')
        self.assertIn('Required output estimate:result is unavailable', proc.stderr)

    def test_unknown_required_stage_is_refused(self):
        proc, _ = self.execute('--require-output', 'absent:result')
        self.assertEqual(proc.returncode, 2)
        self.assertIn('Required stage is not in the manifest', proc.stderr)


class Publication(unittest.TestCase):
    def staged(self, base):
        staging = Path(tempfile.mkdtemp(prefix='.pkg-', dir=base))
        (staging / 'a.txt').write_text('a')
        (staging / 'run.sh').write_text('#!/bin/sh\n')
        os.chmod(staging / 'run.sh', 0o755)
        (staging / 'inventory.json').write_text('{}')
        return staging

    def test_no_replace_rename_refused_by_the_filesystem(self):
        gate = reproduction.state.gate
        refused = OSError(errno.EINVAL, 'Invalid argument')
        for rename_works in (True, False):
            with self.subTest(rename_works=rename_works), tempfile.TemporaryDirectory() as base:
                base = Path(base)
                staging, target = self.staged(base), base / 'package'
                real = os.rename
                def rename(source, destination):
                    if rename_works:
                        return real(source, destination)
                    raise OSError(errno.EXDEV, 'cross-device')
                with patch.object(gate, '_rename_no_replace', side_effect=refused), \
                        patch.object(gate.os, 'rename', rename):
                    gate.atomic_publish(staging, target)
                self.assertEqual(sorted(os.listdir(target)), ['a.txt', 'inventory.json', 'run.sh'])
                self.assertTrue(os.access(target / 'run.sh', os.X_OK))
                self.assertEqual(staging.exists(), not rename_works)

    def test_existing_target_is_kept(self):
        gate = reproduction.state.gate
        with tempfile.TemporaryDirectory() as base:
            base = Path(base)
            target = base / 'package'
            target.mkdir()
            (target / 'keep.txt').write_text('y')
            staging = self.staged(base)
            with patch.object(gate, '_rename_no_replace', side_effect=OSError(errno.EINVAL, 'Invalid argument')):
                with self.assertRaises(FileExistsError):
                    gate.atomic_publish(staging, target)
            self.assertEqual(sorted(os.listdir(target)), ['keep.txt'])

    def test_other_errors_propagate(self):
        gate = reproduction.state.gate
        with tempfile.TemporaryDirectory() as base:
            with patch.object(gate, '_rename_no_replace', side_effect=OSError(errno.EACCES, 'denied')):
                with self.assertRaises(PermissionError):
                    gate.atomic_publish(self.staged(Path(base)), Path(base) / 'package')


class SupersededResults(unittest.TestCase):
    def test_superseded_result_is_refused(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base).resolve()
            (root / 'gallery.json').write_text(json.dumps({
                'schema': 'research-artifact-registry-v1', 'items': {},
                'records': {'old': {'source_result': {'v': 1}}, 'new': {'source_result': {'v': 2}}}}))
            registry = research_dashboard.p6.gallery_registry(root, 'gallery.json')[1]
            research_dashboard.require_current(registry, {'result_id': 'old', 'item_id': 'i'})
            research_dashboard.supersede(root, 'gallery.json', 'old', 'new')
            registry = research_dashboard.p6.gallery_registry(root, 'gallery.json')[1]
            research_dashboard.require_current(registry, {'result_id': 'new', 'item_id': 'i'})
            with self.assertRaisesRegex(ValueError, 'superseded by new; bind result_version [0-9a-f]{64}'):
                research_dashboard.source_item(registry, {'result_id': 'old', 'item_id': 'i'})
            with self.assertRaisesRegex(ValueError, 'cycle|different'):
                research_dashboard.supersede(root, 'gallery.json', 'new', 'old')

    def test_superseding_a_result_that_already_has_a_successor_extends_the_chain(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base).resolve()
            (root / 'gallery.json').write_text(json.dumps({
                'schema': 'research-artifact-registry-v1', 'items': {},
                'records': {name: {'source_result': {'v': name}} for name in 'ABC'}}))
            research_dashboard.supersede(root, 'gallery.json', 'B', 'C')
            research_dashboard.supersede(root, 'gallery.json', 'A', 'B')
            registry = research_dashboard.p6.gallery_registry(root, 'gallery.json')[1]
            self.assertEqual(registry['superseded'], {'B': 'C', 'A': 'B'})
            self.assertEqual(research_dashboard.current_result(registry, 'A'), 'C')
            with self.assertRaisesRegex(ValueError, 'cycle'):
                research_dashboard.supersede(root, 'gallery.json', 'C', 'A')
            registry = research_dashboard.p6.gallery_registry(root, 'gallery.json')[1]
            self.assertEqual(registry['superseded'], {'B': 'C', 'A': 'B'})

    def test_replacing_an_item_result_supersedes_the_old_result(self):
        registry = {'records': {'old': {}, 'new': {}, 'other': {}},
                    'items': {'i': {'result_ids': ['old']}, 'j': {'result_ids': ['other']}}}
        research_dashboard.p6.supersede_replaced_results(
            registry, {'i': {'result_ids': ['new']}, 'j': {'result_ids': ['other']}})
        self.assertEqual(registry['superseded'], {'old': 'new'})
        research_dashboard.p6.validate_superseded(registry)
        registry['superseded']['new'] = 'old'
        with self.assertRaisesRegex(ValueError, 'cycle'):
            research_dashboard.p6.validate_superseded(registry)
        with self.assertRaisesRegex(ValueError, 'saved result'):
            research_dashboard.p6.validate_superseded({'records': {}, 'superseded': {'a': 'b'}})


if __name__ == '__main__':
    unittest.main()
