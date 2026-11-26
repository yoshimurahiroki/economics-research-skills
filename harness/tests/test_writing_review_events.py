"""W5 review event, private learning and context-isolated reader regressions."""
import copy
from contextlib import redirect_stdout
import io
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paragraph as p
import sentence_annotation as s
import slop
from test_sentence_annotation import unit, value
from test_writing_requirements import evidence_fixture
from test_writing_review import imported_run, sentence_units, span


PUBLIC_BODY = {
    'p1': (
        '# Estimated effects\n\n'
        'The IV estimate is −0.12 for compliers in 2018–2020. '
        'The treated and comparison groups differ. '
        'This accounts for the change. '
        'A policy group effect follows. '
        'We use the resilience index. '
        'No one claims that firms face fixed costs. '
        '\n\n<!-- PRIVATE: unconfirmed placebo estimate. -->\n\n'
        '![Figure: Estimated effects among compliers](private/never-share-dataset.svg)\n\n'
        'The instrument shifts participation.[^1]\n\n'
        '[^1]: Eligibility was determined before selection.'
    ),
    'p2': (
        'The clustered standard error is 0.04. '
        'The IV estimate applies to all residents. '
        'The firm maximizes profits, for example when the entire market clears. '
        'The IV estimate is −0.12 for compliers in 2018–2020. '
        'The draft uses the same font as our seminar slides.'
    ),
}


def current_unit(run, uid):
    return value(run.state['sentence_annotations'])['units'][uid]


def unit_id(run, prefix, pid=None):
    matches = [r['unit_id'] for paragraph_id in (run.state['paragraphs'] if pid is None else [pid])
               for r in sentence_units(run, paragraph_id) if r['text'].startswith(prefix)]
    if len(matches) != 1:
        raise AssertionError(f'{prefix!r}: expected one matching unit, found {matches}')
    return matches[0]


def update_unit(run, uid, text):
    return run.apply_unit_change(
        {'op': 'update', 'unit_id': uid, 'patch': {'text': text},
         'reason': 'Author-approved wording adjustment.', 'authority': 'editor'},
        expected_sha256=s.state_hash(run.state['sentence_annotations']))


def update_brief(run, item, text):
    bp = copy.deepcopy(run.state['blueprint'])
    brief = copy.deepcopy(bp['requirements']['value'])
    next_revision = bp['requirements']['revision'] + 1
    bp['version'] = f'd{next_revision}'
    row = next(row for row in brief['requirements'] if row['item_id'] == item)
    row['text'] = text
    specs = [dict(row['spec'], blueprint_version=bp['version']) for row in run.state['paragraphs'].values()]
    return run.update_requirements(brief, bp, specs, summary='Clarify manuscript requirement',
                                   reason='Author approved revised requirement text.')


