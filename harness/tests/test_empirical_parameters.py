"""The empirical templates take their split, geography and exhibit mapping as data."""
from pathlib import Path
import sys
import unittest

import pandas as pd
from shapely.geometry import Point, box

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
sys.path.insert(0, str(ROOT / 'skills/econ-data/templates'))
import empirical_prediction as prediction
import empirical_spatial as spatial
import empirical_study as study


class SplitColumns(unittest.TestCase):
    def test_split_follows_the_column_map_of_another_field(self):
        rows = pd.DataFrame({'id': list('abcdef'), 'firm': [1, 1, 2, 2, 3, 3], 'quarter': [1, 2, 1, 2, 1, 2],
                             'labelled': [2, 3, 2, 3, 2, 3]}).set_index('id', drop=False)
        columns = {**prediction.COLUMNS, 'group': 'firm', 'time': 'quarter', 'available': 'labelled'}
        training, evaluation = prediction.split_rows(rows, 'group_time', [3], 2, 2, columns=columns)
        self.assertEqual(training.id.tolist(), ['a', 'c'])
        self.assertEqual(evaluation.id.tolist(), ['f'])
        with self.assertRaises(ValueError):
            prediction.split_rows(rows, 'group', [9], 2, 2, columns=columns)


class Geography(unittest.TestCase):
    def test_coverage_comes_from_the_supplied_geometry(self):
        x, y = 390000, 3960000
        spec = spatial.from_features(
            {'a': box(x, y, x + 1000, y + 1000), 'b': box(x + 1000, y, x + 2000, y + 1000)},
            {'s': Point(x + 500, y + 500)}, {'a': 10, 'b': 30}, crs=spatial.SYNTHETIC['crs'], distance_m=500,
            key='tract', version='demo', year=2020)
        result = spatial.geography(spec)
        self.assertEqual(result['geographic_key'], 'tract')
        self.assertEqual({row['tract'] for row in result['districts']}, {'a', 'b'})
        shares = {row['tract']: row['coverage_share'] for row in result['districts']}
        self.assertGreater(shares['a'], shares['b'])
        self.assertIsNone(result['shape_repair'])
        self.assertAlmostEqual(result['population_coverage'],
                               sum(r['covered_population'] for r in result['districts']) / 40)


class ExhibitMapping(unittest.TestCase):
    def test_scalars_resolve_from_the_mapping(self):
        mapping = {'scalars': [('effect', 'focal', ('estimate',), ('from', 'focal', 'unit')),
                               ('rmse', 'prediction', ('test', 'rmse'), 'USD')]}
        values = study.scalar_values(mapping, {'focal': {'estimate': 2.5, 'unit': 'hours'},
                                               'prediction': {'test': {'rmse': 4.}}})
        self.assertEqual(values, {'effect': {'value': 2.5, 'unit': 'hours'}, 'rmse': {'value': 4., 'unit': 'USD'}})


if __name__ == '__main__':
    unittest.main()
