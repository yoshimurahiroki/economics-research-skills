"""End-to-end static projection: synthetic economics candidates, acquisitions and claims."""
import csv
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest

from test_literature_extracts import LiteratureFixture, SCRIPTS, sha, landscape, sources
from test_literature_digest import digest_spec


class LiteratureReportTest(LiteratureFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.events = []
        docs = {row['id']: row for row in self.case['documents']}
        for row in self.case['searches']:
            hits = [{'study_id': docs[key]['study_id'], 'edition_id': key, 'candidate_id': 'candidate-' + key,
                     'venue_id': docs[key]['medium'], 'language': docs[key]['language'], 'title': docs[key]['title'],
                     'url': 'https://example.org/' + key,
                     **({'excluded_reason': 'different control group'} if key == 'journal-2025' else {})} for key in row['hits']]
            self.events.append(landscape.make_search_event(task_id='synthetic-wages', issue_id=self.case['issue_id'],
                round=1, actor='fixture-retriever', response_hash='a'*64, time='2026-11-26T00:00:00+00:00',
                **dict(row, hits=hits)))
        self.fetches = deepcopy(self.case['fetches'])
        self.spec = {'extracts': self.extract_spec, 'digest': digest_spec(), 'stop_reason': 'Synthetic contrast fixes the identifying comparison.'}

    def report(self, output=None, spec=None):
        return sources.literature_report(self.record_path, self.digest, self.spec if spec is None else spec,
            self.events, self.fetches, output or self.root / 'report')

    def test_all_hits_unique_edition_counts_and_attempts(self):
        result = sources.project_literature_search(self.record, self.events, self.fetches)
        self.assertEqual([r['hit_count'] for r in result['queries']], [3, 1, 1, 0, 0])
        self.assertEqual(len([p for p in result['candidates'] if p['hit']]), 5)
        self.assertEqual(len(result['fetches']), 5)
        rows = {(r['medium'], r['language']): r for r in result['medium_language_counts']}
        dp = rows['university-dp', 'en']
        self.assertEqual({k: dp[k] for k in ('hit', 'unique_studies', 'candidates', 'fetched', 'read', 'adopted', 'failed', 'not_fetched', 'index_fetched')},
                         {'hit': 3, 'unique_studies': 2, 'candidates': 2, 'fetched': 1, 'read': 1, 'adopted': 1, 'failed': 2, 'not_fetched': 1, 'index_fetched': 1})
        self.assertEqual(rows['journal', 'en']['adopted'], 0)
        self.assertEqual(rows['official-statistics', 'ja']['adopted'], 1)
        self.assertEqual(rows['search-external','und']['hit'], 0)
        self.assertEqual(rows['search-external','und']['failed'], 1)
        missing, = [r for r in result['candidates'] if r['edition_id'] == 'index-only']
        self.assertEqual(missing['state'], 'failed')
        self.assertTrue(missing['index_fetched'])
        self.assertFalse(missing['fetched'])
        published, = [r for r in result['candidates'] if r['edition_id'] == 'journal-2025']
        self.assertEqual(published['excluded_reason'], 'different control group')
        self.assertIn('fetch-dp-first', [r['fetch_id'] for r in result['candidates'][0]['attempts']])
        self.assertIn('fetch-outside', [r['fetch_id'] for r in result['unmatched_fetches']])

    def test_report_cli_static_files_and_replay(self):
        ledger = self.root / 'ledger'
        landscape.append_search_events(ledger, self.events)
        for row in self.fetches: sources.append_fetch_event(ledger, row)
        specification = self.root / 'spec.json'
        specification.write_text(json.dumps(self.spec, ensure_ascii=False), encoding='utf-8')
        output = self.root / 'report'
        cmd = [sys.executable, str(SCRIPTS / 'research_sources.py'), 'report', '--record', str(self.record_path),
               '--sha256', self.digest, '--spec', str(specification), '--event-dir', str(ledger), '--output', str(output)]
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        summary = json.loads(result.stdout)
        expected = {'evidence-extracts.json', 'evidence-extracts.md', 'evidence-extracts.csv', 'literature-digest.json',
                    'literature-digest.md', 'literature-digest.csv', 'search-appendix.json', 'search-appendix.md',
                    'search-counts.csv', 'search-candidates.csv', 'search-queries.csv', 'search-fetches.csv', 'ranked.md', 'literature-handoff.md'}
        self.assertEqual(set(summary['files']), expected)
        before = {p.name: p.read_bytes() for p in output.iterdir()}
        self.assertEqual(summary['record_sha256'], self.digest)
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        self.assertEqual(before, {p.name: p.read_bytes() for p in output.iterdir()})
        self.assertEqual(sha(self.record_path.read_bytes()), self.digest)
        result = json.loads(before['evidence-extracts.json'])
        self.assertEqual(result, self.extracts())
        digest = json.loads(before['literature-digest.json'])
        self.assertEqual(digest['record_sha256'], result['record_sha256'])
        self.assertIn('−2.6 percentage points', before['evidence-extracts.md'].decode())
        self.assertIn('+2.6 percentage points', before['evidence-extracts.md'].decode())
        self.assertIn('Translation (not authenticated; ar, rtl', before['evidence-extracts.md'].decode())
        self.assertIn('researcher\\_inference', before['literature-digest.md'].decode())
        self.assertIn('national causal estimate', before['search-appendix.md'].decode())
        self.assertIn('access\\_denied', before['literature-handoff.md'].decode())
        self.assertIn('Synthetic contrast fixes', before['literature-handoff.md'].decode())
        count_rows = list(csv.DictReader(io.StringIO(before['search-counts.csv'].decode())))
        self.assertEqual(sum(int(r['hit']) for r in count_rows), 5)
        evidence = list(csv.DictReader(io.StringIO(before['evidence-extracts.csv'].decode())))
        self.assertEqual(evidence[0]['quote_sha256'], sha(evidence[0]['quote'].encode()))
        self.assertEqual(json.loads(evidence[0]['translations'])[0]['language'], 'ar')

    def test_invalid_projection_does_not_write_and_original_not_overwritten(self):
        output = self.root / 'report'
        spec = deepcopy(self.spec)
        spec['extracts'][0]['fragments'][0]['quote'] = 'wrong'
        with self.assertRaises(ValueError): self.report(output, spec)
        self.assertFalse(output.exists())
        with self.assertRaises(ValueError): self.report(self.record_path.parent)
        self.assertEqual(sha(self.record_path.read_bytes()), self.digest)
        output.mkdir()
        (output / 'evidence-extracts.md').symlink_to(self.record_path)
        with self.assertRaises(ValueError): self.report(output)
        self.assertEqual(sha(self.record_path.read_bytes()), self.digest)

    def test_unadopted_editions_and_search_external_acquisition(self):
        result = sources.project_literature_search(self.record, [], [])
        self.assertEqual(len(result['candidates']), 4)
        self.assertEqual(sum(row['hit'] for row in result['candidates']), 0)
        stats, = [r for r in result['candidates'] if r['edition_id'] == 'stats-2024']
        self.assertTrue(stats['adopted'])
        result = sources.project_literature_search(self.record, self.events, self.fetches + [
            {'fetch_id': 'outside-success', 'edition_id': 'external-edition', 'study_id': 'new-study', 'status': 'ok', 'purpose': 'source'}])
        external, = [r for r in result['candidates'] if r['edition_id'] == 'external-edition']
        self.assertTrue(external['fetched'])
        self.assertFalse(external['read'])
        self.assertFalse(external['adopted'])

    def test_provisional_doi_join_and_shared_doi_does_not_choose_version(self):
        record = deepcopy(self.record)
        doc = record['documents'][0]
        doc['metadata']['doi'] = '10.1234/synthetic-wages'
        doc['paper_id'] = '10.1234/synthetic-wages'
        hit = {'study_id': doc['paper_id'], 'edition_id': 'doi:' + doc['paper_id'],
               'doi': doc['paper_id'], 'identity_status': 'identifier_candidate', 'candidate_id': 'doi-candidate'}
        event = landscape.make_search_event(task_id='T', issue_id='I', route_id='crossref', round=1,
            query='synthetic wage floor estimate', actor='retriever', status='found', hits=[hit], response_hash='a'*64)
        result = sources.project_literature_search(record, [event], [])
        candidate = result['candidates'][0]
        self.assertEqual(candidate['document_id'], 'dp-2024')
        self.assertTrue(candidate['adopted'])
        self.assertEqual(candidate['search_hit']['edition_id'], hit['edition_id'])
        record['documents'][1]['metadata']['doi'] = doc['metadata']['doi']
        record['documents'][1]['paper_id'] = doc['paper_id']
        result = sources.project_literature_search(record, [event], [])
        self.assertIsNone(result['candidates'][0]['document_id'])
        self.assertFalse(result['candidates'][0]['adopted'])
        self.assertEqual(len([r for r in result['candidates'] if r['study_id'] == doc['paper_id']]), 3)
