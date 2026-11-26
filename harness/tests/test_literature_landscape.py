"""Economics landscape fixtures use the existing local_corpus owner."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/econ-literature/scripts'
sys.path.insert(0, str(SCRIPTS))
import landscape
import research_search
import research_sources


class LiteratureLandscapeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.issues = ['I1', 'I2']
        docs = []
        texts = {
            'dp': 'The identifying variation is a regional minimum wage change.',
            'journal': 'The estimate is local to treated prefectures. Standard error: 0.7.',
            'jp-law': '地域別最低賃金の適用範囲は都道府県である。',
        }
        for name, body in texts.items():
            path = self.root / f'{name}.txt'
            path.write_text(body, encoding='utf-8')
            doc = {'id': name, 'path': str(path), 'format': 'text', 'version': name,
                   'paper_id': 'study-a' if name != 'jp-law' else 'law-jp',
                   'metadata': {'title': body, 'url': f'https://example.org/{name}'}}
            if name != 'dp':
                doc['reading_observations'] = [{'kind': 'ai_inspected', 'reader': 'researcher',
                    'basis': 'fixture original', 'evidence': [{'page': 1, 'start': 0, 'end': len(body)}]}]
            if name in ('dp', 'jp-law'):
                doc['research_selection'] = {'status': 'adopted', 'reason': 'fixture adoption',
                                            'actor': 'author', 'authority': 'researcher'}
            docs.append(doc)
        docs.append({'id': 'index-only', 'path': None, 'format': 'metadata', 'paper_id': 'study-b',
                     'metadata': {'title': 'Employment effects of wage floors', 'url': 'https://example.org/abstract'}})
        self.record = research_search.corpus(research_sources, {'query': 'minimum wage', 'documents': docs, 'limit': 10},
                                             self.root / 'corpus')
        self.record_path = self.root / 'corpus' / 'source_record.json'
        self.docs = {d['id']: d for d in self.record['documents']}
        self.raw_hash = hashlib.sha256(self.record_path.read_bytes()).hexdigest()
        self.map = {
            'task_id': 'T-minimum-wage', 'issue_ids': self.issues,
            'terms': [
                {'term_id': 'term-jp', 'issue_ids': ['I1'], 'original': '地域別最低賃金', 'language': 'ja',
                 'translation': 'minimum wage', 'translation_language': 'en', 'jurisdiction': 'JP', 'period': '2024',
                 'jel': ['J38'], 'aliases': [{'text': '旧地域最低賃金', 'language': 'ja', 'kind': 'old_name', 'period': '1970'}],
                 'source_locator': self.locator('jp-law')},
                {'term_id': 'term-us', 'issue_ids': ['I1'], 'original': 'minimum wage', 'language': 'en',
                 'translation': '最低賃金', 'translation_language': 'ja', 'jurisdiction': 'US', 'period': '2024',
                 'aliases': [{'text': 'wage floor', 'language': 'en', 'kind': 'synonym',
                              'source_locator': {'url': 'https://example.org/terminology'}}],
                 'source_locator': {'url': 'https://example.org/us-law'}},
            ],
            'researchers': [
                {'researcher_id': 'r1', 'issue_ids': ['I2'], 'name': 'A. Sato', 'orcid': '0000-0002-1825-0097',
                 'affiliation': 'Japanese university', 'affiliation_language': 'ja', 'representative_studies': ['study-a'],
                 'source_locator': self.locator('journal')},
                {'researcher_id': 'r2', 'issue_ids': ['I2'], 'name': 'Ａ. Sato', 'openalex_id': 'A1234',
                 'affiliation': 'US university', 'affiliation_language': 'en',
                 'source_locator': {'url': 'https://example.org/author'}},
                {'researcher_id': 'r3', 'issue_ids': ['I2'], 'name': 'A. Sato',
                 'source_locator': {'url': 'https://example.org/other-author'}},
            ],
            'venues': [self.venue('dp-venue', 'university_dp', 'en', 'JP'),
                       self.venue('journal-venue', 'journal', 'en', 'US'),
                       self.venue('law-venue', 'legislation', 'ja', 'JP'),
                       self.venue('index-venue', 'journal', 'en', 'US')],
            'studies': [
                {'study_id': 'study-a', 'issue_ids': ['I2'], 'title': 'Identifying wage floor effects',
                 'versions': [self.version('dp', 'dp-venue', 'en', 'working_paper'),
                              self.version('journal', 'journal-venue', 'en', 'journal_article')]},
                {'study_id': 'law-jp', 'issue_ids': ['I1'], 'title': '地域別最低賃金の適用範囲',
                 'versions': [self.version('jp-law', 'law-venue', 'ja', 'law')]},
                {'study_id': 'study-b', 'issue_ids': ['I2'], 'title': 'Employment effects of wage floors',
                 'versions': [self.version('index-only', 'index-venue', 'en', 'journal_article'),
                              {'candidate_id': 'lead-b', 'url': 'https://example.org/paywall', 'venue_id': 'index-venue',
                               'language': 'en', 'source_type': 'journal_article', 'status': 'unreachable',
                               'unresolved_reason': 'Paid access; author repository checked and no public copy located'}]},
            ],
            'edges': [{'from': 'I1', 'to': 'term-jp', 'relation': 'needs_definition'},
                      {'from': 'r1', 'to': 'study-a', 'relation': 'author'},
                      {'from': 'dp', 'to': 'journal', 'relation': 'version_of'}],
            'scope_languages': [{'language': 'ja', 'reason': 'Japanese legislation determines eligibility', 'evidence_id': 'I1'}],
        }

    def locator(self, name):
        return {'document_id': name, 'raw_sha256': self.docs[name]['raw_sha256'], 'page': 1}

    def version(self, name, venue_id, language, source_type):
        return {'document_id': name, 'raw_sha256': self.docs[name]['raw_sha256'], 'venue_id': venue_id,
                'language': language, 'source_type': source_type}

    def venue(self, venue_id, kind, language, jurisdiction):
        url = f'https://example.org/{venue_id}'
        return {'venue_id': venue_id, 'issue_ids': self.issues, 'name': venue_id, 'kind': kind, 'language': language,
                'jurisdiction': jurisdiction, 'url': url, 'checked_at': '2026-11-26', 'retrieval_status': 'available',
                'source_locator': {'url': url}}

    def project(self, map_=None, record=None):
        return landscape.project_landscape(self.map if map_ is None else map_, self.record if record is None else record,
                                           issue_ids=self.issues)

    def test_four_kinds_preserve_issue_ids_and_do_not_change_inputs(self):
        original_map, original_record = copy.deepcopy(self.map), copy.deepcopy(self.record)
        projected = self.project()
        self.assertEqual(self.map, original_map)
        self.assertEqual(self.record, original_record)
        self.assertEqual(projected['task_id'], 'T-minimum-wage')
        self.assertEqual(projected['issue_ids'], self.issues)
        self.assertEqual([len(projected[k]) for k in landscape.COLLECTIONS], [2, 3, 4, 3])
        self.assertEqual(projected['edges'], self.map['edges'])
        self.assertEqual(projected, self.project(projected))
        projected['terms'][0]['issue_ids'].append('other')
        self.assertEqual(self.map, original_map)

    def test_editions_and_candidate_states_are_not_study_count(self):
        result = self.project()
        study = result['studies'][0]
        self.assertEqual(study['study_id'], 'study-a')
        self.assertEqual([v['paper_id'] for v in study['versions']], ['study-a', 'study-a'])
        self.assertEqual([v['version'] for v in study['versions']], ['dp', 'journal'])
        self.assertNotEqual(study['versions'][0]['raw_sha256'], study['versions'][1]['raw_sha256'])
        self.assertEqual([v['status'] for v in study['versions']], ['acquired', 'read'])
        self.assertEqual(study['versions'][0]['selection_status'], 'adopted')  # adoption without reading is not verified
        self.assertEqual(result['studies'][1]['versions'][0]['status'], 'adopted')
        self.assertEqual([v['status'] for v in result['studies'][2]['versions']], ['candidate', 'unreachable'])
        self.assertEqual(len(result['studies']), 3)  # one study, two editions; another has two discovery entries

    def test_original_language_and_new_queries_keep_jurisdiction_and_time(self):
        result = self.project()
        self.assertEqual(result['terms'][0]['locator_status'], 'edition_linked')
        self.assertEqual(result['terms'][1]['locator_status'], 'candidate')
        self.assertEqual(result['language_plan'][0]['language'], 'ja')  # explicit legal scope beats English hit volume
        self.assertEqual(result['language_plan'][0]['reasons'][0]['evidence_id'], 'I1')
        self.assertIn({'reason': 'discovered original language', 'evidence_id': 'jp-law', 'basis': 'adopted'},
                      result['language_plan'][0]['reasons'])
        english = next(row for row in result['language_plan'] if row['language'] == 'en')
        self.assertEqual((english['candidate'], english['acquired'], english['verified']), (4, 2, 1))
        same_words = [row for row in result['next_queries'] if row['query'] == 'minimum wage']
        self.assertEqual({(row['derived_from'], row['jurisdiction']) for row in same_words},
                         {('term-jp', 'JP'), ('term-us', 'US')})
        old = next(row for row in result['next_queries'] if row['kind'] == 'old_name')
        self.assertEqual((old['period'], old['derived_from']), ('1970', 'term-jp'))
        self.assertEqual(old['source_locator'], self.locator('jp-law'))
        synonym = next(row for row in result['next_queries'] if row['kind'] == 'synonym')
        self.assertEqual(synonym['source_locator'], {'url': 'https://example.org/terminology'})

    def test_same_names_do_not_establish_same_author(self):
        authors = self.project()['researchers']
        self.assertEqual([r['identity_status'] for r in authors], ['identified', 'identifier_reported', 'unresolved'])
        self.assertEqual(authors[0]['homonyms'], ['r2', 'r3'])
        self.assertEqual(authors[1]['openalex_id'], 'A1234')
        self.assertEqual(authors[0]['representative_studies'], ['study-a'])
        self.map['researchers'][1]['orcid'] = 'https://orcid.org/0000-0002-1825-0097'
        with self.assertRaisesRegex(ValueError, 'repeated researcher identifier'):
            self.project()

    def test_venue_language_and_evidence_type_distribution(self):
        result = self.project()
        counts = {(row['venue_id'], row['language'], row['source_type']): row for row in result['distribution']}
        law = counts[('law-venue', 'ja', 'law')]
        self.assertEqual((law['candidate'], law['acquired'], law['verified'], law['adopted']), (1, 1, 1, 1))
        dp = counts[('dp-venue', 'en', 'working_paper')]
        self.assertEqual((dp['candidate'], dp['acquired'], dp['verified']), (1, 1, 0))
        index = counts[('index-venue', 'en', 'journal_article')]
        self.assertEqual((index['candidate'], index['acquired'], index['verified'], index['unreachable']), (2, 0, 0, 1))
        self.assertEqual(sum(row['candidate'] for row in result['distribution']), 5)
        self.assertEqual(result['venues'][2]['checked_at'], '2026-11-26')
        self.map['venues'][2].pop('checked_at')
        with self.assertRaisesRegex(ValueError, 'checked_at'):
            self.project()
        self.map['venues'][2]['retrieval_status'] = 'not_checked'
        self.assertEqual(self.project()['venues'][2]['retrieval_status'], 'not_checked')

    def test_unread_and_stale_reading_cannot_be_verified(self):
        record = copy.deepcopy(self.record)
        doc = next(d for d in record['documents'] if d['id'] == 'jp-law')
        doc['reading_observations'][0]['raw_sha256'] = '0' * 64
        self.assertEqual(self.project(record=record)['studies'][1]['versions'][0]['status'], 'acquired')
        doc['reading_observations'][0]['raw_sha256'] = doc['raw_sha256']
        doc['reading_observations'][0]['current'] = False
        self.assertEqual(self.project(record=record)['studies'][1]['versions'][0]['status'], 'acquired')
        self.map['studies'][2]['versions'][1]['status'] = 'read'
        with self.assertRaisesRegex(ValueError, 'unregistered version'):
            self.project()
        self.map['studies'][2]['versions'][1]['status'] = 'candidate'
        self.map['studies'][2]['versions'][1]['raw_sha256'] = 'a' * 64
        with self.assertRaisesRegex(ValueError, 'unregistered candidate'):
            self.project()

    def test_unknown_issue_edge_language_evidence_or_duplicate_rejected(self):
        bad_map = copy.deepcopy(self.map)
        bad_map['terms'][0]['issue_ids'] = ['NoSuchIssue']
        with self.assertRaisesRegex(ValueError, 'unknown identifiers'):
            self.project(bad_map)
        bad_map = copy.deepcopy(self.map)
        bad_map['edges'][0]['to'] = 'invented'
        with self.assertRaisesRegex(ValueError, 'edge endpoint'):
            self.project(bad_map)
        bad_map = copy.deepcopy(self.map)
        bad_map['scope_languages'][0]['evidence_id'] = 'invented'
        with self.assertRaisesRegex(ValueError, 'unknown language-plan evidence'):
            self.project(bad_map)
        bad_map = copy.deepcopy(self.map)
        bad_map['studies'][0]['versions'].append(copy.deepcopy(bad_map['studies'][0]['versions'][0]))
        with self.assertRaisesRegex(ValueError, 'duplicate document or candidate'):
            self.project(bad_map)

    def test_stale_version_and_unavailable_locator_are_rejected(self):
        bad_map = copy.deepcopy(self.map)
        bad_map['studies'][0]['versions'][0]['raw_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'changed edition'):
            self.project(bad_map)
        bad_map = copy.deepcopy(self.map)
        bad_map['studies'][0]['study_id'] = 'unrelated-study'
        bad_map['researchers'][0]['representative_studies'] = ['unrelated-study']
        with self.assertRaisesRegex(ValueError, 'paper_id'):
            self.project(bad_map)
        bad_map = copy.deepcopy(self.map)
        bad_map['terms'][0]['source_locator']['page'] = 2
        with self.assertRaisesRegex(ValueError, 'page is absent'):
            self.project(bad_map)
        bad_map['terms'][0]['source_locator'] = {'document_id': 'index-only', 'raw_sha256': None, 'page': 1}
        with self.assertRaisesRegex(ValueError, 'available edition'):
            self.project(bad_map)

    def test_empty_initial_map_can_choose_local_language_before_first_hit(self):
        start = {'task_id': 'T-minimum-wage', 'issue_ids': self.issues, 'terms': [], 'researchers': [], 'venues': [],
                 'studies': [], 'edges': [], 'scope_languages': [{'language': 'ja', 'reason': 'Japanese law', 'evidence_id': 'I1'}]}
        result = self.project(start, {'documents': []})
        self.assertEqual(result['language_plan'][0]['language'], 'ja')
        self.assertEqual(result['language_plan'][0]['candidate'], 0)
        self.assertEqual(result['distribution'], [])

    def test_cli_verifies_existing_corpus_sha_and_is_read_only(self):
        map_path = self.root / 'map-input.json'
        map_path.write_text(json.dumps(self.map, ensure_ascii=False), encoding='utf-8')
        questions_path = self.root / 'questions.tsv'
        questions_path.write_text('issue_id\tuser_condition\nI1\t制度範囲\nI2\t識別条件\n', encoding='utf-8')
        originals = {file: file.read_bytes() for file in self.root.rglob('*') if file.is_file()}
        command = [sys.executable, str(SCRIPTS / 'landscape.py'), str(map_path), '--questions', str(questions_path),
                   '--source-record', str(self.record_path), '--record-sha256', self.raw_hash]
        output = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(output.stdout), self.project())
        md = subprocess.run(command + ['--format', 'markdown'], capture_output=True, text=True, check=True).stdout
        for marker in ('## terms', '## researchers', '## venues', '## studies', '## edges', '## language_plan',
                       '## next_queries', '## distribution', '地域別最低賃金', '0000-0002-1825-0097',
                       'version: journal', self.docs['journal']['raw_sha256']):
            self.assertIn(marker, md)
        failure = subprocess.run(command[:-1] + ['0' * 64], capture_output=True, text=True)
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn('corpus source record hash differs', failure.stderr)
        self.assertEqual({file: file.read_bytes() for file in self.root.rglob('*') if file.is_file()}, originals)


if __name__ == '__main__':
    unittest.main()
