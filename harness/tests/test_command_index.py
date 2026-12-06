"""docs/ai/commands.md lists every ERS command with its docstring (harness/command_index.py)."""
import collections
import contextlib
import io
from pathlib import Path
import re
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

    def test_documents_name_commands_by_their_path(self):
        """A bare `NAME.py` sent agents to scripts/NAME.py when the command lives in a skill or harness."""
        root = command_index.ROOT
        places = collections.defaultdict(list)
        for name, _ in command_index.commands():
            places[name.rsplit('/', 1)[1]].append(name)
        documents = [*root.glob('runtime/*.md'), *root.glob('skills/*/SKILL.md'), root / 'AGENTS.md',
                     *(path for path in root.glob('skills/*/references/**/*.md') if 'econ-knowledge' not in str(path))]
        bare = [f'{path.relative_to(root)}: `{match.group(1)}` (write {" or ".join(places[match.group(1)])})'
                for path in documents for match in re.finditer(r'`([\w-]+\.py)\b', path.read_text(encoding='utf-8'))
                if match.group(1) in places]
        self.assertEqual(bare, [])


if __name__ == '__main__':
    unittest.main()
