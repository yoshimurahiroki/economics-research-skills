import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import exemplar_pages  # noqa: E402

ABSTRACT = ('We study how a court decision that changed liability for subsidiaries affects pollution. '
            'Using the decision as a shock to some states, we find that stronger protection for parents '
            'raises toxic emissions by subsidiaries by 5 to 9 percent, through lower abatement investment.')


def paper(path):
    import pymupdf
    document = pymupdf.open()
    first = document.new_page()
    first.insert_textbox(pymupdf.Rect(72, 60, 540, 90), 'The Limits of Liability')
    first.insert_textbox(pymupdf.Rect(72, 100, 540, 220), ABSTRACT)
    first.insert_textbox(pymupdf.Rect(72, 240, 540, 400),
                         'Limited liability is a defining feature of corporations. Figure 1 shows the states.')
    second = document.new_page()
    second.insert_textbox(pymupdf.Rect(72, 60, 540, 80), 'I. Background')
    second.insert_textbox(pymupdf.Rect(72, 90, 540, 140), 'The decision applied in some circuits.')
    second.insert_textbox(pymupdf.Rect(72, 300, 540, 330), 'Figure 1. Treatment and control states')
    third = document.new_page()
    third.insert_textbox(pymupdf.Rect(72, 60, 540, 80), 'II. Conclusion')
    third.insert_textbox(pymupdf.Rect(72, 90, 540, 140), 'Liability shapes pollution.')
    document.save(path)


class ExemplarPagesTest(unittest.TestCase):
    def test_opens_parts_and_renders_their_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / 'akey.pdf'
            paper(pdf)
            rows = exemplar_pages.lines(pdf)
            text = lambda part: ' '.join(t for _, t in rows[slice(*exemplar_pages.span(rows, part))])
            self.assertIn('5 to 9 percent', text('abstract'))
            self.assertNotIn('defining feature', text('abstract'))
            self.assertIn('defining feature', text('introduction'))
            self.assertNotIn('circuits', text('introduction'))
            self.assertIn('Treatment and control', text('figure 1'))
            self.assertIn('circuits', text('section background'))
            self.assertIn('shapes pollution', text('conclusion'))
            self.assertIn('circuits', text('page 2'))
            self.assertNotIn('circuits', text('pages 1-1'))
            parts = exemplar_pages.part_map(pdf)
            self.assertIn('p. 2\tFigure 1. Treatment and control states', parts)
            pages = exemplar_pages.render(pdf, [2], Path(tmp) / 'pages')
            self.assertTrue(pages[0].is_file())

    def test_paragraphs_join_page_breaks_and_sentences_split_at_full_stops(self):
        rows = [(1, exemplar_pages.BREAK), (1, 'O'), (1, exemplar_pages.BREAK), (1, 'ne of the most debated rules is the'),
                (1, 'cap on fees.'), (1, exemplar_pages.BREAK), (1, '1 Press Release, City Council (2020).'),
                (2, exemplar_pages.BREAK), (2, 'We use data from Smith et al. 2020 on 4,000 restau-'),
                (2, 'rants. Fees fell by 3 percent.')]
        self.assertEqual(exemplar_pages.paragraphs(rows),
                         [(1, 'One of the most debated rules is the cap on fees.'),
                          (2, 'We use data from Smith et al. 2020 on 4,000 restaurants. Fees fell by 3 percent.')])
        self.assertEqual(exemplar_pages.sentences('We use data from Smith et al. 2020 on 4,000 restaurants. Fees fell.'),
                         ['We use data from Smith et al. 2020 on 4,000 restaurants.', 'Fees fell.'])

    def test_japanese_paragraphs_sentences_and_captions(self):
        rows = [(1, exemplar_pages.BREAK), (1, '1. はじめに'), (1, exemplar_pages.BREAK),
                (1, '本稿は最低賃金の引き上げが雇用に与えた影響を調べ'), (1, 'る。賃金の分布は上に移った。'),
                (1, exemplar_pages.BREAK), (2, '表1 県別の最低賃金と雇用'), (2, exemplar_pages.BREAK),
                (2, '表1は県別の値を示す。'), (2, exemplar_pages.BREAK), (3, '2. 制度'), (3, exemplar_pages.BREAK),
                (3, '審議会が毎年改定額を答申する。')]
        start, end = exemplar_pages.span(rows, 'introduction')
        paragraphs = exemplar_pages.paragraphs(rows[start:end])
        self.assertEqual(paragraphs[0], (1, '本稿は最低賃金の引き上げが雇用に与えた影響を調べる。賃金の分布は上に移った。'))
        self.assertEqual(exemplar_pages.sentences(paragraphs[0][1]),
                         ['本稿は最低賃金の引き上げが雇用に与えた影響を調べる。', '賃金の分布は上に移った。'])
        self.assertEqual(rows[slice(*exemplar_pages.span(rows, '表1'))][0][1], '表1 県別の最低賃金と雇用')
        self.assertIn('審議会', ' '.join(t for _, t in rows[slice(*exemplar_pages.span(rows, 'section 制度'))]))

    def test_every_unit_of_the_draft_needs_its_row(self):
        markdown = '# Abstract\n\nFees fell. Orders rose.\n\n- Restaurants paid less.\n- Couriers earned more.\n\n| a | b |\n'
        self.assertEqual(exemplar_pages.draft_units(markdown, '.md'), {'section': 1, 'paragraph': 3, 'sentence': 5})
        slides = ('\\begin{document}\n\\begin{frame}{雇用は横ばいだった}\n\\begin{itemize}\n\\item 被保険者数は前年と同じ。\n'
                  '\\item 事業所数は増えた。\n\\end{itemize}\n\\end{frame}\n')
        self.assertEqual(exemplar_pages.draft_units(slides, '.tex'), {'section': 1, 'paragraph': 2, 'sentence': 3})

    def test_record_starts_with_its_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = Path(tmp) / 'imitation.tsv'
            self.assertEqual(exemplar_pages.main(['record', str(record)]), 0)
            self.assertEqual(record.read_text().split('\n')[0].split('\t'), list(exemplar_pages.RECORD_COLUMNS))
            self.assertEqual(len(exemplar_pages.record_problems(record)), 3)
            rows = [['section', 'Introduction', 'akey.pdf p.1-6; soliman.pdf p.1-4', 'problem, setting, data, result',
                     'problem before setting', 'we study', 'In this paper', 'limited liability'],
                    ['paragraph', 'Intro ¶3', 'akey.pdf p.2 ¶3; frakes.pdf p.2 ¶4', 'setting', 'rule then timing',
                     'clarified', 'Our empirical setting uses', 'Supreme Court case'],
                    ['sentence', 'Abstract s2', 'akey.pdf p.1 ¶1.4', 'size', 'actor then change', 'leads to',
                     'we find that', 'increase']]
            record.write_text(record.read_text() + '\n'.join('\t'.join(row) for row in rows) + '\n')
            self.assertTrue(any('akey.pdf is no saved exemplar' in p for p in exemplar_pages.record_problems(record)))
            for name in ('akey.pdf', 'soliman.pdf', 'frakes.pdf'):
                (Path(tmp) / name).write_bytes(b'%PDF')
            problems = exemplar_pages.record_problems(record)
            self.assertEqual(len(problems), 1)
            self.assertIn('two or more exemplar units', problems[0])


if __name__ == '__main__':
    unittest.main()
