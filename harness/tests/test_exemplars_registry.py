"""Regression tests for the exemplar registry and its command-line interface."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/econ-writing/scripts'))
import exemplars


class ExemplarRegistry(unittest.TestCase):
    def test_pdf_registration_stores_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sample.pdf'
            with pymupdf.open() as pdf:
                for number in range(2):
                    page = pdf.new_page()
                    page.insert_text((72, 72), f'Page {number + 1} describes the research sample.')
                pdf.save(path)
            db = exemplars.connect(Path(tmp) / 'library.sqlite')
            self.addCleanup(db.close)
            args = exemplars.argparse.Namespace(paths=[str(path)], refresh=False,
                                                ocr_language=None, lang='en', kind='prose', genre='paper')
            with contextlib.redirect_stdout(io.StringIO()):
                exemplars.cmd_add(args, db)
            rows = db.execute('select page, seq, kind, text, bbox, spans, column_no '
                              'from blocks order by page, seq').fetchall()
            expected = [(page['page'], block['seq'], block['kind'], block['text'],
                         block['bbox'], block['spans'], block['column_no'])
                        for page in exemplars.extract_pdf(path) for block in page['blocks']]
            self.assertGreater(len(rows), 0)
            self.assertEqual([(p, s, k, t, json.loads(b), json.loads(sp), c)
                              for p, s, k, t, b, sp, c in rows], expected)
            self.assertEqual({row[0] for row in rows}, {1, 2})

    def test_sentences_help_describes_json(self):
        self.assertIn('original sentences (JSON)', exemplars.__doc__)
        self.assertNotIn('editable source prose (Markdown)', exemplars.__doc__)

    def test_find_has_no_position_option(self):
        def help_text(command):
            output = io.StringIO()
            with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as error:
                exemplars.main([command, '--help'])
            self.assertEqual(error.exception.code, 0)
            return output.getvalue()

        self.assertNotIn('--position', help_text('find'))
        for command in ('outline', 'sentences', 'transitions', 'borrow'):
            self.assertIn('--position', help_text(command))
