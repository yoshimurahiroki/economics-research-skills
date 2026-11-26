"""Fixed economics originals exercise extraction, quality and versioned source ranges."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import shutil
import importlib.util
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/econ-literature/scripts'
sys.path.insert(0, str(SCRIPTS))
import research_search as search
import research_sources as sources


DOI = '10.1234/wage-floor'
URL = 'https://example.org/policy/notice.html'
PDF = b'%PDF-1.7\nfixture for a three-page statistical report'
NATIVE = 'The treatment increases employment by 2.6 points.\n'
OCR = 'Table 2: estimate −0.7; standard error 0.2.'
JATS = '''<?xml version="1.0" encoding="UTF-8"?>
<article xmlns="urn:jats"><front><article-meta>
<article-id pub-id-type="doi">10.1234/wage-floor</article-id>
<title-group><article-title>Employment and wage floors</article-title></title-group>
<abstract><p>We estimate the local employment effect.</p></abstract>
</article-meta></front><body><sec id="ident"><title>Identification</title>
<p>Parallel trends identify the ATT for treated prefectures.</p>
<table-wrap id="t2"><caption><p>Table 2. Estimates</p></caption><table>
<tr><th>ATT</th><th>SE</th></tr><tr><td>−0.7</td><td>0.2</td></tr></table></table-wrap>
<disp-formula id="eq1">ΔY = βD + ε</disp-formula>
<fn id="fn1"><p>Standard errors are clustered by prefecture.</p></fn>
</sec></body><back><ref-list><title>References</title><ref id="r1">Author (2024).</ref></ref-list></back></article>'''.encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def success(stdout=b'', stderr=b''):
    return subprocess.CompletedProcess([], 0, stdout=stdout, stderr=stderr)


def mock_pdf(call, **kw):
    if call[0] == 'pdftotext':
        if '-v' in call:
            return success(stderr=b'pdftotext version fixture-1\n')
        texts = [NATIVE, '', 'The identifying variation is regional.\n']
        return success(''.join(text + '\f' for text in texts[:int(call[call.index('-l')+1])]).encode())
    if call[0] == 'pdfinfo':
        return success(b'Title: Regional employment statistics\nPages: 3\n')
    if call[0] == sys.executable:
        return success(json.dumps({'page': {'page': 1, 'ocr': True, 'blocks': [
            {'kind': 'caption', 'text': OCR, 'bbox': [10, 20, 80, 50]}]}, 'tool_version': 'fixture-2'}).encode())
    raise AssertionError(call)


def two_page_pdf():
    stream = b'BT /F1 18 Tf 50 700 Td (Employment increases by 2.6 points.) Tj ET'
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 7 0 R >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
               b'<< /Length 0 >>\nstream\nendstream']
    raw, offsets = bytearray(b'%PDF-1.4\n'), [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(raw)
    raw.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:
        raw.extend(f'{offset:010d} 00000 n \n'.encode())
    raw.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(raw)


class LiteratureSourceTextTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def extract(self, raw, kind, **kw):
        result = search.extract_source(raw, kind, **kw)
        self.assertEqual(result['raw_sha256'], sha(raw))
        self.assertEqual(result['extractor_version'], search.EXTRACTOR_VERSION)
        for i, page in enumerate(result['pages'], 1):
            self.assertEqual(page['page'], i)
            self.assertEqual(page['text_sha256'], sha(page['text'].encode('utf-8')))
            self.assertNotIn('\r', page['text'])
            for locator in page['locators']:
                self.assertLess(locator['start'], locator['end'])
                self.assertLessEqual(locator['end'], len(page['text']))
        return result

    def doc(self, raw, kind='text', **fields):
        path = self.root / ('original.' + kind)
        path.write_bytes(raw)
        return {'id': 'wage-floor', 'path': str(path), 'format': kind, **fields}

    def corpus(self, docs, name='corpus', reuse=None):
        return search.corpus(sources, {'query': 'employment estimate', 'documents': docs, 'limit': 10},
                             self.root / name, reuse)

    def record(self, name='corpus'):
        return self.root / name / 'source_record.json'

    def test_html_sections_tables_and_public_link_ranges(self):
        raw = '''<html><head><title>Regional employment report</title><script>not evidence</script></head>
        <body><nav>navigation</nav><main><h1 id="results">Results</h1><section><h2>Estimates</h2>
        <p>Employment rose 2.6 points. See <a href="tables.html#t2">Table 2</a>.</p>
        <table id="t2"><tr><th>ATT</th><th>SE</th></tr><tr><td>2.6</td><td>0.7</td></tr></table>
        <div hidden>hidden estimate</div><p style="display:none">unpublished estimate</p>
        <template>template estimate</template><script>script estimate</script>
        <a href="javascript:void(0)">invalid link</a><a href="http://localhost/private">private link</a>
        </section><h1>Inference</h1><p>Clustered standard errors.</p></main></body></html>'''.encode()
        result = self.extract(raw, 'html', source_url=URL)
        page = result['pages'][0]
        self.assertEqual(result['metadata']['title'], 'Regional employment report')
        for hidden in ('navigation', 'hidden estimate', 'unpublished estimate', 'template estimate', 'script estimate', 'not evidence'):
            self.assertNotIn(hidden, page['text'])
        links = [loc for loc in page['locators'] if loc['kind'] == 'link']
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['url'], 'https://example.org/policy/tables.html')
        self.assertEqual(links[0]['fragment'], 't2')
        self.assertEqual(page['text'][links[0]['start']:links[0]['end']], 'Table 2')
        row = next(loc for loc in page['locators'] if loc['kind'] == 'table_row' and '2.6' in page['text'][loc['start']:loc['end']])
        self.assertIn('0.7', page['text'][row['start']:row['end']])
        section = next(loc for loc in page['locators'] if loc['kind'] == 'section' and loc.get('element_id') == 'results')
        self.assertIn('Employment rose', page['text'][section['start']:section['end']])
        self.assertNotIn('Clustered standard errors', page['text'][section['start']:section['end']])

    def test_declared_cp932_html_and_latin1_http(self):
        japanese = '<meta charset="Windows-31J"><p>最低賃金の改定を識別する。</p>'
        result = self.extract(japanese.encode('cp932'), 'html')
        self.assertEqual(result['decoding']['codec'], 'cp932')
        self.assertEqual(result['decoding']['origin'], 'html')
        self.assertIn('最低賃金', result['text'])
        french = 'Évaluation de la politique fiscale.'
        result = self.extract(french.encode('latin-1'), 'text', content_type='text/plain; charset=ISO-8859-1')
        self.assertEqual(result['text'], french)
        self.assertEqual(result['decoding']['error_count'], 0)

    def test_bom_and_conflicting_declarations(self):
        raw = '<meta charset="utf-8"><p>識別条件</p>'.encode('utf-16')
        result = self.extract(raw, 'html')
        self.assertIn('識別条件', result['text'])
        self.assertIn('conflicting_charset', result['issues'])
        self.assertEqual(result['document_validity'], 'needs_review')
        self.assertFalse(result['evidence_allowed'])
        self.assertEqual(self.extract('実質賃金'.encode('utf-8-sig'), 'text')['text'], '実質賃金')

    def test_ambiguous_or_invalid_charset_is_not_evidence(self):
        raw = '地域別最低賃金'.encode('cp932')
        ambiguous = self.extract(raw, 'text')
        self.assertIn('ambiguous_charset', ambiguous['issues'])
        self.assertEqual(ambiguous['document_validity'], 'needs_review')
        specified = self.extract(raw, 'text', options={'charset': 'cp932'})
        self.assertEqual(specified['text'], '地域別最低賃金')
        invalid = self.extract(b'ATT \xff', 'text', options={'charset': 'utf-8'})
        self.assertGreater(invalid['decoding']['error_count'], 0)
        self.assertFalse(invalid['evidence_allowed'])
        unknown = self.extract(b'estimate', 'text', options={'charset': 'not-a-codec'})
        self.assertIn('unknown_charset:specified', unknown['issues'])

    def test_jats_doi_tables_equation_footnote_and_references(self):
        result = self.extract(JATS, 'jats', expected_doi='https://doi.org/10.1234/WAGE-FLOOR')
        self.assertEqual(result['document_validity'], 'valid')
        self.assertEqual(result['metadata']['dois'], [DOI])
        self.assertTrue(result['metadata']['body_present'])
        page = result['pages'][0]
        for kind, ident, quote in [('section', 'ident', 'Parallel trends'), ('table', 't2', '−0.7'),
                                    ('equation', 'eq1', 'ΔY = βD + ε'), ('footnote', 'fn1', 'clustered'),
                                    ('reference', 'r1', 'Author (2024)')]:
            loc = next(loc for loc in page['locators'] if loc['kind'] == kind and loc.get('element_id') == ident)
            self.assertIn(quote, page['text'][loc['start']:loc['end']])
        mismatch = self.extract(JATS, 'xml', expected_doi='10.1234/other')
        self.assertIn('doi_unconfirmed_or_mismatch', mismatch['issues'])
        self.assertFalse(mismatch['evidence_allowed'])

    def test_invalid_xml_and_nonexpansion(self):
        for raw in (b'<article><body>', b'<!DOCTYPE article [<!ENTITY local "unverified">]><article>&local;</article>'):
            result = self.extract(raw, 'jats')
            self.assertEqual(result['document_validity'], 'error')
            self.assertEqual(result['pages'], [])
            self.assertEqual(result['receipts'][0]['reason'], 'invalid_xml')
        raw = b'<!DOCTYPE article SYSTEM "https://example.org/jats.dtd"><article><body><p>Estimate.</p></body></article>'
        with patch.object(sources, 'urlopen', side_effect=AssertionError('no network')):
            result = self.extract(raw, 'xml')
        self.assertIn('Estimate.', result['text'])

    def test_abstract_is_not_full_text(self):
        abstract = b'<article><front><article-meta><abstract><p>We estimate a LATE.</p></abstract></article-meta></front></article>'
        for raw, kind in ((abstract, 'jats'), (b'<h1>Abstract</h1><p>We estimate a LATE.</p>', 'html'),
                          (b'Abstract: We estimate a LATE.', 'text')):
            result = self.extract(raw, kind)
            self.assertIn('abstract_or_metadata_only', result['issues'])
            self.assertFalse(result['evidence_allowed'])

    def test_short_notice_verification_and_stale_hash(self):
        raw = '最低賃金の改定は十月一日から施行する。'.encode()
        check = {'actor': 'researcher', 'reason': 'official one-page effective-date notice', 'raw_sha256': sha(raw),
                 'locator': {'page': 1, 'start': 0, 'end': len(raw.decode())}, 'text_sha256': sha(raw)}
        result = self.extract(raw, 'text', options={'short_verification': check})
        self.assertEqual(result['document_validity'], 'short')
        self.assertTrue(result['verified_short'])
        self.assertEqual(result['short_verification'], check)
        check['raw_sha256'] = 'wrong'
        self.assertFalse(self.extract(raw, 'text', options={'short_verification': check})['verified_short'])
        long_cjk = ('地域別最低賃金の適用範囲を都道府県ごとに定める。' * 3).encode()
        self.assertEqual(self.extract(long_cjk, 'text')['document_validity'], 'valid')

    def test_wall_error_empty_and_pdf_format_mismatch(self):
        for body, kind, expected in ((b'<h1>Access denied</h1>', 'html', 'restricted'),
                                      (b'<h1>404 Not Found</h1>', 'html', 'error'),
                                      (b'<html><script>noise</script></html>', 'html', 'error'),
                                      (b'<h1>Policy briefing</h1>', 'pdf', 'error'),
                                      (b'<h1>Access denied</h1>', 'pdf', 'restricted')):
            result = self.extract(body, kind)
            self.assertEqual(result['document_validity'], expected)
            self.assertFalse(result['evidence_allowed'])

    def test_pdf_native_pages_preserved_and_only_empty_page_ocr(self):
        with patch.object(search.subprocess, 'run', side_effect=mock_pdf) as run:
            result = self.extract(PDF, 'pdf', options={'ocr_language': 'jpn+eng'})
        self.assertEqual([p['quality']['method'] for p in result['pages']], ['pdftotext', 'ocr', 'pdftotext'])
        self.assertEqual(result['pages'][0]['text'], NATIVE)
        self.assertEqual(result['metadata']['title'], 'Regional employment statistics')
        self.assertEqual(result['metadata']['physical_page_count'], 3)
        page = result['pages'][1]
        self.assertIn(OCR, page['text'])
        self.assertEqual(page['quality']['confidence'], 'unknown')
        self.assertEqual(page['quality']['language'], 'jpn+eng')
        self.assertTrue(page['quality']['complete'])
        self.assertTrue(page['quality']['needs_review'])
        self.assertEqual(page['locators'][0]['bbox'], [10, 20, 80, 50])
        self.assertEqual(result['document_validity'], 'needs_review')
        call = run.call_args_list[-1]
        self.assertEqual(call.args[0][-3], '2')
        self.assertEqual(call.args[0][-1], 'jpn+eng')
        self.assertIn('exemplars.extract_pdf', call.args[0][3])
        self.assertLessEqual(call.kwargs['timeout'], 60)
        self.assertEqual(result['pages'][0]['quality']['receipt']['tool_version'], 'pdftotext version fixture-1')

    def test_real_pdf_keeps_physical_page_numbers(self):
        if shutil.which('pdftotext') is None:
            result = self.extract(two_page_pdf(), 'pdf')
            self.assertEqual(result['receipts'][0]['reason'], 'missing_dependency')
            return
        result = self.extract(two_page_pdf(), 'pdf', options={'ocr_language': None})
        self.assertEqual(len(result['pages']), 2)
        self.assertIn('Employment increases by 2.6 points.', result['pages'][0]['text'])
        self.assertEqual(result['pages'][1]['quality']['receipt']['reason'], 'ocr_disabled')
        self.assertTrue(search.page_evidence_allowed(result, result['pages'][0]))
        self.assertFalse(search.page_evidence_allowed(result, result['pages'][1]))

    def test_real_image_pdf_ocr_or_missing_dependency_receipt(self):
        if shutil.which('pdftotext') is None:
            result = self.extract(two_page_pdf(), 'pdf')
            self.assertEqual(result['receipts'][0]['reason'], 'missing_dependency')
            return
        if importlib.util.find_spec('pymupdf') is None:
            result = self.extract(two_page_pdf(), 'pdf')
            self.assertEqual(result['pages'][1]['quality']['receipt']['reason'], 'missing_pymupdf')
            return
        import pymupdf
        with pymupdf.open() as pdf, pymupdf.open() as raster:
            page = pdf.new_page()
            page.insert_text((60, 80), 'Employment increases by 2.6 points.', fontsize=18)
            source = raster.new_page()
            source.insert_text((60, 80), 'Standard error: 0.7.', fontsize=22)
            page = pdf.new_page()
            page.insert_image(page.rect, pixmap=source.get_pixmap(dpi=150))
            raw = pdf.tobytes()
        result = self.extract(raw, 'pdf')
        page = result['pages'][1]
        self.assertTrue(page['quality']['needs_review'])
        if page['quality']['complete']:
            self.assertIn('Standard error: 0.7.', page['text'])
            self.assertTrue(page['quality']['receipt']['ocr_used'])
        else:
            self.assertIn(page['quality']['receipt']['reason'], {'ocr_or_language_data_unavailable', 'empty_ocr'})

    def test_ocr_review_requires_matching_original_and_page_hash(self):
        with patch.object(search.subprocess, 'run', side_effect=mock_pdf):
            first = self.extract(PDF, 'pdf')
            check = {'page': 2, 'raw_sha256': sha(PDF), 'text_sha256': first['pages'][1]['text_sha256'],
                     'actor': 'researcher', 'basis': 'compared signed estimate and SE against page image'}
            result = self.extract(PDF, 'pdf', options={'image_checks': [check]})
            self.assertTrue(search.page_evidence_allowed(result, result['pages'][1]))
            self.assertFalse(result['pages'][1]['quality']['needs_review'])
            check['text_sha256'] = 'stale'
            result = self.extract(PDF, 'pdf', options={'image_checks': [check]})
            self.assertFalse(search.page_evidence_allowed(result, result['pages'][1]))

    def test_pdf_missing_processor_timeout_and_page_limit(self):
        for failure, reason in ((FileNotFoundError(), 'missing_dependency'),
                                (subprocess.TimeoutExpired('pdftotext', 1), 'time_limit'),
                                (subprocess.CalledProcessError(2, 'pdftotext'), 'processor_failed')):
            with patch.object(search.subprocess, 'run', side_effect=failure):
                result = self.extract(PDF, 'pdf')
            self.assertEqual(result['document_validity'], 'error')
            self.assertEqual(result['receipts'][0]['reason'], reason)
        with patch.object(search.subprocess, 'run', side_effect=mock_pdf):
            result = self.extract(PDF, 'pdf', options={'max_pages': 1})
        self.assertEqual(len(result['pages']), 1)
        self.assertFalse(result['complete'])
        self.assertEqual(result['receipts'][-1]['reason'], 'page_limit')
        self.assertTrue(search.page_evidence_allowed(result, result['pages'][0]))

    def test_pdf_page_mapping_mismatch_blocks_evidence(self):
        def mismatched(call, **kw):
            if call[0] == 'pdfinfo':
                return success(b'Pages: 5\n')
            return mock_pdf(call, **kw)
        with patch.object(search.subprocess, 'run', side_effect=mismatched):
            result = self.extract(PDF, 'pdf')
        self.assertIn('page_count_mismatch', result['issues'])
        self.assertFalse(search.page_evidence_allowed(result, result['pages'][0]))
        self.assertFalse(result['complete'])

    def test_missing_ocr_dependency_leaves_native_pages_and_failure_receipt(self):
        def missing(call, **kw):
            if call[0] == sys.executable:
                return success(b'{"error":"ocr_or_language_data_unavailable"}')
            return mock_pdf(call, **kw)
        with patch.object(search.subprocess, 'run', side_effect=missing):
            result = self.extract(PDF, 'pdf')
        page = result['pages'][1]
        self.assertFalse(page['quality']['complete'])
        self.assertEqual(page['quality']['receipt']['reason'], 'ocr_or_language_data_unavailable')
        self.assertEqual(result['pages'][2]['page'], 3)
        self.assertFalse(result['complete'])

    def test_corpus_original_and_derived_hash_and_lf_reuse(self):
        raw = b'Employment estimate: 2.6 points.\r\nStandard error: 0.7.\r\n'
        doc = self.doc(raw, version='published')
        first = self.corpus([doc])['documents'][0]
        page = first['pages'][0]
        self.assertEqual(Path(doc['path']).read_bytes(), raw)
        self.assertEqual(Path(page['text_path']).read_bytes(), raw.replace(b'\r\n', b'\n'))
        self.assertEqual(first['raw_sha256'], sha(raw))
        self.assertEqual(page['source_id'], sha(b'wage-floor\0' + b'1'))
        second = self.corpus([doc], 'again', self.record())['documents'][0]
        self.assertTrue(second['reused'])
        self.assertEqual(second['extraction_sha256'], first['extraction_sha256'])
        self.assertEqual(second['pages'][0], page)
        path = self.record('again')
        result = search.corpus_passage(path, sha(path.read_bytes()), 'wage-floor', 1, 0, 10)
        self.assertEqual(result['passage']['quote'], 'Employment')
        self.assertTrue(result['passage']['evidence_allowed'])
        Path(page['text_path']).write_text('tampered', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'conflicting bytes'):
            self.corpus([doc], 'third', self.record())

    def test_legacy_extraction_same_text_revalidates_annotations(self):
        doc = self.doc(b'Employment estimate: 2.6 points.', propositions={'measurement': {
            'claim': 'Employment effect', 'page': 1, 'start': 0, 'end': 10}})
        record = self.corpus([doc])
        old = record['documents'][0]
        old['extractor_version'] = 'canonical-page-text-v1'
        for key in ('extraction', 'extraction_context', 'extraction_options', 'extraction_sha256', 'document_validity'):
            old.pop(key)
        for page in old['pages']:
            page.pop('quality'); page.pop('locators')
        record['corpus_sha256'] = search._corpus_hash(record['documents'])
        sources.save_record(self.root / 'legacy', record)
        fresh = deepcopy(doc)
        fresh.pop('propositions')
        new = self.corpus([fresh], 'new', self.record('legacy'))['documents'][0]
        self.assertEqual(new['propositions'], old['propositions'])
        self.assertEqual(new['pages'][0]['text_sha256'], old['pages'][0]['text_sha256'])
        self.assertEqual(new['extraction_history'][0]['extractor_version'], 'canonical-page-text-v1')
        self.assertEqual(new['extraction_history'][0]['pages'][0]['source_id'], old['pages'][0]['source_id'])

    def test_derived_text_change_requires_explicit_annotations(self):
        doc = self.doc(b'Employment estimate.\r\nStandard error.', propositions={'measurement': {
            'claim': 'Employment effect', 'page': 1, 'start': 0, 'end': 10}})
        record = self.corpus([doc])
        original = record['documents'][0]
        old_page = original['pages'][0]
        old_page['text'] = old_page['text'].replace('\n', '\r\n')
        old_page['text_sha256'] = sha(old_page['text'].encode())
        old_page['text_path'] = str(self.root / 'old-crlf.txt')
        Path(old_page['text_path']).write_bytes(old_page['text'].encode())
        original['extractor_version'] = 'canonical-page-text-v1'
        original.pop('extraction_sha256')
        record['corpus_sha256'] = search._corpus_hash(record['documents'])
        sources.save_record(self.root / 'legacy', record)
        reopened = {k: doc[k] for k in ('id', 'path', 'format')}
        with self.assertRaisesRegex(ValueError, 'explicit propositions'):
            self.corpus([reopened], 'new', self.record('legacy'))
        reopened.update(propositions=[], relations=[], uses=[])
        new = self.corpus([reopened], 'new', self.record('legacy'))['documents'][0]
        self.assertNotEqual(new['pages'][0]['text_sha256'], old_page['text_sha256'])
        self.assertEqual(new['raw_sha256'], original['raw_sha256'])
        self.assertEqual(new['extraction_history'][0]['pages'][0]['text_sha256'], old_page['text_sha256'])
        self.assertEqual(new['extraction_history'][0]['annotations']['propositions'], original['propositions'])
        self.assertEqual(new['propositions'], [])
        self.assertEqual(Path(old_page['text_path']).read_bytes(), old_page['text'].encode())

    def test_corpus_restricted_and_missing_original_record_differ(self):
        record = self.corpus([self.doc(b'<h1>Access denied</h1>', 'html'),
                              {'id': 'metadata', 'path': None, 'format': 'metadata'}])
        wall, missing = record['documents']
        self.assertEqual(wall['document_validity'], 'restricted')
        self.assertEqual(wall['body_status'], 'unavailable')
        self.assertEqual(missing['body_status'], 'missing')
        self.assertEqual(missing['extraction']['issues'], ['original_missing'])
        self.assertEqual(record['ranked_passages'], [])

    def test_unverified_ocr_ranges_viewable_not_evidence(self):
        doc = self.doc(PDF, 'pdf')
        with patch.object(search.subprocess, 'run', side_effect=mock_pdf):
            result = self.corpus([doc])
            record = self.record()
            digest = sha(record.read_bytes())
            viewed = search.corpus_passage(record, digest, doc['id'], 2)
            self.assertEqual(viewed['reading_status'], 'returned_unverified_range')
            self.assertFalse(viewed['passage']['evidence_allowed'])
            self.assertIn(OCR, viewed['passage']['quote'])
            self.assertNotIn(2, {p['page'] for p in result['ranked_passages']})
            with self.assertRaisesRegex(ValueError, 'original-image review'):
                search.verified_passage(result['documents'][0], 2)
            doc['propositions'] = {'measurement': {'claim': 'Estimated effect', 'page': 2, 'start': 0, 'end': 10}}
            with self.assertRaisesRegex(ValueError, 'original-image review'):
                self.corpus([doc], 'unverified')
            doc['extraction_options'] = {'image_checks': [{'page': 2, 'raw_sha256': sha(PDF),
                'text_sha256': viewed['passage']['text_sha256'], 'actor': 'researcher', 'basis': 'checked original page image'}]}
            verified = self.corpus([doc], 'verified')['documents'][0]
            self.assertIn('measurement', verified['propositions'])
            self.assertFalse(verified['pages'][1]['quality']['needs_review'])

    def test_fetch_retains_acquisition_and_extraction_separately(self):
        raw = b'<h1>Identification</h1><p>ATT measures effects in treated regions.</p>'
        original = self.root / 'original.html'
        original.write_bytes(raw)
        response = {'retrieval_url': URL, 'raw_path': str(original), 'raw_sha256': sha(raw),
                    'body_path': str(original), 'body_sha256': sha(raw), 'content_type': 'text/html'}
        with patch.object(sources, 'retrieve', return_value=(raw, response)):
            result = sources.fetch(URL, self.root / 'fetch', extract=True)
        self.assertEqual(result['acquisition_status'], 'ok')
        self.assertEqual(result['extraction_status'], 'short')
        doc = result['document']
        self.assertEqual(doc['sha256'], response['body_sha256'])
        self.assertEqual(Path(doc['pages'][0]['text_path']).read_bytes(), doc['pages'][0]['text'].encode())
        self.assertEqual(original.read_bytes(), raw)
        raw = b'<h1>Access denied</h1>'
        with patch.object(sources, 'retrieve', return_value=(raw, {**response, 'raw_sha256': sha(raw), 'body_sha256': sha(raw)})):
            result = sources.fetch(URL, self.root / 'restricted', extract=True)
        self.assertEqual(result['acquisition_status'], 'ok')
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['extraction_status'], 'restricted')
        self.assertTrue((self.root / 'restricted/source_record.json').is_file())


if __name__ == '__main__':
    unittest.main()
