"""Local bibliographic fixtures: discovery is not original-source evidence."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from urllib.error import HTTPError
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/econ-literature/scripts'
sys.path.insert(0, str(SCRIPTS))
import landscape
import literature_search as search


TITLE = 'Identifying employment effects of minimum wages'
DOI = '10.1234/wages'
WORK = 'https://openalex.org/W101'
ORCID = '0000-0002-1825-0097'


def oa_work(wid='W101', doi=DOI, title=TITLE, year=2024,
            author='Akira Sato', aid='A100', affiliation='Tokyo Economics Institute', **extra):
    return {'id': 'https://openalex.org/' + wid, 'doi': 'https://doi.org/' + doi if doi else None,
            'title': title, 'publication_year': year, 'publication_date': f'{year}-11-01',
            'type': 'article', 'cited_by_count': 10,
            'primary_location': {'source': {'display_name': 'Journal of Labor Economics'}},
            'authorships': [{'author': {'id': 'https://openalex.org/' + aid, 'display_name': author,
                                       'orcid': 'https://orcid.org/' + ORCID if aid == 'A100' else None},
                             'institutions': [{'display_name': affiliation}]}], **extra}


def cr_work(doi=DOI, title=TITLE, venue='Journal of Labor Economics', **extra):
    return {'DOI': doi, 'title': [title], 'container-title': [venue], 'issued': {'date-parts': [[2024]]},
            'author': [{'given': 'Akira', 'family': 'Sato', 'affiliation': [{'name': 'Tokyo Economics Institute'}]}],
            'type': 'journal-article', 'URL': 'https://doi.org/' + doi, **extra}


class LiteratureLookupTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / 'output'
        self.calls = []
        self.known = self.write('known.json', {'study_ids': ['study-wages'], 'author_ids': ['A100'],
                                               'term_ids': ['minimum-wage']})
        self.identities = self.write('identities.json', {
            'doi:10.1234/wages': {'study_id': 'study-wages', 'edition_id': 'journal-wages'},
            'doi:10.1234/dp-wages': {'study_id': 'study-wages', 'edition_id': 'dp-wages'}})

    def write(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return str(path)

    def run_search(self, command, reply, *, metadata=True):
        def fetch(url, raw_dir, name, headers=None, retries=2):
            self.calls.append((url, name))
            data, status = reply(url, name)
            body = data if isinstance(data, str) else json.dumps(data)
            raw_dir.mkdir(parents=True, exist_ok=True)
            (raw_dir / name).write_text(json.dumps({'url': url, 'status': status, 'body': body}),
                                        encoding='utf-8')
            return body, status

        options = ['--output', str(self.output)]
        if metadata:
            options += ['--task-id', 'T-wages', '--issue-id', 'I-identification',
                        '--round', '1', '--actor', 'retriever-1', '--hypothesis-id', 'H-late',
                        '--language', 'en', '--known', self.known, '--identities', self.identities]
        with patch.object(search, 'fetch', side_effect=fetch), patch.object(search.time, 'sleep'), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return search.main(command + options)

    def events(self):
        events = landscape.read_search_events(self.output)
        for event in events:
            path = self.output / event['response_path']
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), event['response_hash'])
        return events

    def works(self):
        return json.loads((self.output / 'works.json').read_text(encoding='utf-8'))

    def test_search_preserves_all_hits_before_display_and_versions(self):
        journal = oa_work()
        dp = oa_work('W102', '10.1234/dp-wages')
        unrelated = oa_work('W103', '10.1234/other', author='Rei Tanaka', aid='A300')
        no_id = oa_work('W104', None)
        def reply(url, name):
            if 'api.openalex.org' in url:
                return {'results': [journal, dp, unrelated, no_id, journal]}, 200
            return {'message': {'items': [cr_work()]}}, 200

        self.assertEqual(self.run_search(['search', '--query', 'minimum wage employment',
                                          '--sources', 'openalex,crossref', '--limit', '1'], reply), 0)
        events = self.events()
        self.assertEqual(len(events), 2)
        self.assertEqual([len(e['hits']) for e in events], [5, 1])
        first = events[0]
        self.assertEqual(first['task_id'], 'T-wages')
        self.assertEqual(first['issue_id'], 'I-identification')
        self.assertEqual(first['actor'], 'retriever-1')
        self.assertEqual(first['round'], 1)
        self.assertEqual(first['known']['study_ids'], ['study-wages'])
        editions = {h['edition_id'] for h in first['hits'] if h['study_id'] == 'study-wages'}
        self.assertEqual(editions, {'journal-wages', 'dp-wages'})
        self.assertEqual(len(self.works()['works']), 4)
        self.assertEqual({w['edition_id'] for w in self.works()['works']},
                         {'journal-wages', 'dp-wages', 'doi:10.1234/other', 'openalex:W104'})
        self.assertEqual(len([line for line in (self.output / 'ranked.md').read_text().splitlines()
                              if line.startswith('| 1 |')]), 1)
        self.assertNotIn('| 2 |', (self.output / 'ranked.md').read_text())
        self.assertIn('notes', self.works())
        self.assertTrue(list((self.output / 'raw').glob('openalex-*.json')))

    def test_repeat_query_keeps_original_response_and_zero_error_distinct(self):
        command = ['search', '--query', 'minimum wage employment', '--sources', 'openalex']
        self.assertEqual(self.run_search(command, lambda *_: ({'results': [oa_work()]}, 200)), 0)
        event = self.events()[0]
        original = (self.output / event['response_path']).read_bytes()
        self.assertEqual(self.run_search(command, lambda *_: ({'results': []}, 200)), 0)
        self.assertEqual(self.run_search(command, lambda *_: ({'message': 'temporarily unavailable'}, 503)), 1)
        self.assertEqual([e['status'] for e in self.events()], ['found', 'zero', 'error'])
        self.assertEqual((self.output / event['response_path']).read_bytes(), original)
        self.assertEqual(len({e['event_id'] for e in self.events()}), 3)

    def test_targeted_journal_records_excluded_hit_and_partial_failure(self):
        def reply(url, name):
            container = parse_qs(urlparse(url).query).get('query.container-title', [''])[0]
            if container and len(self.calls) == 1:
                return {'message': {'items': [cr_work(venue=container),
                                              cr_work('10.1234/nonmatch', venue='Other Economics Review')]}}, 200
            return {'message': 'index temporarily unavailable'}, 503

        self.assertEqual(self.run_search(['search', '--query', 'employment LATE',
                                          '--sources', 'journals', '--limit', '1'], reply), 0)
        events = self.events()
        hits = [h for e in events for h in e['hits']]
        self.assertEqual({h['doi'] for h in hits}, {DOI, '10.1234/nonmatch'})
        excluded = next(h for h in hits if h['doi'] == '10.1234/nonmatch')
        self.assertTrue(excluded['excluded_reason'])
        self.assertIn('error', {e['status'] for e in events})
        self.assertEqual([h['doi'] for h in self.works()['works']], [DOI])

    def test_lookup_direct_doi_and_openalex_id(self):
        def reply(url, name):
            if 'api.crossref.org/works/' in url:
                return {'message': cr_work()}, 200
            self.assertIn('api.openalex.org/works/', url)
            return oa_work(), 200

        for key in ('https://doi.org/10.1234/wages', WORK):
            with self.subTest(key=key):
                self.assertEqual(self.run_search(['lookup', key], reply), 0)
                works = self.works()['works']
                self.assertEqual(len(works), 1)
                self.assertEqual(works[0]['doi'], DOI)
                self.assertEqual(works[0]['match_status'], 'confirmed')
                self.assertEqual(works[0]['edition_id'], 'journal-wages')
        self.assertTrue(all(e['status'] == 'found' for e in self.events()))
        self.assertTrue(any('/works/W101' in u for u, _ in self.calls))

    def test_lookup_japanese_title_retries_shorter_title(self):
        title = '最低賃金の地域別改定が地域間の雇用格差に与える影響'
        def reply(url, name):
            query = parse_qs(urlparse(url).query).get('filter', [''])[0]
            if title in query:
                return {'results': []}, 200
            self.assertIn(title[:10], query)
            return {'results': [oa_work(title=title)]}, 200
        self.assertEqual(self.run_search(['lookup', title], reply), 0)
        self.assertEqual([e['status'] for e in self.events()], ['zero', 'found'])
        self.assertEqual(self.works()['works'][0]['match_status'], 'candidate')

    def test_lookup_known_paper_asks_next_index_when_first_gives_partial_match(self):
        title = 'Minimum wages and employment: a case study of the fast-food industry'
        partial = [oa_work('W501', '10.1234/other1', title='Minimum wages and tax credits'),
                   oa_work('W502', '10.3386/w4509', title=title, year=1993, aid='A500',
                           primary_location={'source': {'display_name': 'NBER Working Papers'}}),
                   oa_work('W503', '10.1234/reply', title='Reply to ' + title, year=1995),
                   oa_work('W504', '10.1234/comment', title=title + ': Comment', year=1993)]
        def reply(url, name):
            if 'api.openalex.org' in url:
                return {'results': partial}, 200
            self.assertIn('api.crossref.org', url)
            return {'message': {'items': [cr_work('10.5555/aer', title=title, venue='American Economic Review',
                                                  issued={'date-parts': [[1994]]})]}}, 200
        self.assertEqual(self.run_search(['lookup', title, '--author', 'Akira Sato', '--year', '1993'], reply), 0)
        by_doi = {w['doi']: w for w in self.works()['works']}
        self.assertEqual(by_doi['10.5555/aer']['match_status'], 'confirmed')
        self.assertEqual(by_doi['10.5555/aer']['edition_role'], 'published')
        self.assertEqual(by_doi['10.3386/w4509']['edition_role'], 'working_paper')
        self.assertEqual(by_doi['10.3386/w4509']['match_status'], 'candidate')
        self.assertEqual(by_doi['10.1234/reply']['edition_role'], 'reply')
        self.assertEqual(by_doi['10.1234/comment']['edition_role'], 'comment')
        self.assertEqual(by_doi['10.1234/comment']['match_status'], 'candidate')
        self.assertEqual(by_doi['10.1234/other1']['match_status'], 'candidate')
        notes = ' '.join(self.works()['notes'])
        self.assertIn('index openalex', notes)
        self.assertIn('index crossref', notes)
        self.assertNotIn('index semanticscholar', notes)
        self.assertTrue(any('api.crossref.org' in url for url, _ in self.calls))
        self.assertIn('crossref-title', {e['route_id'] for e in self.events()})

    def test_fetch_retries_retain_failed_and_successful_raw_responses(self):
        class Response(io.BytesIO):
            status = 200
        failed = HTTPError('https://api.openalex.org/works', 503, 'unavailable', {},
                           io.BytesIO(b'provider unavailable'))
        body = json.dumps({'results': [oa_work()]}).encode()
        self.output.mkdir()
        with patch.object(search, 'urlopen', side_effect=[failed, Response(body)]), \
                patch.object(search.time, 'sleep'), contextlib.redirect_stdout(io.StringIO()):
            result = search.main(['search', '--query', 'minimum wage', '--sources', 'openalex',
                                  '--output', str(self.output)])
        self.assertEqual(result, 0)
        event = self.events()[0]
        attempts = event['responses'][0]['attempts']
        self.assertEqual(len(attempts), 2)
        for attempt in attempts:
            path = self.output / attempt['response_path']
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), attempt['response_hash'])
        self.assertEqual([json.loads((self.output / a['response_path']).read_text())['status']
                          for a in attempts], [503, 200])

    def test_lookup_title_keeps_homonyms_and_unmatched_candidates(self):
        results = [oa_work(), oa_work('W202', '10.1234/other', affiliation='Osaka Economics Institute',
                                      aid='A200'),
                   oa_work('W303', '10.1234/unrelated', title='Wage floors and firm exit', year=2021)]
        def reply(url, name):
            if 'api.crossref.org' in url:
                return {'message': {'items': []}}, 200
            return {'results': results}, 200
        self.assertEqual(self.run_search(['lookup', TITLE, '--author', 'Akira Sato',
                                          '--year', '2024'], reply), 0)
        works = self.works()['works']
        self.assertEqual({w['doi'] for w in works}, {DOI, '10.1234/other', '10.1234/unrelated'})
        self.assertTrue(all(w['match_status'] == 'candidate' for w in works))
        self.assertEqual(len([h for e in self.events() for h in e['hits']]), 3)

    def test_lookup_unique_title_author_year_affiliation_metadata_match(self):
        results = [oa_work(), oa_work('W202', '10.1234/other', affiliation='Osaka Economics Institute',
                                      aid='A200')]
        self.assertEqual(self.run_search(['lookup', TITLE, '--author', 'Akira Sato', '--year', '2024',
                                          '--affiliation', 'Tokyo Economics Institute'],
                                         lambda *_: ({'results': results}, 200)), 0)
        by_doi = {w['doi']: w for w in self.works()['works']}
        self.assertEqual(by_doi[DOI]['match_status'], 'confirmed')
        self.assertEqual(set(by_doi[DOI]['match_basis']), {'title', 'author', 'year', 'affiliation'})
        self.assertEqual(by_doi[DOI]['resolution_scope'], 'index_metadata')
        self.assertEqual(by_doi['10.1234/other']['match_status'], 'candidate')

    def test_author_orcid_and_same_name_candidates(self):
        author_a = {'id': 'https://openalex.org/A100', 'orcid': 'https://orcid.org/' + ORCID,
                    'display_name': 'Akira Sato',
                    'last_known_institutions': [{'display_name': 'Tokyo Economics Institute'}]}
        author_b = {'id': 'https://openalex.org/A200', 'display_name': 'Akira Sato',
                    'last_known_institutions': [{'display_name': 'Osaka Economics Institute'}]}
        def reply(url, name):
            parsed = urlparse(url)
            if parsed.path == '/authors':
                return {'results': [author_a, author_b]}, 200
            if parsed.path.startswith('/authors/'):
                return author_a, 200
            self.assertEqual(parsed.path, '/works')
            params = parse_qs(parsed.query)
            self.assertIn('A100', params.get('filter', [''])[0])
            self.assertIn('2020', params.get('filter', [''])[0])
            self.assertIn('2026', params.get('filter', [''])[0])
            self.assertIn('J38', params.get('search', [''])[0])
            self.assertIn('minimum wages', params.get('search', [''])[0])
            return {'results': [oa_work()]}, 200

        self.assertEqual(self.run_search(['author', 'https://orcid.org/' + ORCID, '--from', '2020',
                                          '--to', '2026', '--topic', 'minimum wages', '--jel', 'J38',
                                          '--parent-study-id', 'study-wages'], reply), 0)
        self.assertTrue(self.works()['works'])
        self.assertTrue(any('JEL' in note and 'classification' in note for note in self.works()['notes']))
        events = self.events()
        self.assertTrue(any('A100' in h.get('author_ids', []) for e in events for h in e['hits']))
        self.assertTrue(any(edge['parent_study_id'] == 'study-wages'
                            for e in events for edge in e['edges']))
        before = len(self.events())
        before_calls = len(self.calls)
        self.run_search(['author', 'Akira Sato'], reply)
        named = self.events()[before:]
        self.assertFalse(any(urlparse(url).path == '/works' for url, _ in self.calls[before_calls:]))
        self.assertEqual(len([h for event in named for h in event['hits']]), 2)

    def test_neighbors_keeps_relation_and_filters_same_issue(self):
        def reply(url, name):
            return {'message': {'items': [cr_work('10.1234/near', title='Employment and hours',
                                                volume='42', issue='2', ISSN=['0734-306X']),
                                          cr_work('10.1234/far', title='Unemployment insurance',
                                                  volume='42', issue='3', ISSN=['0734-306X'])]}}, 200
        self.assertEqual(self.run_search(['neighbors', '--parent-study-id', 'study-wages',
                                          '--issn', '0734-306X', '--volume', '42', '--issue', '2'], reply), 0)
        events = self.events()
        self.assertEqual({h['doi'] for e in events for h in e['hits']},
                         {'10.1234/near', '10.1234/far'})
        self.assertEqual({w['doi'] for w in self.works()['works']}, {'10.1234/near'})
        edges = [edge for e in events for edge in e['edges']]
        self.assertTrue(any(e['relation'] == 'same_issue' and e['parent_study_id'] == 'study-wages'
                            and e['child_id'] == '10.1234/near' for e in edges))
        self.assertFalse(any(e['relation'] == 'same_issue' and e['child_id'] == '10.1234/far'
                             for e in edges))

    def test_neighbors_discussion_paper_series_adjacent_numbers(self):
        series = 'NBER Working Papers'
        def reply(url, name):
            return {'message': {'items': [cr_work('10.3386/w101', venue=series),
                                          cr_work('10.3386/w103', venue=series),
                                          cr_work('10.3386/w110', venue=series)]}}, 200
        self.assertEqual(self.run_search(['neighbors', '--parent-study-id', 'study-wages',
                                          '--series', series, '--number', '102'], reply), 0)
        self.assertEqual({w['doi'] for w in self.works()['works']}, {'10.3386/w101', '10.3386/w103'})
        self.assertEqual({e['child_id'] for event in self.events() for e in event['edges']
                          if e['relation'] == 'adjacent_series'}, {'10.3386/w101', '10.3386/w103'})

    def test_snowball_all_root_references_before_display_and_partial_resolution(self):
        work_ids = ['https://openalex.org/W' + str(i) for i in (202, 303, 404)]
        def reply(url, name):
            if 'api.openalex.org/works/' in url:
                return oa_work(referenced_works=work_ids), 200
            filt = parse_qs(urlparse(url).query).get('filter', [''])[0]
            if filt.startswith('openalex:'):
                return {'message': 'index temporarily unavailable'}, 503
            self.assertTrue(filt.startswith('cites:'))
            return {'results': []}, 200
        self.run_search(['snowball', '--doi', DOI, '--limit', '1', '--per-source', '1',
                         '--parent-study-id', 'study-wages'], reply)
        events = self.events()
        refs = next(e for e in events if e['route_id'] == 'openalex-backward')
        self.assertEqual([h['ids']['openalex'] for h in refs['hits']], work_ids)
        self.assertEqual({edge['child_id'] for edge in refs['edges']},
                         {'openalex:W202', 'openalex:W303', 'openalex:W404'})
        self.assertTrue(any(e['status'] == 'error' for e in events if 'metadata' in e['route_id']))
        self.assertEqual(len(self.works()['works']), 3)

    def test_snowball_fails_when_no_direction_has_a_successful_fetch(self):
        def unavailable(url, name):
            return {'message': 'unavailable'}, 503
        self.assertEqual(self.run_search(['snowball', '--doi', DOI], unavailable), 1)
        self.assertTrue((self.output / 'works.json').exists())

        def backward_only(url, name):
            if 'api.openalex.org/works/' in url:
                return oa_work(referenced_works=[]), 200
            if 'api.crossref.org/works/' in url:
                return {'message': {'reference': []}}, 200
            return {'message': 'unavailable'}, 503
        self.assertEqual(self.run_search(['snowball', '--doi', DOI], backward_only), 0)

    def test_snowball_zero_index_then_body_references_and_other_links(self):
        def reply(url, name):
            if 'api.openalex.org/works/' in url:
                return oa_work(referenced_works=[]), 200
            if 'api.crossref.org/works/' in url:
                return {'message': {'reference': []}}, 200
            return {'results': []}, 200

        self.run_search(['snowball', '--doi', DOI, '--parent-study-id', 'study-wages'], reply)
        events = self.events()
        zero = next(e for e in events if e['status'] == 'zero' and 'backward' in e['route_id'])
        self.assertEqual(zero['hits'], [])
        locator = {'document_id': 'journal-wages', 'raw_sha256': 'a' * 64, 'page': 15}
        relations = ['reference', 'policy', 'implementation', 'law', 'data', 'related_material']
        candidates = [{'relation': relation, 'source_locator': locator,
                       'raw_text': 'Bibliography: Employment reform and local labor markets (2023)',
                       'title': 'Employment reform and local labor markets',
                       'url': 'https://example.org/' + relation, 'study_id': relation + '-study',
                       'edition_id': relation + '-edition'} for relation in relations]
        packet = self.write('links.json', candidates)
        self.assertEqual(self.run_search(['links', '--parent-study-id', 'study-wages', '--input', packet,
                                          '--index-event-id', zero['event_id'], '--publication-date', '2024-11-01'],
                                         lambda *_: self.fail('links must record supplied originals, not query the index')), 0)
        after = self.events()
        self.assertEqual(after[:len(events)], events)
        manual = after[len(events):]
        self.assertTrue(any(zero['event_id'] in e['derived_from'] for e in manual))
        edges = [edge for e in manual for edge in e['edges']]
        self.assertEqual({e['relation'] for e in edges}, set(relations))
        for edge in edges:
            self.assertEqual(edge['parent_study_id'], 'study-wages')
            self.assertEqual(edge['source_locator'], locator)
            self.assertTrue(edge['raw_hash'])
        self.assertEqual(len([h for e in manual for h in e['hits']]), len(relations))

    def test_contexts_keeps_papers_without_context(self):
        papers = [{'citingPaper': {'paperId': 'p1', 'title': TITLE, 'externalIds': {'DOI': DOI}},
                   'contexts': ['The identifying variation comes from regional wage floors.'], 'intents': ['methodology']},
                  {'citingPaper': {'paperId': 'p2', 'title': 'Policy evaluation and selection'}, 'contexts': []}]
        self.assertEqual(self.run_search(['contexts', '--doi', DOI, '--limit', '1'],
                                          lambda *_: ({'data': papers}, 200), metadata=False), 0)
        self.assertEqual(len(self.events()[0]['hits']), 2)
        self.assertEqual(len(json.loads((self.output / 'contexts.json').read_text())), 1)
        self.assertTrue((self.output / 'contexts.md').exists())


if __name__ == '__main__':
    unittest.main()
