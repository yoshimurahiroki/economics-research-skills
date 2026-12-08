"""Plugin build in --check, manifest generation."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import export_project


class References(unittest.TestCase):
    def test_template_links_and_generated_figures_are_external(self):
        external = export_project.external_reference
        self.assertTrue(external(ROOT, 'skills/project-work/templates/materials-index.md', 'materials/data.md'))
        self.assertTrue(external(ROOT, 'skills/econ-writing/references/models/research-publication/employment-marp.md', 'employment.svg'))
        self.assertFalse(external(ROOT, 'runtime/ECONOMIST.md', '../absent.md'))
        self.assertFalse(external(ROOT, 'skills/econ-writing/references/models/reading-metrics-en.md', 'reading-metrics-results.png'))


class Manifests(unittest.TestCase):
    def test_source_manifests_are_generated_from_the_identity_registry(self):
        identity = json.loads((ROOT / export_project.PLUGIN_IDENTITY).read_text())
        for name, data in export_project.plugin_manifests(ROOT).items():
            self.assertEqual((ROOT / name).read_bytes(), data)
            manifest = json.loads(data)
            for field in ('name', 'version', 'description'):
                self.assertEqual(manifest[field], identity[field])


class BinaryResources(unittest.TestCase):
    WORKBOOK = 'skills/econ-data/templates/intake/municipal-sales.xlsx'

    def test_flat_and_deployed_exports_keep_binary_resources_as_bytes(self):
        source = (ROOT / self.WORKBOOK).read_bytes()
        with self.assertRaises(UnicodeDecodeError):
            source.decode('utf-8')
        with tempfile.TemporaryDirectory() as directory:
            for output_format, name in (('flat', 'MUNICIPAL_SALES.xlsx'),
                                        ('deployed', '.agents/skills/econ-data/templates/intake/municipal-sales.xlsx')):
                target = Path(directory) / output_format
                count = export_project.export(target, task='econ-data', references=['data-intake'],
                                              output_format=output_format)
                self.assertEqual((target / name).read_bytes(), source, output_format)
                self.assertEqual(count, sum(1 for path in target.rglob('*') if path.is_file()), output_format)


class CheckRunsTheDistributionOnce(unittest.TestCase):
    def check(self, changed, stop=False):
        calls = []
        def prepare(root, check=False):
            calls.append(check)
            return changed
        out = StringIO()
        with patch.object(export_project, '_prepare_distribution', prepare), \
                patch('sync_common_core.repository', return_value=(ROOT, ROOT, 'rev')), \
                patch.object(export_project, 'load_routes',
                             side_effect=ValueError('stop after the distribution check') if stop else export_project.load_routes), \
                patch.object(sys, 'argv', ['export_project.py', '--check']), redirect_stdout(out):
            try:
                export_project.main()
                code = 0
            except SystemExit as exit:
                code = exit.code
        return calls, code, out.getvalue()

    def test_changed_files_print_once_and_exit_one(self):
        calls, code, out = self.check(['skills/a.md', 'skills/b.md'])
        self.assertEqual((calls, code, out), ([True], 1, 'skills/a.md\nskills/b.md\n'))

    def test_a_clean_distribution_is_checked_once_before_the_build(self):
        calls, code, _ = self.check([], stop=True)
        self.assertEqual((calls, code), ([True], 2))


class CheckBuildsThePlugin(unittest.TestCase):
    def test_check_fails_on_an_unregistered_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            tree = Path(directory) / 'tree'
            # A developer tree can hold a dangling link in an ignored folder; the build never reads it.
            shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns('.git', '.pixi', '__pycache__', '.econ-generation-lock-*'),
                            ignore_dangling_symlinks=True)
            git = ['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com']
            def run(*command):
                return subprocess.run(command, cwd=tree, capture_output=True, text=True,
                                      env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
            def build():
                for step in (['--generate-entries'],):
                    self.assertEqual(run(sys.executable, 'scripts/export_project.py', *step).returncode, 0)
                run(*git, 'add', '-A')
                self.assertEqual(run(*git, 'commit', '-qm', 'tree').returncode, 0)
                return run(sys.executable, 'scripts/export_project.py', '--check')
            run('git', 'init', '-q', '.')
            run('git', 'remote', 'add', 'origin', 'https://github.com/example/ers.git')
            self.assertEqual(build().returncode, 0)
            economist = tree / 'runtime/ECONOMIST.md'
            economist.write_text(economist.read_text() + '\n[injected](../injected-missing.md)\n')
            result = build()
            self.assertEqual(result.returncode, 2)
            self.assertIn('Unregistered plugin reference', result.stderr)


if __name__ == '__main__':
    unittest.main()
