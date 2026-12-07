import sys
import tempfile
import unittest
from unittest.mock import patch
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
    def test_resolve_reuses_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'sample.txt'
            file.write_text('Fees fell. Orders rose.\n\nCosts rose.\n')
            cache = {}
            with patch.object(exemplar_pages, 'lines', wraps=exemplar_pages.lines) as extract:
                for _ in range(100):
                    self.assertEqual(exemplar_pages.resolve('sample.txt all ¶1.1', [file.parent], cache),
                                     'Fees fell.')
                self.assertEqual(extract.call_count, 1)

    def test_resolve_reuses_units_per_part(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'sample.txt'
            file.write_text('Fees fell. Orders rose.\n\nCosts rose.\n')
            cache = {}
            with patch.object(exemplar_pages, 'units_of', wraps=exemplar_pages.units_of) as units, \
                 patch.object(exemplar_pages, 'paragraphs', wraps=exemplar_pages.paragraphs) as paragraphs:
                for _ in range(100):
                    self.assertEqual(exemplar_pages.resolve('sample.txt all ¶1.2', [file.parent], cache),
                                     'Orders rose.')
                self.assertEqual(units.call_count, 1)
                self.assertEqual(paragraphs.call_count, 1)
                self.assertEqual(exemplar_pages.resolve('sample.txt page 1 ¶1.1', [file.parent], cache),
                                 'Fees fell.')
                self.assertEqual(units.call_count, 2)

    def test_resolve_longest_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'sample.txt').write_text('Wrong result.')
            (folder / 'sample.txt name.txt').write_text('Fees fell. Orders rose.')
            self.assertEqual(exemplar_pages.resolve('sample.txt name.txt all ¶1.1', [folder]), 'Fees fell.')
            self.assertEqual(exemplar_pages.resolve('sample.txt all ¶1.1', [folder]), 'Wrong result.')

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
            # A heading as `map` prints it names its section; a malformed part lists the forms.
            heading = next(line.split('\t')[1] for line in parts if 'Background' in line)
            self.assertIn('circuits', text(heading))
            with self.assertRaisesRegex(ValueError, 'PART is abstract'):
                exemplar_pages.span(rows, 'figure one')
            record = Path(tmp) / 'work' / 'memo-imitation.tsv'
            record.parent.mkdir()
            self.assertIn('copy it to', exemplar_pages.unsaved(record, pdf))
            (record.parent / 'exemplars').mkdir()
            (record.parent / 'exemplars' / 'akey.pdf').write_bytes(pdf.read_bytes())
            self.assertEqual(exemplar_pages.unsaved(record, pdf), '')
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

    def test_prune_drops_rows_of_cut_units(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft, record = Path(tmp) / 'memo.md', Path(tmp) / 'memo-imitation.tsv'
            draft.write_text('# Outlook\n\nFees fell. Orders rose.\n', encoding='utf-8')
            head = '\t'.join(exemplar_pages.RECORD_COLUMNS)
            rows = [('section', 'memo.md section 1', 'Outlook'), ('sentence', 'memo.md sentence 1', 'Fees fell.'),
                    ('sentence', 'memo.md sentence 2', 'Costs rose.'), ('sentence', 'memo.md sentence 3', 'Orders rose.')]
            record.write_text('\n'.join([head, *('\t'.join((*row, 'a ¶1; b ¶1', 'x‖y', '')) for row in rows)]) + '\n',
                              encoding='utf-8')
            self.assertEqual(exemplar_pages.main(['prune', str(record), '--document', str(draft)]), 0)
            kept = [row['draft_text'] for row in exemplar_pages.read_rows(record)]
            self.assertEqual(kept, ['Outlook', 'Fees fell.', 'Orders rose.'])

    def test_every_unit_of_the_draft_needs_its_row(self):
        markdown = '# Abstract\n\nFees fell. Orders rose.\n\n- Restaurants paid less.\n- Couriers earned more.\n\n| a | b |\n'
        units = exemplar_pages.draft_units(markdown, '.md')
        self.assertEqual({k: len(v) for k, v in units.items()}, {'section': 1, 'paragraph': 3, 'sentence': 4})
        slides = ('\\begin{document}\n\\begin{frame}{雇用は横ばいだった}\n\\begin{itemize}\n\\item 被保険者数は前年と同じ。\n'
                  '\\item 事業所数は増えた。\n\\end{itemize}\n\\end{frame}\n')
        units = exemplar_pages.draft_units(slides, '.tex')
        self.assertEqual(units['section'], ['雇用は横ばいだった'])
        plain = exemplar_pages.draft_units('\\begin{frame}[plain,b]\n\\frametitle{結論}\n便数で払う。\n\\end{frame}\n', '.tex')
        self.assertEqual(plain['paragraph'], ['便数で払う。'])
        self.assertEqual(units['sentence'], ['被保険者数は前年と同じ。', '事業所数は増えた。'])
        paper = ('\\begin{document}\\title{T}\\begin{abstract}Fees fell by 4\\%.\\end{abstract}\n\n'
                 '\\section{Data}\nWe use records \\citep{a}.\n\\begin{table}x\\end{table}\n')
        units = exemplar_pages.draft_units(paper, '.tex')
        self.assertEqual(units['section'], ['Abstract', 'Data'])
        display = '\\section{Model}\nThe cost is\n\\begin{equation}c = a + b\\end{equation}\nwhere a is the fare.\n'
        self.assertEqual(len(exemplar_pages.draft_units(display, '.tex')['paragraph']), 1)
        axis = [(1, exemplar_pages.BREAK), (1, '2009m1 2009m3 2009m5 2009m7 2010m1 2010m3 2010m5 2010m7 Panel A.'),
                (1, exemplar_pages.BREAK), (1, 'Deaths rose after the reformulation of the pill in 2010.')]
        self.assertEqual([t for _, t in exemplar_pages.paragraphs(axis)], ['Deaths rose after the reformulation of the pill in 2010.'])
        self.assertEqual(exemplar_pages.key(units['sentence'][0]), exemplar_pages.key('Fees fell by 5%.'))

    def test_slide_pages_keep_short_lines_and_join_wrapped_items(self):
        B = exemplar_pages.BREAK
        rows = [(4, B), (4, '理論的な枠組み'), (4, B), (4, '•'), (4, B), (4, '買い手独占では雇用量を抑えて'),
                (4, B), (4, '賃金を低く設定する'), (4, B), (4, '–'), (4, B), (4, '効率賃金'), (4, B), (4, '4')]
        self.assertEqual([t for _, t in exemplar_pages.units_of(rows, 'page 4')],
                         ['理論的な枠組み', '買い手独占では雇用量を抑えて賃金を低く設定する', '効率賃金'])

    def test_trace_copies_the_exemplar_units_and_check_resolves_them(self):
        import contextlib, io
        def run(*argv):
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                exemplar_pages.main([str(a) for a in argv])
            return printed.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            record = Path(tmp) / 'imitation.tsv'
            run('record', record)
            self.assertEqual(record.read_text().split('\n')[0].split('\t'), list(exemplar_pages.RECORD_COLUMNS))
            pdf, note = Path(tmp) / 'akey.pdf', Path(tmp) / 'sample name.txt'
            paper(pdf)
            note.write_text('Fees fell after the cap. Orders rose.\n')
            refs = ['akey.pdf abstract ¶1.1', 'sample name.txt all ¶1.1']
            self.assertIn('print abstract of akey.pdf', exemplar_pages.trace(record, 'sentence', 'x', 'Fees fell.', refs)[0])
            run('open', 'abstract', pdf, '--sentences', '--record', record)
            run('open', 'all', note, '--sentences', '--record', record)
            self.assertIn('has 1 paragraphs', exemplar_pages.trace(
                record, 'sentence', 'x', 'Fees fell.', ['akey.pdf abstract ¶2', 'sample name.txt all ¶1'])[0])
            self.assertEqual(exemplar_pages.trace(record, 'sentence', 'Abstract s1', 'Fees fell.', refs, 'result first'), [])
            row = record.read_text().splitlines()[1].split('\t')
            self.assertTrue(row[4].startswith('We study how a court decision'))
            self.assertIn('‖ Fees fell after the cap.', row[4])
            problems = exemplar_pages.record_problems(record)
            self.assertTrue(any('akey.pdf: pages 1-3 unread' in p for p in problems), problems)
            self.assertTrue(any('1 of 1 rows unread beside' in p for p in problems), problems)
            self.assertIn('pp. 1–2 of 3', run('read', pdf, '--record', record, '--pages', '1-2'))
            self.assertTrue(any('akey.pdf: pages 3-3 unread' in p for p in exemplar_pages.record_problems(record)))
            run('read', pdf, note, '--record', record)
            printed = run('beside', record, '--unit', 'sentence')
            self.assertIn('DRAFT     Fees fell.', printed)
            self.assertIn('EXEMPLAR  [sample name.txt all ¶1.1] Fees fell after the cap.', printed)
            self.assertEqual(exemplar_pages.record_problems(record), [])
            self.assertEqual(exemplar_pages.trace(record, 'sentence', 'Abstract s1', 'Fees dropped.', refs), [])
            self.assertEqual(len(exemplar_pages.read_rows(record)), 1)
            self.assertTrue(any('rows unread beside' in p for p in exemplar_pages.record_problems(record)))
            record.write_text(record.read_text().replace('We study how a court decision', 'Invented prose names zebras, violins and glaciers'))
            self.assertIn('no text of the units named', exemplar_pages.record_problems(record)[0])

    def test_library_documents_need_no_file(self):
        import contextlib, io, os, sqlite3
        from unittest import mock
        def run(*argv):
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                status = exemplar_pages.main([str(a) for a in argv])
            return status, printed.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / 'library.sqlite'
            db = sqlite3.connect(library)
            db.executescript('''
                create table docs(id text primary key, name text, path text, lang text, kind text, units integer,
                                  genre text not null default '');
                create table units(doc text, seq integer, lang text, kind text, function text, section text,
                                   page integer, text text);
                create table blocks(doc text, page integer, seq integer, kind text, text text, bbox text, spans text,
                                    column_no integer, primary key(doc, page, seq));
                create table layouts(doc text, page integer, layout text, image text, primary key(doc, page));''')
            # A paper whose PDF is gone, kept as text blocks, and a column kept as paragraphs only; both names
            # carry a space, so a REF names them by ID.
            db.execute("insert into docs values ('aa11bb22cc33', 'The Limits.pdf', '/gone/The Limits.pdf', 'en', 'prose', 4, '')")
            db.execute("insert into docs values ('dd44ee55ff66', 'コラム 最低賃金.txt', '/gone/コラム 最低賃金.txt', 'ja', 'prose', 2, '')")
            blocks = [(1, 'heading', 'The Limits of Liability'), (1, 'body', ABSTRACT),
                      (1, 'figure', '2009m1 2009m3 2009m5'), (1, 'figure', ''),
                      (1, 'body', 'Limited liability is a defining feature of corporations. Figure 1 shows the states.'),
                      (2, 'heading', 'I. Background'), (2, 'body', 'The decision applied in some circuits.'),
                      (2, 'caption', 'Figure 1. Treatment and control states'),
                      (3, 'heading', 'II. Conclusion'), (3, 'body', 'Liability shapes pollution.')]
            db.executemany("insert into blocks values ('aa11bb22cc33', ?, ?, ?, ?, '', '', 0)",
                           [(page, seq, kind, text) for seq, (page, kind, text) in enumerate(blocks)])
            db.executemany("insert into units values ('dd44ee55ff66', ?, 'ja', 'prose', null, '', 1, ?)",
                           [(0, '最低賃金は上昇を続けている。平均は737円に上がった。'), (1, '引き上げは10代の雇用を減らす。')])
            image = Path(tmp) / 'page-0001.png'
            image.write_bytes(b'png')
            db.execute("insert into layouts values ('aa11bb22cc33', 1, '{}', ?)", (str(image),))
            db.commit()
            db.close()
            record = Path(tmp) / 'work' / 'imitation.tsv'
            with mock.patch.dict(os.environ, {'ERS_EXEMPLARS': str(library)}):
                exemplar_pages.stored_document.cache_clear()
                status, printed = run('read', 'aa11bb22cc33', '--record', record)
                self.assertEqual(status, 0)
                self.assertIn('===== aa11bb22cc33 (The Limits.pdf) pp. 1–3 of 3', printed)
                self.assertIn('5 to 9 percent', printed)
                self.assertNotIn('2009m1', printed)
                self.assertIn('I. Background', run('map', 'aa11bb22cc33')[1])
                status, printed = run('open', 'abstract', 'aa11bb22cc33', '--sentences', '--record', record,
                                      '--render', Path(tmp) / 'pages')
                self.assertIn('[aa11bb22cc33 abstract ¶1.1] (p. 1) We study how a court decision', printed)
                self.assertTrue((Path(tmp) / 'pages' / 'aa11bb22cc33-p1.png').is_file())
                # the name or the recorded path finds the same document, logged under its ID
                run('read', 'コラム 最低賃金.txt', '--record', record)
                status, printed = run('open', 'all', '/gone/コラム 最低賃金.txt', '--sentences', '--record', record)
                self.assertIn('[dd44ee55ff66 all ¶1.1] (p. 1) 最低賃金は上昇を続けている。', printed)
                refs = ['aa11bb22cc33 abstract ¶1.1', 'dd44ee55ff66 all ¶1.1']
                self.assertEqual(exemplar_pages.trace(record, 'sentence', 'Abstract s1', '最低賃金は上がった。', refs), [])
                self.assertIn('‖ 最低賃金は上昇を続けている。', record.read_text().splitlines()[1])
                run('beside', record)
                self.assertEqual(exemplar_pages.record_problems(record), [])
                status, printed = run('read', 'nosuch.pdf', '--record', record)
                self.assertEqual(status, 2)
                self.assertIn('nosuch.pdf: no such file and no library document', printed)
                self.assertIn('library document by the ID', exemplar_pages.trace(
                    record, 'sentence', 'x', 'y', ['nosuch.pdf all ¶1.1', 'dd44ee55ff66 all ¶1.1'])[0])
            exemplar_pages.stored_document.cache_clear()

    def test_library_file_follows_exemplars_library_path(self):
        import importlib.util, os
        from unittest import mock
        script = Path(__file__).resolve().parents[2] / 'skills/econ-writing/scripts/exemplars.py'
        spec = importlib.util.spec_from_file_location('exemplars_for_path', script)
        exemplars = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(exemplars)
        for env in ({'ERS_EXEMPLARS': '/x/lib.sqlite'}, {'XDG_DATA_HOME': '/y'}, {}):
            with mock.patch.dict(os.environ, env, clear=False):
                for key in {'ERS_EXEMPLARS', 'XDG_DATA_HOME', 'LOCALAPPDATA'} - set(env):
                    os.environ.pop(key, None)
                self.assertEqual(exemplar_pages.library_file(), exemplars.library_path())


if __name__ == '__main__':
    unittest.main()
