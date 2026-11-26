"""Owned economic originals and supplied lecture tracks use the existing corpus."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/econ-literature/scripts'
sys.path.insert(0, str(SCRIPTS))
import research_search as search
import research_sources as sources

URL = 'https://example.org/wage-floor/working-paper'
VIDEO = 'https://example.org/seminar/employment'
PAPER = ('Identification\r\nParallel trends identify effects for the treated prefectures.\r\n'
         'Results\r\nEmployment rises by 2.6 percentage points, with a standard error of 0.7.\r\n'
         'The estimates are weighted by employment before the policy change.').encode()
HTML = ('<html><body><h1>Results</h1><p>Local employment rose by 2.6 percentage points.</p>'
        '<p>Standard errors are clustered at the prefecture level.</p></body></html>').encode()
VTT = ('WEBVTT\r\n\r\nNOTE Source: labor economics workshop\r\n\r\n'
       'identification\r\n00:01.200 --> 00:05.700 align:start\r\n'
       'Parallel trends identify the ATT.\r\n\r\n'
       '00:06.000 --> 00:11.025\r\nThe signed estimate is −0.7; SE = 0.2.\r\n').encode('utf-8-sig')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def subtitle(track_type='manual', language='en', **fields):
    return {'original_language': 'en', 'language': language, 'track_type': track_type,
            'selection_reason': 'Original recording language', 'video_url': VIDEO,
            'subtitle_version': 'seminar-2026-11-01', **fields}


class LiteratureIngestTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'research'
        self.inbox = self.root / 'inbox'
        self.inbox.mkdir(parents=True)
        self.out = self.root / 'sources'
        self.manifest = self.root / 'manifest.json'

    def file(self, name, data):
        target = self.inbox / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def row(self, name='study.txt', ident='study-wp', **fields):
        return {'id': ident, 'path': name, 'format': 'text', 'paper_id': 'wage-floor',
                'version': 'working-paper', 'source_type': 'paper', 'acquisition': 'owned',
                'visibility': 'private', 'rights': 'User holds a lawful research copy',
                'source_url': URL, **fields}

    def run_ingest(self, documents, *args, output=None, manifest=None, expected=0):
        manifest = manifest or self.manifest
        manifest.write_text(json.dumps({'query': 'employment estimates', 'limit': 20,
                                        'documents': documents}), encoding='utf-8')
        command = ['corpus', '--manifest', str(manifest), '--research-root', str(self.root),
                   '--inbox', str(self.inbox), '--output', str(output or self.out), *map(str, args)]
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr), patch.object(
                sources, 'urlopen', side_effect=AssertionError('local intake must not fetch')):
            try:
                code = sources.main(command) or 0
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expected, stdout.getvalue() + stderr.getvalue())
        return output or self.out

    def receipt(self, directory=None):
        return json.loads(((directory or self.out) / 'ingest_receipts.json').read_text(encoding='utf-8'))

    def record(self, directory=None):
        return sources.read_record((directory or self.out) / 'source_record.json')

    def test_owned_single_manifest_preserves_original_and_corpus_hash(self):
        path = self.file('study.txt', PAPER)
        self.run_ingest(self.row(expected_sha256=sha(PAPER)))
        row = self.receipt()['receipts'][0]
        self.assertEqual((row['status'], row['raw_sha256']), ('imported', sha(PAPER)))
        record = self.record()
        doc = record['documents'][0]
        self.assertEqual(doc['raw_sha256'], sha(PAPER))
        self.assertEqual(path.read_bytes(), PAPER)
        self.assertEqual(Path(doc['path']).read_bytes(), PAPER)
        self.assertEqual(doc['metadata']['url'], URL)
        for key, val in self.row().items():
            if key in ('source_type', 'acquisition', 'visibility', 'rights', 'source_url'):
                self.assertEqual(doc['metadata']['ingest'][key], val)
        page = doc['pages'][0]
        self.assertEqual(page['text_sha256'], sha(page['text'].encode()))
        self.assertEqual(Path(page['text_path']).read_bytes(), page['text'].encode())
        self.assertEqual(doc['body_status'], 'available')
        adopted = self.out / 'source_record.json'
        search.verified_corpus_record(adopted, sha(adopted.read_bytes()))
        self.assertEqual(record['ingest']['manifest_sha256'], sha(self.manifest.read_bytes()))

    def test_batch_browser_sources_with_file_receipts(self):
        self.file('study.txt', PAPER)
        saved = self.file('ministerial.html', HTML)
        rows = [self.row(), self.row('ministerial.html', 'ministerial-results', format='html',
                acquisition='browser', source_type='policy-report', visibility='public',
                rights='Public institutional report', version='official-release')]
        self.run_ingest(rows)
        record = self.record()
        self.assertEqual([r['status'] for r in self.receipt()['receipts']], ['imported', 'imported'])
        doc = record['documents'][1]
        self.assertEqual(doc['metadata']['ingest']['acquisition'], 'browser')
        self.assertEqual(doc['metadata']['ingest']['visibility'], 'public')
        self.assertIn('2.6 percentage points', doc['pages'][0]['text'])
        self.assertEqual(saved.read_bytes(), HTML)

    def test_duplicate_reference_distinct_edition_and_name_collision(self):
        self.file('study.txt', PAPER)
        self.file('repeated.txt', PAPER)
        journal = PAPER.replace(b'2.6', b'2.8')
        self.file('journal.txt', journal)
        rows = [self.row(), self.row('repeated.txt', 'duplicate'),
                self.row('journal.txt', 'study-journal', version='published'),
                self.row('journal.txt', 'study-wp', version='published'),
                self.row('repeated.txt', 'different-study', paper_id='unrelated-paper')]
        self.run_ingest(rows, expected=1)
        receipts = self.receipt()['receipts']
        self.assertEqual([r['status'] for r in receipts], ['imported', 'duplicate', 'imported', 'rejected', 'rejected'])
        self.assertEqual(receipts[1]['existing_document_id'], 'study-wp')
        self.assertTrue(all(r['reason'] for r in receipts[3:]))
        docs = {doc['id']: doc for doc in self.record()['documents']}
        self.assertEqual(set(docs), {'study-wp', 'study-journal'})
        self.assertEqual(docs['study-wp']['paper_id'], docs['study-journal']['paper_id'])
        self.assertEqual((docs['study-wp']['raw_sha256'], docs['study-journal']['raw_sha256']),
                         (sha(PAPER), sha(journal)))

    def test_malformed_metadata_does_not_discard_other_originals(self):
        self.file('study.txt', PAPER)
        self.file('rejected.txt', b'Published policy evaluation.')
        rows = [self.row(metadata={'title': 'Employment effects of the wage floor'}),
                self.row('rejected.txt', 'bad-meta', metadata={'url': 'https://example.org/different'}),
                self.row('rejected.txt', 'bad-doi', metadata={'doi': 260})]
        self.run_ingest(rows, expected=1)
        self.assertEqual([r['status'] for r in self.receipt()['receipts']],
                         ['imported', 'rejected', 'rejected'])
        self.assertEqual(self.record()['documents'][0]['metadata']['title'],
                         'Employment effects of the wage floor')

    def test_expected_hash_mismatch_and_missing_file_leave_successful_rows(self):
        self.file('study.txt', PAPER)
        self.file('wrong.txt', b'Estimates from a different sample.')
        self.run_ingest([self.row(), self.row('wrong.txt', 'wrong-hash', expected_sha256=sha(PAPER)),
                         self.row('missing.txt', 'missing')], expected=1)
        rows = self.receipt()['receipts']
        self.assertEqual([r['status'] for r in rows], ['imported', 'rejected', 'rejected'])
        self.assertTrue(all(row.get('reason') for row in rows[1:]))
        self.assertEqual(len(self.record()['documents']), 1)

    def test_digest_named_destination_with_conflicting_bytes_is_not_overwritten(self):
        self.file('study.txt', PAPER)
        directory = self.out / 'originals'
        directory.mkdir(parents=True)
        collision = directory / (sha(PAPER) + '.txt')
        collision.write_bytes(b'Other original')
        self.run_ingest([self.row()], expected=1)
        row = self.receipt()['receipts'][0]
        self.assertEqual(row['status'], 'rejected')
        self.assertTrue(row['reason'])
        self.assertEqual(collision.read_bytes(), b'Other original')

    def test_archive_copies_only_explicitly_and_does_not_overwrite_name(self):
        original = self.file('study.txt', PAPER)
        archive = self.root / 'archive'
        archive.mkdir()
        (archive / original.name).write_bytes(b'Existing data from another paper')
        self.run_ingest([self.row()], '--archive', archive, expected=1)
        self.assertEqual(self.receipt()['receipts'][0]['status'], 'rejected')
        self.assertEqual((archive / original.name).read_bytes(), b'Existing data from another paper')
        self.assertEqual(original.read_bytes(), PAPER)
        archive2 = self.root / 'approved-archive'
        self.run_ingest([self.row()], '--archive', archive2, output=self.root / 'second')
        self.assertEqual((archive2 / original.name).read_bytes(), PAPER)
        self.assertEqual(original.read_bytes(), PAPER)
        self.assertEqual(self.receipt(self.root / 'second')['receipts'][0]['status'], 'imported')

    def test_reuse_preserves_prior_corpus_and_deduplicates(self):
        self.file('study.txt', PAPER)
        existing = self.root / 'prior'
        original = self.inbox / 'study.txt'
        search.corpus(sources, {'query': 'employment', 'limit': 4, 'documents': [
            {'id': 'study-wp', 'path': str(original), 'format': 'text',
             'version': 'working-paper', 'paper_id': 'wage-floor'}]}, existing)
        previous = existing / 'source_record.json'
        prior_bytes = previous.read_bytes()
        self.file('repeat.txt', PAPER)
        self.file('revised.txt', PAPER.replace(b'2.6', b'3.1'))
        self.run_ingest([self.row('repeat.txt', 'repeat'), self.row('revised.txt', 'revision',
                        version='revised-working-paper')], '--reuse', previous)
        self.assertEqual(previous.read_bytes(), prior_bytes)
        self.assertEqual([r['status'] for r in self.receipt()['receipts']], ['duplicate', 'imported'])
        self.assertEqual({d['id'] for d in self.record()['documents']}, {'study-wp', 'revision'})

    def test_all_rejected_rows_preserve_existing_corpus_in_same_output(self):
        self.file('study.txt', PAPER)
        self.run_ingest(self.row())
        prior = self.out / 'source_record.json'
        before = prior.read_bytes()
        self.run_ingest(self.row('missing.txt', 'missing'), '--reuse', prior, expected=1)
        self.assertEqual(prior.read_bytes(), before)
        self.assertEqual(self.receipt()['receipts'][0]['status'], 'rejected')

    def test_reuse_rejects_original_and_extracted_page_outside_root(self):
        original = self.file('study.txt', PAPER)
        existing = self.root / 'prior'
        prior = search.corpus(sources, {'query': 'employment', 'limit': 4, 'documents': [
            {'id': 'study-wp', 'path': str(original), 'format': 'text', 'version': 'working-paper'}]}, existing)
        external = self.root.parent / 'external'
        external.mkdir()
        raw_file, page_file = external / 'study.txt', external / 'page.txt'
        raw_file.write_bytes(PAPER)
        page_file.write_text(prior['documents'][0]['pages'][0]['text'], encoding='utf-8')
        for field in ('path', 'text_path'):
            with self.subTest(field=field):
                forged = deepcopy(prior)
                doc = forged['documents'][0]
                if field == 'path':
                    doc['path'] = str(raw_file)
                else:
                    doc['pages'][0]['text_path'] = str(page_file)
                record_path = sources.save_record(existing, forged)
                before = record_path.read_bytes()
                output = self.root / ('rejected-' + field)
                self.run_ingest([self.row()], '--reuse', record_path, output=output, expected=1)
                self.assertFalse((output / 'source_record.json').exists())
                self.assertEqual(record_path.read_bytes(), before)
        self.assertEqual(raw_file.read_bytes(), PAPER)
        self.assertEqual(page_file.read_text(encoding='utf-8'), prior['documents'][0]['pages'][0]['text'])

    def test_boundaries_reject_outside_input_symlink_and_overlap(self):
        outside = self.root.parent / 'outside.txt'
        outside.write_bytes(PAPER)
        self.file('study.txt', PAPER)
        (self.inbox / 'linked.txt').symlink_to(outside)
        rows = [self.row(), self.row('../../outside.txt', 'escape'),
                self.row(str(outside), 'absolute-outside'), self.row('linked.txt', 'link')]
        self.run_ingest(rows, expected=1)
        self.assertEqual([r['status'] for r in self.receipt()['receipts']],
                         ['imported', 'rejected', 'rejected', 'rejected'])
        self.assertEqual(outside.read_bytes(), PAPER)
        self.run_ingest([self.row()], output=self.inbox / 'output', expected=1)
        self.assertFalse((self.inbox / 'output').exists())
        self.run_ingest([self.row()], output=self.root.parent / 'outside-output', expected=1)
        self.assertFalse((self.root.parent / 'outside-output').exists())

    def test_reject_unsafe_output_child_and_external_manifest(self):
        external = self.root.parent / 'external'
        external.mkdir()
        self.file('study.txt', PAPER)
        self.out.mkdir()
        for child in ('originals', 'pages'):
            with self.subTest(child=child):
                (self.out / child).symlink_to(external, target_is_directory=True)
                self.run_ingest([self.row()], expected=1)
                self.assertEqual(list(external.iterdir()), [])
                (self.out / child).unlink()
        self.run_ingest([self.row()], output=self.root / 'second',
                        manifest=external / 'manifest.json', expected=1)
        self.assertFalse((self.root / 'second').exists())
        bad_receipt = self.root / 'bad-receipt'
        (bad_receipt / 'ingest_receipts.json').mkdir(parents=True)
        self.run_ingest([self.row()], output=bad_receipt, expected=1)
        self.assertFalse((bad_receipt / 'source_record.json').exists())
        self.assertFalse((bad_receipt / 'originals').exists())

    def vtt_row(self, tracks, **fields):
        row = self.row(ident='lecture', format='vtt', acquisition='provider', source_type='lecture',
                       source_url=VIDEO, version='recording-v1', **fields)
        row.pop('path')
        row['subtitle'] = {'original_language': 'en', 'video_url': VIDEO, 'tracks': tracks}
        return row

    def track(self, path, language, kind):
        return {'path': path, 'language': language, 'track_type': kind,
                'subtitle_version': 'track-' + kind + '-' + language}

    def test_subtitle_track_selection_original_manual_then_auto_and_requested_language(self):
        self.file('manual.vtt', VTT)
        self.file('auto.vtt', VTT.replace('−0.7'.encode(), b'0.7'))
        self.file('ja.vtt', VTT.replace(b'Parallel trends identify the ATT.', '平行トレンドでATTを識別する。'.encode()))
        tracks = [self.track('ja.vtt', 'ja', 'translated'), self.track('auto.vtt', 'en', 'auto'),
                  self.track('manual.vtt', 'en', 'manual')]
        row = self.vtt_row(tracks)
        self.run_ingest([row])
        doc = self.record()['documents'][0]
        self.assertEqual(doc['raw_sha256'], sha(VTT))
        self.assertEqual(doc['metadata']['subtitle']['track_type'], 'manual')
        self.assertEqual(doc['metadata']['subtitle']['language'], 'en')
        self.assertEqual(doc['metadata']['subtitle']['video_url'], VIDEO)
        self.assertTrue(doc['metadata']['subtitle']['selection_reason'])
        record = self.out / 'source_record.json'
        viewed = search.corpus_view(record, sha(record.read_bytes()), document_ids=['lecture'])
        self.assertEqual(viewed['documents'][0]['subtitle']['track_type'], 'manual')
        row['subtitle']['tracks'] = tracks[:2]
        self.run_ingest([row], output=self.root / 'auto')
        auto = self.record(self.root / 'auto')['documents'][0]
        self.assertEqual(auto['metadata']['subtitle']['track_type'], 'auto')
        self.assertEqual(auto['body_status'], 'unavailable')
        row['subtitle']['requested_language'] = 'ja'
        self.run_ingest([row], output=self.root / 'translated')
        translated = self.record(self.root / 'translated')['documents'][0]
        self.assertEqual(translated['metadata']['subtitle']['language'], 'ja')
        self.assertEqual(translated['metadata']['subtitle']['track_type'], 'translated')
        self.assertFalse(search.page_evidence_allowed(translated['extraction'], translated['pages'][0]))
        row['subtitle']['requested_language'] = 'fr'
        self.run_ingest([row], output=self.root / 'absent', expected=1)
        self.assertEqual(self.receipt(self.root / 'absent')['receipts'][0]['status'], 'rejected')

    def test_single_direct_subtitle_manifest(self):
        self.file('seminar.vtt', VTT)
        row = self.row('seminar.vtt', 'lecture', format='vtt', acquisition='provider',
                       source_type='lecture', source_url=VIDEO, version='recording-v1',
                       subtitle=subtitle())
        self.run_ingest(row)
        doc = self.record()['documents'][0]
        self.assertEqual(doc['body_status'], 'available')
        self.assertEqual(doc['metadata']['subtitle']['subtitle_version'], 'seminar-2026-11-01')
        self.assertTrue(doc['metadata']['subtitle']['selection_reason'])
        self.assertEqual(doc['metadata']['ingest']['acquisition'], 'provider')

    def test_vtt_time_locators_and_hashes_positive_and_negative(self):
        result = search.extract_source(VTT, 'vtt', subtitle=subtitle())
        self.assertEqual(result['raw_sha256'], sha(VTT))
        self.assertEqual(len(result['pages']), 2)
        for page, bounds in zip(result['pages'], [(1200, 5700), (6000, 11025)]):
            loc = next(loc for loc in page['locators'] if loc['kind'] == 'timestamp')
            self.assertEqual((loc['start_ms'], loc['end_ms']), bounds)
            self.assertEqual(page['text'][loc['start']:loc['end']], page['text'])
            self.assertEqual(page['text_sha256'], sha(page['text'].encode()))
            self.assertTrue(search.page_evidence_allowed(result, page))
        markup = b'WEBVTT\n\n00:01.000 --> 00:02.000\n<v Economist>Wages &amp; employment</v>\n'
        parsed = search.extract_source(markup, 'vtt', subtitle=subtitle())
        self.assertEqual(parsed['pages'][0]['text'], 'Wages & employment')
        for broken in (b'not a VTT', b'WEBVTT\n\n', b'WEBVTT\n\n00:11.000 --> 00:10.000\nATT',
                       b'WEBVTT\n\n00:01.000 --> 00:02.000\n\xff'):
            result = search.extract_source(broken, 'vtt', subtitle=subtitle())
            self.assertFalse(any(search.page_evidence_allowed(result, p) for p in result['pages']), broken)

    def test_malformed_subtitle_retains_acquired_original_but_not_evidence(self):
        raw = b'WEBVTT\n\n00:01.000 --> 00:00.500\nThe coefficient is 2.6.'
        original = self.file('broken.vtt', raw)
        row = self.vtt_row([self.track('broken.vtt', 'en', 'manual')])
        self.run_ingest([row])
        doc = self.record()['documents'][0]
        receipt = self.receipt()['receipts'][0]
        self.assertEqual((receipt['status'], receipt['body_status']), ('imported', 'unavailable'))
        self.assertEqual(doc['document_validity'], 'error')
        self.assertEqual(doc['raw_sha256'], sha(raw))
        self.assertEqual(original.read_bytes(), raw)
        self.assertEqual(self.record()['ranked_passages'], [])

    def test_auto_video_check_clears_only_exact_reviewed_page(self):
        original = self.file('auto.vtt', VTT)
        doc = {'id': 'lecture', 'path': str(original), 'format': 'vtt', 'version': 'seminar-v1',
               'metadata': {'url': VIDEO, 'subtitle': subtitle('auto')}}
        spec = {'query': 'estimate', 'limit': 20, 'documents': [doc]}
        result = search.corpus(sources, spec, self.out)
        self.assertEqual(result['ranked_passages'], [])
        record = self.out / 'source_record.json'
        span = search.corpus_passage(record, sha(record.read_bytes()), 'lecture', 2)
        self.assertEqual(span['reading_status'], 'returned_unverified_range')
        self.assertIn('−0.7', span['passage']['quote'])
        self.assertFalse(span['passage']['evidence_allowed'])
        self.assertEqual(span['passage']['locators'][0]['start_ms'], 6000)
        with self.assertRaises(ValueError):
            search.verified_passage(result['documents'][0], 2)
        check = {'page': 2, 'raw_sha256': sha(VTT),
                 'text_sha256': span['passage']['text_sha256'], 'actor': 'researcher',
                 'basis': 'Compared the signed coefficient and SE with the original recording at 00:06–00:11.'}
        checked = deepcopy(spec)
        checked['documents'][0]['extraction_options'] = {'video_checks': [check]}
        reviewed = search.corpus(sources, checked, self.root / 'reviewed', record)['documents'][0]
        self.assertTrue(search.page_evidence_allowed(reviewed['extraction'], reviewed['pages'][1]))
        self.assertFalse(search.page_evidence_allowed(reviewed['extraction'], reviewed['pages'][0]))
        self.assertIn('−0.7', search.verified_passage(reviewed, 2)['quote'])
        changed = deepcopy(spec)
        changed_doc = changed['documents'][0]
        changed_doc['metadata']['subtitle']['video_url'] = 'https://example.org/seminar/revision'
        changed_doc['metadata']['subtitle']['subtitle_version'] = 'new-track'
        reused = self.root / 'reviewed' / 'source_record.json'
        with self.assertRaises(ValueError):
            search.corpus(sources, changed, self.root / 'changed-recording', reused)
        changed_doc.update(propositions=[], relations=[], uses=[])
        different_recording = search.corpus(sources, changed, self.root / 'changed-recording', reused)['documents'][0]
        self.assertFalse(search.page_evidence_allowed(different_recording['extraction'], different_recording['pages'][1]))
        check['raw_sha256'] = sha(b'other recording')
        stale = search.extract_source(VTT, 'vtt', subtitle=subtitle('auto'), options={'video_checks': [check]})
        self.assertFalse(search.page_evidence_allowed(stale, stale['pages'][1]))


if __name__ == '__main__':
    unittest.main()
