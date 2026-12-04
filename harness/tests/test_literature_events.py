"""Search history preserves economic discovery evidence, not adopted findings."""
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


class LiteratureEventsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.known = {'study_ids': ['wage-study', 'parent-policy'],
                      'author_ids': ['A1'], 'term_ids': ['wage-floor']}
        self.dp = self.hit('wage-study', 'dp', 'A1', 'wage-floor')
        self.journal = self.hit('wage-study', 'published', 'A1', 'wage-floor')
        self.policy = self.hit('parent-policy', 'law-2024', 'A2', 'exemptions')

    def hit(self, study, edition, author, term):
        return {'study_id': study, 'edition_id': edition,
                'title': 'Identification of minimum wage employment effects',
                'author_ids': [author], 'term_ids': [term],
                'url': 'https://example.org/economics/' + edition}

    def event(self, route='openalex', hits=None, **changes):
        defaults = dict(task_id='T-wages', issue_id='I-identification', hypothesis_id='H-local-effect',
                        language='en', route_id=route, round=1, actor='retriever',
                        query='minimum wage employment effects', status='found',
                        hits=[self.dp] if hits is None else hits, response_hash='a' * 64, known=self.known)
        return landscape.make_search_event(**dict(defaults, **changes))

    def test_append_all_hits_status_and_lineage(self):
        found = self.event(hits=[self.dp, self.journal, self.dp, self.policy], actor='author')
        zero = self.event('policy-index', [], status='zero', derived_from=[found['event_id']])
        failure = self.event('crossref', [], status='error', error='HTTP 503')
        pending = self.event('jstage', [], status='not_searched', response_hash=None)
        for row in (found, zero, failure, pending):
            landscape.append_search_event(self.root, row)
        preserved = landscape.read_search_events(self.root)
        self.assertEqual(preserved, [found, zero, failure, pending])
        self.assertEqual(len(preserved[0]['hits']), 4)  # even the identical response hit
        self.assertEqual(preserved[1]['derived_from'], [found['event_id']])
        self.assertEqual([r['status'] for r in preserved], list(landscape.SEARCH_STATES))
        self.assertEqual(len({r['event_id'] for r in preserved}), 4)
        ledger = self.root / landscape.SEARCH_EVENTS
        before = ledger.read_bytes()
        with self.assertRaisesRegex(ValueError, 'duplicate event_id'):
            landscape.append_search_event(self.root, found)
        self.assertEqual(ledger.read_bytes(), before)

    def test_validation_rejects_bad_type_state_hash_and_edge(self):
        good = self.event()
        invalid = (
            {'round': True}, {'query': 12}, {'actor': ''}, {'hits': {}},
            {'status': 'zero'}, {'status': 'found', 'hits': []},
            {'status': 'not_searched', 'hits': []}, {'response_hash': 'bad'},
            {'time': '2026-11-26'}, {'known': {'study_ids': []}},
            {'known': dict(self.known, term_ids=['wage-floor', 'wage-floor'])},
            {'derived_from': good['event_id']}, {'derived_from': [good['event_id']]},
            {'hits': [{'url': 'not an original URL'}]},
            {'hits': [{'study_id': 17}]}, {'hits': [{'author_ids': 'A1'}]},
        )
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(ValueError):
                landscape.validate_search_event(dict(good, **change))
        edge = dict(parent_study_id='wage-study', child_id='law-2024', relation='legislation',
                    source_locator={'page': 1}, raw_hash='b' * 64)
        row = self.event(edges=[edge])
        row['edges'][0]['event_id'] = 'wrong-event'
        with self.assertRaisesRegex(ValueError, 'edge event_id'):
            landscape.validate_search_event(row)
        with self.assertRaises(ValueError):
            landscape.append_search_events(self.root, [good, dict(good, round='1')])
        self.assertFalse((self.root / landscape.SEARCH_EVENTS).exists())

    def test_corrupt_ledger_and_changed_raw_rejected(self):
        raw = self.root / 'response.json'
        raw.write_bytes(b'raw wage paper evidence')
        row = self.event(response_path='response.json', response_hash=hashlib.sha256(raw.read_bytes()).hexdigest())
        landscape.append_search_event(self.root, row)
        raw.write_text('changed response', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'raw response hash differs'):
            landscape.append_search_event(self.root, dict(row, event_id='retry'))
        with self.assertRaisesRegex(ValueError, 'raw response hash differs'):
            landscape.read_search_events(self.root)
        with self.assertRaisesRegex(ValueError, 'inside the event output'):
            landscape.append_search_event(self.root, self.event(response_path='../outside.json'))
        ledger = self.root / landscape.SEARCH_EVENTS
        with ledger.open('ab') as handle:
            handle.write(b'{broken\n')
        before = ledger.read_bytes()
        with self.assertRaisesRegex(ValueError, 'search_events.jsonl:2'):
            landscape.read_search_events(self.root)
        with self.assertRaisesRegex(ValueError, 'search_events.jsonl:2'):
            landscape.append_search_event(self.root, self.event())
        self.assertEqual(ledger.read_bytes(), before)

    def test_sequential_appends_verify_history_once_and_match_a_batch(self):
        from unittest.mock import patch
        events = []
        for number in range(40):
            raw = self.root / f'response-{number}.json'
            raw.write_bytes(f'response {number}'.encode())
            events.append(self.event(query=f'query {number}', response_path=raw.name,
                                     response_hash=hashlib.sha256(raw.read_bytes()).hexdigest()))
        sequential, batch = self.root / 'sequential', self.root / 'batch'
        for directory in (sequential, batch):
            directory.mkdir()
            for number in range(40):
                (directory / f'response-{number}.json').write_bytes(f'response {number}'.encode())
        with patch.object(landscape, 'search_event_lines', wraps=landscape.search_event_lines) as lines:
            for event in events:
                landscape.append_search_event(sequential, event)
            self.assertEqual(lines.call_count, 1)  # the first append reads the empty ledger; later ones chain onto it
            landscape._VERIFIED_LEDGERS.clear()  # resuming in a new process verifies the stored history again
            landscape.append_search_event(sequential, self.event(query='resumed', derived_from=[events[-1]['event_id']]))
            self.assertEqual(lines.call_count, 2)
        landscape.append_search_events(batch, events)
        ledger = landscape.SEARCH_EVENTS
        self.assertEqual((sequential / ledger).read_bytes().splitlines()[:40], (batch / ledger).read_bytes().splitlines())
        with self.assertRaisesRegex(ValueError, 'duplicate event_id'):
            landscape.append_search_event(sequential, events[0])
        with self.assertRaisesRegex(ValueError, 'unknown prior search event'):
            landscape.append_search_event(sequential, self.event(derived_from=['search-unknown']))

    def test_nested_response_and_retry_hashes_are_verified(self):
        paths = {}
        for name in ('manifest', 'provider', 'first-attempt'):
            path = self.root / (name + '.json')
            path.write_bytes(('response for ' + name).encode())
            paths[name] = {'response_path': path.name,
                           'response_hash': hashlib.sha256(path.read_bytes()).hexdigest()}
        row = self.event(**paths['manifest'],
                         responses=[dict(paths['provider'], attempts=[paths['first-attempt']])])
        landscape.append_search_event(self.root, row)
        self.assertEqual(landscape.read_search_events(self.root), [row])
        (self.root / paths['first-attempt']['response_path']).write_bytes(b'updated')
        with self.assertRaisesRegex(ValueError, 'raw response hash differs'):
            landscape.read_search_events(self.root)

    def test_route_comparison_independent_of_edition_and_append_order(self):
        unresolved = {'title': 'Local wage law and compliance', 'candidate_id': 'abstract-r', 'study_id': None}
        left = self.event(hits=[self.dp, self.journal, self.dp, unresolved])
        right = self.event('legislation', [self.policy, self.journal])
        uncovered = self.event('unvisited', [], status='not_searched', response_hash=None)
        different_hypothesis = self.event('alt', hypothesis_id='H-national-effect')
        different_language = self.event('ja', language='ja')
        changed_set = copy.deepcopy(self.known)
        changed_set['author_ids'].append('A2')  # discovery after the round began
        different_known = self.event('different-set', known=changed_set)
        unknown = self.event('unrecorded', known=None)
        different_issue = self.event('another-issue', issue_id='I-welfare')
        zero = self.event('empty', [], status='zero')
        events = [left, right, uncovered, different_hypothesis, different_language,
                  different_known, unknown, different_issue, zero]
        before = copy.deepcopy(events)
        view = landscape.project_search_events(events, threshold=.8)
        routes = {r['route_id']: r for r in view['routes']}
        self.assertEqual(routes['openalex']['counts']['study_ids'], {'known': 1, 'total': 1, 'new_ids': []})
        self.assertEqual(routes['openalex']['unresolved_study_candidates'], 1)
        self.assertEqual(routes['openalex']['hit_count'], 4)
        self.assertEqual(routes['legislation']['counts']['term_ids']['new_ids'], ['exemptions'])
        self.assertEqual(routes['legislation']['saturation'], {
            'known': 3, 'total': 4, 'rate': .75, 'threshold': .8, 'at_reference_threshold': False})
        self.assertIsNone(routes['empty']['saturation']['rate'])
        self.assertIsNone(routes['unrecorded']['saturation']['rate'])
        self.assertEqual({frozenset(c['routes']) for c in view['comparisons']},
                         {frozenset(pair) for pair in [('openalex', 'legislation'), ('empty', 'openalex'),
                                                      ('empty', 'legislation')]})
        comparison = next(c for c in view['comparisons'] if c['routes'] == ['openalex', 'legislation'])
        self.assertEqual(comparison['overlap']['study_ids'], {'shared_ids': ['wage-study'], 'union_count': 2, 'rate': .5})
        self.assertEqual(view['next_candidates'], [uncovered])
        self.assertEqual(events, before)
        self.assertEqual(view, landscape.project_search_events(events, threshold=.8))

    def test_failed_search_hits_do_not_count_toward_later_saturation(self):
        failed = self.event(hits=[self.dp], status='error', error='HTTP 503')
        retry = self.event(hits=[], status='zero')
        route = landscape.project_search_events([failed, retry])['routes'][0]
        self.assertEqual(route['hit_count'], 1)
        self.assertEqual(route['saturation']['total'], 0)
        self.assertIsNone(route['saturation']['rate'])
        self.assertIsNone(route['saturation']['at_reference_threshold'])

    def test_provisional_identifier_aliases_do_not_double_count_or_merge_collisions(self):
        stub = dict(self.dp, study_id='openalex:W123', edition_id='openalex:W123',
                    identity_status='identifier_candidate', ids={'openalex': 'https://openalex.org/W123'})
        enriched = dict(self.journal, study_id='10.1234/wage', edition_id='doi:10.1234/wage',
                        identity_status='identifier_candidate', doi='10.1234/wage',
                        ids={'openalex': 'W123'})
        known = dict(self.known, study_ids=['openalex:W123'])
        left = self.event(hits=[stub, enriched], known=known)
        right = self.event('crossref', [enriched], known=known)
        events = [left, right]
        before = copy.deepcopy(events)
        view = landscape.project_search_events(events)
        self.assertEqual(view['routes'][0]['counts']['study_ids'], {'known': 1, 'total': 1, 'new_ids': []})
        self.assertEqual(view['comparisons'][0]['overlap']['study_ids']['shared_ids'], ['10.1234/wage'])
        self.assertEqual(view['identity_aliases'][0]['resolved_edition_id'], 'doi:10.1234/wage')
        self.assertEqual(events, before)
        self.assertEqual(view['events'], before)  # raw event IDs and known snapshots remain fixed

        registered = dict(enriched, study_id='study-adopted', edition_id='document-2024',
                          identity_status='registered_mapping')
        view = landscape.project_search_events(events + [self.event('registry', [registered], known=known)])
        self.assertEqual(view['routes'][0]['discovered']['study_ids'], ['study-adopted'])
        self.assertEqual(view['routes'][0]['counts']['study_ids']['known'], 1)

        other_doi = dict(enriched, doi='10.1234/other', study_id='10.1234/other', edition_id='doi:10.1234/other')
        conflict = landscape.project_search_events([self.event(hits=[stub, enriched, other_doi], known=known)])
        self.assertEqual(conflict['routes'][0]['discovered']['study_ids'], ['10.1234/other', '10.1234/wage'])
        self.assertEqual(conflict['routes'][0]['unresolved_study_candidates'], 1)
        self.assertEqual(conflict['identity_aliases'], [])
        self.assertEqual(conflict['identity_conflicts'][0]['edition_id'], 'openalex:W123')

        other_registered = dict(registered, study_id='study-other', edition_id='document-other')
        conflict = landscape.project_search_events([self.event(hits=[stub, registered, other_registered])])
        self.assertEqual(conflict['routes'][0]['discovered']['study_ids'], ['study-adopted', 'study-other'])
        self.assertEqual(conflict['identity_aliases'], [])

    def test_planned_routes_distinguish_zero_failure_and_not_searched(self):
        found = self.event()
        zero = self.event('journal', [], status='zero')
        failed = self.event('crossref', [], status='error')
        planned = [{k: found[k] for k in ('task_id', 'issue_id', 'hypothesis_id', 'language', 'round', 'query')}
                   | {'route_id': route} for route in ('openalex', 'journal', 'crossref', 'jstage')]
        view = landscape.project_search_events([found, zero, failed], planned=planned)
        self.assertEqual([r['status'] for r in view['planned_states']], list(landscape.SEARCH_STATES))
        self.assertEqual([r['l1_status'] for r in view['planned_states']], ['searched', 'zero', 'failed', 'unsearched'])
        self.assertEqual([r['route_id'] for r in view['next_candidates']], ['jstage'])
        self.assertEqual(view['planned_states'][0]['event_ids'], [found['event_id']])

    def test_partial_error_hits_preserved_but_incomplete_route_not_compared(self):
        found = self.event(hits=[dict(self.dp, source_id='S-dp')])
        partial = self.event(hits=[dict(self.policy, source_id='S-policy')], query='exemptions',
                             status='error', error='one page HTTP 503')
        unsearched = self.event(hits=[], query='wage floor enforcement', status='not_searched', response_hash=None)
        complete = self.event('crossref', [self.journal])
        plan = {key: found[key] for key in ('task_id', 'issue_id', 'hypothesis_id', 'language', 'round', 'route_id')}
        view = landscape.project_search_events([found, partial, unsearched, complete], planned=[plan])
        route = view['routes'][0]
        self.assertEqual(route['status'], 'error')
        self.assertEqual(route['l1_status'], 'failed')
        self.assertEqual(route['hit_count'], 2)
        self.assertEqual(route['counts']['study_ids']['total'], 1)
        self.assertEqual(route['source_ids'], ['S-dp', 'S-policy'])
        self.assertIsNone(route['saturation']['rate'])
        self.assertEqual(view['comparisons'], [])
        self.assertEqual(view['next_candidates'][0]['query_states']['wage floor enforcement'], 'not_searched')
        self.assertEqual(view['planned_states'][0]['l1_status'], 'failed')
        with self.assertRaisesRegex(ValueError, 'unknown prior search event'):
            landscape.project_search_events([self.event(derived_from=['search-missing'])])

        failed_venue = self.event('journals', [], status='error', attempt_key='QJE')
        successful_venue = self.event('journals', attempt_key='Econometrica')
        retry = self.event('journals', [], status='zero', attempt_key='QJE')
        route = landscape.project_search_events([failed_venue, successful_venue])['routes'][0]
        self.assertEqual(route['status'], 'error')
        self.assertFalse(route['comparable'])
        retried = landscape.project_search_events([failed_venue, successful_venue, retry])['routes'][0]
        self.assertEqual(retried['status'], 'found')
        self.assertTrue(retried['comparable'])

        shared_route = 'academic-index'
        crossref = self.event(shared_route, [], status='error', provider='crossref')
        openalex = self.event(shared_route, provider='openalex')
        route = landscape.project_search_events([crossref, openalex])['routes'][0]
        self.assertEqual(route['status'], 'error')
        self.assertFalse(route['comparable'])

    def test_fetches_join_by_event_and_edition_and_keep_failure_retry(self):
        same_url = 'https://example.org/wage-estimates'
        dp = dict(self.dp, url=same_url)
        journal = dict(self.journal, url=same_url)
        separate = self.event('neighbor', [dict(self.policy, url='https://www.example.org/wage-law/#p1')])
        event = self.event(hits=[dp, journal, dp], edges=[
            {'parent_study_id': 'wage-study', 'child_id': 'law-2024', 'relation': 'legislation',
             'source_locator': {'document_id': 'published', 'page': 4}, 'raw_hash': 'c' * 64}])
        fetches = [
            {'fetch_id': 'F1', 'event_id': event['event_id'], 'edition_id': 'dp', 'url': same_url, 'status': 'error'},
            {'fetch_id': 'F2', 'event_id': event['event_id'], 'edition_id': 'dp', 'url': same_url, 'status': 'acquired'},
            {'fetch_id': 'F3', 'event_id': event['event_id'], 'edition_id': 'published', 'url': same_url, 'status': 'acquired'},
            {'fetch_id': 'F4', 'event_id': event['event_id'], 'url': same_url, 'status': 'acquired'},  # ambiguous
            {'fetch_id': 'F5', 'event_id': event['event_id'], 'edition_id': 'other', 'url': same_url, 'status': 'acquired'},
            {'fetch_id': 'F6', 'event_id': separate['event_id'], 'url': 'http://example.org/wage-law', 'status': 'acquired'},
        ]
        view = landscape.project_search_events([event, separate], fetches=fetches)
        histories = view['histories']
        self.assertEqual(histories[0]['first_failure']['fetch_id'], 'F1')
        self.assertEqual(histories[0]['last_attempt']['fetch_id'], 'F2')
        self.assertEqual(histories[2]['attempts'], histories[0]['attempts'])
        self.assertIsNone(histories[1]['first_failure'])
        self.assertEqual(histories[1]['last_attempt']['fetch_id'], 'F3')
        self.assertEqual(histories[3]['last_attempt']['fetch_id'], 'F6')
        self.assertEqual([row['fetch_id'] for row in view['unmatched_fetches']], ['F4', 'F5'])
        self.assertEqual(view['edges'][0]['event_id'], event['event_id'])
        self.assertEqual(view['edges'][0]['raw_hash'], 'c' * 64)
        self.assertEqual(view['edges'][0]['relation'], 'legislation')
        with self.assertRaisesRegex(ValueError, 'unknown fetch event_id'):
            landscape.project_search_events([event], fetches=[dict(fetches[0], event_id='unknown')])

    def test_external_agent_and_manual_search_ingest_cli_hashes_actual_return(self):
        command = [sys.executable, str(SCRIPTS / 'landscape.py')]
        incoming = [self.event(actor='search-agent', hits=[self.dp, self.journal]),
                    self.event('manual-policy', actor='author', hits=[self.policy])]
        for row in incoming:
            row.pop('response_hash')
        path = self.root / 'agent-return.json'
        payload = json.dumps(incoming, ensure_ascii=False, indent=2).encode()
        path.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        output = self.root / 'results'
        added = subprocess.run(command + ['events-add', str(output), str(path)], capture_output=True, text=True, check=True)
        records = json.loads(added.stdout)
        self.assertEqual([event['actor'] for event in records], ['search-agent', 'author'])
        self.assertEqual([event['response_hash'] for event in records], [digest, digest])
        self.assertEqual((output / records[0]['response_path']).read_bytes(), payload)
        previous = (output / landscape.SEARCH_EVENTS).read_bytes()
        fetches = self.root / 'fetches.jsonl'
        attempts = [{'fetch_id': f'F{i}', 'event_id': records[0]['event_id'], 'edition_id': 'dp', 'status': status}
                    for i, status in enumerate(('error', 'acquired'))]
        fetches.write_text(''.join(json.dumps(row) + '\n' for row in attempts), encoding='utf-8')
        projected = subprocess.run(command + ['events-project', str(output), '--fetches', str(fetches)],
                                   capture_output=True, text=True, check=True)
        result = json.loads(projected.stdout)
        self.assertEqual(len(result['events']), 2)
        self.assertEqual(result['histories'][0]['attempts'], attempts)
        self.assertEqual((output / landscape.SEARCH_EVENTS).read_bytes(), previous)


if __name__ == '__main__':
    unittest.main()
