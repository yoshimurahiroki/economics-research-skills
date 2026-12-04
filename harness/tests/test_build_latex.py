"""scripts/build_latex.py: every pass must produce its own PDF, and a failed build restores the previous one."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import build_latex


def fake_runner(behaviour):
    """behaviour[i] is the outcome of the i-th pass: 'pdf', 'empty' (exit 0, no PDF) or 'fail' (PDF written, exit 1)."""
    passes = []

    def run(command, cwd=None, check=False, **_):
        outcome = behaviour[len(passes)]
        passes.append(outcome)
        pdf = Path(cwd) / 'paper.pdf'
        if outcome in ('pdf', 'fail'):
            pdf.write_bytes(b'new%d' % len(passes))
        if outcome == 'fail':
            raise subprocess.CalledProcessError(1, command)
        return subprocess.CompletedProcess(command, 0)
    return run, passes


class RunLatexPasses(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.source = Path(self.directory.name) / 'paper.tex'
        self.source.write_text('\\documentclass{article}\\begin{document}x\\end{document}\n')
        self.pdf = self.source.with_suffix('.pdf')

    def test_a_later_failed_pass_does_not_keep_the_first_pdf(self):
        self.pdf.write_bytes(b'previous')
        run, passes = fake_runner(['pdf', 'pdf', 'fail'])
        with patch.object(build_latex.subprocess, 'run', run), self.assertRaises(subprocess.CalledProcessError):
            build_latex.build(self.source)
        self.assertEqual(len(passes), 3)
        self.assertEqual(self.pdf.read_bytes(), b'previous')

    def test_a_failed_pass_without_a_previous_pdf_leaves_none(self):
        run, _ = fake_runner(['pdf', 'pdf', 'fail'])
        with patch.object(build_latex.subprocess, 'run', run), self.assertRaises(subprocess.CalledProcessError):
            build_latex.build(self.source)
        self.assertFalse(self.pdf.exists())

    def test_a_zero_exit_pass_without_a_new_pdf_fails(self):
        self.pdf.write_bytes(b'previous')
        run, _ = fake_runner(['pdf', 'pdf', 'empty'])
        with patch.object(build_latex.subprocess, 'run', run), self.assertRaises(FileNotFoundError):
            build_latex.build(self.source)
        self.assertEqual(self.pdf.read_bytes(), b'previous')

    def test_each_pass_removes_the_pdf_before_running(self):
        seen = []

        def run(command, cwd=None, check=False, **_):
            seen.append(self.pdf.exists())
            self.pdf.write_bytes(b'new')
            return subprocess.CompletedProcess(command, 0)
        self.pdf.write_bytes(b'previous')
        with patch.object(build_latex.subprocess, 'run', run):
            self.assertEqual(build_latex.build(self.source), self.pdf)
        self.assertEqual(seen, [False, False, False])
        self.assertEqual(self.pdf.read_bytes(), b'new')


if __name__ == '__main__':
    unittest.main()
