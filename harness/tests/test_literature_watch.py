"""Literature watch fixtures: publications, identification, and policy evidence."""

import copy
import csv
from datetime import datetime, timezone
from email.utils import format_datetime
import hashlib
from functools import partial
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from xml.sax.saxutils import escape

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/econ-literature/scripts'
sys.path.insert(0, str(SCRIPTS))
import literature_watch as watch
import research_sources as sources


PAGE = 'https://example.org/working-papers'
FEED = 'https://example.org/feed.xml'
JOURNAL = 'https://example.org/journal'
ATOM = 'https://example.org/journal/atom.xml'
PAPER = 'https://example.org/wp/42'
DOI = '10.1234/wp.42'
AS_OF = '2026-11-26'
HEAD = 'The identifying comparison uses regional minimum wage reforms.'
TITLE = 'Employment effects of regional minimum wages'


def rss_item(guid='wp42', title=TITLE, url=PAPER, published='2026-11-23',
             summary=HEAD, doi=DOI, author='A. Sato', term='Minimum wage', venue=''):
    pub = ''
    if published:
        stamp = datetime.fromisoformat(published).replace(tzinfo=timezone.utc)
        pub = f'<pubDate>{format_datetime(stamp, usegmt=True)}</pubDate>'
    source = f'<source url="{PAGE}">{escape(venue)}</source>' if venue else ''
    return f'''<item><guid isPermaLink="false">{escape(guid)}</guid>
        <title>{escape(title)}</title><link>{escape(url)}</link>{pub}
        <description>{escape(summary)}</description>
        <dc:identifier>doi:{escape(doi)}</dc:identifier>
        <prism:doi>{escape(doi)}</prism:doi>
        <dc:creator>{escape(author)}</dc:creator>
        <category>{escape(term)}</category>{source}</item>'''


def rss(*items):
    return (f'''<?xml version="1.0" encoding="utf-8"?>
    <rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/"
         xmlns:prism="http://prismstandard.org/namespaces/basic/2.0/">
        <channel><title>Public Economics Working Papers</title><link>{PAGE}</link>
        <description>Research on employment and wage policy</description>
        {''.join(items)}</channel></rss>''').encode()


def atom_item(*, version='1', updated='2026-11-25', title='Identification of wage-floor effects',
              summary='The estimated employment elasticity is -0.12; standard error 0.08.',
              item_id='https://doi.org/10.1234/journal.4', url='https://example.org/journal/4'):
    return f'''<entry><id>{escape(item_id)}</id>
        <title>{escape(title)}</title><link href="{escape(url)}"/>
        <published>2026-11-20T00:00:00Z</published>
        <updated>{updated}T00:00:00Z</updated>
        <dc:identifier>10.1234/journal.4</dc:identifier>
        <version>{version}</version>
        <author><name>Keiko Mori</name></author>
        <category term="Identification"/>
        <summary>{escape(summary)}</summary></entry>'''


def atom(*items):
    return (f'''<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">
      <id>{JOURNAL}</id><title>Journal of Public Economics Studies</title>
      <updated>2026-11-26T12:00:00Z</updated>{''.join(items)}</feed>''').encode()


class FeedFixture:
    """Public retrieval adapter with L3-shaped receipts and no external calls."""

    def __init__(self):
        self.responses = {}
        self.calls = []

    def put(self, url, body, content_type, resolved=None):
        self.responses[url] = (body, content_type, resolved or url)

    def __call__(self, url, directory, name, **kwargs):
        self.calls.append(url)
        response = self.responses[url]
        if isinstance(response, Exception):
            raise response
        body, media_type, resolved = response
        digest = hashlib.sha256(body).hexdigest()
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (digest + '.bin')
        path.write_bytes(body)
        return body, {'fetch_id': f'fetch-{len(self.calls)}', 'status': 'ok',
                      'requested_url': url, 'retrieval_url': resolved, 'resolved_url': resolved,
                      'content_type': media_type, 'raw_sha256': digest, 'body_sha256': digest,
                      'raw_path': str(path), 'body_path': str(path), 'attempts': []}


class LiteratureWatchTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fixture = FeedFixture()
        self.map = {
            'task_id': 'T-wage-floor', 'issue_ids': ['I-employment', 'I-eligibility'],
            'venues': [
                {'venue_id': 'dp', 'issue_ids': ['I-employment'], 'url': PAGE,
                 'name': 'Public Economics Working Papers', 'language': 'en', 'kind': 'working_papers'},
                {'venue_id': 'journal', 'issue_ids': ['I-employment'], 'url': JOURNAL,
                 'name': 'Journal of Public Economics Studies', 'language': 'en', 'kind': 'journal'},
            ],
            'researchers': [
                {'researcher_id': 'sato', 'name': 'A. Sato', 'issue_ids': ['I-employment'],
                 'source_locator': {'url': 'https://example.org/author/sato'}},
            ],
            'terms': [
                {'term_id': 'min-wage', 'original': 'Minimum wage', 'language': 'en',
                 'issue_ids': ['I-employment']},
            ],
            'studies': [
                {'study_id': 'study-wage', 'title': TITLE, 'issue_ids': ['I-employment'],
                 'versions': [{'document_id': 'wp-42-original', 'doi': DOI, 'url': PAPER,
                               'registered': True, 'version': 'working-paper',
                               'venue_id': 'dp', 'language': 'en', 'source_type': 'working_paper'}]},
            ],
        }
        self.approval = {'venue_id': 'dp', 'official_url': PAGE,
                         'series': 'Working Papers', 'field': 'labor', 'language': 'en'}
        self.journal_approval = dict(self.approval, venue_id='journal',
                                     official_url=JOURNAL, series='Journal')
        self.fixture.put(PAGE, b'<html><head><link rel="alternate" type="application/rss+xml" '
                         b'href="/feed.xml"></head></html>', 'text/html')
        self.fixture.put(FEED, rss(rss_item()), 'application/rss+xml')
        self.fixture.put(JOURNAL, b'<html><head><link type="application/atom+xml" '
                         b'href="/journal/atom.xml" rel="alternate"></head></html>', 'text/html')
        self.fixture.put(ATOM, atom(atom_item()), 'application/atom+xml')

    def register(self, *approvals):
        return watch.register(self.root, self.map, list(approvals or [self.approval]),
                              fetch=self.fixture)

    def check(self, **options):
        return watch.check(self.root, self.map, as_of=options.pop('as_of', AS_OF),
                           fetch=self.fixture, **options)

    def runfile(self, run, suffix='json'):
        return self.root / 'watch' / f"{run['run_id']}.{suffix}"

    def test_official_metadata_only_and_watch_table(self):
        original = copy.deepcopy(self.map)
        ready = self.register()[0]
        self.assertEqual(ready['status'], 'ready')
        self.assertEqual(ready['feed_url'], FEED)
        self.assertEqual(self.fixture.calls, [PAGE, FEED])
        self.assertEqual(self.map, original)
        with (self.root / 'watch.tsv').open(newline='', encoding='utf-8') as stream:
            rows = list(csv.DictReader(stream, delimiter='\t'))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['source_id'], ready['source_id'])
        self.assertEqual(rows[0]['venue_id'], 'dp')
        self.assertEqual(rows[0]['series'], 'Working Papers')
        self.assertEqual(rows[0]['field'], 'labor')
        self.assertEqual(rows[0]['language'], 'en')
        self.assertIn('cursor', rows[0])
        # The URL was selected using metadata, never /rss or /feed guesses.
        self.fixture.calls.clear()
        with self.assertRaises(ValueError):
            self.register(dict(self.approval, venue_id='not-in-map'))
        self.assertEqual(self.fixture.calls, [])

    def test_unadvertised_feed_is_not_retrieved_or_registered(self):
        guessed = 'https://example.org/invented.xml'
        try:
            rows = self.register(dict(self.approval, feed_url=guessed))
        except ValueError:
            rows = []
        self.assertNotIn(guessed, self.fixture.calls)
        self.assertFalse(any(row.get('feed_url') == guessed and row['status'] == 'ready'
                             for row in rows))

    def test_author_registration_preserves_approved_identity(self):
        author_url = 'https://example.org/author/sato'
        self.fixture.put(author_url, rss(rss_item()), 'application/rss+xml')
        approval = {'author_id': 'sato', 'official_url': author_url,
                    'series': 'Research updates', 'field': 'labor', 'language': 'en'}
        row = self.register(approval)[0]
        self.assertEqual(row['status'], 'ready')
        self.assertEqual(row['author_id'], 'sato')
        self.assertEqual(row['feed_url'], author_url)

    def test_redirected_official_page_resolves_relative_advertised_feed(self):
        self.fixture.put(PAGE, b'<html><head><link rel="alternate" type="application/rss+xml" '
                         b'href="latest.xml"></head></html>', 'text/html',
                         resolved='https://example.org/official/working-papers/')
        redirected_feed = 'https://example.org/official/working-papers/latest.xml'
        self.fixture.put(redirected_feed, rss(rss_item()), 'application/rss+xml')
        row = self.register()[0]
        self.assertEqual(row['feed_url'], redirected_feed)
        self.assertEqual(self.fixture.calls, [PAGE, redirected_feed])

    def test_no_metadata_unsupported_and_failed_are_different(self):
        for body, media, status in [
            (b'<html><head><title>Employment research</title></head></html>', 'text/html',
             'undiscovered'),
            (b'%PDF-1.7', 'application/pdf', 'unsupported'),
        ]:
            with self.subTest(status=status):
                self.fixture.put(PAGE, body, media)
                row = self.register()[0]
                self.assertEqual(row['status'], status)
                checked = self.check()['sources'][0]
                self.assertEqual(checked['status'], status)
                self.assertFalse(checked.get('cursor'))
        self.fixture.responses[PAGE] = sources.AcquisitionError('Provider unavailable')
        row = self.register()[0]
        self.assertEqual(row['status'], 'failed')
        self.assertEqual(self.check()['sources'][0]['status'], 'failed')

    def test_rss_atom_and_known_study_match(self):
        self.register(self.approval, self.journal_approval)
        result = self.check()
        self.assertIsNone(result.get('previous_run'))
        self.assertEqual(result['as_of'], AS_OF)
        self.assertTrue(result['checked_at'])
        self.assertRegex(result['result_hash'], r'^[0-9a-f]{64}$')
        by_id = {source['source_id']: source for source in result['sources']}
        self.assertEqual(len(by_id), 2)
        items = [item for s in by_id.values() for item in s['items']]
        by_doi = {item['doi']: item for item in items}
        self.assertEqual(set(by_doi), {DOI, '10.1234/journal.4'})
        original = by_doi[DOI]
        self.assertEqual(original['registered_study_id'], 'study-wage')
        self.assertEqual(original['registered_edition_id'], 'wp-42-original')
        self.assertEqual(original['publication_date'][:10], '2026-11-23')
        self.assertIsNone(original['revision_date'])  # RSS publication date is not a revision
        revised = by_doi['10.1234/journal.4']
        self.assertEqual(revised['revision_date'][:10], '2026-11-25')
        self.assertEqual(str(revised['edition']), '1')
        for item in items:
            self.assertEqual(item['status'], 'new')
            self.assertTrue(item['item_id'])
            self.assertRegex(item['content_sha256'], r'^[0-9a-f]{64}$')

    def test_same_doi_different_explicit_editions_remain_distinct(self):
        self.map['studies'].append({'study_id': 'study-journal', 'title': 'Wage floor effects',
                                   'issue_ids': ['I-employment'],
                                   'versions': [{'document_id': 'journal-v1', 'registered': True,
                                                 'doi': '10.1234/journal.4', 'version': '1',
                                                 'url': 'https://example.org/journal/4'}]})
        self.register(self.journal_approval)
        first_item = self.check()['sources'][0]['items'][0]
        self.assertEqual(first_item['registered_edition_id'], 'journal-v1')
        revised_abstract = 'The sensitivity analysis changes the wage elasticity to -0.10.'
        self.fixture.put(ATOM, atom(atom_item(), atom_item(version='2', updated='2026-11-26',
                         item_id='paper-4-v2', url='https://example.org/journal/4/v2',
                         summary=revised_abstract)), 'application/atom+xml')
        items = {str(i['edition']): i for i in self.check()['sources'][0]['items']}
        self.assertEqual(set(items), {'1', '2'})
        self.assertEqual(items['1']['item_id'], first_item['item_id'])
        self.assertNotEqual(items['1']['item_id'], items['2']['item_id'])
        self.assertEqual(items['1']['status'], 'seen')
        self.assertEqual(items['2']['status'], 'new')
        self.assertEqual(items['2']['registered_study_id'], 'study-journal')
        self.assertIsNone(items['2']['registered_edition_id'])

    def test_reuses_l3_retrieval_and_retains_original_bytes(self):
        fixture = self.fixture

        class Response(io.BytesIO):
            def __init__(self, request_url):
                data, media_type, self.url = fixture.responses[request_url]
                super().__init__(data)
                self.status = 200
                self.headers = {'Content-Type': media_type, 'Content-Length': str(len(data))}

            def geturl(self):
                return self.url

        def transport(request, **options):
            return Response(request.full_url)

        fetch = partial(sources.retrieve, open_request=transport, retries=0)
        watch.register(self.root, self.map, [self.approval], fetch=fetch)
        run = watch.check(self.root, self.map, as_of=AS_OF, fetch=fetch)
        self.assertEqual(run['sources'][0]['status'], 'new')
        ledger = self.root / 'raw' / sources.FETCH_EVENTS
        events = [json.loads(line) for line in ledger.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(len(events), 3)
        self.assertTrue(all(row['status'] == 'ok' for row in events))
        self.assertEqual(events[-1]['raw_sha256'], hashlib.sha256(rss(rss_item())).hexdigest())
        self.assertEqual(Path(events[-1]['raw_path']).read_bytes(), rss(rss_item()))

    def test_initial_window_fresh_and_late_observation(self):
        old = rss_item(guid='wp-old', title='Minimum wage coverage in 2019',
                       published='2026-10-20', url='https://example.org/wp/old',
                       doi='10.1234/wp.old')
        undated = rss_item(guid='wp-undated', title='Institutional coverage',
                           published=None, url='https://example.org/wp/undated',
                           doi='10.1234/wp.undated')
        future = rss_item(guid='wp-future', title='Effects of the new wage floor',
                          published='2026-11-27', url='https://example.org/wp/future',
                          doi='10.1234/wp.future')
        self.fixture.put(FEED, rss(rss_item(), old, undated, future), 'application/rss+xml')
        self.register()
        first = self.check()['sources'][0]
        states = {r['doi']: r['status'] for r in first['items']}
        self.assertEqual(states, {DOI: 'new', '10.1234/wp.old': 'outside_window',
                                  '10.1234/wp.undated': 'undated',
                                  '10.1234/wp.future': 'future'})
        self.assertEqual(first['new_count'], 1)
        next_ = self.check(as_of='2026-11-28')['sources'][0]
        self.assertEqual(next_['new_count'], 1)  # future item now within as_of
        self.assertEqual(next_['last_publication'][:10], '2026-11-27')
        fresh = self.check(as_of='2026-11-28', days=60, fresh=True)['sources'][0]
        self.assertEqual(fresh['new_count'], 3)  # date-based replay, not a seen-ID reset
        self.assertEqual(len(fresh['items']), 4)

    def test_revision_seen_and_failure_preserve_success_cursor(self):
        self.register()
        first = self.check()
        initial = first['sources'][0]
        item_id = initial['items'][0]['item_id']
        self.assertEqual(initial['cursor'], first['run_id'])
        self.fixture.responses[FEED] = sources.AcquisitionError('Server unavailable')
        failed = self.check()
        s = failed['sources'][0]
        self.assertEqual(s['status'], 'failed')
        self.assertEqual(s['cursor'], first['run_id'])
        self.assertEqual(s['previous_cursor'], first['run_id'])
        self.assertEqual(s['last_success_checked_at'], initial['last_success_checked_at'])
        self.assertEqual(s['last_publication'], initial['last_publication'])
        self.assertIsNone(s['returned_count'])
        self.assertEqual(failed['previous_run'], first['run_id'])
        self.fixture.put(FEED, rss(rss_item(summary='The standard error is 0.6 percentage points.')),
                         'application/rss+xml')
        revised = self.check()
        s = revised['sources'][0]
        self.assertEqual(s['status'], 'updated')
        self.assertEqual((s['new_count'], s['updated_count']), (0, 1))
        self.assertEqual(s['items'][0]['item_id'], item_id)
        self.assertNotEqual(s['items'][0]['content_sha256'], initial['items'][0]['content_sha256'])
        self.assertEqual(s['previous_cursor'], first['run_id'])
        self.assertEqual(s['cursor'], revised['run_id'])
        self.assertEqual(revised['previous_run'], failed['run_id'])
        unchanged = self.check()['sources'][0]
        self.assertEqual(unchanged['status'], 'zero')
        self.assertEqual(unchanged['items'][0]['status'], 'seen')
        self.assertEqual(unchanged['updated_count'], 0)

    def test_empty_feed_old_latest_and_pause_are_distinct(self):
        self.fixture.put(FEED, rss(rss_item(published='2025-10-01')), 'application/rss+xml')
        row = self.register()[0]
        old = self.check()
        s = old['sources'][0]
        self.assertEqual(s['status'], 'zero')
        self.assertEqual(s['last_publication'][:10], '2025-10-01')
        self.assertEqual(s['latest_item']['title'], TITLE)
        watch.set_paused(self.root, row['source_id'], True)
        self.fixture.calls.clear()
        paused = self.check()['sources'][0]
        self.assertEqual(paused['status'], 'paused')
        self.assertEqual(paused['cursor'], old['run_id'])
        self.assertIsNone(paused['returned_count'])
        self.assertEqual(self.fixture.calls, [])
        watch.set_paused(self.root, row['source_id'], False)
        self.fixture.put(FEED, rss(), 'application/rss+xml')
        empty = self.check()
        self.assertEqual(empty['sources'][0]['status'], 'zero')
        self.assertEqual(empty['sources'][0]['items'], [])
        self.assertEqual(empty['sources'][0]['returned_count'], 0)
        self.assertEqual(empty['sources'][0]['cursor'], empty['run_id'])

    def test_duplicate_entries_are_counted_once_but_retained(self):
        self.fixture.put(FEED, rss(rss_item(), rss_item()), 'application/rss+xml')
        self.register()
        result = self.check()
        source = result['sources'][0]
        self.assertEqual(source['returned_count'], 2)
        self.assertEqual(source['new_count'], 1)
        items = source['items']
        self.assertEqual(len(items), 2)
        self.assertEqual({item['item_id'] for item in items}, {items[0]['item_id']})
        self.assertEqual([item['status'] for item in items], ['new', 'seen'])
        self.assertTrue(items[1]['duplicate'])
        self.assertEqual(len(json.loads(self.runfile(result).read_text())['sources'][0]['items']), 2)

    def test_conflicting_feed_identity_keeps_all_records_and_cursor(self):
        self.register()
        first = self.check()
        self.fixture.put(FEED, rss(rss_item(), rss_item(summary='The standard error was revised.')),
                         'application/rss+xml')
        source = self.check()['sources'][0]
        self.assertEqual(source['status'], 'failed')
        self.assertEqual(source['error']['error_class'], 'identity_conflict')
        self.assertEqual(source['cursor'], first['run_id'])
        self.assertEqual(source['returned_count'], 2)
        self.assertEqual({item['status'] for item in source['items']}, {'identity_conflict'})

    def test_metadata_only_items_and_revision_only_dates(self):
        self.fixture.put(FEED, rss('<item><title>Regional wage statistics</title>'
                                  '<description>Employment counts by prefecture.</description>'
                                  '<pubDate>Mon, 23 Nov 2026 00:00:00 GMT</pubDate></item>'),
                         'application/rss+xml')
        self.fixture.put(ATOM, atom(atom_item().replace('<published>2026-11-20T00:00:00Z</published>', '')),
                         'application/atom+xml')
        self.register(self.approval, self.journal_approval)
        first = self.check()['sources']
        self.assertEqual(first[0]['items'][0]['identity_basis'], 'content_only')
        self.assertIsNone(first[0]['items'][0]['url'])
        self.assertEqual(first[1]['latest_item']['revision_date'], '2026-11-25')
        self.assertIsNone(first[1]['last_publication'])
        second = self.check()['sources']
        self.assertEqual(second[0]['items'][0]['status'], 'seen')

    def test_malformed_feed_cannot_advance_cursor(self):
        self.register()
        old = self.check()
        self.fixture.put(FEED, b'<rss version="2.0"><channel><title>Economics', 'application/rss+xml')
        failed = self.check()['sources'][0]
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(failed['cursor'], old['run_id'])

    def test_full_json_and_preview_history_and_research_leads(self):
        original_map = copy.deepcopy(self.map)
        extra = [rss_item(guid=f'wp-{i}', title=f'Local projection estimates {i}',
                          url=f'https://example.org/wp/{i}', doi=f'10.1234/wp.{i}',
                          author='Unknown Economist', term='Local projection',
                          venue='Central Bank Research Notes') for i in range(1, 4)]
        self.fixture.put(FEED, rss(rss_item(), *extra), 'application/rss+xml')
        self.register()
        original_watch = (self.root / 'watch.tsv').read_bytes()
        first = self.check(limit=1)
        first_path = self.runfile(first)
        data = first_path.read_bytes()
        saved = json.loads(data)
        self.assertEqual(saved['run_id'], first['run_id'])
        self.assertEqual(len(saved['sources'][0]['items']), 4)
        preview = self.runfile(first, 'md').read_text(encoding='utf-8')
        self.assertIn(first_path.name, preview)
        self.assertIn('>', preview)  # literal excerpt, not a model summary
        with self.runfile(first, 'leads.tsv').open(newline='', encoding='utf-8') as stream:
            candidates = list(csv.DictReader(stream, delimiter='\t'))
        self.assertTrue(candidates)
        self.assertEqual({row['issue_id'] for row in candidates}, {'I-employment'})
        self.assertTrue({row['kind'] for row in candidates} >= {'study', 'term', 'author', 'venue'})
        economist = [row for row in candidates
                     if row['kind'] == 'author' and row['candidate'] == 'Unknown Economist']
        self.assertEqual(len(economist), 1)
        self.assertEqual(int(economist[0]['evidence_count']), 3)
        venue = [row for row in candidates if row['kind'] == 'venue'
                 and row['candidate'] == 'Central Bank Research Notes']
        self.assertEqual(len(venue), 1)
        self.assertEqual(int(venue[0]['evidence_count']), 3)
        second = self.check(limit=1)
        self.assertNotEqual(first['run_id'], second['run_id'])
        self.assertEqual(second['previous_run'], first['run_id'])
        self.assertEqual(first_path.read_bytes(), data)
        self.assertTrue(self.runfile(second).exists())
        self.assertEqual(self.map, original_map)
        updated_watch = (self.root / 'watch.tsv').read_bytes()
        self.assertNotEqual(original_watch, updated_watch)  # cursor projection only
        with (self.root / 'watch.tsv').open(newline='', encoding='utf-8') as stream:
            self.assertEqual(len(list(csv.DictReader(stream, delimiter='\t'))), 1)


if __name__ == '__main__':
    unittest.main()
