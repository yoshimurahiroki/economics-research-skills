"""Number density of paper prose: counts reported numbers per paragraph."""
import tempfile
import unittest
from pathlib import Path

from harness import number_density as nd


class NumberDensityTests(unittest.TestCase):
    def test_counts_estimates_and_skips_references_years_and_citations(self):
        para = ('In 2022 the ruling raised days by 207.9 (Table 4, Section 5.3), '
                'claims by 4.09 percent and length by 0.041 days, as equation (4) '
                'predicts (Akey and Appel 2021; 78 F.4th 595; 21 U.S.C. §841) at 0.75 per 10,000.')
        self.assertEqual(nd.count_numbers(para), ['207.9', '4.09 percent', '0.041', '0.75'])

    def test_skips_tables_headings_and_display_math(self):
        text = ('## 5. Results\n\n| a | 1 | 2 | 3 | 4 | 5 |\n\n$$x = 1 + 2 + 3 + 4 + 5$$\n\n'
                'Claims rose by 4.1 percent and length by 0.2 percent.\n')
        paras = list(nd.paragraphs(text))
        self.assertEqual(len(paras), 1)
        self.assertEqual(len(nd.count_numbers(paras[0][1])), 2)

    def test_flags_dense_paragraph_with_line_and_limits_by_file_role(self):
        dense = 'Days rose by 1.2, 4.6 and 8.1 percent, claims by 7.79 and length by 0.041.\n'
        with tempfile.TemporaryDirectory() as tmp:
            body = Path(tmp, '05-results.md'); body.write_text('Intro line.\n\n' + dense)
            abstract = Path(tmp, '00-abstract.md'); abstract.write_text(dense)
            self.assertEqual([(l, n) for l, n, _ in nd.check(body, 4)], [(3, 5)])
            self.assertEqual(nd.main([str(abstract)]), 0)
            self.assertEqual(nd.main([str(body)]), 1)


if __name__ == '__main__':
    unittest.main()
