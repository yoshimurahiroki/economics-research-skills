"""Regression tests for the C18 audit fixes in skills/econ-data/templates."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / 'skills/econ-data/templates'
sys.path[:0] = [str(TEMPLATES), str(TEMPLATES / 'intake'), str(TEMPLATES / 'dashboard'),
                str(ROOT / 'skills/econ-data/scripts'), str(ROOT / 'harness')]

import data_audit
import empirical_analysis
import empirical_design
import empirical_prediction
import empirical_spatial


def sha(content):
    return hashlib.sha256(content).hexdigest()


class DataAudit(unittest.TestCase):
    def test_missing_declared_columns_block(self):
        report = data_audit.audit(pd.DataFrame({'id': [1]}), ['id'], {'industry': {'allowed': ['A']}}, ['sales'])
        self.assertEqual(report['status'], 'BLOCK')
        self.assertIn('industry', ' '.join(report['blocks']))
        self.assertIn('sales', ' '.join(report['blocks']))

    def test_missing_key_column_blocks(self):
        self.assertEqual(data_audit.audit(pd.DataFrame({'a': [1]}), ['id'], {}, [])['status'], 'BLOCK')

    def test_duplicate_column_names_block_without_error(self):
        frame = pd.DataFrame([[1, 2, 3]], columns=['id', 'x', 'x'])
        report = data_audit.audit(frame, ['id'], {}, ['x'])
        self.assertEqual(report['status'], 'BLOCK')
        self.assertIn('duplicate', report['blocks'][0])

    def test_complete_table_still_passes(self):
        self.assertEqual(data_audit.audit(pd.DataFrame({'id': [1, 2], 'y': ['1', '2']}), ['id'], {}, ['y'])['status'], 'PASS')


class Prediction(unittest.TestCase):
    def test_time_split_has_no_overlap(self):
        d = pd.DataFrame({'id': [1, 2, 3], 'district': [1, 1, 1], 'month': [0, 1, 2], 'label_at': [0, 1, 2]}).set_index('id', drop=False)
        training, evaluation = empirical_prediction.split_rows(d, 'time', [], 1, 2)
        self.assertEqual(training.id.tolist(), [1])
        self.assertEqual(evaluation.id.tolist(), [2, 3])
        self.assertFalse(set(training.id) & set(evaluation.id))

    def test_overlapping_ids_are_rejected(self):
        d = pd.DataFrame({'id': [1, 1, 2], 'district': [1, 2, 3], 'month': [0, 1, 1], 'label_at': [0, 0, 0]})
        with self.assertRaises(ValueError):
            empirical_prediction.split_rows(d, 'time', [], 1, 2)

    def test_horizon_sets_label_clock(self):
        d = empirical_analysis.employment()
        for horizon in (1, 2, 3):
            panel = empirical_prediction.prediction_panel(d, horizon)
            self.assertEqual(set((panel.label_at - panel.month).tolist()), {horizon})
        self.assertEqual(set((empirical_prediction.prediction_panel(d).label_at
                              - empirical_prediction.prediction_panel(d).month).tolist()), {2})


class Prepare(unittest.TestCase):
    def test_weighted_mean_does_not_overflow(self):
        import prepare
        result = prepare.weighted_totals(pd.DataFrame({'q': [2**62], 'w': [4]}), 'q', 'w')
        self.assertEqual(result['value'], float(2**62))
        self.assertEqual(result['numerator'], float(2**64))


class MatchingPrePeriod(unittest.TestCase):
    def test_prior_wage_carries_no_program_effect(self):
        d = empirical_analysis.employment()
        prior = {row['id']: row['prior_wage'] for row in empirical_design.match(d)['data']}
        early = d.loc[d.month < empirical_design.MATCH['baseline_before']]
        self.assertEqual(set(prior), set(early.id))
        self.assertFalse(early.started.any())
        for identity, value in prior.items():
            self.assertAlmostEqual(value, d.wage[identity])
        self.assertTrue(d.loc[d.month.ge(4), 'started'].eq(d.loc[d.month.ge(4), 'program']).all())


class Partition(unittest.TestCase):
    def test_window_gap_is_rejected(self):
        d = empirical_analysis.employment()
        design = {**empirical_spatial.PARTITION, 'windows': {'a': (0, 1), 'c': (3, 7)}}
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'reconstruct'):
                empirical_spatial.partition(d, 'x', Path(directory), design)

    def test_default_windows_still_reconstruct(self):
        d = empirical_analysis.employment()
        with tempfile.TemporaryDirectory() as directory:
            result = empirical_spatial.partition(d, 'x', Path(directory))
        self.assertEqual(result['n'], int(d.month.between(0, 7).sum()))


class Forecast(unittest.TestCase):
    def test_latest_release_wins_whatever_the_list_order(self):
        for releases in ([(0, -1.5), (2, 0)], [(2, 0), (0, -1.5)]):
            vintages = pd.DataFrame([{'t': t, 'released': t + lag, 'value': float(10 * t + adjustment)}
                                     for t in range(4) for lag, adjustment in releases])
            available = empirical_analysis.latest_vintages(vintages, 3)
            self.assertEqual(available.t.tolist(), [0, 1, 2, 3])
            self.assertEqual(available.value.tolist(), [0., 10., 18.5, 28.5])

    def test_series_must_be_consecutive_months(self):
        good = pd.DataFrame({'period': pd.period_range('2020-01', periods=4, freq='M').to_timestamp()})
        empirical_analysis.require_monthly(good)
        empirical_analysis.require_monthly(empirical_analysis.monthly_sales())
        for periods in (['2020-01-01', '2020-03-01'], ['2020-01-01', '2020-01-01'], ['2020-02-01', '2020-01-01']):
            with self.assertRaises(ValueError):
                empirical_analysis.require_monthly(pd.DataFrame({'period': pd.to_datetime(periods)}))


class Ladder(unittest.TestCase):
    def setUp(self):
        self.calls = []
        stub = types.ModuleType('pyfixest')
        stub.feols = lambda formula, **kw: self.fit(('feols', formula))
        stub.did2s = lambda data, **kw: self.fit(('did2s', kw['first_stage']))
        self.saved = sys.modules.get('pyfixest')
        sys.modules['pyfixest'] = stub
        sys.modules.pop('estimate_ladder', None)
        import estimate_ladder
        self.ladder = estimate_ladder

    def tearDown(self):
        sys.modules.pop('estimate_ladder', None)
        if self.saved is None:
            sys.modules.pop('pyfixest')
        else:
            sys.modules['pyfixest'] = self.saved

    def fit(self, call):
        self.calls.append(call)
        return types.SimpleNamespace(coef=lambda: {'treat': 1.}, se=lambda: {'treat': .5}, _N=7)

    def test_empty_controls_skip_the_controls_rung(self):
        roles = {**self.ladder.ROLES, 'controls': []}
        names = [name for name, _ in self.ladder.ladder(roles)]
        self.assertNotIn('+ pre-determined controls', names)
        for _, rung in self.ladder.ladder(roles):
            rung(None, roles)
        self.assertTrue(all('+  |' not in formula and '+ |' not in formula for _, formula in self.calls))
        self.assertIn(('did2s', '~ 0 | unit + year'), self.calls)

    def test_controls_enter_both_the_controls_rung_and_did2s(self):
        roles = {**self.ladder.ROLES, 'controls': ['x', 'z']}
        results = [rung(None, roles) for _, rung in self.ladder.ladder(roles)]
        self.assertIn(('did2s', '~ x + z | unit + year'), self.calls)
        self.assertEqual(len(results), 4)
        self.assertEqual({r[2] for r in results}, {7})


class StoreIntake(unittest.TestCase):
    def test_exploration_checks_the_panel_hash(self):
        import store_exploration
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            panel = root / 'panel.csv'
            panel.write_text('store_id,row_id,month\nA,1,2020-01\n')
            record = root / 'record.json'
            record.write_text(json.dumps({'table': {'path': 'panel.csv', 'sha256': sha(panel.read_bytes())}}))
            description = root / 'description.json'
            description.write_text(json.dumps({'data_construction': {'record': {'sha256': sha(record.read_bytes())}}}))
            frame = store_exploration.verified_panel(panel, record, description)
            self.assertEqual(len(frame), 1)
            panel.write_text('store_id,row_id,month\nA,1,2020-01\nB,2,2020-01\n')
            with self.assertRaisesRegex(ValueError, 'panel differs'):
                store_exploration.verified_panel(panel, record, description)
            panel.write_text('store_id,row_id,month\nA,1,2020-01\n')
            description.write_text(json.dumps({'data_construction': {'record': {'sha256': 'stale'}}}))
            with self.assertRaisesRegex(ValueError, 'different data record'):
                store_exploration.verified_panel(panel, record, description)

    def test_dashboard_record_verifies_p11(self):
        import store_dashboard
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            p11, record = root / 'p11.json', root / 'record.json'
            p11.write_text('{"a": 1}')
            record.write_text(json.dumps({'p11_sha256': sha(p11.read_bytes())}))
            store_dashboard.verify_p11(record, p11)
            p11.write_text('{"a": 2}')
            with self.assertRaises(ValueError):
                store_dashboard.verify_p11(record, p11)
            record.write_text('{}')
            with self.assertRaises(ValueError):
                store_dashboard.verify_p11(record, p11)

    def test_snapshot_rules(self):
        import build
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'a').mkdir()
            (root / 'b').mkdir()
            (root / 'a/x.csv').write_text('1')
            (root / 'b/x.csv').write_text('2')
            output = root / 'out'
            output.mkdir()
            source = lambda path: {'path': path, 'sha256': sha((root / path).read_bytes())}
            with self.assertRaisesRegex(Exception, 'collide'):
                build.snapshot(root, {'raw': {'one': source('a/x.csv'), 'two': source('b/x.csv')}}, output)
            config = {'raw': {'one': source('a/x.csv')}}
            build.snapshot(root, config, output)
            build.snapshot(root, config, output)  # identical hash: reused, not overwritten
            self.assertEqual((output / 'x.csv').read_text(), '1')
            (output / 'x.csv').chmod(0o644)
            (output / 'x.csv').write_text('changed')
            with self.assertRaisesRegex(Exception, 'differs'):
                build.snapshot(root, config, output)

    def test_saved_quantities_use_each_statistics_own_sample(self):
        import build
        transactions = pd.DataFrame({'real_sales': ['10', '20', '', '30'], 'quantity': ['1', '', '2', '3']})
        record = {'transformations': [{'support': []}]}
        result = build.saved_quantities(transactions, pd.DataFrame(), record)['transactions']
        self.assertEqual((result['mean_real_sales']['n'], result['mean_real_sales']['value']), (3, 20.))
        item = result['real_sales_per_item']
        self.assertEqual((item['n'], item['numerator'], item['denominator'], item['value']), (2, 40., 4., 10.))
        empty = pd.DataFrame({'real_sales': ['', ''], 'quantity': ['', '1']})
        result = build.saved_quantities(empty, pd.DataFrame(), record)['transactions']
        self.assertIsNone(result['mean_real_sales']['value'])
        self.assertIsNone(result['real_sales_per_item']['value'])


if __name__ == '__main__':
    unittest.main()
