"""Research-interpretation contracts and constructed economic comparisons.

Assertions cover saved values, referents, arithmetic and procedure contracts.
The paired interpretations illustrate the author judgment, not a prose score.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'harness'))


def read(path):
    return (ROOT / path).read_text(encoding='utf-8')


import check_formulation
from research_artifacts import decision_record, effect_record
from hooks.check import validate_adopted_results, worksheet_problems

sys.path.insert(0, str(ROOT / 'skills/econ-design/scripts'))
from research_design import interpret_result

WORKSHEET = 'runtime/WORKSHEET.md'


class InterpretationDepth(unittest.TestCase):

    def test_saved_difference_and_relative_magnitude(self):
        # Same-period observations. +3 units versus +30% of B are separate
        # quantities and a unit error cannot pass the existing effect check.
        effect = dict(design='comparison', assignment='groups',
                      population='observed firms', period='2025',
                      outcome='就業率', unit='pp', treated=53, comparison=50)
        self.assertTrue(effect_record(effect, '就業率は+3.0ポイント変わった。'))
        self.assertFalse(effect_record(effect, '就業率は+30.0ポイント変わった。'))
        self.assertFalse(effect_record(effect, '就業率は+3.0%変わった。'))

    def test_adopted_result_keeps_comparison_and_precision(self):
        # Identical numbers alone do not make a result for one sample a
        # result for another. The existing result verifier checks the fields.
        primary = dict(result_id='r1', quantity='+2', unit='pp',
                       sample='treated firms', period='2025',
                       precision={'95% interval': [-1, 5]},
                       comparison={'from': 'treated firms', 'to': 'comparison firms',
                                   'from_quantity': '102', 'to_quantity': '100'})
        other = dict(primary, result_id='r2', sample='continuing firms')
        with tempfile.TemporaryDirectory() as directory:
            worksheet = Path(directory) / 'worksheet.md'
            worksheet.write_text('## 6. Interpretation and decision\n'
                                 + '\n'.join('Adopted result: ' + json.dumps(row)
                                             for row in (primary, other)) + '\n')
            validate_adopted_results(worksheet, {'results': [primary]})
            for change in ({'sample': other['sample']}, {'period': '2024'},
                           {'unit': '%'}, {'precision': {'95% interval': [-1, 8]}},
                           {'comparison': {'from': 'treated firms', 'to': 'comparison firms',
                                           'from_quantity': '92', 'to_quantity': '90'}}, {'result_id': 'old'}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    validate_adopted_results(worksheet, {'results': [dict(primary, **change)]})

    def test_competing_predictions_use_existing_formulation(self):
        text = check_formulation.WORKSHEET.read_text()
        records = check_formulation.check_worksheet(text)
        self.assertEqual({test['verdict'] for test in records[9]['tests']},
                         {'selected', 'requires_evidence'})

    def test_interpretation_observations_and_hashes(self):
        # Both mechanisms explain the same sales increase. Contact counts
        # and conditional conversion rates distinguish accounting contributions;
        # the example does not assign either a causal effect.
        question = 'What accounts for the observed rise in sales?'
        specification = dict(question=question, estimand='descriptive sales change',
                             identification='accounting identity', population='sampled firms',
                             period='2025', unit='sales')
        result = dict(before={'contacts': 100, 'sales': 20},
                      after={'contacts': 150, 'sales': 30})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def save(name, obj):
                path = root / name
                path.write_text(json.dumps(obj))
                return {'path': name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
            contract = dict(specification=save('spec.json', specification),
                            result=save('result.json', result),
                            judgment=dict(owner='researcher', question=question,
                                prediction='More contacts or greater conversion raises sales.',
                                comparison='Sales rise from 20 to 30; conversion is 20% in both periods.',
                                decision_criterion='Compare contact counts and conditional conversion.',
                                conclusion='The observed rise is accounted for by contacts.',
                                decision='retain',
                                observations=[['before', 'contacts'], ['before', 'sales'],
                                              ['after', 'contacts'], ['after', 'sales']]))
            saved = interpret_result(contract, root)['result_interpretation']
            self.assertEqual([r['value'] for r in saved['observations']], [100, 20, 150, 30])
            self.assertEqual(saved['adopted_definition'], specification)
            self.assertEqual(saved['result_sha256'], contract['result']['sha256'])
            bad = deepcopy(contract)
            bad['judgment']['observations'] = [['after', 'unmeasured_mechanism']]
            with self.assertRaisesRegex(ValueError, 'Missing observed result field'):
                interpret_result(bad, root)
            bad = deepcopy(contract)
            bad['judgment']['question'] = 'What is the causal effect of contacts?'
            with self.assertRaisesRegex(ValueError, 'adopted question'):
                interpret_result(bad, root)
            bad = deepcopy(contract)
            bad['judgment']['decision'] = 'repair'
            with self.assertRaisesRegex(ValueError, 'producing owner'):
                interpret_result(bad, root)
            (root / 'result.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'File hash differs'):
                interpret_result(contract, root)

    def test_boundary_and_choice(self):
        # A fixed cost of 10 gives net benefits -2 and +2 at the two revenues.
        for revenue, selection in [(8, 'Keep'), (12, 'Add')]:
            choice = dict(objective='profit', unit='currency', selected=selection,
                          options=[dict(action='Keep', feasible=True, value=0),
                                   dict(action='Add', feasible=True, value=revenue - 10)])
            self.assertTrue(decision_record(choice, f'{selection} the service plan.'))
            other = 'Add' if selection == 'Keep' else 'Keep'
            self.assertFalse(decision_record(dict(choice, selected=other), f'{other} the service plan.'))


    def test_worksheet_requires_interpretation_for_executed_comparison(self):
        # A data interpretation needs the cited result and a meaningful scale.
        # Pure theory, fixed-value transcription and failed estimation retain
        # their own existing completion paths.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = root / 'result.json'
            result.write_text(json.dumps({'a': 13, 'b': 10}))
            path = root / 'worksheet.md'
            opening = ('## 1. Situation and stakes\nFacts and magnitudes: [user]\n'
                       '## 2. Question\nQuestion: Compare groups A and B.\n'
                       '## 3. Model\nKey condition (first-order, incentive, equilibrium): comparison of counts\n')
            empirical = ('## 4. Estimand and identification\nWith data: group counts in 2025\n'
                         '## 5. Execution\nCommands run and saved result files: `result.json`\n')
            ending = ('## 6. Interpretation and decision\n'
                      'Decision: A has 3 more units.\nSpecification changes: none\n')
            interpretation = ('Result against the predictions: In `result.json`, A has 13 units and B has 10 units.\n'
                              'Magnitude: +3 units or +30% relative to B.\n')
            def problems(body):
                path.write_text(body, encoding='utf-8')
                return worksheet_problems(root, 0, 6, path)[1]
            self.assertEqual(problems(opening + empirical + ending + interpretation), [])
            self.assertTrue(any('Result against the predictions' in error
                                for error in problems(opening + empirical + ending)))
            without_magnitude = interpretation.split('Magnitude:')[0]
            self.assertTrue(any('Magnitude' in error for error in
                                problems(opening + empirical + ending + without_magnitude)))
            self.assertTrue(any('saved result' in error for error in problems(
                opening + empirical + ending + interpretation.replace('result.json', 'missing.json'))))
            self.assertEqual(problems(opening + '## 4. Estimand and identification\n'
                                     'Analytical solution: compare payoff and cost.\n'
                                     '## 5. Execution\n' + ending), [])
            self.assertEqual(problems(opening + '## 4. Estimand and identification\n'
                                     '## 5. Execution\nCommands run and saved result files: `result.json`\n'
                                     + ending), [])
            self.assertEqual(problems(opening + empirical.replace('`result.json`', 'estimation failed') + ending), [])

    def test_assessment_applies_only_relevant_fields(self):
        # No required numerical record for a fixed source or a pure model.
        self.assertEqual(check_formulation.validate(read(WORKSHEET)), [])


if __name__ == '__main__':
    unittest.main()
