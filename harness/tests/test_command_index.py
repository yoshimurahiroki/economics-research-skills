"""docs/ai/commands.md lists every ERS command with its docstring (harness/command_index.py)."""
import contextlib
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import command_index  # noqa: E402


class CommandIndex(unittest.TestCase):
    def test_index_matches_the_scripts(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = command_index.main(['check'])
        self.assertEqual(rc, 0, out.getvalue())


if __name__ == '__main__':
    unittest.main()
