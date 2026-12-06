"""Long ERS documents open with a current contents list (harness/doc_section.py --contents)."""
import contextlib
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import doc_section  # noqa: E402


class DocumentContents(unittest.TestCase):
    def test_contents_lists_are_current(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = doc_section.contents([], check=True)
        self.assertEqual(rc, 0, err.getvalue())

    def test_contents_list_follows_the_title_and_names_the_reader(self):
        text = '# Guide\n\nIntro.\n\n' + ''.join(f'## Part {n}\n\n' + 'x' * 1500 + '\n\n' for n in range(1, 10))
        listed = doc_section.with_contents('docs/guide.md', text)
        self.assertTrue(listed.startswith('# Guide\n\n' + doc_section.BEGIN))
        self.assertIn('`python3 harness/doc_section.py docs/guide.md SECTION`', listed)
        self.assertIn('- Part 9\n', listed)
        self.assertEqual(doc_section.with_contents('docs/guide.md', listed), listed)
        self.assertEqual(doc_section.with_contents('docs/guide.md', 'short'), 'short')


if __name__ == '__main__':
    unittest.main()
