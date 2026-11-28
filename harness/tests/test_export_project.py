"""Plugin build in --check, manifest generation."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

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


class CheckBuildsThePlugin(unittest.TestCase):
    def test_check_fails_on_an_unregistered_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            tree = Path(directory) / 'tree'
            shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns('.git', '.pixi', '__pycache__', '.econ-generation-lock-*'))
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
