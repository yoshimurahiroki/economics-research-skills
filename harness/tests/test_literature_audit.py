"""Cross-research curation compares economics literature records without changing originals."""

import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE / 'skills/econ-literature/scripts'))
sys.path.insert(0, str(HERE / 'harness'))
import landscape
import research_curation as curation
import research_search
import research_sources
from research_task import EXPLORE_EXAMPLE, load_literature_contract, validate_exploration
from test_literature_contract import case, save_contract, stopping

TIME = '2026-11-25T15:12:00+00:00'
LEAVES = ('E3', 'E5', 'E7', 'E8', 'E9')
RULE = 'literature.known_proportion'


class LiteratureAuditTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.topic = self.root / 'wages'
        self.second = self.root / 'eligibility'
        self.source_record = self.corpus()
        self.docs = {doc['id']: doc for doc in self.source_record['documents']}
        self.make_contract(self.topic, 'minimum-wage', acquired=True)
        self.make_contract(self.second, 'eligibility-review', acquired=False)
        self.make_landscape()
        self.make_events()
        self.make_watch()
        # An existing, measured empty event ledger is not the same as a missing one.
        (self.second / 'search_events.jsonl').write_text('', encoding='utf-8')
        self.metadata = {
            'reported': {'rounds': 2, 'unique_documents': 2, 'settled_issues': 1},
            'feedback': [{'text': '制度の適用範囲を再確認してから因果効果を報告してほしい。<!-- reviewer note -->',
                          'time': TIME, 'run_id': 'minimum-wage', 'cost': {'amount': 15, 'unit': 'minutes'},
                          'stop_reason': 'access_blocked', 'proposal': 'Compare .7 and .8 against coverage'}],
            'daily_costs': [{'time': TIME, 'amount': 15, 'unit': 'minutes', 'run_id': 'minimum-wage'}],
            'thresholds': {RULE: .8},
        }
        self.write_exploration(self.topic, self.metadata)
        self.write_exploration(self.second)
        self.config = {'title': 'Wage policy', 'purpose': ['Estimate employment and identify statutory scope'],
                       'question': 'Does the wage floor change employment?', 'answer': 'The scope remains open.',
                       'documents': ['materials-input'], 'literature_audit': [
                           {'research_id': 'wages', 'exploration': 'wages/exploration.md',
                            'source_records': ['wages/corpus/source_record.json']},
                           {'research_id': 'eligibility', 'exploration': 'eligibility/exploration.md',
                            'source_records': ['eligibility/corpus/source_record.json']},
                       ]}

    @staticmethod
    def write_json(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    def corpus(self):
        specs = []
        for ident, paper, language, venue, text in [
            ('dp', 'wage-study', 'en', 'Discussion Papers', 'State-border variation identifies employment effects.'),
            ('journal', 'wage-study', 'en', 'Labor Economics', 'Employment rises by 2.6 points; standard error 0.7.'),
            ('law', 'law-study', 'ja', 'Official Gazette', '地域別最低賃金の適用範囲を都道府県ごとに定める。'),
            ('unreadable', 'unreadable-study', 'en', 'Labor Economics', ''),
        ]:
            path = self.topic / (ident + '.txt')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
            doc = {'id': ident, 'path': str(path), 'format': 'text', 'version': ident,
                   'paper_id': paper, 'metadata': {'title': text or 'Unreadable scanned estimate',
                   'url': 'https://example.org/' + ident, 'language': language, 'venue': venue}}
            if ident in ('journal', 'law'):
                doc['reading_observations'] = [{'kind': 'ai_inspected', 'reader': 'researcher',
                    'basis': 'fixture original', 'evidence': [{'page': 1, 'start': 0, 'end': len(text)}]}]
            if ident == 'journal':
                doc['research_selection'] = {'status': 'adopted', 'reason': 'The standard error and estimate are available',
                                             'actor': 'author', 'authority': 'researcher'}
            specs.append(doc)
        specs.append({'id': 'abstract', 'path': None, 'format': 'metadata', 'paper_id': 'lead-only',
                      'metadata': {'title': 'Employment effects of wage floors', 'url': 'https://example.org/abstract'}})
        return research_search.corpus(research_sources,
            {'query': 'minimum wage employment', 'documents': specs, 'limit': 10}, self.topic / 'corpus')

    def make_contract(self, topic, task_id, *, acquired):
        contract, base = case()
        questions = [dict(base[1], issue_id=leaf, user_condition=base[0]['user_condition'],
                          estimand='ATT on employment') for leaf in LEAVES]
        contract.update(task_id=task_id, finding_refs=[])
        if acquired:
            source, law = contract['sources']
            source.update(issue_ids=['E3'], document_id='journal', raw_sha256=self.docs['journal']['raw_sha256'])
            law.update(issue_ids=['E5'])
            questions[0] = dict(base[0], issue_id='E3')
            contract['stop'] = stopping('access_blocked', list(LEAVES[1:]), 'Historical eligibility statute unavailable')
        else:
            contract.update(sources=[], passages=[], completed_rounds=0,
                rounds=[dict(round=0, planned_routes=['search'], route_results=[
                    dict(route_id='search', status='zero', candidate_ids=[])], delegations=[],
                    source_states={}, unretrieved_ids=[])],
                stop=stopping('decision_settled', list(LEAVES), 'Keep the descriptive comparison'))
        save_contract(topic, contract, questions)

    def write_exploration(self, topic, metadata=None):
        body = EXPLORE_EXAMPLE.read_text(encoding='utf-8') + '\n## 文献探索\n\n[探索契約](contract.json)\n'
        if metadata is not None:
            body += '\n## 文献探索の監査記録\n\n```json\n' + json.dumps(metadata, ensure_ascii=False, indent=2) + '\n```\n'
        path = topic / 'exploration.md'
        path.write_text(body, encoding='utf-8')
        validate_exploration(body, path)

    def make_landscape(self):
        venues, studies = [], {}
        for ident, venue, language, source_type in [
            ('dp', 'dp-venue', 'en', 'working_paper'), ('journal', 'journal-venue', 'en', 'journal_article'),
            ('law', 'law-venue', 'ja', 'law'), ('abstract', 'index-venue', 'en', 'journal_article'),
            ('unreadable', 'journal-venue', 'en', 'journal_article')]:
            doc = self.docs[ident]
            if not any(v['venue_id'] == venue for v in venues):
                url = 'https://example.org/' + venue
                venues.append({'venue_id': venue, 'issue_ids': list(LEAVES), 'name': venue, 'kind': source_type,
                               'jurisdiction': 'JP' if language == 'ja' else 'US', 'language': language,
                               'retrieval_status': 'available', 'checked_at': '2026-11-26', 'url': url,
                               'source_locator': {'url': url}})
            study = studies.setdefault(doc['paper_id'], {'study_id': doc['paper_id'], 'issue_ids': ['E3'],
                                                         'title': doc['metadata']['title'], 'versions': []})
            study['versions'].append({'document_id': ident, 'raw_sha256': doc['raw_sha256'],
                                       'venue_id': venue, 'language': language, 'source_type': source_type})
        projected = landscape.project_landscape({'task_id': 'minimum-wage', 'issue_ids': list(LEAVES),
            'terms': [], 'researchers': [], 'venues': venues, 'studies': list(studies.values()), 'edges': []},
            self.source_record, issue_ids=LEAVES)
        self.write_json(self.topic / 'landscape.json', projected)

    def make_events(self):
        self.events = []
        hit = {'study_id': 'wage-study', 'edition_id': 'journal', 'url': 'https://example.org/journal'}
        for index, (number, status, hits) in enumerate(
            [(0, 'found', [hit]), (1, 'found', [hit]), (1, 'error', []), (1, 'zero', []), (2, 'not_searched', [])], 1):
            fields = {'task_id': 'minimum-wage', 'issue_id': 'E3', 'route_id': 'route-' + str(index),
                      'round': number, 'query': 'Employment effects of minimum wage', 'actor': 'researcher',
                      'time': TIME, 'status': status, 'hits': hits,
                      'response_hash': None if status == 'not_searched' else 'b' * 64,
                      'event_id': 'search-' + str(index), 'language': 'en'}
            if index == 1:
                fields['cost'] = {'amount': 2, 'unit': 'minutes'}
            event = landscape.make_search_event(**fields)
            landscape.append_search_event(self.topic, event)
            self.events.append(event)
        for index, (status, purpose, amount, unit) in enumerate(
            [('error', 'source', 3, 'minutes'), ('ok', 'source', 10, 'JPY'), ('error', 'literature_watch_check', 1, 'minutes')], 1):
            research_sources.append_fetch_event(self.topic, dict(fetch_id='fetch-' + str(index),
                event_id='search-2', source_id='source-retry', edition_id='journal', study_id='wage-study',
                requested_url='https://example.org/journal', normalized_url='https://example.org/journal',
                resolved_url='https://example.org/journal', url='https://example.org/journal',
                status=status, error_class='access_denied' if status == 'error' else None, attempt=index,
                method='GET', retrieved_at=TIME, http_status=403 if status == 'error' else 200,
                raw_sha256=self.docs['journal']['raw_sha256'] if status == 'ok' else None,
                body_sha256=self.docs['journal']['raw_sha256'] if status == 'ok' else None,
                edition_match='unknown', purpose=purpose, trust='data', cost={'amount': amount, 'unit': unit}))

    def make_watch(self):
        # Match the L7 run JSON hash convention; a failed feed has no observed new count.
        run = {'task_id': 'minimum-wage', 'run_id': 'watch-1', 'previous_run': None,
               'as_of': '2026-11-26', 'days': 14, 'fresh': False, 'checked_at': TIME,
               'sources': [{'source_id': 'watch-dp', 'status': 'new_and_updated', 'checked_at': TIME,
                            'new_count': 2, 'updated_count': 1, 'returned_count': 3, 'items': [
                                {'item_id': 'wp1', 'status': 'new'}, {'item_id': 'wp2', 'status': 'new'},
                                {'item_id': 'wp3', 'status': 'updated'}]},
                           {'source_id': 'watch-policy', 'status': 'failed', 'checked_at': TIME,
                            'new_count': 0, 'updated_count': 0, 'returned_count': None,
                            'items': [], 'error': {'error_class': 'access_denied'}}], 'leads': []}
        run['result_hash'] = hashlib.sha256(json.dumps(run, ensure_ascii=False, sort_keys=True,
            indent=2, allow_nan=False).encode('utf-8')).hexdigest()
        self.write_json(self.topic / 'watch/1.json', run)

    def audit(self):
        return curation.literature_audit(self.root, self.config)

    def test_cross_research_counts_and_missing_data(self):
        result = self.audit()
        studies = {row['research_id']: row for row in result['studies']}
        wage, eligibility = studies['wages'], studies['eligibility']
        self.assertEqual((wage['issues'], wage['settled_issues'], wage['issue_coverage']), (5, 1, .2))
        self.assertEqual((wage['rounds'], wage['search_rounds']), (1, 1))
        self.assertEqual((wage['unique_studies'], wage['unique_documents']), (2, 3))
        self.assertEqual((wage['read_documents'], wage['adopted_documents']), (2, 1))
        self.assertEqual(wage['venues'], {'dp-venue': 1, 'journal-venue': 1, 'law-venue': 1})
        self.assertEqual(wage['languages'], {'en': 2, 'ja': 1})
        self.assertEqual((wage['search_failures'], wage['fetch_failures'], wage['read_failures']), (1, 1, 1))
        self.assertEqual((wage['watch_new'], wage['watch_updated'], wage['watch_failures']), (2, 1, 1))
        self.assertEqual(wage['stop_reason'], 'access_blocked')
        self.assertEqual((eligibility['settled_issues'], eligibility['rounds'], eligibility['search_failures']), (0, 0, 0))
        self.assertIsNone(eligibility['fetch_failures'])
        self.assertIsNone(eligibility['unique_documents'])
        self.assertIn('unique_documents', eligibility['missing_metrics'])
        self.assertNotIn('search_failures', eligibility['missing_metrics'])
        self.assertEqual(eligibility['stop_reason'], 'decision_settled')

    def test_isolate_jsonl_corruption_with_original_line_positions(self):
        path = self.topic / 'search_events.jsonl'
        with path.open('a', encoding='utf-8') as stream:
            stream.write('{broken\n[]\n')
            for row in (dict(self.events[0], event_id='bad-time', time='2026-11-25'), self.events[0],
                        dict(self.events[2], event_id='recovery-error')):
                stream.write(json.dumps(row) + '\n')
        snapshot = path.read_bytes()
        result = self.audit()
        self.assertEqual(path.read_bytes(), snapshot)
        bad = [row for row in result['invalid_events'] if str(row['path']).endswith('search_events.jsonl')]
        self.assertEqual({row['line'] for row in bad}, {6, 7, 8, 9})
        self.assertTrue(all(row['reason'] for row in bad))
        wage = next(row for row in result['studies'] if row['research_id'] == 'wages')
        self.assertEqual(wage['search_failures'], 2)
        self.assertIn('search_failures', wage['missing_metrics'])

    def test_fetch_ledger_corruption_and_observed_zero_versions(self):
        path = self.topic / 'fetch_events.jsonl'
        first = json.loads(path.read_text(encoding='utf-8').splitlines()[0])
        with path.open('a', encoding='utf-8') as stream:
            stream.write('null\n')
            stream.write(json.dumps(dict(first, fetch_id='bad-date', retrieved_at='yesterday')) + '\n')
            stream.write(json.dumps(first) + '\n')
        before = path.read_bytes()
        research_search.corpus(research_sources, {'query': 'Statutory wage floor',
            'documents': [{'id': 'eligibility-lead', 'paper_id': 'eligibility-study',
                           'path': None, 'format': 'metadata', 'metadata': {
                               'title': 'Eligibility under state minimum wage statute'}}], 'limit': 1},
            self.second / 'corpus')
        result = self.audit()
        bad = [row for row in result['invalid_events'] if str(row['path']).endswith('fetch_events.jsonl')]
        self.assertEqual({row['line'] for row in bad}, {4, 5, 6})
        self.assertEqual(path.read_bytes(), before)
        study = next(row for row in result['studies'] if row['research_id'] == 'eligibility')
        self.assertEqual((study['unique_documents'], study['unique_studies']), (0, 0))
        self.assertNotIn('unique_documents', study['missing_metrics'])

    def test_all_invalid_events_and_absent_daily_streams_are_unknown(self):
        broken = self.topic / 'search_events.jsonl'
        broken.write_text(json.dumps(dict(self.events[0], cost={'unit': 'JPY', 'amount': float('nan')}))
                          + '\nnull\n', encoding='utf-8')
        self.write_exploration(self.second, {'daily_costs': [
            {'time': TIME, 'amount': 12, 'unit': 'minutes', 'run_id': 'eligibility-review'}]})
        result = self.audit()
        bad = [row for row in result['invalid_events'] if row['path'] == 'wages/search_events.jsonl']
        self.assertEqual({row['line'] for row in bad}, {1, 2})
        wage = next(row for row in result['studies'] if row['research_id'] == 'wages')
        self.assertIsNone(wage['search_failures'])
        self.assertIsNone(wage['search_rounds'])
        days = {row['research_id']: row for row in result['daily'] if row['date'] == '2026-11-26'}
        self.assertIsNone(days['wages']['search_attempts'])
        self.assertEqual(days['wages']['fetch_attempts'], 3)
        self.assertEqual(days['eligibility']['search_attempts'], 0)
        self.assertIsNone(days['eligibility']['fetch_attempts'])

    def test_sibling_contract_link_survives_invalid_optional_metadata(self):
        old = self.topic / 'exploration.md'
        body = old.read_text(encoding='utf-8').replace('[探索契約](contract.json)', '[探索契約](../contract.json)')
        path = self.topic / 'notes/exploration.md'
        path.parent.mkdir()
        path.write_text(body, encoding='utf-8')
        validate_exploration(body, path)
        self.config['literature_audit'][0]['exploration'] = 'wages/notes/exploration.md'
        baseline = self.audit()
        result = next(row for row in baseline['studies'] if row['research_id'] == 'wages')
        self.assertEqual((result['issues'], result['settled_issues']), (5, 1))
        path.write_text(body.rpartition('## 文献探索の監査記録')[0] +
                        '## 文献探索の監査記録\n\n```json\n{broken\n```\n', encoding='utf-8')
        damaged = self.audit()
        result = next(row for row in damaged['studies'] if row['research_id'] == 'wages')
        self.assertEqual((result['issues'], result['settled_issues']), (5, 1))
        self.assertTrue(any(row['path'] == 'wages/notes/exploration.md' for row in damaged['invalid_events']))

    def test_contract_cannot_omit_a_recorded_leaf_issue(self):
        contract = json.loads((self.topic / 'contract.json').read_text(encoding='utf-8'))
        with (self.topic / 'questions.tsv').open(encoding='utf-8', newline='') as stream:
            questions = [row for row in csv.DictReader(stream, delimiter='\t') if row['issue_id'] != 'E9']
        contract['stop']['unresolved_issue_ids'].remove('E9')
        path = save_contract(self.topic, contract, questions)
        self.assertEqual(len(load_literature_contract(path)['unresolved_issue_ids']), 3)
        result = self.audit()
        wage = next(row for row in result['studies'] if row['research_id'] == 'wages')
        self.assertIsNone(wage['issue_coverage'])
        self.assertIn('issues', wage['missing_metrics'])
        self.assertTrue(any(row['path'] == 'wages/contract.json' and 'literature_coverage' in row['reason']
                            for row in result['invalid_events']))

    def test_fetch_requires_link_to_complete_search_ledger(self):
        path = self.topic / 'fetch_events.jsonl'
        event = json.loads(path.read_text(encoding='utf-8').splitlines()[0])
        research_sources.append_fetch_event(self.topic, dict(event, fetch_id='orphan-fetch',
                                                              event_id='search-unknown'))
        result = self.audit()
        wage = next(row for row in result['studies'] if row['research_id'] == 'wages')
        self.assertEqual(wage['fetch_failures'], 1)
        self.assertIn('fetch_failures', wage['missing_metrics'])
        self.assertTrue(any(row['path'] == 'wages/fetch_events.jsonl' and row['line'] == 4
                            and 'search event' in row['reason'] for row in result['invalid_events']))

    def test_manual_discrepancies_and_feedback_are_not_new_rules(self):
        result = self.audit()
        comparisons = [row for row in result['manual_vs_record'] if row['research_id'] == 'wages']
        rounds = next(row for row in comparisons if row['metric'] == 'rounds')
        self.assertEqual((rounds['reported'], rounds['computed']), (2, 1))
        self.assertEqual(rounds['difference'], 1)
        self.assertTrue(rounds['reason'])
        generic = next(row for row in comparisons if row['metric'] == 'exploration_rounds')
        self.assertEqual((generic['reported'], generic['computed']), (4, 1))
        self.assertIsNone(generic['difference'])
        self.assertTrue(generic['reason'])
        settled = next(row for row in comparisons if row['metric'] == 'settled_issues')
        self.assertEqual(settled['difference'], 0)
        self.assertTrue(any(row['rule_id'] == RULE and row['reason'] for row in result['rules']))
        feedback = next(row for row in result['feedback'] if row['research_id'] == 'wages')
        self.assertEqual(feedback['text'], self.metadata['feedback'][0]['text'])
        self.assertEqual(feedback['run_id'], 'minimum-wage')

    def test_rule_history_requires_evidence_and_retains_versions(self):
        for name in ('trial-a.md', 'trial-b.md', 'adoption.md'):
            (self.root / name).write_text('Compare causal identification coverage and policy scope before stopping.\n',
                                          encoding='utf-8')
        v1 = {'rule_id': RULE, 'version': 1, 'previous_version': None, 'threshold': .75,
              'source': {'document_id': 'journal', 'version': 'journal', 'page': 1},
              'trial_refs': ['trial-a.md', 'trial-b.md'], 'run_ids': ['minimum-wage', 'eligibility-review'],
              'trial_conditions': 'Same policy scope and identifying variation',
              'comparison_result': 'Both studies covered the issues relevant to the decision',
              'decision': 'adopted', 'decision_ref': 'adoption.md'}
        v2 = dict(v1, version=2, previous_version=1, threshold=.8)
        self.metadata['rule_evidence'] = [v1, v2]
        self.write_exploration(self.topic, self.metadata)
        result = self.audit()
        rows = [row for row in result['rules'] if row['research_id'] == 'wages' and row['rule_id'] == RULE]
        self.assertTrue({1, 2} <= {row['version'] for row in rows})
        self.assertTrue(any(row['version'] == 2 and row['decision'] == 'adopted' and not row['reason'] for row in rows))
        self.assertFalse(any(row['reason'] for row in rows))
        for change in ({'version': 'working-paper'}, {'page': 99}, {'document_id': 'unknown'}):
            with self.subTest(source=change):
                self.metadata['rule_evidence'] = [v1, dict(v2, source=dict(v2['source'], **change))]
                self.write_exploration(self.topic, self.metadata)
                found = self.audit()['rules']
                self.assertTrue(any(row.get('version') == 2 and 'edition and page' in row['reason']
                                    for row in found))
                self.assertTrue(any(row['decision'] == 'unsubstantiated' for row in found))
        # The rule's theory can be kept in a separate corpus without inflating the study count.
        method_text = self.root / 'method.txt'
        method_text.write_text('Search cost changes the marginal value of another inference check.', encoding='utf-8')
        research_search.corpus(research_sources, {'query': 'Search cost',
            'documents': [{'id': 'method-paper', 'path': str(method_text), 'format': 'text',
                           'version': 'published', 'paper_id': 'method-study'}], 'limit': 1},
            self.root / 'method')
        method_source = {'document_id': 'method-paper', 'version': 'published', 'page': 1,
                         'record': 'method/source_record.json'}
        self.metadata['rule_evidence'] = [v1, dict(v2, source=method_source)]
        self.write_exploration(self.topic, self.metadata)
        adopted = self.audit()
        self.assertTrue(any(row.get('version') == 2 and not row['reason'] for row in adopted['rules']))
        wage = next(row for row in adopted['studies'] if row['research_id'] == 'wages')
        self.assertEqual(wage['unique_studies'], 2)
        # An unadopted change or a missing predecessor cannot justify a new active threshold.
        self.metadata['rule_evidence'] = [v1, dict(v2, decision='proposed')]
        self.write_exploration(self.topic, self.metadata)
        self.assertTrue(any(row['rule_id'] == RULE and row['reason'] for row in self.audit()['rules']))
        self.metadata['rule_evidence'] = [v1, dict(v2, run_ids=['minimum-wage'])]
        self.write_exploration(self.topic, self.metadata)
        self.assertTrue(any(row['rule_id'] == RULE and row['reason'] for row in self.audit()['rules']))
        self.metadata['rule_evidence'] = [v2]
        self.write_exploration(self.topic, self.metadata)
        self.assertTrue(any(row['rule_id'] == RULE and row['reason'] for row in self.audit()['rules']))

    def test_reused_corpus_editions_and_damaged_watch_run(self):
        second_record = self.topic / 'second-source_record.json'
        second_record.write_bytes((self.topic / 'corpus/source_record.json').read_bytes())
        self.config['literature_audit'][0]['source_records'].append('wages/second-source_record.json')
        watch_run = json.loads((self.topic / 'watch/1.json').read_text(encoding='utf-8'))
        watch_run['sources'][0]['new_count'] = 999  # original recorded result hash now disagrees
        self.write_json(self.topic / 'watch/2.json', watch_run)
        result = self.audit()
        wage = next(row for row in result['studies'] if row['research_id'] == 'wages')
        self.assertEqual((wage['unique_studies'], wage['unique_documents']), (2, 3))
        self.assertEqual(wage['watch_new'], 2)
        self.assertTrue(any(row['path'] == 'wages/watch/2.json' for row in result['invalid_events']))

    def test_daily_cost_units_and_output_files(self):
        before = {p: p.read_bytes() for p in (self.topic / 'search_events.jsonl', self.topic / 'fetch_events.jsonl',
                  self.topic / 'contract.json', self.topic / 'exploration.md', self.topic / 'watch/1.json',
                  self.topic / 'corpus/source_record.json')}
        result = self.audit()
        day = next(row for row in result['daily'] if row['research_id'] == 'wages' and row['date'] == '2026-11-26')
        self.assertEqual((day['search_attempts'], day['fetch_attempts']), (4, 3))
        self.assertEqual(day['costs'], {'minutes': 6, 'JPY': 10})
        self.assertEqual(day['missing_costs'], 3)
        self.assertEqual(day['reported_costs'], {'minutes': 15})
        wage = next(row for row in result['studies'] if row['research_id'] == 'wages')
        self.assertEqual(wage['daily_costs']['2026-11-26']['costs'], day['costs'])
        self.assertIn('daily_costs', wage['missing_metrics'])
        outputs = ('literature-audit.tsv', 'manual_vs_record.tsv', 'invalid_events.tsv',
                   'literature-daily.tsv', 'literature-rules.tsv', 'literature-feedback.tsv')
        for name in outputs:
            with (self.root / name).open(newline='', encoding='utf-8') as handle:
                self.assertIn('research_id', csv.DictReader(handle, delimiter='\t').fieldnames)
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        rendered = {name: (self.root / name).read_bytes() for name in outputs}
        self.assertEqual(self.audit(), result)
        self.assertEqual({name: (self.root / name).read_bytes() for name in outputs}, rendered)

    def test_refresh_and_cli_preserve_curation_without_opt_in(self):
        legacy = {k: v for k, v in self.config.items() if k != 'literature_audit'}
        self.write_json(self.root / 'curation.json', legacy)
        now = datetime(2026, 11, 26, tzinfo=timezone.utc)
        self.assertEqual(curation.refresh(self.root, now=now), ([], {}))
        self.assertFalse((self.root / 'literature-audit.tsv').exists())
        original = (self.root / 'CONTEXT.md').read_text(encoding='utf-8')
        self.write_json(self.root / 'curation.json', self.config)
        process = subprocess.run([sys.executable, str(HERE / 'harness/research_curation.py'),
            'audit', '--root', str(self.root)], capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(curation.refresh(self.root, now=now), ([], {}))
        context = (self.root / 'CONTEXT.md').read_text(encoding='utf-8')
        self.assertIn('literature-audit.tsv', context)
        self.assertIn('Does the wage floor change employment?', original)
        self.assertIn('Does the wage floor change employment?', context)
        self.assertTrue((self.root / 'MATERIALS.md').is_file())


if __name__ == '__main__':
    unittest.main()
