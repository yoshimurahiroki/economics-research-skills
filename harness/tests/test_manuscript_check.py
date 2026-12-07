"""skills/econ-writing/scripts/manuscript_check.py: citation and exhibit closure of a Markdown draft."""
import contextlib
import io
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


class Fixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def run_check(self, bib, draft, exhibits=None):
        (self.tmp / 'refs.bib').write_text(bib, encoding='utf-8')
        (self.tmp / 'draft.md').write_text(draft, encoding='utf-8')
        return manuscript_check.check([self.tmp / 'draft.md'], self.tmp / 'refs.bib', exhibits)

    def exit_code(self, bib, draft):
        (self.tmp / 'refs.bib').write_text(bib, encoding='utf-8')
        (self.tmp / 'draft.md').write_text(draft, encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return manuscript_check.main([str(self.tmp / 'draft.md'), '--bib', str(self.tmp / 'refs.bib')])


class ReadBib(Fixture):
    ONE = '@article{smith2020, author={Smith, John and Lee, Ann}, year={2020}, title={A {B} study}}\n'
    MANY = ('@article{smith2020,\n  author = {Smith, John\n    and Lee, Ann},\n  title = "A {B}\n study",\n'
            '  year = 2020\n}\n')

    def read(self, text):
        (self.tmp / 'refs.bib').write_text(text, encoding='utf-8')
        return manuscript_check.read_bib(self.tmp / 'refs.bib')

    def test_one_line_equals_multi_line(self):
        self.assertEqual(self.read(self.ONE), self.read(self.MANY))
        self.assertEqual(self.read(self.ONE),
                         {'smith2020': {'authors': ['Smith', 'Lee'], 'year': '2020', 'suffix': ''}})

    def test_braces_quotes_macros_and_comments(self):
        entries = self.read('@comment{ignored {nested} @bad}\n@string{me = "Smith, J."}\n'
                            '@book(k1, author = me # " and {World Bank}", year = "19{9}9a")\n')
        self.assertEqual(entries['k1'], {'authors': ['Smith', 'World Bank'], 'year': '1999', 'suffix': 'a'})

    def test_unclosed_comment_is_an_error(self):
        for text in ('@comment{ignored {nested}', '@comment(ignored (nested)'):
            with self.subTest(text=text):
                with self.assertRaisesRegex(manuscript_check.BibError, r'line 1: @comment'):
                    manuscript_check.parse_bib(text)
                self.assertEqual(self.exit_code(text, 'x\n'), 2)

    def test_unparseable_entry_is_an_error_with_location(self):
        with self.assertRaisesRegex(manuscript_check.BibError, r'refs\.bib: line 3: .*unterminated'):
            self.read('@article{a, author={A}, year={2000}}\n\n@article{b, author={B, X, year={2001},\n')
        with self.assertRaisesRegex(manuscript_check.BibError, 'duplicate key a'):
            self.read('@misc{a, year=1}\n@misc{a, year=2}\n')
        self.assertEqual(self.exit_code('@article{b, author={B, year={2001}}\n', 'x\n'), 2)


class AuthorYear(Fixture):
    BIB = '@article{smith2020,\n author={Smith, John},\n year={2020},\n}\n'

    def test_unregistered_citation_is_missing(self):
        report = self.run_check(self.BIB, 'Jones (2021) reports this.\n')
        self.assertEqual(report['missing_keys'], ['Jones 2021'])
        self.assertEqual(self.exit_code(self.BIB, 'Jones (2021) reports this.\n'), 1)

    def test_registered_citation_passes(self):
        self.assertEqual(self.exit_code(self.BIB, 'Smith (2020) reports this.\n'), 0)

    def test_plain_name_and_year_is_not_a_citation(self):
        report = self.run_check(self.BIB, 'Census 2020 data and Smith 2020 agree.\n')
        self.assertEqual(report['missing_keys'], [])
        self.assertEqual(report['unused_keys'], [])

    def test_standard_forms(self):
        draft = ('Roth et al. (2022) and Lee and Kim (2019) differ; see (Smith, 2020; Park 2018a) and (e.g., Choi 2017) '
                 'and Smith (2020, 2021). In contrast, Wong (2016) agrees.\n')
        report = self.run_check(self.BIB, draft)
        self.assertEqual(report['missing_keys'], ['Choi 2017', 'Lee and Kim 2019', 'Park 2018a', 'Roth et al. 2022',
                                                  'Smith 2021', 'Wong 2016'])

    def test_same_author_year_needs_suffix(self):
        bib = ('@article{smith2020a, author={Smith, J.}, year={2020}}\n@article{smith2020b, author={Smith, J.}, year={2020}}\n')
        report = self.run_check(bib, 'Smith (2020a) and (Smith 2020b) agree. Smith (2020) does not.\n')
        self.assertEqual(report['missing_keys'], [])
        self.assertEqual(report['unresolved_citations'], ['Smith 2020 fits smith2020a, smith2020b'])
        self.assertEqual(report['unused_keys'], [])
        self.assertEqual(self.exit_code(bib, 'Smith (2020).\n'), 1)
        self.assertEqual(self.exit_code(bib, 'Smith (2020a); (Smith 2020b).\n'), 0)
        self.assertEqual(self.run_check(bib, 'Smith (2020c).\n')['missing_keys'], ['Smith 2020c'])

    def test_empty_directory_is_not_an_exhibit(self):
        (self.tmp / 'ex' / 'T2').mkdir(parents=True)
        report = self.run_check(self.BIB, 'Table 2 reports this.\n', [self.tmp / 'ex'])
        self.assertEqual(list(report['missing_exhibits']), ['table-2'])
        self.assertEqual(report['unreferenced_exhibits'], [])


if __name__ == '__main__':
    unittest.main()
