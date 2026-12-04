"""Regression tests for econ-data script fixes: fact selection, filtered rows, panel change."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import pandas as pd

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
import equity_sources
import exploration
import research


def fact(**fields):
    base = dict(entity_id='A', taxonomy='us-gaap', concept='Revenue', unit='USD', value=100,
                start='2025-01-01', end='2025-12-31', filed='2026-02-01', dimensions={},
                scope='entity')
    return {**base, **fields}


def select(records, where):
    mapping = {'revenue': {'where': {'concept': 'Revenue', 'unit': 'USD', 'end': '2025-12-31', **where}}}
    return equity_sources.select_facts({'records': records}, mapping)['revenue']


class SelectFactsDefinition(unittest.TestCase):
    def test_annual_and_quarter_with_one_end_date_need_the_period_start(self):
        records = [fact(value=100), fact(value=25, start='2025-10-01', filed='2026-03-01')]
        with self.assertRaisesRegex(ValueError, r'2 accounting definitions; add start to where'):
            select(records, {})
        self.assertEqual(select(records, {'start': '2025-01-01'})['value'], 100.0)

    def test_equal_values_of_different_entities_need_the_entity(self):
        records = [fact(entity_id='A'), fact(entity_id='B')]
        with self.assertRaisesRegex(ValueError, r'add entity_id to where'):
            select(records, {})
        self.assertEqual(select(records, {'entity_id': 'B'})['fact']['entity_id'], 'B')

    def test_restatement_of_one_definition_still_takes_the_latest_filing(self):
        records = [fact(value=100), fact(value=110, filed='2026-05-01')]
        self.assertEqual(select(records, {})['value'], 110.0)


class FilteredRowsStayOutOfNumericConversion(unittest.TestCase):
    def test_non_numeric_cells_in_excluded_rows_do_not_stop_the_sample(self):
        data = pd.DataFrame({'y': ['2', 'not numeric'], 'x': [1, 2], 'group': ['keep', 'discard'],
                             'tag': ['a', 'b']})
        filters = [{'column': 'group', 'op': 'eq', 'value': 'keep'}]
        numeric, eligible, complete = research.analysis_sample(data, filters, ['y', 'x'], {'tag'})
        self.assertEqual(eligible.tolist(), [True, False])
        self.assertEqual((eligible & complete).tolist(), [True, False])
        self.assertEqual(numeric.loc[0, 'y'], 2.0)

    def test_non_numeric_cells_in_included_rows_are_still_rejected(self):
        data = pd.DataFrame({'y': ['2', 'not numeric'], 'x': [1, 2], 'group': ['keep', 'keep']})
        filters = [{'column': 'group', 'op': 'eq', 'value': 'keep'}]
        with self.assertRaises(ValueError):
            research.analysis_sample(data, filters, ['y', 'x'], set())

    def test_ols_records_the_excluded_filter_id_and_fits_the_kept_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pd.DataFrame({'id': list('abcde'), 'y': ['1', '3', '2', '5', 'not numeric'],
                          'x': [0, 1, 2, 3, 4], 'group': ['keep'] * 4 + ['discard']}
                         ).to_csv(root / 'd.csv', index=False)
            spec = {'method': 'ols', 'data': 'd.csv', 'id': 'id', 'outcome': 'y', 'exog': ['x'],
                    'population': 'rows', 'period': 'p', 'unit': 'u',
                    'sources': [{'description': 'synthetic'}],
                    'filters': [{'column': 'group', 'op': 'eq', 'value': 'keep'}]}
            (root / 'spec.json').write_text(json.dumps(spec))
            result = research.estimate(spec, spec_path=root / 'spec.json')
        self.assertEqual(result['observations'], 4)
        self.assertEqual(result['sample']['excluded_filter_ids'], ['e'])
        self.assertEqual(result['sample']['included_ids'], list('abcd'))

    def test_validate_filters_serves_both_branches(self):
        research.validate_filters([{'column': 'g', 'op': 'in', 'value': [1]}])
        for bad in ([{'column': 'g', 'op': 'like', 'value': 1}], [{'column': 'g', 'op': 'eq'}], ['g']):
            with self.assertRaises(ValueError):
                research.validate_filters(bad)
        with self.assertRaises(TypeError):
            research.validate_filters({'column': 'g'})
        source = (ROOT / 'skills/econ-data/scripts/research.py').read_text(encoding='utf-8')
        self.assertEqual(source.count('\n    validate_filters(filters)\n'), 2)
        self.assertEqual(source.count('set(f) != {"column", "op", "value"}'), 1)


class PanelChangeNeedsFiniteLevels(unittest.TestCase):
    def test_non_finite_levels_are_rejected(self):
        for level in (float('inf'), float('nan'), float('-inf')):
            with self.assertRaisesRegex(ValueError, 'Panel change requires finite levels'):
                exploration.panel_change({'a': level}, {'a': level})
            with self.assertRaisesRegex(ValueError, 'Panel change requires finite levels'):
                exploration.panel_change({'a': 1.0}, {'b': level})

    def test_contributions_sum_to_the_total_change(self):
        before, after = {'a': 10, 'b': 5}, {'a': 12, 'c': 4}
        rows = exploration.panel_change(before, after)
        self.assertEqual({r['entity']: r['state'] for r in rows},
                         {'a': 'continuing', 'b': 'exit', 'c': 'entrant'})
        self.assertEqual(sum(r['contribution'] for r in rows), sum(after.values()) - sum(before.values()))


if __name__ == '__main__':
    unittest.main(verbosity=2)
