"""Audience-specific economics explanations are evidence projections, not generated truths."""
from copy import deepcopy
import unittest

from test_literature_extracts import LiteratureFixture, search


def digest_spec():
    counter = 0

    def sentence(claim, text, inference='author_claim', fragment=0):
        nonlocal counter
        counter += 1
        return {'sentence_id': f's{counter}', 'claim_id': claim, 'passage_ids': [f'{claim}:{fragment}'], 'text': text,
                'inference_kind': inference, 'intent_id': f'intent-{counter}', 'requirement_ids': ['R-identification']}

    def choice():
        return sentence('dp-2024:choice', 'Workers choose hours in response to a binding wage floor.')

    def model():
        return sentence('dp-2024:model', r'The model uses \(Y = βD + ε\).')

    def comparative():
        return sentence('dp-2024:comparative', 'When the wage floor rises, firms reduce labor demand in the model.')

    def unresolved():
        return sentence('dp-2024:scope', 'The result does not establish a national effect.', 'researcher_inference', 1)

    def identification():
        return sentence('dp-2024:ident', 'Parallel trends identify the local effect if untreated outcomes evolve together.')

    def scope():
        return sentence('stats-2024:population', '地域別雇用統計の対象は処置都道府県である。')

    def effect():
        return sentence('dp-2024:effect', 'Employment ATT = −2.6 percentage points.')

    def limit():
        return sentence('dp-2024:scope', 'The estimate applies to treated prefectures only.', 'researcher_inference')

    def exercises(*kinds):
        values = {'comparative_statics': ('How does labor demand change when the binding wage floor rises?', comparative),
                  'identification': ('Which assumption identifies the ATT?', identification),
                  'external_validity': ('Which population does the estimate cover?', limit)}
        return [{'kind': k, 'question': values[k][0], 'answer': [values[k][1]()]} for k in kinds]

    return {'study_ids': ['study-wage', 'study-statistics'], 'levels': {
        'undergraduate': {'reader_id': 'reader-ba', 'genre_id': 'tutorial', 'sections': {'intuition': [choice(), scope()], 'choice': [choice()]},
                          'exercises': exercises('comparative_statics', 'external_validity')},
        'graduate': {'reader_id': 'reader-ma', 'sections': {'model': [model(), scope()], 'identification': [identification()]},
                     'exercises': exercises('comparative_statics', 'identification')},
        'reviewer': {'reader_id': 'reader-review', 'sections': {'estimand': [effect(), scope()], 'assumptions': [identification()],
                     'falsification': [identification()], 'unresolved': [unresolved()]}, 'exercises': exercises('identification', 'external_validity')}
    }}


