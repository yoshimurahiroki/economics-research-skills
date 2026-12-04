"""verify_model labels each sign as a local result and states domain, boundary and global status."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/econ-knowledge/scripts/verify_model.py"


def run(model):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "model.json"
        path.write_text(model, encoding="utf-8")
        return subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)


class VerifyModelScope(unittest.TestCase):
    def test_concave_monopoly_is_certified_global(self):
        result = run('{"objective": "(A - b*q - c - tax)*q", "choices": {"q": "positive"}, "parameters": {"A": "positive", "b": "positive", "c": "positive", "tax": "nonnegative"}, "assumptions": ["A > c + tax"], "outcomes": {"p": "A - b*q"}, "comparative_statics": [{"outcome": "p", "parameter": "tax"}]}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("d p*/d tax = 1/2; sign +", result.stdout)
        self.assertIn("domain: q>0; boundary: interior; global: unique global maximizer", result.stdout)

    def test_local_maximum_without_global_maximum_is_labelled(self):
        result = run('{"objective": "(x-a)**4-(x-a)**2", "choices": {"x": "real"}, "parameters": {"a": "positive"}, "comparative_statics": [{"outcome": "x", "parameter": "a"}]}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("scope: local regular branch", result.stdout)
        self.assertIn("global: not established", result.stdout)

    def test_log_domain_excludes_the_negative_root(self):
        result = run('{"objective": "log(x)-(x+a)**2", "choices": {"x": "real"}, "parameters": {"a": "positive"}, "comparative_statics": [{"outcome": "x", "parameter": "a"}]}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("d x*/d a ="), 1)
        self.assertIn("domain: x>0 (real domain)", result.stdout)

    def test_boundary_optimum_without_regular_branch_is_reported(self):
        result = run('{"objective": "-(x-a)**4", "choices": {"x": "real"}, "parameters": {"a": "positive"}, "comparative_statics": [{"outcome": "x", "parameter": "a"}]}')
        self.assertEqual(result.returncode, 1)
        self.assertIn("No regular local optimum", result.stderr)

    def test_constraint_domain_drops_interior_branch_with_complex_comparison(self):
        result = run('{"objective": "-(x-a)**2", "choices": {"x": "real"}, "parameters": {"a": "positive"}, "constraints": ["log(-x) >= 0"], "outcomes": {"x": "x"}, "comparative_statics": [{"outcome": "x", "parameter": "a"}]}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("d x*/d a = 0; sign region [0 everywhere]", result.stdout)
        self.assertIn("binding log(-x)=0", result.stdout)


if __name__ == "__main__":
    unittest.main()
