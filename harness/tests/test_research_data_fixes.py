"""Regression tests for research_data.py: e-Stat paging and period, missing-group labels, frequency-weight range (C16)."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
import research_data as data


def estat_page(cells, total, first, next_key=None):
    info = {'TOTAL_NUMBER': total, 'FROM_NUMBER': first, 'TO_NUMBER': first + len(cells) - 1}
    if next_key: info['NEXT_KEY'] = next_key
    return {'GET_STATS_DATA': {'RESULT': {'STATUS': 0}, 'STATISTICAL_DATA': {
        'RESULT_INF': info, 'TABLE_INF': {}, 'CLASS_INF': {},
        'DATA_INF': {'VALUE': [{'@time': t, '@area': 'A', '$': str(v)} for t, v in cells]}}}}


class EstatAcquisition(unittest.TestCase):
    spec = {'provider': 'estat', 'series': '0000010103', 'start': 2021, 'end': 2022, 'unit': 'yen', 'definition': 'income'}

    def acquire(self, pages, spec=None):
        urls = []

        def get_json(url, directory, name, **kwargs):
            urls.append(url)
            return pages[len(urls) - 1], {'url': url, 'name': name}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'ESTAT_APP_ID': 'test'}), \
                patch.object(data.sources, 'get_json', get_json):
            return data.acquire(spec or self.spec, Path(directory) / 'out'), urls

    def test_follows_next_key_and_keeps_only_the_requested_period(self):
        pages = [estat_page([('2020000000', 5), ('2021000000', 6)], 3, 1, next_key=3),
                 estat_page([('2022000000', 7)], 3, 3)]
        record, urls = self.acquire(pages)
        self.assertEqual(len(urls), 2)
        self.assertNotIn('startPosition', urls[0])
        self.assertIn('startPosition=3', urls[1])
        self.assertEqual(record['pagination'], {'pages': 2, 'total_number': 3, 'cells_outside_period': 1})
        self.assertEqual(record['table']['rows'], 2)

    def test_incomplete_table_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'TOTAL_NUMBER'):
            self.acquire([estat_page([('2021000000', 6)], 2, 1)])

    def test_time_code_outside_the_calendar_scheme_needs_explicit_cells(self):
        with self.assertRaisesRegex(ValueError, 'not a calendar code'):
            self.acquire([estat_page([('FY2021', 6)], 1, 1)])


class DescribeNumeric(unittest.TestCase):
    def describe(self, rows, group=None, frequency=None):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            header = 'id,x,g,w\n'
            (root / 'd.csv').write_text(header + ''.join(f'{i},{x},{g},{w}\n' for i, (x, g, w) in enumerate(rows)), encoding='utf-8')
            spec = {'result_id': 'r', 'specification': 's', 'row_id': 'id', 'population': 'p', 'denominator': 'records',
                    'data': {'path': 'd.csv', 'sha256': hashlib.sha256((root / 'd.csv').read_bytes()).hexdigest()},
                    'sample': {'id': 'all', 'policy': 'available-case'}, 'period': 'p', 'engine': 'numeric',
                    'variables': [{'name': 'x', 'unit': 'u'}],
                    'weights': ({'kind': 'frequency', 'column': 'w', 'normalization': 'none', 'variance': 'unbiased'}
                                if frequency else {'kind': 'none'}),
                    'quantiles': {'probabilities': [.5], 'method': 'quantile'} if frequency else {'probabilities': [.5], 'type': 7}}
            if group: spec['group'] = group
            return data.describe(spec, root, root / 'out')

    def means(self, result):
        return {row['group']: row['mean'] for row in result['display']['rows']}

    def test_real_group_named_like_the_missing_label_stays_apart_from_missing_rows(self):
        label = data.MISSING_GROUP_LABEL
        rows = [(1, '', 1), (3, label, 1), (5, 'a', 1)]
        excluded = self.describe(rows, {'column': 'g', 'levels': [label, 'a'], 'missing': 'exclude'})
        self.assertEqual(self.means(excluded), {'全体': 4.0, label: 3.0, 'a': 5.0})
        self.assertEqual(excluded['sample']['n_observations'], 2)
        with self.assertRaisesRegex(ValueError, 'display label'):
            self.describe(rows, {'column': 'g', 'levels': [label, 'a'], 'missing': 'include'})
        included = self.describe(rows, {'column': 'g', 'levels': ['a'], 'missing': 'include'})
        self.assertEqual(self.means(included), {'全体': 3.0, 'a': 5.0, label: 1.0})

    def test_frequency_weights_beyond_int64_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'int64'):
            self.describe([(0, '', 9223372036854775808), (100, '', 1)], frequency=True)
        near = 2 ** 62
        with self.assertRaisesRegex(ValueError, 'Cumulative'):
            self.describe([(0, '', near), (1, '', near), (2, '', near)], frequency=True)
        result = self.describe([(0, '', 3), (100, '', 1)], frequency=True)
        self.assertEqual(self.means(result)['全体'], 25.0)


if __name__ == '__main__':
    unittest.main()
