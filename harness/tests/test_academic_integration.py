"""I1: trace a synthetic DiD and IV manuscript from original editions to release.

The host supplies deterministic author decisions, not a scientific endorsement.
All source, sentence, revision, finish, and publication checks use their owners.
"""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))
sys.path.insert(0, str(ROOT / 'skills/econ-literature/scripts'))
import paragraph as paragraph
import research_search as search
import research_sources as sources
import sentence_annotation as sentence
from revision_diff import apply_hunks
from test_revision_review import check
from test_writing_requirements import Host, evidence_fixture


PRIVATE_INTENT = 'PRIVATE-INTENT: consider a robustness exercise before discussing policy.'
PRIVATE_COMMENT = 'PRIVATE-REFEREE: use a less ambiguous verb for the standard error.'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def span(body, quote):
    start = body.index(quote)
    return {'start': start, 'end': start + len(quote), 'quote': quote}


def rewrite_tree(value, replacements):
    if isinstance(value, str):
        for before, after in replacements:
            value = value.replace(before, after)
        return value
    if isinstance(value, list):
        return [rewrite_tree(v, replacements) for v in value]
    if isinstance(value, dict):
        return {k: rewrite_tree(v, replacements) for k, v in value.items()}
    return value


def writing_design(method):
    """Reuse the W1 contract shape; the DiD case regenerates every evidence binding."""
    brief, blueprint, specs, catalog, rules = evidence_fixture()
    if method == 'IV':
        return brief, blueprint, specs, catalog, rules
    replacements = [
        ('The IV estimate is −0.12 for compliers in 2018–2020.',
         'The DiD ATT is +2.6 pp for treated prefectures in 2018–2020.'),
        ('The clustered standard error is 0.04.', 'The clustered standard error is 0.7 pp.'),
        ('lowered the outcome among compliers', 'raised employment in treated prefectures'),
        ('local treatment effect', 'average effect on treated prefectures'),
        ('local effect', 'effect on treated prefectures'),
        ('IV', 'DiD'), ('LATE', 'ATT'), ('compliers', 'treated prefectures'),
        ('all residents', 'all prefectures'), ('late', 'att'),
    ]
    # Do not carry an IV source hash or an IV end offset into the DiD case.
    brief, blueprint, specs = [rewrite_tree(v, replacements) for v in (brief, blueprint, specs)]
    blueprint['scope_note_paragraph_ids'] = {'att': ['p1']}
    graph = blueprint['argument_structure']
    catalog = paragraph.normalize_sources({sid: {'text': rewrite_tree(row['text'], replacements)}
                                           for sid, row in catalog.items()})
    graph['source_manifest'] = {sid: src['sha256'] for sid, src in catalog.items()}
    for node, spec in zip(graph['nodes'][1:], specs):
        sid = spec['required_content'][0]['source_id']
        quote = catalog[sid]['text']
        exact = span(quote, quote)
        node['source_refs'] = [{'source_id': sid, 'source_sha256': catalog[sid]['sha256'], **exact}]
        spec['required_content'][0]['source_location'] = exact
    for node, spec in zip(graph['nodes'][1:], specs):
        spec.update(paragraph._argument_io().paragraph_argument(graph, node['node_id']))
    return brief, blueprint, specs, catalog, rules


class AnnotatedHost(Host):
    """Return the finalized annotation, not the old specification's wording."""
    def __call__(self, task):
        if task['operation'] != 'writing:paragraph':
            return super().__call__(task)
        payload = task['payload']
        value = {'paragraph_id': payload['specification']['paragraph_id'],
                 'text': payload['sentence_annotation']['text'], 'binding': payload['binding']}
        raw = json.dumps(value, ensure_ascii=False)
        event_id = str(len(self.events) + 1)
        result = {'worker_id': 'writer', 'event_id': event_id, 'input_sha256': task['input_sha256'],
                  'return_text': raw, 'turn_ref': 'turn-' + event_id}
        self.events[event_id] = {**result, 'return_sha256': paragraph.sha(raw), 'status': 'completed',
                                 'execution_kind': 'single-agent-sequential'}
        return result


class AcademicIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        # Only the pre-existing hand-rule selection is needed for synthetic text;
        # the independent policy/slopmine check covers the generated rule cache.
        env = patch.dict(os.environ, {'ERS_SLOP_HAND_ONLY': '1', 'PLUGIN_DATA': str(self.root / 'state'),
                                      'ERS_HARNESS_ROLE': 'research'})
        env.start()
        self.addCleanup(env.stop)

    def write(self, path, text):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def ref(self, path):
        return {'path': str(path.relative_to(self.root)), 'sha256': sha(path.read_bytes())}

    def corpus(self, method, claims, alternative):
        """Create two editions of one study; only the older source is adopted."""
        docs = []
        for version, text_claims in [('working-2024', claims), ('journal-2025', [alternative, claims[1]])]:
            body = ('An independent synthetic report of municipal labor-market outcomes. '
                    'The identifying comparison is specific to the policy eligibility rule.\n'
                    + '\n'.join(text_claims) + '\nThe authors discuss sampling uncertainty and external validity.')
            path = self.write(f'data/{version}.txt', body)
            evidence = []
            for i, claim in enumerate(text_claims, 1):
                exact = span(body, claim)
                exact.pop('quote')
                evidence.append({'id': f'n{i}', 'kind': 'result', 'claim': claim,
                                 'attribution': {'actor': 'Synthetic author', 'role': 'author'},
                                 'evidence': [{'page': 1, **exact}]})
            docs.append({'id': version, 'path': str(path), 'format': 'text', 'version': version,
                         'paper_id': f'study-{method}', 'propositions': evidence,
                         'metadata': {'title': f'Synthetic {method} estimates', 'year': 2024 if version == 'working-2024' else 2025,
                                      'authors': ['Synthetic author'], 'language': 'en',
                                      'url': 'https://example.org/' + version},
                         'reading_observations': [{'kind': 'ai_inspected', 'reader': 'fixture-reader',
                                                   'basis': 'synthetic original',
                                                   'evidence': [{'page': 1, 'start': 0, 'end': len(body)}]}],
                         'research_selection': {'status': 'adopted' if version == 'working-2024' else 'excluded',
                                                'reason': 'Different specification and population in the journal edition.',
                                                'actor': 'fixture-author', 'authority': 'researcher'}})
        record = search.corpus(sources, {'query': method + ' identifying assumptions', 'documents': docs, 'limit': 5},
                               self.root / 'work/corpus')
        path = self.root / 'work/corpus/source_record.json'
        adopted = next(d for d in record['documents'] if d['id'] == 'working-2024')
        published = next(d for d in record['documents'] if d['id'] == 'journal-2025')
        self.assertEqual(adopted['paper_id'], published['paper_id'])
        self.assertNotEqual(adopted['raw_sha256'], published['raw_sha256'])
        extracts = []
        for i, claim in enumerate(claims, 1):
            extracts.append({'extract_id': f'extract-n{i}', 'issue_id': 'identified-effect',
                             'claim_id': f'working-2024:n{i}', 'fragments': [
                {'passage_id': f'passage-n{i}', 'document_id': adopted['id'], 'version': adopted['version'],
                 'raw_sha256': adopted['raw_sha256'], 'page': 1, 'language': 'en',
                 **span(adopted['pages'][0]['text'], claim)}]})
        ref = {'path': str(path.relative_to(self.root)), 'sha256': sha(path.read_bytes()),
               'proposition_ids': [e['claim_id'] for e in extracts]}
        result = search.evidence_extracts(path, ref['sha256'], extracts)['extracts']
        self.assertEqual([e['quote'] for e in result], claims)
        # Reject an otherwise byte-correct quote attributed to the excluded edition.
        wrong = copy.deepcopy(extracts)
        wrong[0]['fragments'][0]['version'] = published['version']
        with self.assertRaisesRegex(ValueError, 'document and edition'):
            search.evidence_extracts(path, ref['sha256'], wrong)
        self.assertEqual(search.evidence_extracts(path, ref['sha256'], extracts)['extracts'], result)
        return ref, result

    def create_run(self, method, brief, blueprint, specs, catalog, rules, extracts):
        # The exact passages used in the brief are supplied by L08, with a
        # full corpus reference retained for the R14 evidence contract below.
        for sid, extract in zip(('s1', 's2'), extracts):
            passage = extract['fragments'][0]
            self.assertEqual(catalog[sid]['sha256'], passage['quote_sha256'])
            catalog[sid]['literature'] = {k: extract[k] for k in
                                         ('claim_id', 'proposition_sha256', 'document_id', 'version', 'raw_sha256')}
        blueprint['requirements'] = paragraph.seal_requirements(brief, catalog)
        coverage = paragraph.requirement_coverage(blueprint)
        self.assertEqual(coverage['requirement_paragraph_ids'], {'estimate': ['p1'], 'precision': ['p2'], 'page-limit': []})
        self.assertFalse(coverage['missing_content_requirements'])
        run = paragraph.ParagraphRun.create(run_id='academic-' + method.lower(), request=brief['original_request'],
                    authority=brief['authority'], author_id='editor', operation='econ-writing:compose',
                    blueprint=blueprint, specifications=specs, sources=catalog, rules=rules, composition_mode='detailed')
        for i, (claim_ref, source_ref) in enumerate(zip(('n1', 'n2'), ('s1', 's2')), 1):
            pid, uid = f'p{i}', f'unit-{i}'
            text = catalog[source_ref]['text']
            intent = {'reader_gain': PRIVATE_INTENT if i == 2 else 'Identify the effect for the adopted population.',
                      'claim_ids': [claim_ref], 'source_refs': [source_ref], 'depends_on': [], 'intent_version': 1}
            run.freeze_sentence_intent(pid, uid, intent,
                expected_sha256=sentence.state_hash(run.state['sentence_annotations']))
            pending = sentence.current(run.state['sentence_annotations'])['pending_intent']
            self.assertEqual(pending['intent']['binding'], run.contract_binding(pid))
            self.assertNotIn(uid, sentence.current(run.state['sentence_annotations'])['units'])
            run.accept_sentence(uid, text, intent_sha256=pending['sha256'],
                expected_sha256=sentence.state_hash(run.state['sentence_annotations']))
            self.assertEqual(sentence.current(run.state['sentence_annotations'])['units'][uid]['intent'], pending)
        host = AnnotatedHost()
        self.integrate(run, host)
        return run, host

    def integrate(self, run, host):
        run.write(host, host.observe)
        run.integrate_manuscript(host, host.observe)
        self.assertTrue(run.state['manuscript']['text'])

    def approve_revision(self, run):
        uid = 'unit-2'
        unit = sentence.current(run.state['sentence_annotations'])['units'][uid]
        replacement = unit['text'].replace('error is ', 'error equals ')
        run.record_comment(run.review_target('unit', uid), comment_id='precision-wording', reviewer_id='referee',
                           original=PRIVATE_COMMENT, diagnostic_id='precision-wording')
        def decide(action, **kwargs):
            return run.review_comment('precision-wording', action,
                actor_id=run.state['author_id'], expected_sha256=run.comment_status('precision-wording')['latest_sha256'],
                reason='Keep the value and sampling interpretation; change the reporting verb.', authority='author', **kwargs)
        decide('propose', proposal={'replacement': replacement})
        accepted = decide('accept')
        edit = run.apply_revision('precision-wording', expected_sha256=accepted['sha256'], packet=run.editing_packet(),
                                  reason='The reporting verb is clearer without changing the estimate.', authority='author')
        self.assertEqual(edit['status'], 'applied', edit['research_candidates'])
        current = sentence.current(run.state['sentence_annotations'])['units'][uid]
        self.assertGreater(current['generation'], unit['generation'])
        self.assertEqual(current['text'], replacement)
        run.record_recheck(edit['sha256'], reviewer_id='referee', reason='The saved result and its unit are unchanged.',
                           evidence=[{'unit_id': uid, 'generation': current['generation'], 'quote': replacement}])
        self.assertEqual(run.comment_status('precision-wording')['status'], 'accepted')
        return replacement

    def finalize_checklist(self, run):
        for item in run.final_checklist()['items']:
            if item['mode'] != 'human':
                continue
            now = run.final_checklist()
            current = next(c for c in now['items'] if c['check_id'] == item['check_id'])
            run.confirm_final_check(current['check_id'], checklist=now,
                dispositions=[{'candidate_id': c['candidate_id'], 'decision': 'confirmed',
                               'reason': 'Inspected the adopted original, estimate and uncertainty.'} for c in current['candidates']],
                evidence='Compare with the verified original passages and the current author decisions.')
        self.assertTrue(run.final_checklist()['passed'])

    def exercise(self, method, alternative):
        brief, blueprint, specs, catalog, rules = writing_design(method)
        claims = [catalog[key]['text'] for key in ('s1', 's2')]
        corpus_ref, extracts = self.corpus(method, claims, alternative)
        run, host = self.create_run(method, brief, blueprint, specs, catalog, rules, extracts)
        original_revision = len(run.state['sentence_annotations']['history'])
        original = run.export_record('markdown')['text']
        original_path = self.write('work/original.md', original)
        replacement = self.approve_revision(run)
        self.integrate(run, host)
        self.finalize_checklist(run)
        body = run.state['manuscript']['text']
        self.assertEqual(body, original.replace(claims[1], replacement))
        revised_path = self.write('work/draft.md', body)
        run.save(self.root / 'work/run.json')
        self.assertEqual(run.export_record('markdown', revision=original_revision)['text'], original)
        fixed = {'fixed': [{'id': 'estimate', 'text': claims[0], 'sha256': paragraph.sha(claims[0])}]}
        evidence = {'manuscript': self.ref(original_path), 'corpus': corpus_ref, 'sources': {}, 'claims': []}
        request = {'original': 'work/original.md', 'draft': 'work/draft.md', 'paragraph_state': 'work/run.json',
                   'original_unit_revision': original_revision, 'contract': fixed,
                   'evidence_contract': evidence, 'genre': 'paper', 'profile': 'specialist'}
        # Finish through the real legacy and revised entry point and keep its
        # receipt, not a stubbed W6 provider contract.
        worksheet = self.write('work/topic.md', '# Research results\nStatus: closed\nCurrent step: 7\nNext action: none\n' +
             ''.join('## ' + name + '\n' + ('Decision: adopt the working-paper estimate [user]\nSpecification changes: 0\n'
                 if name.startswith('6.') else 'Saved calculation MC-TEST-01 [user]\n') for name in check.SECTIONS))
        event = {'session_id': method, 'cwd': str(self.root), 'prompt': 'Report the estimate.'}
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(event))), redirect_stdout(io.StringIO()):
            check.main('UserPromptSubmit')
        legacy = check.finish(worksheet, body, method)
        self.assertNotIn('revision_review', legacy)
        finished = check.finish(worksheet, body, method, revision_request=request, revision_output='work/review.json')
        report = finished['revision_review']
        self.assertTrue(report['machine_pass'], report['coverage'])
        self.assertTrue(report['legacy_pass'])
        self.assertFalse(report['scientific_approval'])
        self.assertEqual(set(report['coverage'].values()), {'executed'})
        diff = report['checks']['difference']['result']
        self.assertEqual(apply_hunks(original, diff['hunks']), body)
        self.assertTrue(any('n2' in change['claim_ids'] for change in report['changes']))
        evidence_result = report['checks']['evidence']['result']
        manifest = evidence_result['source_manifest']['sources']
        self.assertEqual({r['version'] for r in manifest}, {'working-2024'})
        self.assertEqual({r['original_sha256'] for r in manifest}, {extracts[0]['raw_sha256']})
        self.assertEqual(check.answer_problem(worksheet), None)
        receipt = json.loads(Path(finished['receipt_path']).read_text())
        self.assertEqual(receipt['revision_review']['sha256'], report['report_sha256'])
        self.assertEqual(Path(finished['answer_path']).read_text(), body)
        provider = check.revision_receipt_provider(self.root, report)
        self.assertTrue(provider(run.revision_input_sha256())['passed'])
        packet = run.packet(revision_receipt_provider=provider, compact=False)
        self.assertTrue(paragraph.validate_packet(packet, body)['valid'])
        self.assertTrue(packet['revision_receipt']['passed'])
        for fmt in ('markdown', 'quarto', 'latex', 'jsonl'):
            release = run.export_record(fmt, mode='release', include_private=True, revision_receipt_provider=provider)
            self.assertTrue(release['report']['publication']['valid'])
            self.assertFalse(release['report']['remaining'])
            self.assertEqual(release['report']['output_sha256'], paragraph.sha(release['text']))
            self.assertEqual(release, run.export_record(fmt, mode='release', include_private=True,
                                                        revision_receipt_provider=provider))
            self.assertIn(replacement, release['text'])
            self.assertIn(claims[0], release['text'])
            self.assertIn(PRIVATE_INTENT, release['private'])
            for private in (PRIVATE_INTENT, PRIVATE_COMMENT, 'Unconfirmed robustness check'):
                self.assertNotIn(private, release['text'])
                self.assertNotIn(private, json.dumps(release['report'], ensure_ascii=False))
        # A manuscript adopting the conflicting population/value must not pass
        # finish or overwrite the verified published answer and receipt.
        bad = body.replace(claims[0], alternative)
        self.write('work/bad.md', bad)
        previous_answer = Path(finished['answer_path']).read_bytes()
        previous_receipt = Path(finished['receipt_path']).read_bytes()
        with self.assertRaises(check.FinishError) as failure:
            check.finish(worksheet, bad, method, revision_request={**request, 'draft': 'work/bad.md',
                         'paragraph_state': None}, revision_output='work/review.json')
        self.assertEqual(failure.exception.result['code'], 'REVISION_MISMATCH')
        self.assertEqual(Path(finished['answer_path']).read_bytes(), previous_answer)
        self.assertEqual(Path(finished['receipt_path']).read_bytes(), previous_receipt)
        # Revision input hash covers metadata/requirements in addition to body bytes.
        run.update_metadata({'title': f'{method}: estimates and identifying population'})
        run.save(self.root / 'work/run.json')
        self.assertEqual(run.state['manuscript']['text'], body)
        self.assertFalse(provider(run.revision_input_sha256())['passed'])
        self.assertEqual(check.answer_problem(worksheet), 'STALE_REVISION_REVIEW')
        with self.assertRaises(ValueError):
            run.packet(revision_receipt_provider=provider)

    def test_did_working_paper_to_revision_and_publication(self):
        self.exercise('DiD', 'The DiD ATT is +2.6% for all prefectures in 2018–2020.')

    def test_iv_working_paper_to_revision_and_publication(self):
        self.exercise('IV', 'The IV estimate is −0.12 for all residents in 2018–2020.')


if __name__ == '__main__':
    unittest.main()