class LiteratureDigestTest(LiteratureFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.spec = digest_spec()
        self.extract_projection = self.extracts()

    def digest_report(self, spec=None, record=None, extracts=None):
        return search.literature_digest(self.record if record is None else record,
            self.extract_projection if extracts is None else extracts, self.spec if spec is None else spec)

    def test_three_levels_exercises_and_same_evidence(self):
        result = self.digest_report()
        self.assertEqual(set(result['levels']), set(search.DIGEST_SECTIONS))
        for key, level in result['levels'].items():
            self.assertEqual(set(level['sections']), set(search.DIGEST_SECTIONS[key]))
            self.assertEqual(len(level['exercises']), 2)
            sentences = [s for rows in level['sections'].values() for s in rows] + [s for e in level['exercises'] for s in e['answer']]
            self.assertEqual({p['study_id'] for s in sentences for p in s['locators']}, set(result['study_ids']))
            for s in sentences:
                self.assertTrue(s['claim_id'] and s['passage_ids'] and s['intent_id'] and s['requirement_ids'])
                self.assertEqual([p['passage_id'] for p in s['locators']], s['passage_ids'])
                self.assertTrue(all(len(p['quote_sha256']) == 64 for p in s['locators']))
        self.assertEqual(result['levels']['undergraduate']['reader_id'], 'reader-ba')
        self.assertIn('scientific judgment', result['status'])

    def test_missing_sentence_claim_or_locator_rejected(self):
        for changes in ({'passage_ids': []}, {'claim_id': 'unknown'}, {'passage_ids': ['dp-2024:ident:0']},
                        {'inference_kind': 'verified_fact'}, {'text': 'Workers choose hours. Wages rise.'}, {'text': 'Workers choose hours'}):
            spec = deepcopy(self.spec)
            spec['levels']['undergraduate']['sections']['intuition'][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError): self.digest_report(spec)
        spec = deepcopy(self.spec)
        spec['levels']['graduate']['sections']['identification'] = []
        with self.assertRaises(ValueError): self.digest_report(spec)
        spec = deepcopy(self.spec)
        spec['levels']['reviewer']['exercises'][0]['answer'] = []
        with self.assertRaises(ValueError): self.digest_report(spec)

    def test_edition_adoption_and_reading_are_distinct(self):
        spec = deepcopy(self.spec)
        row = spec['levels']['reviewer']['sections']['estimand'][0]
        row.update(claim_id='journal-2025:effect', passage_ids=['journal-2025:effect:0'], text='Employment ATT = +2.6 percentage points.')
        with self.assertRaisesRegex(ValueError, 'adopted, read evidence'): self.digest_report(spec)
        spec = deepcopy(self.spec)
        spec['levels']['reviewer']['sections']['estimand'][0]['passage_ids'] = ['journal-2025:effect:0']
        with self.assertRaisesRegex(ValueError, 'adopted, read evidence'): self.digest_report(spec)
        record = deepcopy(self.record)
        record['documents'][0]['reading_observations'][0]['current'] = False
        with self.assertRaisesRegex(ValueError, 'currently inspected'): self.digest_report(record=record)
        spec = deepcopy(self.spec)
        spec['study_ids'].append('study-missing')
        with self.assertRaisesRegex(ValueError, 'currently inspected'): self.digest_report(spec)

    def test_quantity_sign_unit_and_notation_preserved(self):
        for text in ('Employment ATT = +2.6 percentage points.', 'Employment ATT = −2.6%.',
                     'Employment ATT = −2.6 percentage points and 0.7 percentage points.',
                     r'Employment ATT = −2.6 percentage points with \(Y = D\).'):
            spec = deepcopy(self.spec)
            spec['levels']['reviewer']['sections']['estimand'][0]['text'] = text
            with self.subTest(text=text), self.assertRaises(ValueError): self.digest_report(spec)

    def test_required_roles_exercise_kinds_and_ids(self):
        for change in ('level', 'role', 'exercise', 'duplicate_id', 'study'):
            spec = deepcopy(self.spec)
            if change == 'level': del spec['levels']['reviewer']
            elif change == 'role': del spec['levels']['reviewer']['sections']['unresolved']
            elif change == 'exercise': spec['levels']['reviewer']['exercises'].pop()
            elif change == 'duplicate_id':
                spec['levels']['graduate']['sections']['model'][0]['sentence_id'] = spec['levels']['undergraduate']['sections']['intuition'][0]['sentence_id']
            else: spec['levels']['graduate']['sections']['model'].pop()
            with self.subTest(change=change), self.assertRaises(ValueError): self.digest_report(spec)

    def test_digest_rechecks_original_fragment_and_attribution(self):
        edited = deepcopy(self.extract_projection)
        edited['extracts'][0]['fragments'][0]['quote'] = 'Employment ATT = +2.6 percentage points.'
        with self.assertRaisesRegex(ValueError, 'stored digest quote'):
            self.digest_report(extracts=edited)
        edited = deepcopy(self.extract_projection)
        edited['extracts'][0]['fragments'][0]['version'] = 'published-2025'
        with self.assertRaisesRegex(ValueError, 'source edition'):
            self.digest_report(extracts=edited)
        edited = deepcopy(self.extract_projection)
        edited['extracts'][0]['attribution']['role'] = 'researcher'
        with self.assertRaisesRegex(ValueError, 'researcher-attributed'):
            self.digest_report(extracts=edited)
