"""regulated_prose.py --check counts the expressions a change adds, against ERS_CHECK_BASE or HEAD."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import regulated_prose  # noqa: E402


def hit(rule, text, at=1):
    return {'at': at, 'rule': rule, 'text': text, 'context': text}


class IntroducedHits(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        (self.root / 'doc.md').write_text('base\n', encoding='utf-8')
        subprocess.run(['git', 'add', 'doc.md'], cwd=self.root, check=True)
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t', 'commit', '-qm', 'base'], cwd=self.root, check=True)
        self.base = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=self.root, capture_output=True, text=True).stdout.strip()

    def test_moved_expressions_are_kept_and_new_ones_counted(self):
        before = [hit('en-negation', 'never', 3)]
        after = [hit('en-negation', 'never', 9), hit('en-negation', 'never', 12), hit('en-hedge', 'may', 14)]
        # make check on a mirror sets ERS_CHECK_BASE to the source HEAD; this repository has its own base.
        with patch.object(regulated_prose, 'ROOT', self.root), patch.dict(os.environ, {'ERS_CHECK_BASE': self.base}), \
                patch.object(regulated_prose, 'scan_file', return_value=('doc.md', before)):
            added = regulated_prose.introduced('doc.md', after)
        self.assertEqual([(item['rule'], item['at']) for item in added], [('en-negation', 12), ('en-hedge', 14)])

    def test_check_base_follows_the_environment(self):
        with patch.dict(os.environ, {'ERS_CHECK_BASE': self.base}):
            self.assertEqual(regulated_prose.check_base(), self.base)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('ERS_CHECK_BASE', None)
            self.assertEqual(regulated_prose.check_base(), 'HEAD')

    def test_a_new_file_counts_every_expression(self):
        with patch.object(regulated_prose, 'ROOT', self.root):
            added = regulated_prose.introduced('new.md', [hit('en-negation', 'never')])
        self.assertEqual(len(added), 1)


if __name__ == '__main__':
    unittest.main()
