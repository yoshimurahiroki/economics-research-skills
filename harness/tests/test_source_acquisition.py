"""Mock public economics originals, retrieval provenance and edition identity."""

import contextlib
from datetime import datetime, timedelta, timezone
from email.message import Message
from email.utils import format_datetime
import gzip
import hashlib
import io
import json
from pathlib import Path
import socket
import ssl
import sys
import tempfile
import unittest
import zlib
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/econ-literature/scripts'
sys.path.insert(0, str(SCRIPTS))
import landscape
import literature_search as search
import research_sources as sources


JOURNAL = 'https://example.org/economics/wage-floor.pdf'
REPOSITORY = 'https://example.net/repository/wage-floor.pdf'
DP = 'https://example.net/repository/wage-floor-dp.pdf'
DOI = '10.1234/wage-floor'
PDF = b'%PDF-1.7\nEmployment effect: +2.75 FTE (standard error 1.34).'
TEXT = '最低賃金の改定と雇用効果を識別した。'.encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Response(io.BytesIO):
    """The public urllib response interface, without a network connection."""

    def __init__(self, body=PDF, url=None, *, status=200, headers=None):
        super().__init__(body)
        self.url = url
        self.status = status
        self.headers = Message()
        for key, value in (headers or {}).items():
            self.headers[key] = str(value)

    def geturl(self):
        return self.url

    def getcode(self):
        return self.status


def http_error(code, url=JOURNAL, *, headers=None):
    return HTTPError(url, code, 'mock provider response', headers or {}, io.BytesIO(b'not available'))


class SourceAcquisitionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / 'data'
        self.ledger = self.root / 'work'
        # Mock DNS as well as HTTP, so URL checks do not need live infrastructure.
        public_dns = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '',
                       ('93.184.216.34', 443))]
        resolver = patch.object(socket, 'getaddrinfo', return_value=public_dns)
        resolver.start()
        self.addCleanup(resolver.stop)
        sleeper = patch.object(sources.time, 'sleep')
        self.sleep = sleeper.start()
        self.addCleanup(sleeper.stop)
        self.opener = Mock()
        builder = patch.object(sources, 'build_opener', return_value=self.opener)
        builder.start()
        self.addCleanup(builder.stop)

    def replies(self, *responses):
        def reply(request, timeout=None):
            result = next(pending)
            if isinstance(result, BaseException):
                raise result
            if result.url is None:
                result.url = request.full_url
            return result
        pending = iter(responses)
        self.opener.open.side_effect = reply

    def retrieved(self, url=JOURNAL, **options):
        return sources.retrieve(url, self.output, 'original.bin', event_dir=self.ledger, **options)

    def ledger_rows(self, directory=None):
        path = (directory or self.ledger) / 'fetch_events.jsonl'
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

    def assert_event(self, event):
        fields = {'fetch_id', 'requested_url', 'normalized_url', 'resolved_url', 'status', 'error_class',
                  'attempt', 'retrieved_at', 'source_id', 'raw_sha256', 'edition_match', 'trust'}
        self.assertTrue(fields <= event.keys(), fields - event.keys())
        self.assertTrue(event['fetch_id'])
        self.assertTrue(event['source_id'])
        self.assertIsNotNone(datetime.fromisoformat(event['retrieved_at']).tzinfo)
        self.assertEqual(event['trust'], 'data')

    def assert_failed(self, *args, **kwargs):
        with self.assertRaises((RuntimeError, ValueError)) as raised:
            self.retrieved(*args, **kwargs)
        row = self.ledger_rows()[-1]
        self.assert_event(row)
        self.assertEqual(row['status'], 'error')
        self.assertTrue(row['error_class'])
        self.assertFalse(row.get('raw_path'))
        return row

    def test_primary_raw_contract_and_repeat_history(self):
        final_url = 'https://example.org/economics/wage-floor-final.pdf'
        self.replies(Response(url=final_url, headers={'Content-Type': 'application/pdf',
                     'ETag': 'edition-2024'}), Response(url=final_url))
        raw, meta = self.retrieved()
        self.assertEqual(raw, PDF)
        self.assertEqual(meta['raw_sha256'], sha(PDF))
        self.assertEqual(meta['body_sha256'], sha(PDF))
        self.assertEqual(meta['request_url'], JOURNAL)
        self.assertEqual(meta['retrieval_url'], final_url)
        self.assertEqual(meta['http_status'], 200)
        self.assertEqual(meta['etag'], 'edition-2024')
        self.assertEqual(Path(meta['raw_path']).read_bytes(), PDF)
        self.assertEqual(meta['bytes'], len(PDF))
        event = self.ledger_rows()[0]
        self.assert_event(event)
        self.assertEqual(event['requested_url'], JOURNAL)
        self.assertEqual(event['normalized_url'], JOURNAL)
        self.assertEqual(event['resolved_url'], final_url)
        self.assertEqual(event['status'], 'ok')
        self.assertEqual(event['raw_sha256'], meta['raw_sha256'])
        self.assertEqual(event['source_id'], meta['source_id'])
        self.assertEqual(meta['attempts'][-1]['fetch_id'], event['fetch_id'])
        _, second = self.retrieved()
        events = self.ledger_rows()
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0], event)
        self.assertNotEqual(events[0]['fetch_id'], events[1]['fetch_id'])
        self.assertEqual(meta['raw_path'], second['raw_path'])
        self.assertEqual(len(list(self.output.glob('original-*.bin'))), 1)

    def test_retry_seconds_then_success_preserves_failed_attempt(self):
        self.replies(http_error(503, headers={'Retry-After': '2'}), Response())
        raw, meta = self.retrieved()
        self.assertEqual(raw, PDF)
        self.sleep.assert_called_once_with(2)
        events = self.ledger_rows()
        self.assertEqual([e['attempt'] for e in events], [1, 2])
        self.assertEqual([e['http_status'] for e in events], [503, 200])
        self.assertEqual([e['status'] for e in events], ['error', 'ok'])
        self.assertTrue(events[0]['error_class'])
        for row in events:
            self.assert_event(row)
        self.assertEqual([e['fetch_id'] for e in meta['attempts']], [e['fetch_id'] for e in events])
        self.assertEqual(len({e['source_id'] for e in events}), 1)

    def test_retry_after_http_date_is_respected(self):
        date = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=3), usegmt=True)
        self.replies(http_error(429, headers={'Retry-After': date}), Response())
        self.retrieved()
        self.sleep.assert_called_once()
        delay = self.sleep.call_args.args[0]
        self.assertGreater(delay, 0)
        self.assertLessEqual(delay, 4)

    def test_retry_budget_and_permanent_http_errors(self):
        for code in (400, 401, 403, 404, 410):
            with self.subTest(code=code):
                self.opener.reset_mock()
                self.sleep.reset_mock()
                self.replies(http_error(code))
                row = self.assert_failed()
                self.assertEqual(row['http_status'], code)
                self.opener.open.assert_called_once()
                self.sleep.assert_not_called()
        self.opener.reset_mock()
        self.replies(http_error(429, headers={'Retry-After': '3600'}))
        self.assert_failed()
        self.opener.open.assert_called_once()
        self.sleep.assert_not_called()

    def test_bounded_temporary_errors(self):
        self.replies(http_error(500), http_error(502), http_error(504))
        self.assert_failed()
        self.assertEqual(self.opener.open.call_count, 3)
        self.assertEqual([r['http_status'] for r in self.ledger_rows()], [500, 502, 504])
        self.assertEqual(self.sleep.call_count, 2)

    def test_connection_error_classes_and_transient_timeout(self):
        self.replies(URLError(TimeoutError('mock provider timed out')), Response())
        self.retrieved()
        first = self.ledger_rows()[0]
        self.assertEqual(first['status'], 'error')
        self.assertTrue(first['error_class'])
        classes = [first['error_class']]
        for reason in (socket.gaierror(socket.EAI_NONAME, 'unknown host'),
                       ssl.SSLCertVerificationError('certificate not verified')):
            self.opener.reset_mock()
            self.replies(URLError(reason))
            classes.append(self.assert_failed()['error_class'])
            self.opener.open.assert_called_once()
        self.assertEqual(len(set(classes)), 3)

    def test_unicode_url_normalizes_without_changing_original(self):
        original = 'https://経済.example.org/最低賃金?地域=日本'
        self.replies(Response(TEXT))
        raw, meta = self.retrieved(original)
        normalized = self.opener.open.call_args.args[0].full_url
        self.assertEqual(raw, TEXT)
        self.assertEqual(urlsplit(normalized).hostname, '経済.example.org'.encode('idna').decode())
        self.assertIn('%', urlsplit(normalized).path)
        self.assertEqual(parse_qs(urlsplit(normalized).query), {'地域': ['日本']})
        self.assertEqual(self.ledger_rows()[0]['requested_url'], original)
        self.assertEqual(self.ledger_rows()[0]['normalized_url'], normalized)
        self.assertEqual(meta['raw_sha256'], sha(TEXT))

    def test_malformed_and_nonpublic_urls_are_not_requested(self):
        for url in ('not a URL', 'https://example.org/economics#welfare', 'http://127.0.0.1/',
                    'http://localhost/research', 'https://example.org:invalid/economics'):
            with self.subTest(url=url):
                self.assert_failed(url)
                self.opener.open.assert_not_called()
        events = self.ledger_rows()
        self.assertEqual(len(events), 5)
        self.assertEqual(len({r['fetch_id'] for r in events}), 5)

    def test_gzip_wire_and_body_hashes(self):
        wire = gzip.compress(PDF)
        self.replies(Response(wire, headers={'Content-Encoding': 'gzip',
                                             'Content-Length': len(wire)}))
        raw, meta = self.retrieved()
        self.assertEqual(raw, PDF)
        self.assertEqual(meta['raw_sha256'], sha(wire))
        self.assertEqual(meta['body_sha256'], sha(PDF))
        self.assertEqual(Path(meta['raw_path']).read_bytes(), wire)
        self.assertEqual(Path(meta['body_path']).read_bytes(), PDF)
        self.assertEqual(self.ledger_rows()[0]['body_sha256'], sha(PDF))

    def test_size_and_invalid_encoding_failures_do_not_save_original(self):
        oversized_wire = b'x' * 129
        oversized_body = gzip.compress(b'Employment ' * 100)
        with patch.object(sources, 'MAX_BYTES', 128):
            for payload, headers in (
                (oversized_wire, {'Content-Length': len(oversized_wire)}),
                (oversized_wire, {}),
                (oversized_body, {'Content-Encoding': 'gzip'}),
                (b'invalid gzip response', {'Content-Encoding': 'gzip'}),
                (PDF, {'Content-Encoding': 'unknown'})):
                with self.subTest(headers=headers, payload_length=len(payload)):
                    self.replies(Response(payload, headers=headers))
                    self.assert_failed()
        self.assertFalse(list(self.output.glob('original-*.bin')))

    def test_public_redirect_revalidation_and_authenticated_redirect_refusal(self):
        handler = sources.SafeRedirect()
        request = Request(JOURNAL)
        redirected = handler.redirect_request(request, None, 302, '', {}, REPOSITORY)
        self.assertEqual(redirected.full_url, REPOSITORY)
        with self.assertRaises((RuntimeError, ValueError)):
            handler.redirect_request(request, None, 302, '', {}, 'http://localhost/research')
        with self.assertRaises((RuntimeError, ValueError)):
            sources.SafeRedirect(credential_request=True).redirect_request(
                request, None, 302, '', {}, REPOSITORY)

    def test_credentials_in_public_url_are_rejected_without_retention(self):
        secret = 'mock-url-key'
        self.assert_failed('https://example.org/economics?api_key=' + secret)
        self.opener.open.assert_not_called()
        self.assertNotIn(secret, (self.ledger / 'fetch_events.jsonl').read_text())

    def test_statistical_api_credentials_are_scoped_and_not_saved(self):
        key = 'local-test-only-key'
        for endpoint, credential_option, parameter in (
            ('https://api.census.gov/data/2024/acs/acs5?get=NAME', 'census_api_key', 'key'),
            ('https://api.e-stat.go.jp/rest/3.0/app/json/getStatsData?statsDataId=001',
             'estat_app_id', 'appId')):
            self.replies(Response(b'{"observations": [12]}'))
            _, meta = self.retrieved(endpoint, **{credential_option: key})
            request = self.opener.open.call_args.args[0]
            self.assertEqual(parse_qs(urlsplit(request.full_url).query)[parameter], [key])
            self.assertEqual(meta['request_url'], endpoint)
            self.assertEqual(meta['retrieval_url'], endpoint)
            self.opener.reset_mock()
            self.assert_failed(JOURNAL, **{credential_option: key})
            self.opener.open.assert_not_called()
            self.replies(Response(json.dumps({'echo': key}).encode()))
            self.assert_failed(endpoint, **{credential_option: key})
        for path in self.root.rglob('*'):
            if path.is_file():
                self.assertNotIn(key.encode(), path.read_bytes())

    def test_index_credentials_are_scoped_and_not_saved(self):
        key = 'fixture-index-key'
        for endpoint, header in (
            ('https://api.openalex.org/works', {'Authorization': 'Bearer ' + key}),
            ('https://api.semanticscholar.org/graph/v1/paper/search', {'x-api-key': key})):
            self.replies(Response(b'{"results": []}'))
            self.retrieved(endpoint, headers=header, purpose='index')
            request = self.opener.open.call_args.args[0]
            self.assertIn(key, str(request.headers))
            self.opener.reset_mock()
            self.assert_failed(JOURNAL, headers=header, purpose='index')
            self.opener.open.assert_not_called()
            self.replies(Response(json.dumps({'echo': key}).encode()))
            self.assert_failed(endpoint, headers=header, purpose='index')
        for path in self.root.rglob('*'):
            if path.is_file():
                self.assertNotIn(key.encode(), path.read_bytes())

    def test_private_request_is_refused_before_network(self):
        confidential_url = 'https://example.org/search?q=unpublished-employment-estimate'
        self.assert_failed(confidential_url, visibility='private')
        self.opener.open.assert_not_called()
        saved = (self.ledger / 'fetch_events.jsonl').read_text()
        self.assertNotIn('unpublished-employment-estimate', saved)

    def test_l2_document_join_uses_explicit_candidate_and_edition(self):
        candidate = {'candidate_id': 'c-wage', 'study_id': 'study-wage', 'edition_id': 'wage-journal',
                     'url': JOURNAL}
        event = landscape.make_search_event(
            task_id='T-wage', issue_id='I-identification', route_id='official', round=1,
            query='minimum wage', actor='researcher', status='found', hits=[candidate],
            response_hash='a' * 64)
        context = dict(event_id=event['event_id'], **{k: candidate[k] for k in
                      ('candidate_id', 'study_id', 'edition_id')})
        self.replies(http_error(503), Response())
        self.retrieved(event_context=context)
        rows = self.ledger_rows()
        joined = landscape.join_search_fetches([event], rows)
        self.assertEqual(joined['unmatched_fetches'], [])
        history = joined['histories'][0]
        self.assertEqual(history['first_failure']['fetch_id'], rows[0]['fetch_id'])
        self.assertEqual(history['last_attempt']['fetch_id'], rows[1]['fetch_id'])


    def test_compressed_record_resolves_both_saved_representations(self):
        wire = gzip.compress(PDF)
        self.replies(Response(wire, headers={'Content-Encoding': 'gzip'}))
        sources.fetch(JOURNAL, self.output, event_dir=self.ledger)
        path = self.output / 'source_record.json'
        saved = json.loads(path.read_text())
        self.assertFalse(Path(saved['response']['raw_path']).is_absolute())
        self.assertFalse(Path(saved['response']['body_path']).is_absolute())
        original = sources.read_record(path)['response']
        self.assertEqual(Path(original['raw_path']).read_bytes(), wire)
        self.assertEqual(Path(original['body_path']).read_bytes(), PDF)

    def test_fetch_preserves_selected_record_and_unconfirmed_edition(self):
        self.replies(Response(headers={'Content-Type': 'application/pdf'}))
        record = sources.fetch(JOURNAL, self.output, event_dir=self.ledger)
        self.assertEqual(record['response']['edition_match'], 'unconfirmed')
        saved = sources.read_record(self.output / 'source_record.json')
        self.assertEqual(saved['response']['raw_sha256'], sha(PDF))
        self.assertEqual(Path(saved['response']['raw_path']).read_bytes(), PDF)

    def test_oa_fallback_uses_only_confirmed_public_same_edition(self):
        target = {'doi': DOI, 'edition_id': 'wage-journal', 'version': 'publishedVersion'}
        alternatives = [
            {'url': DP, 'provider': 'institution', 'doi': DOI, 'edition_id': 'wage-dp',
             'version': 'acceptedVersion', 'is_oa': True},
            {'url': 'https://example.net/repository/wage-unverified.pdf', 'provider': 'institution',
             'doi': DOI, 'is_oa': True},
            {'url': 'https://example.net/repository/wage-restricted.pdf', 'provider': 'institution',
             **target, 'is_oa': False},
            {'url': REPOSITORY, 'provider': 'institution', **target, 'is_oa': True}]
        self.replies(http_error(403), Response(url=REPOSITORY, headers={'Content-Type': 'application/pdf'}))
        record = sources.fetch(JOURNAL, self.output, target=target, alternatives=alternatives,
                               event_dir=self.ledger)
        self.assertEqual(record['response']['request_url'], REPOSITORY)
        self.assertEqual(record['response']['edition_match'], 'same')
        self.assertEqual([call.args[0].full_url for call in self.opener.open.call_args_list],
                         [JOURNAL, REPOSITORY])
        by_url = {row['url']: row for row in record['alternatives']}
        self.assertEqual(by_url[DP]['edition_match'], 'different')
        self.assertEqual(by_url[alternatives[1]['url']]['edition_match'], 'unconfirmed')
        self.assertEqual(by_url[REPOSITORY]['edition_match'], 'same')
        self.assertTrue(by_url[REPOSITORY]['response']['raw_sha256'])

    def test_nonmatching_oa_candidates_cannot_complete_acquisition(self):
        target = {'doi': DOI, 'version': 'publishedVersion'}
        alternatives = [
            {'url': DP, 'provider': 'institution', 'doi': '10.1234/wage-dp',
             'version': 'submittedVersion', 'is_oa': True},
            {'url': REPOSITORY, 'provider': 'institution', 'doi': DOI, 'is_oa': True}]
        self.replies(http_error(404))
        with self.assertRaises((RuntimeError, ValueError)):
            sources.fetch(JOURNAL, self.output, target=target, alternatives=alternatives,
                          event_dir=self.ledger)
        self.opener.open.assert_called_once()
        record = sources.read_record(self.output / 'source_record.json')
        self.assertEqual(record['status'], 'partial')
        self.assertEqual({r['edition_match'] for r in record['alternatives']},
                         {'different', 'unconfirmed'})
        self.assertFalse(list(self.output.glob('download-*.bin')))

    def test_auto_discovery_checks_doi_and_oa_version(self):
        target = {'doi': DOI, 'version': 'publishedVersion'}
        locations = [
            {'pdf_url': DP, 'is_oa': True, 'version': 'acceptedVersion',
             'source': {'type': 'repository', 'display_name': 'Economics Institute'}},
            {'pdf_url': REPOSITORY, 'is_oa': True, 'version': 'publishedVersion',
             'source': {'type': 'repository', 'display_name': 'Economics Institute'}}]
        openalex = {'id': 'https://openalex.org/W101', 'doi': 'https://doi.org/' + DOI,
                    'locations': locations, 'best_oa_location': locations[0]}
        crossref = {'status': 'ok', 'message': {'DOI': DOI, 'type': 'journal-article', 'link': [],
                                'title': ['Identifying employment effects of minimum wages']}}
        def reply(request, timeout=None):
            url = request.full_url
            host = urlsplit(url).hostname
            if url == JOURNAL:
                raise http_error(404)
            if host == 'api.crossref.org':
                return Response(json.dumps(crossref).encode(), url)
            if host == 'api.openalex.org':
                return Response(json.dumps(openalex).encode(), url)
            if url == REPOSITORY:
                return Response(url=url, headers={'Content-Type': 'application/pdf'})
            self.fail('Unexpected acquisition URL: ' + url)
        self.opener.open.side_effect = reply
        record = sources.fetch(JOURNAL, self.output, target=target, event_dir=self.ledger)
        self.assertEqual(record['response']['request_url'], REPOSITORY)
        self.assertEqual(record['response']['edition_match'], 'same')
        self.assertNotIn(DP, [c.args[0].full_url for c in self.opener.open.call_args_list])
        self.assertEqual(next(r for r in record['alternatives'] if r['url'] == DP)['edition_match'],
                         'different')

    def test_repository_links_select_explicit_public_record_version(self):
        arxiv = {'provider': 'arxiv', 'record_id': '2401.01234v2', 'is_oa': True,
                 'url': 'https://arxiv.org/abs/2401.01234v2'}
        hal = {'provider': 'hal', 'record_id': 'hal-01234567v3', 'is_oa': True,
               'url': 'https://hal.science/hal-01234567v3'}
        self.assertEqual(sources.canonical_repository_url(arxiv), 'https://arxiv.org/pdf/2401.01234v2')
        self.assertEqual(sources.canonical_repository_url(hal), 'https://hal.science/hal-01234567v3/document')
        self.assertFalse(sources.canonical_repository_url(dict(arxiv, is_oa=False)))
        self.assertFalse(sources.canonical_repository_url(dict(arxiv, record_id='2401.01234',
                                                               url='https://arxiv.org/abs/2401.01234')))

    def test_deflate_and_private_dns_destination(self):
        wire = zlib.compress(PDF)
        self.replies(Response(wire, headers={'Content-Encoding': 'deflate'}))
        body, meta = self.retrieved()
        self.assertEqual(body, PDF)
        self.assertEqual(meta['raw_sha256'], sha(wire))
        self.opener.reset_mock()
        private_dns = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', ('10.0.0.1', 443))]
        with patch.object(socket, 'getaddrinfo', return_value=private_dns):
            self.assertEqual(self.assert_failed()['error_class'], 'nonpublic_destination')
        self.opener.open.assert_not_called()

    def test_alternatives_retain_landing_and_later_candidates(self):
        target = {'doi': DOI, 'version': 'publishedVersion'}
        landing = 'https://example.net/repository/wage-floor'
        later = 'https://example.net/repository/other-official-copy.pdf'
        alternatives = [
            {'url': landing, 'link_kind': 'landing_page', 'provider': 'openalex', **target, 'is_oa': True},
            {'url': REPOSITORY, 'provider': 'institution', **target, 'is_oa': True},
            {'url': later, 'provider': 'publisher', **target, 'is_oa': True}]
        self.replies(http_error(404), Response(url=REPOSITORY))
        record = sources.fetch(JOURNAL, self.output, target=target, alternatives=alternatives, event_dir=self.ledger)
        self.assertEqual(self.opener.open.call_count, 2)
        self.assertEqual([row['status'] for row in record['alternatives']], ['candidate', 'ok', 'candidate'])
        self.assertEqual(record['alternatives'][0]['reason'], 'full_text_link_unconfirmed')
        self.assertEqual(record['alternatives'][2]['reason'], 'not_attempted_after_success')
        self.assertTrue(all(row.get('fetch_id') in {event['fetch_id'] for event in self.ledger_rows()}
                            for row in record['alternatives'] if row['status'] == 'candidate'))
        self.assertEqual(record['response']['request_url'], REPOSITORY)

    def test_crossref_links_require_matching_public_license(self):
        target = {'doi': DOI, 'version': 'publishedVersion'}
        crossref = {'status': 'ok', 'message': {'DOI': DOI, 'link': [
            {'URL': DP, 'content-version': 'am'}, {'URL': REPOSITORY, 'content-version': 'vor'}],
            'license': [{'URL': 'https://creativecommons.org/licenses/by/4.0/',
                         'content-version': 'vor', 'start': {'date-parts': [[2024, 1, 1]]}}]}}
        self.replies(http_error(404), Response(json.dumps(crossref).encode()),
                     Response(json.dumps({'doi': DOI, 'locations': []}).encode()),
                     Response(url=REPOSITORY))
        record = sources.fetch(JOURNAL, self.output, target=target, event_dir=self.ledger)
        self.assertEqual(record['response']['request_url'], REPOSITORY)
        self.assertEqual(record['alternatives'][0]['status'], 'candidate')
        self.assertEqual(record['alternatives'][0]['edition_match'], 'different')
        self.assertEqual(record['alternatives'][1]['edition_match'], 'same')

    def test_invalid_repository_target_url_still_records_failure(self):
        target = {'provider': 'arxiv', 'record_id': '2401.01234v2', 'is_oa': True}
        with self.assertRaises(ValueError):
            sources.fetch('not a URL', self.output, target=target, event_dir=self.ledger)
        self.opener.open.assert_not_called()
        self.assertEqual(self.ledger_rows()[0]['error_class'], 'invalid_url')
        self.assertEqual(sources.read_record(self.output / 'source_record.json')['status'], 'partial')

    def test_index_acquisition_references_search_event(self):
        output = self.root / 'search'
        data = json.dumps({'results': []}).encode()
        with patch.object(search, 'urlopen', side_effect=[
                http_error(503, 'https://api.openalex.org/works', headers={'Retry-After': '1'}),
                Response(data, 'https://api.openalex.org/works')]), \
                patch.dict(search.os.environ, {'OPENALEX_API_KEY': ''}), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            search.main(['search', '--query', 'minimum wage employment', '--sources', 'openalex',
                         '--output', str(output)])
        rows = self.ledger_rows(output)
        events = landscape.read_search_events(output)
        self.assertEqual(len(events), 1)
        attempts = events[0]['responses'][0]['attempts']
        self.assertEqual([a['fetch_id'] for a in attempts], [r['fetch_id'] for r in rows])
        self.assertEqual([a['status'] for a in attempts], [503, 200])
        self.assertEqual(rows[-1]['raw_sha256'], sha(data))
        for attempt in attempts:
            frozen = output / attempt['response_path']
            self.assertEqual(sha(frozen.read_bytes()), attempt['response_hash'])

    def test_private_index_search_does_not_transmit_or_save_terms(self):
        output = self.root / 'private-search'
        with patch.object(search, 'urlopen') as opener, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                search.main(['search', '--query', 'confidential wage estimate', '--sources', 'openalex',
                             '--visibility', 'private', '--output', str(output)])
        self.assertNotEqual(error.exception.code, 0)
        opener.assert_not_called()
        self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