def load_exemplars():
    path = Path(p.__file__).resolve().parents[1] / 'skills/econ-writing/scripts/exemplars.py'
    spec = importlib.util.spec_from_file_location('w5_exemplars', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReaderHost:
    """Deterministic observed-return adapter; independent launches are explicit."""
    def __init__(self, response, worker_id='reader-one', independent=False):
        self.events = {}
        self.tasks = []
        self.response = response
        self.worker_id = worker_id
        self.execution_kind = 'independent-subagent' if independent else 'single-agent-sequential'

    def observe(self, event_id):
        return self.events[event_id]

    def __call__(self, task):
        self.tasks.append(copy.deepcopy(task))
        event_id = self.worker_id + '-event-' + str(len(self.tasks))
        output = self.response(task) if callable(self.response) else self.response
        raw = json.dumps(output, ensure_ascii=False)
        returned = {'worker_id': self.worker_id, 'event_id': event_id,
                    'input_sha256': task['input_sha256'], 'return_text': raw}
        if self.execution_kind == 'independent-subagent':
            launch_ref = event_id + '-launch'
            returned['launch_ref'] = launch_ref
            self.events[launch_ref] = {
                'worker_id': self.worker_id, 'input_sha256': task['input_sha256'],
                'status': 'completed', 'execution_kind': self.execution_kind,
            }
        else:
            returned['turn_ref'] = event_id + '-turn'
        self.events[event_id] = {**returned, 'execution_kind': self.execution_kind,
                                 'return_sha256': p.sha(raw), 'status': 'completed'}
        return returned


class ReviewFixture(unittest.TestCase):
    def setUp(self):
        self.run = imported_run(PUBLIC_BODY)
        self.estimate = unit_id(self.run, 'The IV estimate is', 'p1')
        self.precision = unit_id(self.run, 'The clustered standard error', 'p2')
        self.ambiguous = unit_id(self.run, 'This accounts for the change', 'p1')

    def assert_event_schema(self, event):
        import jsonschema
        schema = json.loads(Path(p.__file__).with_suffix('.schema.json').read_text())
        jsonschema.Draft202012Validator({**schema,'$ref':'#/$defs/WritingReviewEvent'}).validate(event)

    def assert_rejected_unchanged(self, call):
        before = copy.deepcopy(self.run.state)
        with self.assertRaises(ValueError):
            call()
        self.assertEqual(self.run.state, before)

    def restored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'review.json'
            self.run.save(path)
            restored = p.ParagraphRun.load(path, resume=False)
        # The detached run may be saved to a new path by another test.
        self.run._checkpoint_path = None
        return restored

    def comment(self, cid, kind, ident, original, *, generation=None, research_review=None):
        target = self.run.review_target(kind, ident, generation)
        return self.run.record_comment(target, comment_id=cid, reviewer_id='referee',
                                       original=original, diagnostic_id='finding-' + cid,
                                       research_review=research_review)

    def action(self, cid, action, *, actor_id=None, **kwargs):
        defaults = dict(actor_id=actor_id or ('referee' if action == 'review-ready' else 'editor'),
                        expected_sha256=self.run.comment_status(cid)['latest_sha256'],
                        reason='The stated recommendation and adopted evidence correspond.',
                        authority='Approved manuscript review.')
        return self.run.review_comment(cid, action, **(defaults | kwargs))

    def approved_replacement(self, cid, uid, replacement, *, learning_consent=False):
        self.comment(cid, 'unit', uid, 'Clarify the wording while preserving the result.')
        self.action(cid, 'propose', proposal={'replacement': replacement})
        return self.action(cid, 'accept', learning_consent=learning_consent)


class CommentEventTests(ReviewFixture):
    def test_old_comment_text_preserved_and_stale_events_refused(self):
        original = 'The IV estimate identifies only compliers; retain that population.'
        research_review = {'review_sha256':'e'*64,'finding_id':'local-effect-scope'}
        event = self.comment('scope', 'unit', self.estimate, original,
                             research_review=research_review)
        status = self.run.comment_status('scope')
        self.assertEqual(status['status'], 'open')
        self.assertEqual(status['original'], original)
        target = status['target']
        self.assert_rejected_unchanged(lambda: self.run.record_comment(
            {**target, 'generation': 999}, comment_id='missing', reviewer_id='referee',
            original=original, diagnostic_id='bad'))
        self.assert_rejected_unchanged(lambda: self.run.record_comment(
            {**target, 'sha256': 'f' * 64}, comment_id='bad-hash', reviewer_id='referee',
            original=original, diagnostic_id='bad'))
        self.assert_rejected_unchanged(lambda: self.run.record_comment(
            target, comment_id='scope', reviewer_id='referee',
            original='Rewritten comment.', diagnostic_id='bad'))
        self.action('scope', 'respond', reason='The authors retain the identified group.')
        self.assert_rejected_unchanged(lambda: self.action(
            'scope', 'accept', expected_sha256=event['sha256']))
        self.assert_rejected_unchanged(lambda: self.action(
            'scope', 'accept', actor_id='referee'))
        self.action('scope', 'propose', proposal={'replacement':
                    'For compliers in 2018–2020, the IV estimate is −0.12.'})
        self.action('scope', 'review-ready')
        self.assertEqual(self.run.comment_status('scope')['status'], 'review-ready')
        self.action('scope', 'accept')
        self.assertEqual(self.run.comment_status('scope')['status'], 'accepted')
        update_unit(self.run, self.precision, 'The clustered standard error equals 0.04.')
        self.assertEqual(self.run.comment_status('scope')['status'], 'accepted')
        update_unit(self.run, self.estimate, 'For compliers in 2018–2020, the IV estimate is −0.12.')
        self.assertNotIn(self.run.comment_status('scope')['status'], ('accepted', 'rejected'))
        loaded = self.restored()
        self.assertEqual(loaded.comment_status('scope')['original'], original)
        self.assertEqual(loaded.comment_status('scope')['research_review'],research_review)
        self.assertEqual(loaded.review_target('unit', self.estimate, target['generation']), target)

    def test_requirement_and_design_comments_track_their_item_not_whole_document(self):
        req = self.comment('population', 'requirement', 'estimate',
                           'State the group for which the instrument identifies an effect.')
        design = self.comment('precision', 'design', 'p2',
                              'Place the sampling uncertainty before the policy interpretation.')
        rtarget = self.run.comment_status('population')['target']
        dtarget = self.run.comment_status('precision')['target']
        self.action('population', 'review-ready')
        self.action('population', 'accept')
        update_brief(self.run, 'page-limit', 'Twelve pages')
        self.assertEqual(self.run.comment_status('population')['status'], 'accepted')
        self.assertEqual(self.run.comment_status('precision')['status'], 'open')
        self.assertEqual(self.run.review_target('requirement', 'estimate', rtarget['generation']), rtarget)
        self.assertEqual(self.run.review_target('design', 'p2', dtarget['generation']), dtarget)
        self.assertNotEqual(req['sha256'], design['sha256'])
        update_brief(self.run, 'estimate',
                     'The IV estimate is −0.12 for compliers in 2018–2020; state the local estimand.')
        self.assertNotIn(self.run.comment_status('population')['status'], ('accepted', 'rejected'))
        self.assertEqual(self.run.comment_status('precision')['status'], 'open')

    def test_retirement_requires_explicit_migration_and_fresh_review(self):
        self.comment('referent', 'unit', self.ambiguous, 'Specify whether this means treatment or selection.')
        before = self.run.comment_status('referent')['target']
        row = current_unit(self.run, self.ambiguous)
        self.run.apply_unit_change(
            {'op': 'replace', 'unit_ids': [self.ambiguous],
             'units': [unit('selection', 'Selection explains the change.', separator=row['separator'])],
             'reason': 'Replace an ambiguous referent.', 'authority': 'editor'},
            expected_sha256=s.state_hash(self.run.state['sentence_annotations']))
        self.assertEqual(self.run.comment_status('referent')['status'], 'orphan')
        self.assert_rejected_unchanged(lambda: self.action('referent', 'accept'))
        self.action('referent', 'migrate', target=self.run.review_target('unit', 'selection'))
        self.assertNotIn(self.run.comment_status('referent')['status'], ('accepted', 'rejected', 'orphan'))
        self.assert_rejected_unchanged(lambda: self.action('referent', 'accept'))
        self.action('referent', 'review-ready')
        self.action('referent', 'accept')
        self.assertEqual(self.run.comment_status('referent')['status'], 'accepted')
        self.assertEqual(self.run.review_target('unit', self.ambiguous, before['generation']), before)
        self.assertEqual(self.restored().comment_status('referent')['original'],
                         'Specify whether this means treatment or selection.')

    def test_checkpoint_preserves_event_history(self):
        self.comment('precision-note', 'unit', self.precision, 'Retain clustered standard errors.')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'review.json'
            self.run.save(path)
            stale = p.ParagraphRun.load(path, resume=False)
            self.action('precision-note', 'respond', reason='Clustering is stated in the result table.')
            self.run.save(path)
            stale.review_comment('precision-note', 'respond', actor_id='editor',
                                  expected_sha256=stale.comment_status('precision-note')['latest_sha256'],
                                  reason='Respond from an older copy.', authority='Author')
            with self.assertRaises(ValueError):
                stale.save(path)
            raw = json.loads(path.read_text())
            # Recomputing the outer snapshot digest cannot authorize a changed event.
            def change_original(value):
                if isinstance(value, dict):
                    if value.get('original') == 'Retain clustered standard errors.':
                        value['original'] = 'Delete the uncertainty statement.'
                        return True
                    return any(change_original(v) for v in value.values())
                if isinstance(value, list):
                    return any(change_original(v) for v in value)
                return False
            self.assertTrue(change_original(raw['state']))
            raw['sha256'] = p.content_hash(raw['state'])
            broken = Path(temp) / 'tampered.json'
            broken.write_text(json.dumps(raw))
            with self.assertRaises(ValueError):
                p.ParagraphRun.load(broken, resume=False)


class RevisionEventTests(ReviewFixture):
    def test_existing_diagnosis_links_to_exact_unit_and_preserves_disposition(self):
        body = self.run.compose_units('p1')['text']
        diagnosis = self.run.freeze_writing_diagnosis(['p1'],assessments=[{
            'kind':'intent-realization', 'target':span(body,'This accounts for the change.'),
            'reason':'Treatment status should be the explicit referent.',
            'evidence':{'unit_id':self.ambiguous}}])
        finding = next(row for row in diagnosis['candidates']
                       if row['kind']=='intent-realization' and
                       row['target']['quote']=='This accounts for the change.')
        diag_id = finding['diagnosis_id']
        self.assertIn(diag_id,self.run.revision_status()['remaining_diagnosis_ids'])
        original='Name the relevant treatment or selection mechanism.'
        self.assert_rejected_unchanged(lambda:self.run.record_comment(
            self.run.review_target('unit',self.precision),comment_id='wrong-unit',
            reviewer_id='referee',original=original,diagnostic_id=diag_id))
        self.run.record_comment(self.run.review_target('unit',self.ambiguous),
            comment_id='mechanism',reviewer_id='referee',original=original,
            diagnostic_id=diag_id)
        self.action('mechanism','propose',proposal={'replacement':'Selection accounts for the change.'})
        self.action('mechanism','reject',reason='The paper does not identify a selection mechanism.')
        self.assertNotIn(diag_id,self.run.revision_status()['remaining_diagnosis_ids'])
        self.assertEqual(self.restored().comment_status('mechanism')['original'],original)

    def test_edit_packet_reads_dictionary_and_attaches_versions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / 'private-config/project-lexicon.json'
            path.parent.mkdir()
            path.write_text(json.dumps({'version': 'policy-review-v1', 'entries': [{
                'id': 'comparison-group-name', 'term': 'comparison groups', 'action': 'watch',
                'context': 'treated', 'reason': 'Check the treatment and control definitions.',
                'positive': 'The treated and comparison groups differ.',
                'negative': 'Comparison groups in a classroom presentation.'
            }]}))
            project = slop.resolve(root)
            packet = self.run.editing_packet(project=project, genre='paper')
            self.assertIn('Unconfirmed robustness check', json.dumps(packet))
            self.assertEqual(packet['prose_report']['lexicon']['sha256'], project['sha256'])
            self.assertIn('comparison-group-name', json.dumps(packet['prose_report']))
            self.assertEqual(packet['bindings']['p1'], self.run.contract_binding('p1'))
            self.assertTrue(any(r['unit_id'] == self.estimate and
                                r['generation'] == current_unit(self.run,self.estimate)['generation']
                                for r in packet['spans']))
            self.assertEqual(packet['sources']['s1']['sha256'], self.run.state['sources']['s1']['sha256'])
            self.assertEqual(packet['sha256'], self.run.editing_packet(project=project, genre='paper')['sha256'])
            events = [row for row in self.run.state['writing_review']['events']
                      if row['event'] == 'editing-packet']
            self.assertEqual(len(events),1)
            self.assertEqual(events[0]['packet'],packet)
            self.assert_event_schema(events[0])
            candidates = [c for c in packet['unit_candidates'] if 'comparison groups' in c['span']['quote']]
            self.assertTrue(candidates)
            group = unit_id(self.run,'The treated and comparison groups')
            self.assertTrue(any(ref['unit_id']==group for c in candidates for ref in c['unit_refs']))
            restored = self.restored()
            self.assertEqual(restored.state['writing_review']['events'][-1],events[0])
            self.assertEqual(path.read_text(),json.dumps({'version': 'policy-review-v1', 'entries': [{
                'id': 'comparison-group-name', 'term': 'comparison groups', 'action': 'watch',
                'context': 'treated', 'reason': 'Check the treatment and control definitions.',
                'positive': 'The treated and comparison groups differ.',
                'negative': 'Comparison groups in a classroom presentation.'
            }]}))

    def test_apply_style_restore_new_generation_and_recheck(self):
        old = current_unit(self.run, self.precision)
        packet = self.run.editing_packet()
        accepted = self.approved_replacement('precision-style', self.precision,
            'The clustered standard error equals 0.04.')
        response = self.action('precision-style', 'respond', reason='The accepted revision retains the standard error.')
        event = self.run.apply_revision('precision-style', expected_sha256=response['sha256'],
                        packet=packet, reason='Use a finite verb.', authority='Author', automatic=True)
        self.assertEqual(event['acceptance_sha256'], accepted['sha256'])
        self.assertEqual(event['comment_head_sha256'], response['sha256'])
        now = current_unit(self.run, self.precision)
        self.assertEqual(now['text'], 'The clustered standard error equals 0.04.')
        self.assertGreater(now['generation'], old['generation'])
        self.assertIn('diff', event)
        self.assertIn('meaning', event)
        self.assert_event_schema(event)
        self.assert_rejected_unchanged(lambda: self.run.apply_revision('precision-style',
            expected_sha256=accepted['sha256'], packet=packet, reason='Retry old edit', authority='Author'))
        proof = [{'unit_id': self.precision, 'generation': now['generation'], 'quote': now['text']}]
        recheck = self.run.record_recheck(event['sha256'], reviewer_id='referee',
                                reason='The value and clustered uncertainty are preserved.', evidence=proof)
        self.assert_event_schema(recheck)
        self.assertEqual(recheck['diff']['inputs']['new'], event['after']['sha256'])
        latest = self.run.comment_status('precision-style')['latest_sha256']
        restore = self.run.apply_revision('precision-style', expected_sha256=latest,
                        packet=self.run.editing_packet(), reason='Restore the original parallel wording.',
                        authority='Author', restore_generation=old['generation'])
        self.assertEqual(current_unit(self.run,self.precision)['text'], old['text'])
        self.assertGreater(current_unit(self.run,self.precision)['generation'], now['generation'])
        self.assertNotEqual(restore['sha256'], event['sha256'])
        self.assertEqual(self.run.review_target('unit', self.precision, old['generation'])['generation'],
                         old['generation'])
        self.assert_rejected_unchanged(lambda: self.run.record_recheck(event['sha256'],
            reviewer_id='referee', reason='Old version cannot clear the new review.', evidence=proof))
        self.assertEqual(self.restored().revision_status(), self.run.revision_status())

    def test_drift_is_not_applied_as_a_wording_repair(self):
        cases = [
            ('The treatment increased employment by 2.6 percentage points.',
             'The treatment increased employment by 2.6 percent.'),
            ('The IV estimate is −0.12 for compliers.', 'The IV estimate is 0.12 for compliers.'),
            ('The IV estimate is −0.12 for compliers.', 'The IV estimate is −0.12 for all residents.'),
            ('The estimate does not identify the ATE.', 'The estimate identifies the ATE.'),
            ('The shock is associated with employment.', 'The shock caused employment.'),
            ('Firms pass costs to households.', 'Households pass costs to firms.'),
            ('The identification argument follows [@angrist1994].',
             'The identification argument follows [@angrist1995].')
        ]
        for old, proposed in cases:
            with self.subTest(old=old, proposed=proposed):
                self.run = imported_run({'p1':old, 'p2':PUBLIC_BODY['p2']})
                uid = unit_id(self.run, old, 'p1')
                packet = self.run.editing_packet()
                event = self.approved_replacement('drift', uid, proposed)
                outcome = self.run.apply_revision('drift', expected_sha256=event['sha256'],
                                                  packet=packet, reason='Test semantic drift.',
                                                  authority='Author', automatic=True)
                self.assertEqual(current_unit(self.run, uid)['text'], old)
                self.assertEqual(outcome['status'], 'research-reassessment-required')
                self.assertTrue(outcome['diff'])
                self.assertTrue(outcome['meaning'])

    def test_retained_candidate_reason_and_style_iteration_limit(self):
        old = current_unit(self.run, self.ambiguous)['text']
        self.comment('keep', 'unit', self.ambiguous,
                     'The text could replace the current causal connective.')
        self.action('keep', 'propose', proposal={'replacement': 'Selection accounts for the change.'})
        self.action('keep', 'reject', reason='Selection has not been established as the mechanism.')
        self.assertEqual(self.run.comment_status('keep')['status'], 'rejected')
        self.assertEqual(current_unit(self.run,self.ambiguous)['text'], old)
        for index, proposed in enumerate(('The clustered standard error equals 0.04.',
                                          'The clustered standard error is 0.04.',
                                          'The clustered standard error equals 0.04.')):
            cid = f'style-{index}'
            packet = self.run.editing_packet()
            approved = self.approved_replacement(cid, self.precision, proposed)
            kwargs = dict(expected_sha256=approved['sha256'], packet=packet,
                          reason='Revise the phrasing only.', authority='Author', automatic=True)
            if index < 2:
                result = self.run.apply_revision(cid, **kwargs)
                self.assertEqual(current_unit(self.run,self.precision)['text'], proposed)
                row = current_unit(self.run, self.precision)
                self.run.record_recheck(result['sha256'], reviewer_id='referee', reason='No semantic change.',
                                        evidence=[{'unit_id':self.precision,'generation':row['generation'],
                                                   'quote':row['text']}])
            else:
                self.assert_rejected_unchanged(lambda: self.run.apply_revision(cid, **kwargs))


class ReaderReviewTests(ReviewFixture):
    def test_review_event_schema_matches_live_contract(self):
        import jsonschema
        schema = json.loads(Path(p.__file__).with_suffix('.schema.json').read_text())
        jsonschema.Draft202012Validator.check_schema(schema)
        event_checker = jsonschema.Draft202012Validator({**schema,'$ref':'#/$defs/WritingReviewEvent'})
        packet_checker = jsonschema.Draft202012Validator({**schema,'$ref':'#/$defs/ReaderPacket'})
        comment = self.comment('population-schema', 'requirement', 'estimate',
                               'The estimand must specify the population.')
        event_checker.validate(comment)
        event_checker.validate(self.action('population-schema', 'respond'))
        packet = self.packet()
        packet_checker.validate(packet)
        packet_checker_bad = {**packet,'private_notes':'Raw research notes'}
        self.assertTrue(list(packet_checker.iter_errors(packet_checker_bad)))
        row = self.run.record_reader_review(packet,self.findings(packet),reviewer_id='reader')
        event_checker.validate(row)
        invalid = copy.deepcopy(row)
        invalid['findings'][0]['type'] = 99
        self.assertTrue(list(event_checker.iter_errors(invalid)))

    def packet(self):
        return self.run.reader_packet(prior_knowledge='Economics graduate students know IV and equilibrium.')

    def finding(self, packet, prefix, typ, problem, proposed, *, pid=None, quote=None):
        uid = unit_id(self.run, prefix, pid)
        row = next(r for r in packet['units'] if r['unit_id'] == uid)
        return {'unit_id': uid, 'generation': row['generation'], 'quote': quote or row['text'],
                'type': typ, 'reader_problem': problem, 'suggested_edit': proposed}

    def findings(self, packet):
        cases = [
            ('This accounts', 1, 'Treatment or control is the referent of this?',
             'Name the group that accounts for the change.', 'p1'),
            ('A policy group', 2, 'The policy group has not been named as either treated or comparison.',
             'Use the previously defined group name.', 'p1'),
            ('We use the resilience', 3, 'The borrowed resilience index lacks an operational definition.',
             'Ask the author to give the index definition.', 'p1'),
            ('No one claims', 4, 'No fixed-cost claim has been introduced.',
             'State the competing economic hypothesis, if relevant.', 'p1'),
            ('The IV estimate is', 5, 'The earlier paragraph already reports this estimate.',
             'State the implication or remove the redundant sentence.', 'p2'),
            ('The IV estimate applies', 6, 'The earlier estimate is local; all residents is a different population.',
             'State the identified group and period.', 'p2'),
            ('The firm maximizes', 7, 'Market clearing is an equilibrium condition, not individual profit maximization.',
             'Use an example of the individual firm choosing output.', 'p2'),
            ('The draft uses', 8, 'The seminar font has no bearing on the result or reproducibility.',
             'Remove this production note.', 'p2'),
        ]
        return [self.finding(packet, prefix, typ, problem, proposed, pid=pid)
                for prefix, typ, problem, proposed, pid in cases]

    def test_packet_contains_only_public_ordered_body_and_reader_knowledge(self):
        packet = self.packet()
        serialized = json.dumps(packet, ensure_ascii=False)
        self.assertIn('Economics graduate students', serialized)
        for private in ('unconfirmed placebo estimate', 'Unconfirmed robustness check',
                        'The policy reader might mistake', 'No submission authorized',
                        'Report only approved results', 'Write from saved results',
                        'Researcher A', 'source_refs', 'private_notes', 'diagnostic_id',
                        'source_manifest', 'argument_structure', 'claim_ids', 'never-share-dataset.svg'):
            with self.subTest(private=private):
                self.assertNotIn(private, serialized)
        body = '\n'.join(row['text'] for row in packet['units'])
        parts = ('Estimated effects', '−0.12 for compliers', 'Figure: Estimated effects among compliers',
                 'The instrument shifts participation.', 'Eligibility was determined before selection.',
                 'The clustered standard error')
        for part in parts:
            self.assertIn(part, body)
        self.assertEqual(sorted(body.index(part) for part in parts), [body.index(part) for part in parts])
        for row in packet['units']:
            self.assertEqual(row['generation'], current_unit(self.run, row['unit_id'])['generation'])

    def test_eight_type_contract_empty_findings_and_version_verification(self):
        packet = self.packet()
        findings = self.findings(packet)
        self.assertEqual([row['type'] for row in findings], list(range(1,9)))
        for changes in ({'quote':'The treatment estimate is positive.'}, {'generation':999},
                        {'type':9}, {'unit_id':'not-a-unit'}, {'reader_problem':''},
                        {'suggested_edit':''}):
            with self.subTest(changes=changes):
                self.assert_rejected_unchanged(lambda: self.run.record_reader_review(
                    packet, [{**findings[0], **changes}], reviewer_id='reader-one'))
        forged = copy.deepcopy(packet)
        forged['units'][0]['text'] += ' The private placebo estimate is statistically significant.'
        self.assert_rejected_unchanged(lambda: self.run.record_reader_review(
            forged, [], reviewer_id='reader-one'))
        result = self.run.record_reader_review(packet, findings, reviewer_id='reader-one')
        self.assertIn('sha256', result)
        self.assertEqual(result['findings'], findings)

        # An empty return has no invented findings.
        self.run = imported_run(PUBLIC_BODY)
        empty = self.run.record_reader_review(self.packet(), [], reviewer_id='reader-empty')
        self.assertEqual(empty['findings'], [])

    def test_reader_decisions_require_evidence_not_hidden_facts(self):
        packet = self.packet()
        findings = self.findings(packet)
        result = self.run.record_reader_review(packet, findings, reviewer_id='reader-one')
        key = result['sha256']
        # Reject the suggestion only with evidence visible to the reader or already adopted.
        body_evidence = [{'unit_id': self.estimate, 'generation': current_unit(self.run,self.estimate)['generation'],
                          'quote':'for compliers in 2018–2020'}]
        private = next(u for u in value(self.run.state['sentence_annotations'])['units'].values()
                       if 'unconfirmed placebo estimate' in u['text'])
        for evidence in ([], [{'unit_id': private['unit_id'], 'generation': private['generation'],
                                'quote':'unconfirmed placebo estimate'}],
                         [{'unit_id': self.estimate, 'generation': 999, 'quote':'for compliers'}],
                         [{'source_id':'s1', 'quote':'The outcome increases for all residents.'}],
                         [{'unit_id': self.estimate, 'generation': 1, 'quote':'unknown research conclusion'}]):
            self.assert_rejected_unchanged(lambda: self.run.decide_reader_finding(
                key, 5, decision='reject', reason='The previous evidence supports a different interpretation.',
                actor_id='editor', authority='Author', evidence=evidence))
        self.run.decide_reader_finding(
            key, 5, decision='accept',
            reason='The local group stated in the first sentence contradicts the later generalization.',
            actor_id='editor', authority='Author', evidence=body_evidence)
        self.assertIn('all residents', self.run.compose_units('p2')['text'])
        self.run.decide_reader_finding(
            key, 4, decision='reject',
            reason='Result recap retains the estimand for the later interpretation.',
            actor_id='editor', authority='Author', evidence=body_evidence)
        escalation = self.run.decide_reader_finding(
            key, 6, decision='research-review', reason='Check the example against the adopted equilibrium conditions.',
            actor_id='editor', authority='Author', evidence=body_evidence)
        self.assertEqual(escalation['decision'], 'research-review')
        self.assertTrue(any(e['kind']=='invalidated' and e['change_kind']=='argument-change' for e in self.run.state['events']))
        loaded = self.restored()
        self.assertEqual(self.run.second_reader_due(), loaded.second_reader_due())

    def test_new_reader_after_four_modified_sentences(self):
        packet = self.packet()
        def output(task):
            return {'packet_sha256':task['payload']['sha256'],'findings':[]}
        first_host = ReaderHost(output, worker_id='reader-one', independent=True)
        first = self.run.read_independently(first_host, first_host.observe,
                            prior_knowledge=packet['prior_knowledge'], independent=True)
        self.assertFalse(self.run.second_reader_due())
        edits = [
            ('The treated and comparison groups differ.', 'The treatment and comparison groups differ.', 'p1'),
            ('This accounts for the change.', 'This explains the change.', 'p1'),
            ('A policy group effect follows.', 'A policy group effect is reported.', 'p1'),
            ('The draft uses the same font as our seminar slides.',
             'The draft uses the seminar slides font.', 'p2'),
        ]
        for index,(old,new,pid) in enumerate(edits):
            uid = unit_id(self.run,old,pid)
            update_unit(self.run,uid,new)
            self.assertEqual(self.run.second_reader_due(), index == 3)
        self.assert_rejected_unchanged(lambda: self.run.read_independently(
            first_host, first_host.observe, prior_knowledge=packet['prior_knowledge'], independent=True))
        second_host = ReaderHost(output, worker_id='reader-two', independent=True)
        second = self.run.read_independently(second_host, second_host.observe,
                            prior_knowledge=packet['prior_knowledge'], independent=True)
        self.assertNotEqual(first['sha256'], second['sha256'])
        self.assertFalse(self.run.second_reader_due())

    def test_selected_public_subset_does_not_trigger_repeat_without_changes(self):
        packet = self.run.reader_packet(prior_knowledge='Policy economists know IV.',
                                       public_unit_ids=[self.estimate,self.ambiguous])
        self.assertEqual([row['unit_id'] for row in packet['units']],[self.estimate,self.ambiguous])
        self.run.record_reader_review(packet,[],reviewer_id='reader-subset')
        self.assertFalse(self.run.second_reader_due())
        update_unit(self.run,self.precision,'The clustered standard error equals 0.04.')
        self.assertFalse(self.run.second_reader_due())
        private = next(u for u in value(self.run.state['sentence_annotations'])['units'].values()
                       if 'unconfirmed placebo estimate' in u['text'])
        self.assert_rejected_unchanged(lambda:self.run.reader_packet(
            prior_knowledge='Economists', public_unit_ids=[private['unit_id']]))

    def test_paragraph_structure_change_requires_new_reader(self):
        self.run.record_reader_review(self.packet(), [], reviewer_id='reader-one')
        self.run.apply_unit_change(
            {'op':'move','unit_id':self.ambiguous,'parent_id':'p2','after_id':self.precision},
            expected_sha256=s.state_hash(self.run.state['sentence_annotations']))
        self.assertTrue(self.run.second_reader_due())

    def test_host_observation_separates_sequential_from_independent(self):
        def output(task):
            packet = task['payload'].get('packet', task['payload'])
            return {'packet_sha256':packet['sha256'], 'findings':[]}
        for independent in (False, True):
            with self.subTest(independent=independent):
                self.run = imported_run(PUBLIC_BODY)
                host = ReaderHost(output, independent=independent)
                result = self.run.read_independently(
                    host, host.observe, prior_knowledge='Economists know IV.', independent=independent)
                contents = json.dumps(host.tasks[0], ensure_ascii=False)
                self.assertNotIn('Unconfirmed robustness check', contents)
                self.assertNotIn('unconfirmed placebo estimate', contents)
                self.assertNotIn('Report only approved results', contents)
                self.assertIn(host.execution_kind, json.dumps(result))
                self.assertEqual(self.restored().second_reader_due(), self.run.second_reader_due())
        self.run = imported_run(PUBLIC_BODY)
        host = ReaderHost(output, independent=True, worker_id='editor')
        self.assert_rejected_unchanged(lambda: self.run.read_independently(
            host, host.observe, prior_knowledge='Economists know IV.', independent=True))


class ApprovedLearningTests(ReviewFixture):
    def own_run(self):
        brief, blueprint, specs, sources, rules = evidence_fixture()
        brief['credited_author'] = 'editor'
        blueprint['requirements'] = p.seal_requirements(brief, sources)
        return p.ParagraphRun.create(
            run_id='own-manuscript', request=brief['original_request'], authority=brief['authority'],
            author_id='editor', operation='econ-writing:compose', blueprint=blueprint,
            specifications=specs, sources=sources, rules=rules, composition_mode='import',
            original_paragraphs={'p1':'The comparison group is used in the estimation. The draft uses a seminar font.',
                                 'p2':'The clustered standard error is 0.04.'})

    def forms(self):
        return dict(before_form='The {group} is used in the {method}.',
                    after_form='The {group} is included in the {method}.',
                    reason='Express inclusion in an estimation sample directly.',
                    field='econometrics',genre='paper',lang='en',
                    excluded_examples=['Do not rewrite a claim of exogenous treatment assignment.'])

    def test_only_author_approved_correction_is_registered_for_reuse(self):
        exemplars = load_exemplars()
        self.run = self.own_run()
        uid = unit_id(self.run,'The comparison group')
        replacement = 'The comparison group is included in the estimation.'
        cid = 'direct-voice'
        self.comment(cid,'unit',uid,'Use a direct account of the estimation procedure.')
        with tempfile.TemporaryDirectory() as folder:
            db = exemplars.connect(Path(folder)/'project.sqlite')
            try:
                self.assert_rejected_unchanged(lambda: self.run.approved_example(cid,db=db,**self.forms()))
                self.action(cid,'propose',proposal={'replacement':replacement})
                accept = self.action(cid,'accept',learning_consent=True)
                event = self.run.apply_revision(cid,expected_sha256=accept['sha256'],
                                         packet=self.run.editing_packet(),reason='Adopt direct wording.',
                                         authority='Author')
                row = current_unit(self.run,uid)
                self.run.record_recheck(event['sha256'],reviewer_id='referee',
                                        reason='Estimation content stays unchanged.',
                                        evidence=[{'unit_id':uid,'generation':row['generation'],'quote':row['text']}])
                self.run.approved_example(cid,db=db,**self.forms())
                found = exemplars.find_approved_examples(db,lang='en',field='econometrics',genre='paper')
                self.assertEqual(len(found),1)
                self.assertEqual(found[0]['before_form'],self.forms()['before_form'])
                self.assertEqual(found[0]['after_form'],self.forms()['after_form'])
                self.assertNotIn('The comparison group is used in the estimation.',json.dumps(found))
                self.assertEqual(exemplars.find_approved_examples(db,lang='ja',field='econometrics',genre='paper'),[])
                self.assertEqual(exemplars.find_approved_examples(db,lang='en',field='macroeconomics',genre='paper'),[])
                self.assertEqual(exemplars.find_approved_examples(db,lang='en',field='econometrics',genre='referee-report'),[])
                out = io.StringIO()
                with redirect_stdout(out):
                    exemplars.main(['--library',str(Path(folder)/'project.sqlite'),'borrow',
                                    '--lang','en','--field','econometrics','--genre','paper',
                                    '--author-id','editor'])
                borrowed = json.loads(out.getvalue())['approved_examples']
                self.assertEqual(borrowed,found)
            finally:
                db.close()

    def test_deleted_nonresearch_note_can_be_registered_after_recheck(self):
        exemplars = load_exemplars()
        self.run = self.own_run()
        uid = unit_id(self.run, 'The draft uses')
        retained = unit_id(self.run,'The comparison group')
        approved = self.approved_replacement('delete-production-note',uid,'',learning_consent=True)
        revision = self.run.apply_revision('delete-production-note',expected_sha256=approved['sha256'],
                                           packet=self.run.editing_packet(),
                                           reason='Remove a note irrelevant to the econometric result.',
                                           authority='Author')
        self.assertEqual(revision['status'],'applied')
        self.assert_event_schema(revision)
        self.assertNotIn('seminar font',self.run.compose_units('p1')['text'])
        row = current_unit(self.run,retained)
        self.run.record_recheck(revision['sha256'],reviewer_id='referee',
                                reason='The estimation group remains in the paragraph.',
                                evidence=[{'unit_id':retained,'generation':row['generation'],
                                           'quote':row['text']}])
        with tempfile.TemporaryDirectory() as folder:
            db = exemplars.connect(Path(folder)/'project.sqlite')
            try:
                self.run.approved_example('delete-production-note',db=db,
                    before_form='The draft uses a {production_detail}.',
                    after_form='',reason='Remove internal production notes.',
                    field='econometrics',genre='paper',lang='en',
                    excluded_examples=['Retain information needed for replication.'])
                forms = exemplars.find_approved_examples(db,lang='en',field='econometrics',genre='paper')
                self.assertEqual(forms[0]['after_form'],'')
                self.assertNotIn('seminar font',json.dumps(forms))
            finally:
                db.close()

    def test_library_rejects_unconsented_third_party_and_data_reuse(self):
        exemplars = load_exemplars()
        example = dict(old_text='Acme employment rose by 2.6 points.',
                       new_text='Employment at Acme increased by 2.6 points.',
                       before_form='{outcome} rose by {estimate}.',
                       after_form='{outcome} increased by {estimate}.',
                       reason='Use a direct description of the estimated change.',
                       field='labor',genre='paper',lang='en',
                       excluded_examples=['Do not remove the comparison group in a DiD study.'],
                       unit_id='estimate',generation=1,
                       span=span('Acme employment rose by 2.6 points.'),
                       protected_literals=['Acme'])
        approval = dict(author_id='editor',actor_id='editor',decision='accepted',comment_id='labor-1',
                        event_sha256='a'*64,ownership='own',learning_consent=True)
        with tempfile.TemporaryDirectory() as folder:
            db = exemplars.connect(Path(folder)/'project.sqlite')
            try:
                for bad in ({'ownership':'third-party'},{'learning_consent':False},
                            {'actor_id':'referee'},{'decision':'proposed'},{'event_sha256':'forged'}):
                    with self.subTest(bad=bad), self.assertRaises(ValueError):
                        exemplars.register_approved_example(db,example,approval={**approval,**bad})
                for bad in ({'after_form':'Employment grew by 2.6 points.'},
                            {'before_form':'Acme {outcome} rose by {estimate}.'}):
                    with self.subTest(bad=bad), self.assertRaises(ValueError):
                        exemplars.register_approved_example(db,{**example,**bad},approval=approval)
                self.assertEqual(exemplars.find_approved_examples(db,lang='en',field='labor',genre='paper'),[])
                exemplars.register_approved_example(db,example,approval=approval)
                retrieved = exemplars.find_approved_examples(db,lang='en',field='labor',genre='paper')
                text=json.dumps(retrieved,ensure_ascii=False)
                self.assertNotIn('2.6',text)
                self.assertNotIn('Acme',text)
                self.assertIn('{estimate}',text)
            finally:
                db.close()

    def test_editor_cannot_learn_from_third_party_manuscript(self):
        self.assertNotEqual(self.run.state['author_id'],
                            self.run.state['blueprint']['requirements']['value']['credited_author'])
        cid='third-party'
        self.approved_replacement(cid,self.precision,'The clustered standard error equals 0.04.',
                                  learning_consent=True)
        self.assert_rejected_unchanged(lambda:self.run.dictionary_candidate(
            cid,{},approved=True,consent=True))
        with tempfile.TemporaryDirectory() as folder:
            lib=load_exemplars()
            db=lib.connect(Path(folder)/'project.sqlite')
            try:
                self.assert_rejected_unchanged(lambda:self.run.approved_example(cid,db=db,**self.forms()))
            finally:
                db.close()

    def test_approved_dictionary_candidate_delegates_to_R02_without_writing(self):
        self.run=self.own_run()
        uid=unit_id(self.run,'The comparison group')
        cid='preferred-term'
        self.comment(cid,'unit',uid,'Use a single name for the comparison unit in the estimation.')
        entry={'id':'control-group','term':'comparison group','action':'preferred',
               'preferred':'control group','context':'estimation',
               'reason':'The group is the designated comparison population in the estimation.',
               'positive':'We use the comparison group in the estimation.',
               'negative':'The comparison group discussed table design.'}
        self.assert_rejected_unchanged(lambda:self.run.dictionary_candidate(cid,entry,approved=True,consent=True))
        self.action(cid,'propose',proposal={'replacement':'The control group is used in the estimation.'})
        self.action(cid,'accept',learning_consent=True)
        self.assert_rejected_unchanged(lambda:self.run.dictionary_candidate(cid,entry,approved=False,consent=True))
        self.assert_rejected_unchanged(lambda:self.run.dictionary_candidate(cid,entry,approved=True,consent=False))
        provider = p._prose_io()
        with patch.object(provider, 'propose_lexicon_entry', wraps=provider.propose_lexicon_entry) as delegate:
            candidate=self.run.dictionary_candidate(cid,entry,approved=True,consent=True)
            self.assertEqual(delegate.call_count,1)
            self.assertIn('control-group',json.dumps(candidate))
            self.assertIn('estimation',json.dumps(candidate))
            self.assertIn('comparison group',self.run.compose_units('p1')['text'])
            self.assertEqual(candidate['target']['id'],uid)
            self.assertEqual(candidate['original_spans'][0]['quote'],'comparison group')
            self.assertTrue(candidate['dictionary']['sha256'])
            checks = candidate['context_check']['candidates']
            self.assertTrue(checks)
            self.assertEqual(checks[0]['span']['quote'],'comparison group')
            self.assertTrue(any(ref['unit_id']==uid for ref in checks[0]['unit_refs']))
            event=self.run.state['writing_review']['events'][-1]
            self.assertEqual(event['event'],'dictionary-candidate')
            self.assertEqual(event['proposal'],candidate)
            self.assert_event_schema(event)
            self.assertEqual(self.restored().state['writing_review']['events'][-1],event)


if __name__ == '__main__':
    unittest.main()
