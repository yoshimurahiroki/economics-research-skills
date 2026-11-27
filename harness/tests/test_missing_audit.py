"""Missingness and sample-definition audits using a synthetic prescriber panel."""
import copy
from pathlib import Path
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/templates'))
from data_audit import (
    detect_outcome_selection,
    detect_reference_period_use,
    missingness_table,
)


STATUSES = ('observed', 'suppressed', 'zero', 'not_listed', 'not_reported', 'unknown')


def prescriber_panel():
    # Each eligible prescriber has one row per year, even when the source has no row.
    # The constructed release reports zero and values >=11, and suppresses 1--10.
    # Separate release metadata distinguishes absence, nonresponse, and unknown status.
    cases = {
        ('Treated', 2021): [('observed', 12), ('suppressed', None),
                            ('zero', 0), ('not_listed', None)],
        ('Treated', 2022): [('suppressed', None), ('observed', 14),
                            ('not_reported', None), ('unknown', None)],
        ('Comparison', 2021): [('observed', 11), ('observed', 25), ('zero', 0)],
        ('Comparison', 2022): [('not_listed', None), ('zero', 0), ('suppressed', None)],
    }
    return pd.DataFrame([
        {'prescriber': f'{group}_{i}', 'group': group, 'year': year,
         'publication_status': status, 'claims': claims}
        for (group, year), observations in cases.items()
        for i, (status, claims) in enumerate(observations)
    ])


def definition(name, role, columns, periods):
    return {'name': name, 'role': role, 'columns': columns, 'periods': periods}


class MissingnessAudit(unittest.TestCase):
    def test_counts_and_shares_use_the_population_frame(self):
        panel = prescriber_panel()
        original = panel.copy(deep=True)
        result = missingness_table(panel, 'group', 'year', 'publication_status')
        self.assertEqual(list(result.columns), ['group', 'year', 'status', 'count', 'total', 'share'])
        self.assertEqual(len(result), 4 * len(STATUSES))
        expected = {
            ('Treated', 2021): [1, 1, 1, 1, 0, 0],
            ('Treated', 2022): [1, 1, 0, 0, 1, 1],
            ('Comparison', 2021): [2, 0, 1, 0, 0, 0],
            ('Comparison', 2022): [0, 1, 1, 1, 0, 0],
        }
        for (group, year), counts in expected.items():
            with self.subTest(group=group, year=year):
                rows = result.loc[(result.group == group) & (result.year == year)]
                self.assertEqual(rows.status.tolist(), list(STATUSES))
                self.assertEqual(rows['count'].tolist(), counts)
                self.assertEqual(rows.total.tolist(), [sum(counts)] * len(STATUSES))
                for recorded, count in zip(rows.share, counts):
                    self.assertAlmostEqual(recorded, count / sum(counts))
                self.assertAlmostEqual(rows.share.sum(), 1.0)
        pd.testing.assert_frame_equal(panel, original)

    def test_zero_is_a_distinct_status_from_unpublished_values(self):
        table = missingness_table(prescriber_panel(), 'group', 'year', 'publication_status')
        self.assertEqual(table.loc[table.status == 'zero', 'count'].sum(), 3)
        self.assertEqual(table.loc[table.status == 'suppressed', 'count'].sum(), 3)
        self.assertEqual(table.loc[table.status == 'not_listed', 'count'].sum(), 2)
        self.assertEqual(table.loc[table.status == 'not_reported', 'count'].sum(), 1)
        self.assertEqual(table.loc[table.status == 'unknown', 'count'].sum(), 1)
        self.assertEqual(table['count'].sum(), len(prescriber_panel()))

    def test_unclassified_status_requires_explicit_classification(self):
        for value in ('unclassified', None, ''):
            with self.subTest(value=value):
                panel = prescriber_panel()
                panel.loc[0, 'publication_status'] = value
                with self.assertRaises(ValueError):
                    missingness_table(panel, 'group', 'year', 'publication_status')

    def test_missing_group_or_period_requires_resolution(self):
        for column in ('group', 'year'):
            with self.subTest(column=column):
                panel = prescriber_panel()
                panel.loc[0, column] = None
                with self.assertRaises(ValueError):
                    missingness_table(panel, 'group', 'year', 'publication_status')


