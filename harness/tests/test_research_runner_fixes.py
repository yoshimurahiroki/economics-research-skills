"""Regression tests for runner input names, numeric output checks and the Markdown section parser."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import importlib.util

sys.dont_write_bytecode = True
HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))
import requirements_check
import research


class RerunWithRelativeInput(unittest.TestCase):
    def test_dot_slash_input_is_normalized_and_rerun_reports_the_same_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / 'input.txt').write_text('x')
            stage = {'id': 'a', 'inputs': ['./input.txt'], 'depends': {}, 'outputs': {'r': 'o.txt'},
                     'argv': [sys.executable, '-c', 'import sys; sys.exit(7)']}
            manifest = {'pipeline': 'p1', 'stages': [stage]}
            self.assertEqual(research.validate(root, manifest)[0]['inputs'], ['input.txt'])
            (root / 'manifest.json').write_text(json.dumps(manifest))
            runs = []
            for _ in range(2):
                done = subprocess.run([sys.executable, str(HARNESS / 'research.py'), '--root', str(root), 'manifest.json'],
                                      capture_output=True, text=True)
                self.assertNotIn('KeyError', done.stderr)
                runs.append(json.loads(done.stdout)['a'])
            self.assertEqual([row['status'] for row in runs], ['failed', 'failed'])
            self.assertEqual(runs[0]['task'], runs[1]['task'])


class NumberEquality(unittest.TestCase):
    def check(self, value, field_type, equals):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'o.json'
            target.write_text(json.dumps({'n': value}))
            stage = {'checks': [{'type': 'json', 'output': 'r',
                                 'fields': [{'key': ['n'], 'type': field_type, 'equals': equals}]}]}
            try:
                research.output_checks(stage, {'r': target})
            except ValueError:
                return False
            return True

    def test_number_compares_numerically_and_other_types_stay_strict(self):
        self.assertTrue(self.check(1.0, 'number', 1))
        self.assertTrue(self.check(1, 'number', 1.0))
        self.assertFalse(self.check(1, 'number', 2))
        self.assertFalse(self.check(1, 'number', True))
        self.assertFalse(self.check(1, 'number', '1'))
        self.assertTrue(self.check(1, 'integer', 1))
        self.assertFalse(self.check(1, 'integer', 1.0))
        self.assertTrue(self.check(True, 'boolean', True))
        self.assertFalse(self.check(True, 'boolean', 1))
        self.assertTrue(self.check('a', 'string', 'a'))


class MarkdownParserLoading(unittest.TestCase):
    def test_parser_module_is_loaded_once(self):
        requirements_check._markdown_module.cache_clear()
        load = importlib.util.spec_from_file_location
        with patch.object(importlib.util, 'spec_from_file_location', side_effect=load) as spec:
            counts = [requirements_check._sections('# Title\n## One\n', level) for level in (1, 2, 1)]
        self.assertEqual(counts, [1, 1, 1])
        self.assertEqual(spec.call_count, 1)


if __name__ == '__main__':
    unittest.main()
