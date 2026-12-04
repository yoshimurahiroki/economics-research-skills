"""R4: pinned economic evidence, candidate matches, and exact binding checks."""
import copy
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import research_evidence as evidence
from revision_diff import compare_revisions


def target(body, quote):
    start = body.index(quote)
    return {'start': start, 'end': start + len(quote), 'quote': quote}


class RevisionEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, path, body):
        raw = body.encode('utf-8')
        (self.root / path).write_bytes(raw)
        return {'path': path, 'sha256': hashlib.sha256(raw).hexdigest()}

    def contract(self, old):
        return {'manuscript': self.write('old.md', old), 'adopted': {}, 'sources': {}, 'claims': []}

    def source(self, contract, sid, body, *, version='working-paper', origin='primary', excerpts=()):
        ref = self.write(sid + '.txt', body)
        ref['metadata'] = {'identities': {}, 'revision': {'version': version, 'origin': origin,
            'retrieved_at': '2025-08-12', 'role': 'evidence', 'locator': {'kind': 'page', 'value': 5},
            'excerpts': list(excerpts)}}
        contract['sources'][sid] = ref
        return ref

    def compare(self, contract, old, new, **kwargs):
        revised = self.write('new.md', new)
        diff = compare_revisions(old, new,
            old_units=[{'unit_id': 's1', 'text': old, 'start': 0, 'end': len(old), 'claim_ids': ['c1']}],
            new_units=[{'unit_id': 's1', 'text': new, 'start': 0, 'end': len(new), 'claim_ids': ['c1']}])
        return evidence.compare_revision_evidence(contract, self.root, revised, diff, **kwargs)

    def fixture(self):
        old = 'The estimated LATE for compliers was 2.6 percentage points.'
        c = self.contract(old)
        p = 'The provisional LATE estimate among compliers is 2.6 percentage points.\nStandard errors were 1.2 percentage points.'
        self.source(c, 'wp', p, excerpts=[{'span': target(p, p.splitlines()[0]),
            'locator': {'kind': 'table-cell', 'value': 'Table 3, row LATE, column IV'},
            'label': 'LATE', 'specification': 'IV', 'result_id': 'late-IV', 'required': True,
            'certainty': 'provisional', 'names': ['LATE']}])
        q = 'The ATT for treated firms is 2.6% in the final specification.'
        self.source(c, 'journal', q, version='published-2025', excerpts=[{'span': target(q, q),
            'label': 'ATT', 'specification': 'DiD', 'result_id': 'att-DiD', 'certainty': 'final'}])
        return old, c

    def test_bare_number_unit_estimand_specification_and_certainty_are_distinct(self):
        old, c = self.fixture()
        new = 'The estimated LATE for all firms was 2.6%.'
        packet = self.compare(c, old, new, target_context={'s1': {'label': 'LATE', 'specification': 'IV',
                                                                  'result_id': 'late-IV'}})
        row = next(r for r in packet['findings'] if r['kind'] == 'quantity')
        self.assertEqual(row['status'], 'candidate')
        self.assertEqual(row['old'][0]['sentence_id'], 's1')
        self.assertEqual(row['new']['sentence_id'], 's1')
        by_id = {m['evidence']['source_id']: m for m in row['matches']}
        self.assertEqual(by_id['wp']['match'], 'number-only')
        self.assertIn('unit-differs', by_id['wp']['differences'])
        self.assertIn('source-provisional-not-stated', by_id['wp']['differences'])
        self.assertIn('scope-differs-or-unresolved', by_id['wp']['differences'])
        self.assertIn('label-differs', by_id['journal']['differences'])
        self.assertIn('specification-differs', by_id['journal']['differences'])
        self.assertIn('result_id-differs', by_id['journal']['differences'])
        self.assertEqual(by_id['wp']['evidence']['locator']['kind'], 'table-cell')
        excerpt = by_id['wp']['evidence']['span']['quote']
        self.assertEqual(by_id['wp']['evidence']['quote_sha256'], evidence.paragraph.sha(excerpt))
        self.assertEqual(packet['gate_inputs'], [])
        self.assertEqual({x['required'] for x in packet['unused']}, {True, False})
        bare = self.compare(c, old, 'The estimated LATE for compliers was 2.6.')
        q = next(r for r in bare['findings'] if r['kind'] == 'quantity')
        self.assertTrue(all(m['match'] == 'number-only' for m in q['matches']))
        self.assertFalse(bare['gate_inputs'])

    def test_same_value_for_a_wider_target_population_is_flagged(self):
        old, c = self.fixture()
        new = 'The estimated LATE for all firms was 2.6 percentage points.'
        packet = self.compare(c, old, new, target_context={'s1': {
            'label': 'LATE', 'specification': 'IV', 'result_id': 'late-IV'}})
        row = next(r for r in packet['findings'] if r['kind'] == 'quantity')
        match = next(m for m in row['matches'] if m['evidence']['source_id'] == 'wp')
        self.assertIn('scope-differs-or-unresolved', match['differences'])
        self.assertNotIn('value-differs', match['differences'])
        self.assertNotIn('unit-differs', match['differences'])
        self.assertEqual(packet['gate_inputs'], [])

    def test_same_result_identity_with_different_value_or_scaled_unit_is_correction_candidate(self):
        old, c = self.fixture()
        context = {'s1': {'label': 'LATE', 'specification': 'IV', 'result_id': 'late-IV'}}
        for new in ('The LATE is 3.1 pp.', 'The LATE is 2.6 bp.'):
            with self.subTest(new=new):
                report = self.compare(c, old, new, target_context=context)
                q = next(r for r in report['findings'] if r['kind'] == 'quantity')
                match = next(m for m in q['matches'] if m['evidence']['source_id'] == 'wp')
                self.assertIn('value-differs', match['differences'])
                self.assertEqual(match['match'], 'number-only' if '2.6' in new else 'identity-only')
                self.assertEqual(report['gate_inputs'], [])

    def test_source_manifest_and_raw_excerpt_are_pinned_to_versions(self):
        old, c = self.fixture()
        first = self.compare(c, old, 'The provisional LATE estimate is 2.6 percentage points.')
        self.assertEqual({s['version'] for s in first['source_manifest']['sources']},
                         {'working-paper', 'published-2025'})
        digest = first['source_manifest_sha256']
        second = self.compare(c, old, 'The LATE estimate remains uncertain.', expected_manifest_sha256=digest)
        self.assertEqual(second['source_manifest_sha256'], digest)
        changed = copy.deepcopy(c)
        changed['sources']['wp']['metadata']['revision']['version'] = 'new-revision'
        with self.assertRaisesRegex(evidence.EvidenceError, 'source set/version changed'):
            self.compare(changed, old, old, expected_manifest_sha256=digest)
        changed = copy.deepcopy(c)
        changed['sources']['wp']['metadata']['revision']['excerpts'][0]['quote_sha256'] = '0'*64
        with self.assertRaisesRegex(evidence.EvidenceError, 'excerpt hash differs'):
            self.compare(changed, old, old)
        changed = copy.deepcopy(c)
        changed['sources']['wp']['metadata']['revision']['excerpts'][0]['span']['quote'] = 'invented value'
        with self.assertRaisesRegex(ValueError, 'quote differs'):
            self.compare(changed, old, old)
        (self.root / 'wp.txt').write_text('altered material', encoding='utf-8')
        with self.assertRaisesRegex(evidence.EvidenceError, 'hash differs'):
            self.compare(c, old, old)

    def test_material_role_mismatch_and_ai_exclusion(self):
        old = 'The policy cost estimate includes administrative costs in fiscal year 2024.'
        c = self.contract(old)
        self.source(c, 'duplicate', ' ' + old + '\n')
        with self.assertRaisesRegex(evidence.EvidenceError, 'identical body'):
            self.compare(c, old, old)
        c['sources'].clear()
        self.source(c, 'new-draft', old.replace('2024', '2025'))
        report = self.compare(c, old, 'The policy cost includes administration in 2024.')
        self.assertTrue(report['role_mismatches'])
        c['sources'].clear()
        self.source(c, 'ai', 'The cost was 2 million dollars.', origin='ai-generated')
        with self.assertRaisesRegex(evidence.EvidenceError, 'source origin'):
            self.compare(c, old, old)

    def test_named_variable_and_source_claim_are_locations_not_factual_approval(self):
        old = 'The IV identifies the response for compliers.'
        c = self.contract(old)
        body = 'In the IV specification, LATE applies to compliers. The variable is compliance_rate.'
        self.source(c, 'source', body, excerpts=[{'span': target(body, body), 'names': ['compliance_rate']}])
        c['claims'] = [{'id': 'c1', 'target': target(old, old),
                       'sources': [{'id': 'source', 'span': target(body, body.split('. ')[0] + '.')}]}]
        new = 'The IV identifies compliance_rate for compliers with NBER data.'
        report = self.compare(c, old, new, target_context={'s1': {'names': ['compliance_rate'],
                                                                'general_terms': ['IV']}})
        by_name = {r['name']: r for r in report['findings'] if r['kind'] == 'name'}
        self.assertEqual(by_name['compliance_rate']['status'], 'candidate')
        self.assertEqual(by_name['NBER']['status'], 'unmatched')
        self.assertEqual(by_name['IV']['classification'], 'general-term')
        self.assertEqual(report['original_review']['status'], 'binding-only')
        self.assertEqual(report['original_review']['claims'][0]['id'], 'c1')
        self.assertTrue(report['claim_coverage']['candidates'])
        self.assertEqual(report['claim_coverage']['unregistered'], [])

    def test_registered_quantity_confirmation_and_gate_only_for_selected_binding(self):
        old = 'The employment LATE estimate is 2.6 percentage points.'
        c = self.contract(old)
        result = self.write('iv.json', json.dumps({'specification': 'iv-late', 'estimate': {'value': 2.6, 'unit': 'pp'}}))
        c['adopted'] = {'specification': 'iv-late'}
        c['numbers'] = [{'id': 'late-1', 'result': {**result, 'key': ['estimate'], 'unit': 'pp', 'format': '.1f',
                                'identity_keys': {'specification': ['specification']}},
                         'target': target(old, '2.6'), 'unit_target': target(old, 'percentage points'),
                         'unit_display': 'percentage points'}]
        context = {'s1': {'binding_id': 'late-1'}}
        candidate = self.compare(c, old, 'The employment LATE is 2.6%.')
        self.assertFalse(candidate['gate_inputs'])
        self.assertNotIn('confirmed', [r['status'] for r in candidate['findings']])
        self.assertIn('unverified-registered-binding', [r.get('status') for r in candidate['unused']])
        good = self.compare(c, old, 'The LATE estimate for employment is 2.6 pp.', target_context=context)
        q = next(r for r in good['findings'] if r['kind'] == 'quantity')
        self.assertEqual(q['status'], 'confirmed')
        self.assertFalse(good['gate_inputs'])
        equivalent = self.compare(c, old, 'The employment LATE is 260 bp.', target_context=context)
        self.assertFalse(equivalent['gate_inputs'])
        self.assertEqual(next(r for r in equivalent['findings'] if r['kind'] == 'quantity')['status'], 'candidate')
        changed_spec = self.compare(c, old, 'The LATE is 3.1 percentage points.',
                                    target_context={'s1': {'binding_id': 'late-1', 'specification': 'other-IV'}})
        self.assertFalse(changed_spec['gate_inputs'])
        for new in ('The LATE is 2.6%.', 'The LATE is 3.1 percentage points.'):
            with self.subTest(new=new):
                bad = self.compare(c, old, new, target_context=context)
                q = next(r for r in bad['findings'] if r['kind'] == 'quantity')
                self.assertEqual(q['status'], 'contradiction')
                self.assertEqual(len(bad['gate_inputs']), 1)
                with self.assertRaises(evidence.EvidenceError):
                    evidence.bind(bad['gate_inputs'][0], self.root)
        invalid_old = copy.deepcopy(c)
        invalid_old['numbers'][0]['result']['format'] = '.2f'
        with self.assertRaisesRegex(evidence.EvidenceError, 'formatted statistic differs'):
            self.compare(invalid_old, old, 'The employment LATE is 3.1 pp.', target_context=context)
        c['adopted']['specification'] = 'different-IV'
        with self.assertRaisesRegex(evidence.EvidenceError, 'identity differs'):
            self.compare(c, old, old, target_context=context)

    def test_unaligned_selected_result_cannot_confirm_other_sentence(self):
        old = 'The employment LATE estimate is 2.6 pp. The ATT concerns treated firms.'
        new = 'The employment LATE estimate is 2.6 pp. The ATT is 2.6 pp.'
        c = self.contract(old)
        result = self.write('iv.json', json.dumps({'estimate': {'value': 2.6, 'unit': 'pp'}}))
        c['numbers'] = [{'id': 'late-1', 'result': {**result, 'key': ['estimate'], 'unit': 'pp', 'format': '.1f'},
                         'target': target(old, '2.6'), 'unit_target': target(old, 'pp'), 'unit_display': 'pp'}]
        revised = self.write('new.md', new)
        def units(body):
            a, b = body.split('. ', 1)
            return [{'unit_id': 's1', 'start': 0, 'end': len(a)+1},
                    {'unit_id': 's2', 'start': len(a)+2, 'end': len(body)}]
        diff = compare_revisions(old, new, old_units=units(old), new_units=units(new))
        with self.assertRaisesRegex(evidence.EvidenceError, 'not aligned'):
            evidence.compare_revision_evidence(c, self.root, revised, diff,
                                              target_context={'s2': {'binding_id': 'late-1'}})

    def test_same_estimate_in_provisional_and_published_sources_has_distinct_certainty(self):
        old = 'The LATE among compliers is uncertain.'
        new = 'The LATE among compliers is 2.6 pp.'
        c = self.contract(old)
        for sid, version, qualifier in [('wp', 'preprint-v1', 'provisional'), ('journal', 'published-v2', 'final')]:
            body = 'The ' + qualifier + ' LATE among compliers is 2.6 pp.'
            self.source(c, sid, body, version=version, excerpts=[{'span': target(body, body),
                'label': 'LATE', 'specification': 'IV', 'result_id': 'late-1', 'certainty': qualifier}])
        report = self.compare(c, old, new, target_context={'s1': {'label': 'LATE', 'specification': 'IV',
                                  'result_id': 'late-1', 'certainty': 'provisional'}})
        row = next(r for r in report['findings'] if r['kind'] == 'quantity')
        self.assertEqual(row['declared_certainty'], 'provisional')
        self.assertNotIn('provisional', row['certainty'])
        by_version = {m['evidence']['version']: m for m in row['matches']}
        self.assertIn('source-provisional-not-stated', by_version['preprint-v1']['differences'])
        self.assertNotIn('source-provisional-not-stated', by_version['published-v2']['differences'])
        self.assertEqual(row['status'], 'candidate')

    def test_author_disposition_does_not_turn_lexical_match_into_confirmation(self):
        old, c = self.fixture()
        new = 'The provisional LATE estimate is 2.6 percentage points.'
        report = self.compare(c, old, new)
        q = next(r for r in report['findings'] if r['kind'] == 'quantity')
        anchor = next(m['evidence'] for m in q['matches'] if m['evidence']['source_id'] == 'wp')
        ref = {k: anchor[k] for k in ('source_id', 'version', 'quote_sha256')}
        decision = {'finding_id': q['finding_id'], 'decision': 'correct', 'reason': 'Use provisional IV interpretation.',
                    'source_refs': [ref], 'authority': 'author-PI'}
        with self.assertRaisesRegex(evidence.EvidenceError, 'author authority'):
            self.compare(c, old, new, decisions=[decision])
        accepted = self.compare(c, old, new, decisions=[decision], author_authority='author-PI')
        self.assertEqual(next(r for r in accepted['findings'] if r['finding_id'] == q['finding_id'])['status'], 'candidate')
        ledger = next(r for r in accepted['decisions'] if r['finding_id'] == q['finding_id'])
        self.assertEqual(ledger['status'], 'author-declared')
        self.assertEqual(ledger['sources'][0]['span'], anchor['span'])
        self.assertEqual(ledger['new']['quote'], new)
        self.assertFalse(accepted['gate_inputs'])
        decision['source_refs'][0]['version'] = 'other-version'
        with self.assertRaisesRegex(evidence.EvidenceError, 'one verified excerpt'):
            self.compare(c, old, new, decisions=[decision], author_authority='author-PI')

    def test_policy_year_and_vague_effect_questions_are_not_invented(self):
        old = 'The policy costs and welfare improvement are pending.'
        c = self.contract(old)
        body = 'The policy cost in the 2023 fiscal year was 4 million dollars.'
        self.source(c, 'cost', body, excerpts=[{'span': target(body, body), 'label': 'policy cost'}])
        new = 'The policy cost in 2024 was 4 million dollars, with a substantial welfare improvement.'
        report = self.compare(c, old, new, target_context={'s1': {'label': 'policy cost'}})
        q = [r for r in report['findings'] if r['kind'] == 'quantity']
        self.assertTrue(any(r['status'] == 'unmatched' for r in q))
        self.assertTrue(any('period-differs-or-unresolved' in m['differences'] for r in q for m in r['matches']))
        self.assertTrue(any(r['kind'] == 'unspecified-magnitude-or-mechanism' for r in report['findings']))
        self.assertIn('original-hold', {r['origin'] for r in report['unresolved']})
        self.assertEqual([r['priority'] for r in report['unresolved']], sorted(r['priority'] for r in report['unresolved']))
        self.assertIn('question', {r['decision'] for r in report['decisions']})
        self.assertEqual((self.root / 'new.md').read_text(), new)

    def number_contract(self, body, stored_unit, display, value=5):
        c = self.contract(body)
        result = self.write('stat.json', json.dumps({'stat': {'value': value, 'unit': stored_unit}}))
        c['numbers'] = [{'id': 'n', 'result': {**result, 'key': ['stat'], 'unit': stored_unit, 'format': '.0f'},
                         'target': target(body, '5'), 'unit_target': target(body, display), 'unit_display': display}]
        return c

    def test_bind_requires_stored_and_displayed_units_to_agree(self):
        for stored, display, body in (('percent', 'dollars', 'The effect is 5 dollars.'),
                                      ('percent', 'pp', 'The effect is 5 pp.'),
                                      ('sd', 'standard deviations', 'The effect is 5 standard deviations.')):
            with self.subTest(stored=stored, display=display):
                with self.assertRaisesRegex(evidence.EvidenceError, 'display unit differs'):
                    evidence.bind(self.number_contract(body, stored, display), self.root)
        for stored, display, body in (('USD', 'dollars', 'The effect is 5 dollars.'),
                                      ('percent', '%', 'The effect is 5%.'),
                                      ('pp', 'percentage points', 'The effect is 5 percentage points.'),
                                      ('sd', 'SD', 'The effect is 5 SD.')):
            with self.subTest(stored=stored, display=display):
                packet = evidence.bind(self.number_contract(body, stored, display), self.root)
                self.assertEqual(packet['statistic_checks'][0]['unit'], stored)
        mapped = self.number_contract('The effect is 5 standard deviations.', 'sd', 'standard deviations')
        mapped['numbers'][0]['unit_map'] = {'result': 'sd', 'display': 'standard deviations'}
        evidence.bind(mapped, self.root)

    def registry(self, references):
        return {'schema': 'research-artifact-registry-v1',
                'records': {'R': {'references': references, 'label': 'late'}},
                'items': {'I': {'result_ids': ['R']}}}

    def test_registered_item_checks_producer_references_of_its_result_records(self):
        with self.assertRaisesRegex(evidence.EvidenceError, 'item is missing'):
            evidence.check_registered_inputs(self.registry({}), self.root, ['items', 'missing'])
        with self.assertRaisesRegex(evidence.EvidenceError, 'result and code references'):
            evidence.check_registered_inputs(self.registry({}), self.root, ['items', 'I'])
        refs = {'result': self.write('r.json', '{}'), 'code': self.write('r.py', 'x = 1')}
        evidence.check_registered_inputs(self.registry(refs), self.root, ['items', 'I'])
        stale = copy.deepcopy(refs)
        stale['code']['sha256'] = '0' * 64
        with self.assertRaisesRegex(evidence.EvidenceError, 'hash differs'):
            evidence.check_registered_inputs(self.registry(stale), self.root, ['items', 'I'])

    def test_review_resolves_item_ids_to_result_records(self):
        body = 'The effect is 5 pp.'
        refs = {'result': self.write('r.json', '{}'), 'code': self.write('r.py', 'x = 1')}
        registry = self.registry(refs)
        registry['items']['I'].update(value=5, unit='pp')
        saved = self.write('registry.json', json.dumps(registry))
        c = self.contract(body)
        c['numbers'] = [{'id': 'n', 'result': {**saved, 'key': ['items', 'I'], 'unit': 'pp', 'format': '.0f'},
                         'target': target(body, '5'), 'unit_target': target(body, 'pp'), 'unit_display': 'pp'}]
        c['claims'] = [{'id': 'c1', 'target': target(body, body), 'bindings': ['n']}]
        inputs = evidence.review(c, self.root)['binding_context']['n']['producing_inputs']
        self.assertEqual(set(inputs), {'R'})
        self.assertEqual(inputs['R']['label'], 'late')
        self.assertEqual(set(inputs['R']['references']), {'code'})
        registry['records']['R']['references'] = {}
        c['numbers'][0]['result'] = {**self.write('registry.json', json.dumps(registry)), 'key': ['items', 'I'],
                                     'unit': 'pp', 'format': '.0f'}
        with self.assertRaisesRegex(evidence.EvidenceError, 'result and code references'):
            evidence.review(c, self.root)

    def test_empty_correspondence_must_cover_every_sentence(self):
        old = 'The LATE is 2.6 pp. The ATT is 1.0 pp.'
        new = 'The LATE is 2.6 pp.'
        c = self.contract(old)
        revised = self.write('new.md', new)
        for empty in ([], {'correspondence': []}):
            with self.subTest(empty=empty):
                with self.assertRaisesRegex(evidence.EvidenceError, 'does not cover old sentence'):
                    evidence.compare_revision_evidence(c, self.root, revised, empty)
        # A full diff that omits one old sentence from its correspondence is rejected as well.
        diff = compare_revisions(old, new)
        diff['correspondence'] = [p for p in diff['correspondence'] if p['new']]
        with self.assertRaisesRegex(evidence.EvidenceError, 'does not cover old sentence: The ATT'):
            evidence.compare_revision_evidence(c, self.root, revised, diff)
        full = evidence.compare_revision_evidence(c, self.root, revised, compare_revisions(old, new))
        self.assertEqual(full['execution_status'], 'ok')

    def test_empty_correspondence_is_allowed_only_for_documents_without_sentences(self):
        c = self.contract('')
        revised = self.write('new.md', '')
        report = evidence.compare_revision_evidence(c, self.root, revised, [])
        self.assertEqual(report['execution_status'], 'ok')


if __name__ == '__main__':
    unittest.main()