class SampleDefinitionAudit(unittest.TestCase):
    def test_outcome_selection_includes_preperiod_and_derived_conditions(self):
        rules = [
            definition('three preperiod years with claims >= 11', 'sample',
                       ['claims'], [2019, 2020, 2021]),
            definition('published claims', 'sample', ['claims', 'publication_status'], [2021]),
            definition('positive log and days available', 'sample',
                       ['log_claims', 'claims', 'days'], [2022, 2023, 2024]),
            definition('registered prescribers', 'sample', ['registry_id'], [2018]),
            definition('baseline claims weight', 'weight', ['claims'], [2021]),
        ]
        original = copy.deepcopy(rules)
        flags = detect_outcome_selection(rules, ['claims', 'days'])
        self.assertEqual([flag['rule'] for flag in flags], [rule['name'] for rule in rules[:3]])
        self.assertEqual([flag['columns'] for flag in flags],
                         [['claims'], ['claims'], ['claims', 'days']])
        for flag in flags:
            self.assertEqual(flag['code'], 'OUTCOME_SELECTED_SAMPLE')
            self.assertEqual(flag['level'], 'FLAG')
            self.assertEqual(flag['role'], 'sample')
            self.assertTrue(flag['message'])
        self.assertEqual(rules, original)

    def test_outcome_selection_matches_declared_dependencies(self):
        rules = [
            definition('registry inclusion', 'sample', ['claims_registry_id'], [2021]),
            definition('equal population weights', 'weight', ['population'], [2021]),
            definition('claim type', 'type', ['claims'], [2018]),
            definition('display outcome', 'outcome', ['claims'], [2022]),
        ]
        self.assertEqual(detect_outcome_selection(rules, ['claims']), [])
        self.assertEqual(detect_outcome_selection([], ['claims']), [])

    def test_reference_period_usage_for_sample_weights_and_types(self):
        rules = [
            definition('listed in 2021', 'sample', ['publication_status'], [2021]),
            definition('2021 prescription count', 'weight', ['claims'], [2021]),
            definition('2019-21 chronic pain classification', 'type',
                       ['claims', 'days'], [2019, 2020, 2021]),
            definition('2016-18 classification', 'type', ['claims', 'days'], [2016, 2017, 2018]),
            definition('fixed preperiod registry', 'sample', ['registry_id'], [2018]),
            definition('omitted coefficient', 'normalization', ['claims'], [2021]),
        ]
        original = copy.deepcopy(rules)
        flags = detect_reference_period_use(rules, 2021)
        self.assertEqual([flag['rule'] for flag in flags], [rule['name'] for rule in rules[:3]])
        self.assertEqual([flag['role'] for flag in flags], ['sample', 'weight', 'type'])
        for flag in flags:
            self.assertEqual(flag['code'], 'REFERENCE_PERIOD_USE')
            self.assertEqual(flag['level'], 'FLAG')
            self.assertEqual(flag['reference_period'], 2021)
            self.assertTrue(flag['message'])
        self.assertEqual(rules, original)

    def test_relative_event_time_reference(self):
        rules = [
            definition('event time -1 weight', 'weight', ['patient_count'], [-1]),
            definition('prior-period weights', 'weight', ['patient_count'], [-3, -2]),
            definition('zero omitted event coefficient', 'normalization', ['claims'], [-1]),
            definition('post-treatment outcome', 'outcome', ['claims'], [0, 1]),
        ]
        flags = detect_reference_period_use(rules, -1)
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0]['rule'], rules[0]['name'])
        self.assertEqual(flags[0]['reference_period'], -1)
        self.assertEqual(detect_reference_period_use([], -1), [])

    def test_one_condition_can_trigger_both_warnings(self):
        rules = [definition('2021 claims >= 11', 'sample', ['claims'], [2021])]
        outcome_flags = detect_outcome_selection(rules, ['claims'])
        reference_flags = detect_reference_period_use(rules, 2021)
        self.assertEqual(len(outcome_flags), 1)
        self.assertEqual(len(reference_flags), 1)
        self.assertEqual(outcome_flags[0]['rule'], reference_flags[0]['rule'])


if __name__ == '__main__':
    unittest.main()
