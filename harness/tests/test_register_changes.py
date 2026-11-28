"""Exercise registration proposals and their write boundary in disposable repositories."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))
import register_changes as registration


class RegisterChangesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git('init', '-q')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True).strip()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        return path

    def json_file(self, name, content):
        return self.write(name, json.dumps(content, indent=2) + '\n')

    def base(self):
        self.git('add', '.')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                 'commit', '-qm', 'Base fixture')
        return self.git('rev-parse', 'HEAD')

    def test_changed_paths(self):
        for name in ['staged.py', 'unstaged.py', 'deleted.py', 'same.py']:
            self.write(name, 'x = 1\n')
        self.write('.gitignore', 'ignored.py\n')
        base = self.base()
        self.write('staged.py', 'x = 2\n')
        self.git('add', 'staged.py')
        self.write('unstaged.py', 'x = 3\n')
        (self.root / 'deleted.py').unlink()
        self.write('new file.py', 'x = 4\n')
        self.write('ignored.py', 'x = 5\n')
        self.assertEqual(registration.changed_paths(self.root, base),
                         ['deleted.py', 'new file.py', 'staged.py', 'unstaged.py'])

    def registries(self):
        self.json_file('registry/resources.json', {
            'schema_version': 3,
            'resources': {'guide': {'source_path': 'runtime/guide.md', 'resource_kind': 'rule'}},
            'sections': {'guide': {'explanation': {'heading': 'Original heading'}}},
            'rules': {'guide.explanation': {'resource_id': 'guide', 'section_id': 'explanation'}},
            'examples': {},
            'reading_stages': {'entry': {'guide': ['explanation']}},
        })
        self.json_file('registry/placements.json', {
            'schema_version': 2,
            'resources': {'guide': {'deployment_path': '.agents/runtime/guide.md',
                                    'export_alias': 'GUIDE.md'}},
        })
        self.json_file('registry/operations.json', {
            'schema_version': 3,
            'operations': [{'id': 'example.read', 'owner_skill': 'guide', 'mode': 'read',
                            'trigger': 'Read the guide', 'required_rules': ['guide.explanation']}],
        })
        self.write('runtime/guide.md', '# Guide\n\n## Original heading\n\nThe explanation.\n')

    def test_registry_candidates_preserve_ids(self):
        self.registries()
        base = self.base()
        self.write('runtime/guide.md', '# Guide\n\n## Revised heading\n\nThe explanation.\n')
        self.write('harness/batch.py', 'print("batch")\n')
        self.write('harness/tests/test_batch.py', 'print("test")\n')
        result = registration.registry_plan(self.root, base,
                                             registration.changed_paths(self.root, base))
        resources = result['resources']['resources']
        placements = result['placements']['resources']
        generated = [rid for rid, row in resources.items()
                     if row['source_path'] == 'harness/batch.py']
        self.assertEqual(len(generated), 1)
        self.assertIn(generated[0], placements)
        self.assertNotIn('harness/tests/test_batch.py', {r['source_path'] for r in resources.values()})
        self.assertEqual(result['resources']['sections']['guide']['explanation']['heading'], 'Revised heading')
        self.assertIn('guide.explanation', result['resources']['rules'])
        self.assertFalse(result['blocked'])
        heading = next(row for row in result['notes'] if row['kind'] == 'heading-change')
        self.assertEqual(heading['operations'], ['example.read'])
        self.assertEqual(heading['reading_stages'], ['entry'])
        candidate = registration.resource_candidate(
            'harness/source_tool.py', 'from scripts import export_project',
            {'export-tool': {'source_path': 'scripts/export_project.py',
                             'source_distribution_only': True}})
        self.assertTrue(candidate[1]['source_distribution_only'])
        self.assertEqual(candidate[2]['deployment_path'], 'harness/source_tool.py')
        self.write('runtime/guide.md', '# Guide\n\n## ORIGINAL HEADING\n\nThe explanation.\n')
        renamed = registration.registry_plan(self.root, base, ['runtime/guide.md'])
        self.assertEqual(renamed['resources']['sections']['guide']['explanation']['heading'],
                         'ORIGINAL HEADING')

    def test_cli_previews_and_writes_generator_outputs(self):
        self.registries()
        self.json_file(registration.MANIFEST, {'assets': {}})
        base = self.base()
        body = 'title = "\u65e5\u672c"\n'
        self.write('harness/batch.py', body)
        old_status = self.git('status', '--porcelain')

        def generate(stage, *, details):
            self.assertNotEqual(stage, self.root)
            registry = json.loads((stage / registration.RESOURCES).read_text())
            resource_id = next(rid for rid, row in registry['resources'].items()
                               if row['source_path'] == 'harness/batch.py')
            asset = stage / 'harness/batch.py'
            manifest = stage / registration.MANIFEST
            manifest.write_text(json.dumps({'assets': {resource_id: sha256(asset.read_bytes()).hexdigest()}}))
            details['paths'] = [str(manifest)]

        with patch.object(registration.export_project, 'generate_distribution', side_effect=generate) as generator:
            with redirect_stdout(io.StringIO()) as captured:
                self.assertEqual(registration.main(['--base', base], root=self.root), 0)
            self.assertIn(registration.MANIFEST, captured.getvalue())
            self.assertEqual(self.git('status', '--porcelain'), old_status)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(registration.main(['--base', base, '--write'], root=self.root), 0)
            self.assertEqual(generator.call_count, 2)
            actual_registry = json.loads((self.root / registration.RESOURCES).read_text())
            resource_id = next(rid for rid, row in actual_registry['resources'].items()
                               if row['source_path'] == 'harness/batch.py')
            manifest = json.loads((self.root / registration.MANIFEST).read_text())
            self.assertEqual(manifest['assets'][resource_id], sha256(body.encode()).hexdigest())
            self.assertFalse((self.root / 'quality/japanese_paths.txt').exists())

    def test_write_plans_once(self):
        self.registries()
        self.json_file(registration.MANIFEST, {'assets': {}})
        base = self.base()
        self.write('harness/batch.py', 'x = 1\n')

        def generate(stage, *, details):
            manifest = stage / registration.MANIFEST
            manifest.write_text(json.dumps({'assets': {'batch': 'x'}}))
            details['paths'] = [str(manifest)]

        with patch.object(registration.export_project, 'generate_distribution', side_effect=generate) as generator:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(registration.main(['--base', base, '--write'], root=self.root), 0)
            self.assertEqual(generator.call_count, 1)

    def test_write_with_blocked_registration_writes_nothing(self):
        self.registries()
        self.json_file(registration.MANIFEST, {'assets': {}})
        base = self.base()
        self.write('runtime/guide.md', '# Guide\n\n## One\n\n## Two\n\nThe explanation.\n')
        before = self.git('status', '--porcelain')
        with redirect_stdout(io.StringIO()) as captured, redirect_stderr(io.StringIO()):
            self.assertEqual(registration.main(['--base', base, '--write'], root=self.root), 1)
        self.assertIn('BLOCKED', captured.getvalue())
        self.assertEqual(self.git('status', '--porcelain'), before)


if __name__ == '__main__':
    unittest.main()
