"""skills/econ-writing/scripts/manuscript_check.py: citation and exhibit closure of a Markdown draft."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/econ-writing/scripts'))
import manuscript_check


class ManuscriptCheck(unittest.TestCase):
    def test_citations_and_exhibits_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'refs.bib').write_text(
                '@article{CS2021,\n  author = {Callaway, Brantly and Sant’Anna, Pedro},\n  year = {2021},\n}\n'
                '@article{FV2024,\n  author = {Fern{\\\'a}ndez-Val, Iv{\\\'a}n and Meier, J. and Vella, F.},\n  year = {2024},\n}\n'
                '@book{Unused2000,\n  author = {Nobody, A.},\n  year = {2000},\n}\n', encoding='utf-8')
            (tmp / 'draft.md').write_text(
                "Callaway and Sant'Anna (2021) define the estimator; see also (Fernández-Val et al. 2024; "
                "Missing 2019) and [@ghost]. Table 2 and Figure A1 report it.\n", encoding='utf-8')
            (tmp / 'ex').mkdir()
            for name in ('T2.tex', 'figureA1.pdf', 'F3.tex'):
                (tmp / 'ex' / name).write_text('x')
            report = manuscript_check.check([tmp / 'draft.md'], tmp / 'refs.bib', [tmp / 'ex'])
            self.assertEqual(report['missing_keys'], ['@ghost', 'Missing 2019'])
            self.assertEqual(report['unused_keys'], ['Unused2000'])
            self.assertEqual(report['missing_exhibits'], {})
            self.assertEqual(report['unreferenced_exhibits'], ['F3.tex'])


if __name__ == '__main__':
    unittest.main()
