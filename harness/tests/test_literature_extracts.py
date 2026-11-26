"""Synthetic economics source fixture: existing corpus is the evidence owner."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/econ-literature/scripts'
sys.path.insert(0, str(SCRIPTS))
import landscape
import research_search as search
import research_sources as sources

FIXTURE = Path(__file__).resolve().parent / 'fixtures/literature_landscape/case.json'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class LiteratureFixture:
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.case = json.loads(FIXTURE.read_text(encoding='utf-8'))
        assert self.case['synthetic']
        docs = []
        for row in self.case['documents']:
            original = row['body']
            path = None
            props = []
            if original is not None:
                path = self.root / (row['id'] + '.txt')
                path.write_text(original, encoding='utf-8')
                for claim in row['claims']:
                    props.append({'id': claim['id'], 'claim': claim['claim'], 'kind': claim['kind'],
                                  'attribution': {'actor': 'Synthetic author', 'role': 'author'},
                                  'evidence': [{'page': 1, 'start': original.index(q), 'end': original.index(q) + len(q)} for q in claim['quotes']],
                                  **({'location': {'table': claim['table']}} if 'table' in claim else {})})
            doc = {'id': row['id'], 'path': str(path) if path else None, 'format': 'text' if path else 'metadata',
                   'version': row['version'], 'paper_id': row['study_id'], 'propositions': props,
                   'metadata': {'title': row['title'], 'language': row['language'], 'venue_id': row['medium'],
                                'url': 'https://example.org/' + row['id'], 'authors': ['Synthetic Author'], 'year': 2024},
                   'research_selection': {'status': row['selection'], 'reason': 'Synthetic selection: ' + row['selection'],
                                          'actor': 'fixture-author', 'authority': 'researcher'}}
            if row['read']:
                doc['reading_observations'] = [{'kind': 'ai_inspected', 'reader': 'fixture-reader', 'basis': 'synthetic original',
                                                'evidence': [{'page': 1, 'start': 0, 'end': len(original)}]}]
            docs.append(doc)
        self.record = search.corpus(sources, {'query': self.case['query'], 'documents': docs, 'limit': 10}, self.root / 'corpus')
        self.record_path = self.root / 'corpus/source_record.json'
        self.digest = sha(self.record_path.read_bytes())
        self.docs = {doc['id']: doc for doc in self.record['documents']}
        self.extract_spec = []
        for row in self.case['documents']:
            for claim in row['claims']:
                claim_id = row['id'] + ':' + claim['id']
                fragments = [self.fragment(row['id'], q, claim_id + ':' + str(i), language=row['language'],
                              **({'table': claim['table']} if 'table' in claim else {})) for i, q in enumerate(claim['quotes'])]
                self.extract_spec.append({'extract_id': claim_id, 'issue_id': self.case['issue_id'], 'claim_id': claim_id,
                                          'fragments': fragments, 'annotation': 'Synthetic decision note',
                                          'omission_judgment': 'Researcher checked the omitted context.'})
        first = self.extract_spec[0]
        first['translations'] = [{'original_passage_id': first['fragments'][0]['passage_id'], 'translator': 'fixture translator',
                                  'language': 'ar', 'text': 'ترجمة تجريبية'}]

    def fragment(self, document, quote, passage_id, *, page=1, **fields):
        doc = self.docs[document]
        text = doc['pages'][page-1]['text']
        start = text.index(quote)
        return {'passage_id': passage_id, 'document_id': document, 'version': doc['version'],
                'raw_sha256': doc['raw_sha256'], 'page': page, 'start': start, 'end': start + len(quote),
                'quote': quote, 'language': 'en', **fields}

    def extracts(self, raw=None):
        return search.evidence_extracts(self.record_path, self.digest, self.extract_spec if raw is None else raw)


class LiteratureExtractsTest(LiteratureFixture, unittest.TestCase):
    def test_legacy_passage_and_report_identity(self):
        first = self.extracts()['extracts'][0]
        p = first['fragments'][0]
        prior = search.corpus_passage(self.record_path, self.digest, 'dp-2024', 1, p['start'], p['end'])['passage']
        for key in ('document_id', 'version', 'raw_sha256', 'page', 'start', 'end', 'quote', 'quote_sha256', 'text_sha256', 'source_id'):
            self.assertEqual(prior[key], p[key])
        self.assertEqual(p['quote_sha256'], sha(p['quote'].encode()))
        self.assertEqual(p['table'], '2')
        self.assertEqual(first['translations'][0]['direction'], 'rtl')
        self.assertNotIn(first['translations'][0]['text'], first['quote'])
        self.assertIn('not-authenticated', first['translations'][0]['status'])
        self.assertEqual(first['annotation'], 'Synthetic decision note')
        self.assertEqual(len(p['context']), 2)
        self.assertIn('https://example.org/', first['bibliography']['url'])
        self.assertEqual(self.record_path.read_bytes() and sha(self.record_path.read_bytes()), self.digest)

    def test_candidate_search_nfc_whitespace_and_numeric_notation(self):
        doc = self.docs['dp-2024']
        result = search.quote_candidates(doc, 1, 'The café workers choose hours')
        p, = result['candidates']
        self.assertEqual(p['quote'], 'The café\nworkers choose hours')
        self.assertEqual(doc['pages'][0]['text'][p['start']:p['end']], p['quote'])
        for invalid in ('2.6 percentage points', '−2.6', '2.6e−3', '−2.6e', '10', '−4.0', '−1.2 percentage points', 'Y = βD'):
            with self.subTest(invalid=invalid):
                self.assertEqual(search.quote_candidates(doc, 1, invalid)['candidates'], [])
        for valid in ('−2.6 percentage points', '−2.6e−3', '10²', '−4.0 to −1.2 percentage points', r'\(Y = βD + ε\)'):
            with self.subTest(valid=valid):
                self.assertTrue(search.quote_candidates(doc, 1, valid)['candidates'])
        self.assertFalse(search.quote_candidates(doc, 1, '10^2')['candidates'])
        self.assertGreater(len(search.quote_candidates(doc, 1, 'the')['candidates']), 1)

    def test_exact_quote_and_edition_mismatch_rejected(self):
        for changed in ({'version': 'published-2025'}, {'raw_sha256': '0'*64}, {'quote': 'Employment ATT = +2.6 percentage points; standard error = 0.7 percentage points.'},
                        {'text_sha256': 'a'*64}, {'quote_sha256': 'b'*64}, {'page': 2}, {'end': None}):
            spec = deepcopy(self.extract_spec)
            spec[0]['fragments'][0].update(changed)
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.extracts(spec)
        spec = deepcopy(self.extract_spec)
        spec[0]['fragments'][0] = self.fragment('dp-2024', '2.6 percentage points', 'wrong-sign')
        with self.assertRaisesRegex(ValueError, 'signed quantity'):
            self.extracts(spec)
        spec = deepcopy(self.extract_spec)
        spec[0]['translations'][0]['original_passage_id'] = 'missing'
        with self.assertRaisesRegex(ValueError, 'translation'):
            self.extracts(spec)

    def test_omitted_fragments_order_and_context(self):
        row = next(r for r in self.extracts()['extracts'] if r['claim_id'] == 'dp-2024:scope')
        self.assertIn('[…]', row['quote'])
        omission, = row['omissions']
        self.assertEqual(omission['from'], [1, row['fragments'][0]['end']])
        self.assertEqual(omission['to'], [1, row['fragments'][1]['start']])
        for change in ('reverse', 'missing_judgment', 'overlap'):
            spec = deepcopy(self.extract_spec)
            r = next(r for r in spec if r['claim_id'] == 'dp-2024:scope')
            if change == 'reverse': r['fragments'].reverse()
            elif change == 'missing_judgment': del r['omission_judgment']
            else: r['fragments'].insert(1, deepcopy(r['fragments'][0]))
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.extracts(spec)

    def test_multiple_pages_use_original_order_and_offsets(self):
        body = b'%PDF-1.4 synthetic fixture'
        path = self.root / 'multi.pdf'
        path.write_bytes(body)
        page_texts = ['The ATT is −2.6 percentage points.', 'The estimate applies to treated prefectures.']
        pages = [search.page_text(i+1, t, 'pdftotext') for i, t in enumerate(page_texts)]
        evidence = [{'page': i+1, 'start': 0, 'end': len(t)} for i, t in enumerate(page_texts)]
        doc = {'id': 'multi', 'path': str(path), 'format': 'pdf', 'version': 'DP', 'propositions': [
            {'id': 'effect', 'kind': 'result', 'claim': page_texts[0], 'attribution': {'actor': 'fixture', 'role': 'author'}, 'evidence': evidence}]}
        with patch.object(search, 'pdf_pages', return_value=(pages, [], {})):
            record = search.corpus(sources, {'query': 'ATT', 'documents': [doc], 'limit': 10}, self.root / 'multi')
        record_path = self.root / 'multi/source_record.json'
        digest = sha(record_path.read_bytes())
        frags = [dict(e, passage_id=f'p{i}', document_id='multi', version='DP', raw_sha256=sha(body), language='en') for i, e in enumerate(evidence)]
        spec = [{'extract_id': 'x', 'issue_id': 'i', 'claim_id': 'multi:effect', 'fragments': frags, 'omission_judgment': 'Fixture review.'}]
        report = search.evidence_extracts(record_path, digest, spec)['extracts'][0]
        self.assertEqual([p['page'] for p in report['fragments']], [1, 2])
        self.assertEqual(report['quote'], ' […] '.join(page_texts))
        spec[0]['fragments'].reverse()
        with self.assertRaises(ValueError):
            search.evidence_extracts(record_path, digest, spec)

    def test_changed_original_page_and_record_rejected(self):
        path = Path(self.docs['dp-2024']['pages'][0]['text_path'])
        original = path.read_bytes()
        path.write_bytes(original + b' altered')
        with self.assertRaises(ValueError): self.extracts()
        path.write_bytes(original)
        Path(self.docs['dp-2024']['path']).write_bytes(b'changed')
        with self.assertRaises(ValueError): self.extracts()
        with self.assertRaises(ValueError): search.evidence_extracts(self.record_path, 'x'*64, self.extract_spec)

    def test_quote_candidate_cli(self):
        result = subprocess.run([sys.executable, str(SCRIPTS / 'research_sources.py'), 'quote-candidates', '--record', str(self.record_path),
                                 '--sha256', self.digest, '--document', 'dp-2024', '--page', '1', '--text', 'The café workers choose hours'],
                                check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout)['candidates'][0]['quote'], 'The café\nworkers choose hours')
