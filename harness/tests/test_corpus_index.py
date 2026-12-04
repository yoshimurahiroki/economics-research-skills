"""Cross-research full-text retrieval reuses canonical literature extractions."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACKAGE / 'skills/econ-literature/scripts'))
import research_search as search
import research_sources as sources


PDF = b'%PDF-1.7\nconstructed paper for a cross-research search fixture'
BODY = 'The treatment increases employment in the treated prefectures.'
APPENDIX = 'Appendix B\nTable B2:  coefficient  −0.7\nFootnote: clustered standard errors.'
JATS = '''<article><front><article-meta><title-group><article-title>Wage policies</article-title>
</title-group></article-meta></front><body><sec id="main"><title>Results</title>
<p>Local firms adjust hours and employment following a wage floor change.</p></sec></body>
<back><sec id="app"><title>Appendix</title><table-wrap id="tab"><caption><p>Supplementary estimates</p></caption>
<table><tr><td>−2.6</td><td>0.7</td></tr></table></table-wrap>
<fn id="fn"><p>Inference clusters by municipality. 地域別の比較。</p></fn></sec></back></article>'''


class CorpusIndexTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.index_path = self.root / 'corpus.sqlite'

    def original(self, name, raw):
        path = self.root / name
        path.write_bytes(raw)
        return path

    def corpus(self, name, path, ident, *, index=None, version='WP', propositions=None):
        doc = {'id': ident, 'path': str(path), 'format': 'pdf', 'version': version}
        if propositions is not None:
            doc['propositions'] = propositions
        spec = {'query': 'employment', 'documents': [doc], 'limit': 10}
        directory = self.root / name
        kwargs = {} if index is None else {'index': index}
        record = search.corpus(sources, spec, directory, **kwargs)
        return record['documents'][0], directory / 'source_record.json'

    def assert_range(self, hit, page_text):
        self.assertGreater(hit['end'], hit['start'])
        self.assertEqual(hit['text'], page_text[hit['start']:hit['end']])

    def test_registered_corpora_share_extraction_and_keep_source_ids(self):
        first = self.original('paper.pdf', PDF)
        second = self.original('copy.pdf', PDF)
        pages = [search.page_text(1, BODY, 'pdftotext'), search.page_text(2, APPENDIX, 'pdftotext')]
        claim = {'id': 'effect', 'kind': 'result', 'claim': 'Regional adjustment mechanism',
                 'attribution': {'actor': 'fixture', 'role': 'researcher'},
                 'evidence': [{'page': 1, 'start': 0, 'end': len(BODY)}]}
        with patch.object(search, 'pdf_pages', side_effect=lambda *a, **k: (deepcopy(pages), [], {})):
            old, record_a = self.corpus('research-a', first, 'paper-a', propositions=[claim])
            with search.CorpusIndex(self.index_path) as index, patch.object(
                    search, 'extract_source', wraps=search.extract_source) as extract:
                index.register_corpus(record_a, hashlib.sha256(record_a.read_bytes()).hexdigest(),
                                      research_id='research-a')
                new, record_b = self.corpus('research-b', second, 'paper-b', index=index, version='published')
                with patch.dict(os.environ, {'ERS_CORPUS_INDEX': str(self.index_path)}):
                    self.corpus('research-c', second, 'paper-c', version='published')
                index.register_corpus(record_b, research_id='research-b')
                self.assertEqual(extract.call_count, 0)
                self.assertEqual([p['text_sha256'] for p in new['pages']], [p['text_sha256'] for p in old['pages']])

                hits = index.search(['clustered', 'coefficient'], research_ids=['research-b'])
                hit = next(h for h in hits if h['page'] == 2 and h['document_id'] == 'paper-b')
                self.assert_range(hit, APPENDIX)
                self.assertTrue({'clustered', 'coefficient'} <= set(hit['matched_queries']))
                all_hits = index.search(['clustered'])
                aliases = {a['document_id'] for h in all_hits for a in h['sources']}
                self.assertTrue({'paper-a', 'paper-b'} <= aliases)
                hit = next(h for h in index.search(['Regional adjustment mechanism'], research_ids=['research-a'])
                           if h['document_id'] == 'paper-a')
                self.assert_range(hit, BODY)
                self.assertIn('paper-a:effect', hit['proposition_ids'])

                # File intake can reuse the corpus extraction. A changed body or extraction setting is a new extraction.
                index.register_file(second, document_id='holdings', research_id='research-c')
                self.assertEqual(extract.call_count, 0)
                index.register_file(second, document_id='holdings', research_id='research-c')
                self.assertEqual(extract.call_count, 0)
                changed = self.original('new.pdf', PDF + b' new version')
                index.register_file(changed, document_id='new-version', research_id='research-c')
                self.assertEqual(extract.call_count, 1)
                index.register_file(first, document_id='other-settings', research_id='research-c',
                                    options={'max_pages': 10})
                self.assertEqual(extract.call_count, 2)

        # The index persists across independent research sessions.
        with search.CorpusIndex(self.index_path) as index:
            self.assertTrue(index.search(['coefficient'], research_ids=['research-b']))

    def test_partial_pages_are_reused_for_search(self):
        path = self.original('partial.pdf', PDF)
        pages = [search.page_text(1, BODY, 'pdftotext'),
                 search.page_text(2, '', 'ocr', complete=False, needs_review=True)]
        receipts = [{'processor': 'exemplars.extract_pdf', 'status': 'error'}]
        with search.CorpusIndex(self.index_path) as index, patch.object(
                search, 'pdf_pages', return_value=(pages, receipts, {})) as extract:
            self.assertEqual(index.register_file(path, research_id='first')['extracted'], 1)
            self.assertEqual(index.register_file(path, research_id='second')['reused'], 1)
            self.assertEqual(extract.call_count, 1)
            hit = index.search('employment', research_ids=['second'])[0]
            self.assert_range(hit, BODY)
            self.assertEqual(hit['page'], 1)

    def test_structured_appendix_tables_and_footnotes(self):
        path = self.original('appendix.xml', JATS.encode())
        page_text = search.extract_source(path.read_bytes(), 'xml')['pages'][0]['text']
        with search.CorpusIndex(self.index_path) as index:
            result = index.register_file(path, document_id='xml-paper', research_id='replication')
            self.assertEqual(result['extracted'], 1)
            for query, kind in [('−2.6', 'table'), ('municipality', 'footnote'), ('地域', 'footnote')]:
                with self.subTest(query=query):
                    hit = index.search([query], research_ids=['replication'])[0]
                    self.assertEqual((hit['document_id'], hit['page']), ('xml-paper', 1))
                    self.assertIn(query, hit['text'])
                    self.assert_range(hit, page_text)
                    self.assertIn(kind, {loc['kind'] for loc in hit['locators']})
            self.assertEqual(index.search(['municipality'], research_ids=['another-study']), [])
            repeated = index.register_file(path, document_id='xml-paper', research_id='replication')
            self.assertEqual(repeated['extracted'], 0)

    def test_curated_holding_and_corpus_search_cli(self):
        path = self.original('study.txt', BODY.encode())
        corpus_dir = self.root / 'first-study'
        spec = {'query': 'employment', 'limit': 10,
                'documents': [{'id': 'prior-paper', 'path': str(path), 'format': 'text'}]}
        search.corpus(sources, spec, corpus_dir)
        config = {'corpus_index': {'files': [{'path': 'study.txt', 'research_id': 'holdings',
                                              'document_id': 'owned-copy'}]},
                  'literature_audit': [{'research_id': 'first-study',
                                        'source_records': ['first-study/source_record.json']}]}
        self.original('curation.json', json.dumps(config).encode())

        def cli(operation, *args):
            completed = subprocess.run([sys.executable, str(PACKAGE / 'harness/research_curation.py'),
                                        operation, '--root', str(self.root), *args],
                                       capture_output=True, text=True, check=True)
            return json.loads(completed.stdout)

        built = cli('corpus-index')
        self.assertEqual((built['corpus_records'], built['files']), (1, 1))
        self.assertEqual(built['counts'].get('extracted', 0), 0)
        hits = cli('corpus-search', '--query', 'employment', '--research-id', 'first-study')['matches']
        self.assertEqual(hits[0]['document_id'], 'prior-paper')
        self.assert_range(hits[0], BODY)

    def test_retained_versions_and_unlocated_sources_are_not_current_evidence(self):
        path = self.original('old.txt', b'The obsoleteword estimate appears only in the first version.')
        config = {'corpus_index': {'path': 'index.sqlite', 'files': [{'path': str(path), 'research_id': 'holdings'}]}}
        sys.path.insert(0, str(PACKAGE / 'harness'))
        import research_curation as curation
        curation.build_corpus_index(self.root, config)
        found = curation.search_corpus_index(self.root, config, ['obsoleteword'])['matches']
        self.assertEqual([(h['status'], h['evidence_allowed']) for h in found], [('current', True)])
        # The configuration drops the source and the file is deleted: a retained version, not the current target.
        config['corpus_index']['files'] = []
        path.unlink()
        curation.build_corpus_index(self.root, config)
        self.assertEqual(curation.search_corpus_index(self.root, config, ['obsoleteword'])['matches'], [])
        kept = curation.search_corpus_index(self.root, config, ['obsoleteword'], include_retained=True)['matches']
        self.assertEqual([(h['status'], h['evidence_allowed']) for h in kept], [('retained', False)])
        # Without a project scope the original's location decides: a missing file is not a current hit.
        with search.CorpusIndex(self.root / 'index.sqlite') as index:
            self.assertEqual(index.search(['obsoleteword']), [])
            hit, = index.search(['obsoleteword'], include_retained=True)
        self.assertEqual((hit['status'], hit['evidence_allowed']), ('unavailable', False))

    def test_current_alias_represents_a_text_shared_with_a_retained_alias(self):
        body = b'The sharedword estimate appears in both registered versions.'
        old, new = self.original('a-old.txt', body), self.original('b-new.txt', body)
        config = {'corpus_index': {'path': 'index.sqlite', 'files': [
            {'path': str(old), 'research_id': 'a-old'}, {'path': str(new), 'research_id': 'b-new'}]}}
        sys.path.insert(0, str(PACKAGE / 'harness'))
        import research_curation as curation
        curation.build_corpus_index(self.root, config)
        config['corpus_index']['files'] = config['corpus_index']['files'][1:]
        curation.build_corpus_index(self.root, config)
        hit, = curation.search_corpus_index(self.root, config, ['sharedword'], include_retained=True)['matches']
        by_status = {s['status']: s for s in hit['sources']}
        self.assertEqual(set(by_status), {'current', 'retained'})
        self.assertEqual((hit['status'], hit['evidence_allowed']), ('current', True))
        self.assertEqual((hit['document_id'], hit['raw_sha256']),
                         (by_status['current']['document_id'], by_status['current']['raw_sha256']))
        self.assertEqual(hit['sources'][0]['status'], 'current')

    def test_removed_changed_and_missing_originals_leave_the_current_hits(self):
        sys.path.insert(0, str(PACKAGE / 'harness'))
        import research_curation as curation
        kept = self.original('kept.txt', b'The keptword estimate stays in the current holdings.')
        gone = self.original('gone.txt', b'The goneword estimate was indexed before the file was deleted.')
        edited = self.original('edited.txt', b'The editword estimate was indexed before the file changed.')
        config = {'corpus_index': {'path': 'index.sqlite', 'files': [
            {'path': str(path), 'research_id': 'holdings'} for path in (kept, gone, edited)]}}
        curation.build_corpus_index(self.root, config)
        words = ['keptword', 'goneword', 'editword']

        def found(include_retained=False):
            return {word: [(h['status'], h['evidence_allowed']) for h in curation.search_corpus_index(
                self.root, config, [word], include_retained=include_retained)['matches']] for word in words}
        self.assertEqual(found(), {word: [('current', True)] for word in words})
        # The configured original is deleted and another is edited in place, before any rebuild.
        gone.unlink()
        edited.write_bytes(b'The editword estimate was replaced by a later draft.')
        self.assertEqual(found(), {'keptword': [('current', True)], 'goneword': [], 'editword': []})
        self.assertEqual(found(True)['goneword'], [('unavailable', False)])
        # A rebuild skips the missing original, reports it and keeps the past registration as retained.
        built = curation.build_corpus_index(self.root, config)
        self.assertEqual(built['missing'], [str(gone.resolve())])
        self.assertEqual(found(), {'keptword': [('current', True)], 'goneword': [], 'editword': [('current', True)]})
        self.assertEqual(found(True)['goneword'], [('retained', False)])

    def test_query_without_a_matching_term_returns_no_candidates(self):
        path = self.original('nomatch.txt', b'Wages rose in the treated prefectures after the reform.')
        claim = {'id': 'effect', 'kind': 'result', 'claim': 'Wages rose.',
                 'attribution': {'actor': 'fixture', 'role': 'researcher'},
                 'evidence': [{'page': 1, 'start': 0, 'end': 5}]}
        doc = {'id': 'n', 'path': str(path), 'format': 'text', 'propositions': [claim]}
        for query, expected in (('wages', (1, 1)), ('zzznosuchtermzzz', (0, 0))):
            with self.subTest(query=query):
                record = search.corpus(sources, {'query': query, 'documents': [doc], 'limit': 3}, self.root / query)
                self.assertEqual((record['passage_count'], record['proposition_count']), expected)
                self.assertEqual((len(record['ranked_passages']), len(record['ranked_propositions']), record['returned']), (expected[0],) * 2 + (expected[0],))

    def test_evidence_keeps_the_unit_sign_and_range_of_a_quantity(self):
        body = 'Wrongful-discharge rules reduced state employment rates by 0.8% and shifted wages by -1.2 to 1.7%.'
        path = self.original('quantity.txt', body.encode())

        def register(start, end):
            claim = {'id': 'effect', 'kind': 'result', 'claim': 'Employment fell.',
                     'attribution': {'actor': 'fixture', 'role': 'researcher'},
                     'evidence': [{'page': 1, 'start': start, 'end': end}]}
            doc = {'id': 'q', 'path': str(path), 'format': 'text', 'propositions': [claim]}
            return search.corpus(sources, {'query': 'employment', 'documents': [doc], 'limit': 3}, self.root / f'q{start}-{end}')
        at = body.index('0.8%')
        for start, end, dropped in ((at, at + 3, '%'), (body.index('-1.2'), body.index('-1.2') + 4, ' to 1.7%'),
                                    (body.index('1.2 to'), body.index('1.7') + 3, '-')):
            with self.subTest(span=body[start:end]):
                with self.assertRaisesRegex(ValueError, 'signed quantity'):
                    register(start, end)
        record = register(at, at + 4)
        self.assertEqual(record['ranked_propositions'][0]['evidence'][0]['quote'], '0.8%')

    def test_quote_candidates_on_a_long_page_are_bounded(self):
        import time
        page = ('Table 3  employment  rate  0.8%  (1.2)  -3.4  to  5.6  percent\n' + ' ' * 400 + '7.1 ' * 40 + '\n') * 120
        path = self.original('long.txt', page.encode())
        record = search.corpus(sources, {'query': 'employment', 'limit': 3,
                                         'documents': [{'id': 'long', 'path': str(path), 'format': 'text'}]}, self.root / 'long')
        doc = record['documents'][0]
        started = time.monotonic()
        found = search.quote_candidates(doc, 1, '0.8%')['candidates']
        self.assertEqual(len(found), 120)
        self.assertEqual(found[0]['quantities'][0]['raw'], '0.8%')
        self.assertEqual(search.quote_candidates(doc, 1, '0.8')['candidates'], [])
        self.assertLess(time.monotonic() - started, 5)


if __name__ == '__main__':
    unittest.main()
