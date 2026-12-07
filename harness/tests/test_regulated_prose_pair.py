"""Comparison arguments select either the legacy or the detailed metrics."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import regulated_prose as metrics


class ComparisonPair(unittest.TestCase):
    def test_partial_pair_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / 'old.md', Path(tmp) / 'new.md'
            old.write_text('The estimate is positive.', encoding='utf-8')
            new.write_text('The estimate is negative.', encoding='utf-8')
            for option, value in [('--genre', 'paper'), ('--profile', 'specialist')]:
                with self.subTest(option=option):
                    result = subprocess.run([sys.executable, metrics.__file__, '--compare-deliverables',
                                             str(old), str(new), option, value], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn('--genre', result.stderr)
                    self.assertIn('--profile', result.stderr)
                    self.assertIn('both', result.stderr)
                    self.assertEqual(result.stdout, '')

    def test_complete_pair_and_legacy_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / 'old.md', Path(tmp) / 'new.md'
            old.write_text('The estimate is positive.', encoding='utf-8')
            new.write_text('The estimate is negative.', encoding='utf-8')
            for args, kwargs in [([], {}), (['--genre', 'paper', '--profile', 'specialist'],
                                           {'genre': 'paper', 'profile': 'specialist'})]:
                result = subprocess.run([sys.executable, metrics.__file__, '--compare-deliverables',
                                         str(old), str(new), *args], capture_output=True, text=True, check=True)
                self.assertEqual(json.loads(result.stdout), metrics.compare_deliverables(old, new, **kwargs))
