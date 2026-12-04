"""The runner calls the R and Julia of its own environment before any on PATH."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
import research_data  # noqa: E402


def executable(path):
    path.write_text('#!/bin/sh\nexit 0\n')
    path.chmod(0o755)
    return path


class CompanionRuntime(unittest.TestCase):
    def test_environment_rscript_precedes_path(self):
        with tempfile.TemporaryDirectory() as env_dir, tempfile.TemporaryDirectory() as path_dir:
            own = executable(Path(env_dir) / 'Rscript')
            executable(Path(path_dir) / 'Rscript')
            environ = {k: v for k, v in os.environ.items() if k != 'ERS_R_ARGV'}
            environ['PATH'] = path_dir
            with mock.patch.dict(os.environ, environ, clear=True), \
                    mock.patch.object(sys, 'executable', str(Path(env_dir) / 'python')):
                self.assertEqual(research_data.companion_command('r')[0], str(own))

    def test_path_serves_when_environment_has_no_rscript(self):
        with tempfile.TemporaryDirectory() as env_dir, tempfile.TemporaryDirectory() as path_dir:
            on_path = executable(Path(path_dir) / 'Rscript')
            environ = {k: v for k, v in os.environ.items() if k != 'ERS_R_ARGV'}
            environ['PATH'] = path_dir
            with mock.patch.dict(os.environ, environ, clear=True), \
                    mock.patch.object(sys, 'executable', str(Path(env_dir) / 'python')):
                self.assertEqual(research_data.companion_command('r')[0], str(on_path))


class EngineFailure(unittest.TestCase):
    def test_message_carries_the_engine_error_and_the_next_step(self):
        sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
        import research_causal
        stderr = ('compute.aggte(MP = MP, type = type) でエラー: \n'
                  "  No event times fall within the requested window. Adjust 'min_e'/'max_e'.\n"
                  '呼び出し: do.call -> <Anonymous> -> compute.aggte\n実行が停止されました\n')
        proc = mock.Mock(returncode=1, stderr=stderr)
        message = str(research_causal.engine_failure('did', proc))
        self.assertIn('return code 1', message)
        self.assertIn('No event times fall within the requested window', message)
        self.assertIn('rerun the same command', message)


if __name__ == '__main__':
    unittest.main()
