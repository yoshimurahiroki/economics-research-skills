"""The fixed-effect IV diagnostics live with the shared market models, not in one company case."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
import equity
import equity_airline_case
import equity_io

# The company case parses HTML with lxml, which the unit tests do not exercise.
_stub = types.ModuleType('lxml')
_stub.html = types.SimpleNamespace(fromstring=lambda text: text)
with mock.patch.dict(sys.modules, {'lxml': _stub, 'lxml.html': _stub.html}):
    import equity_company_case


def products():
    rng = np.random.default_rng(11)
    rows = [dict(route=f'r{r}', period=f'q{q}', market_ids=f'r{r}q{q}') for r in range(10) for q in range(6)]
    frame = pd.DataFrame(rows)
    frame['reference_price'] = 100 + rng.normal(0, 3, len(frame))
    frame['demand_instruments0'] = rng.normal(0, 1, len(frame))
    frame['prices'] = frame.reference_price + 2 * frame.demand_instruments0 + rng.normal(0, 1, len(frame))
    frame['shares'] = rng.uniform(.02, .2, len(frame))
    reference = pd.Series(rng.uniform(.1, .3, len(frame)), index=frame.market_ids)
    return frame, reference


class ClusterIvDiagnostics(unittest.TestCase):
    def test_price_coefficient_matches_the_within_estimator(self):
        frame, reference = products()
        result = equity_io.cluster_iv_diagnostics(frame, reference, effects=['route'], clusters=['route', 'period'],
                                                  common_shock='period')
        x = frame.prices - frame.reference_price
        y = np.log(frame.shares / frame.market_ids.map(reference))
        z = frame.demand_instruments0
        within = lambda v: v - v.groupby(frame.route).transform('mean')
        expected = float(within(z) @ within(y) / (within(z) @ within(x)))
        self.assertAlmostEqual(result['price_coefficient'], expected, places=10)
        self.assertEqual(result['quarters'], sorted(frame.period.unique()))
        self.assertEqual(set(result['clusters']), {'route', 'period'})
        self.assertEqual(len(result['leave_one_quarter_out']), 6)
        self.assertEqual(result['anderson_rubin']['common_shock_clusters'], 6)

    def test_an_irrelevant_instrument_is_refused(self):
        frame, reference = products()
        frame['demand_instruments0'] = frame.groupby('route').demand_instruments0.transform('mean')
        with self.assertRaises(ValueError):
            equity_io.cluster_iv_diagnostics(frame, reference, effects=['route'], clusters=['route'], common_shock='period')


def conditional_frame(market_ids=('a', 'a'), firm_ids=('x', 'y'), product_ids=('p', 'q')):
    return pd.DataFrame(dict(prices=[10., 10.], shares=[.5, .5], market_ids=list(market_ids),
                             firm_ids=list(firm_ids), product_ids=list(product_ids)))


class MissingIdentifiers(unittest.TestCase):
    def test_complete_market_solves_every_row(self):
        result = equity_io.conditional_logit(conditional_frame(), -1, {'costs': [8., 8.]})
        np.testing.assert_allclose(result['baseline_costs'], [8, 8])
        np.testing.assert_allclose(result['prices'], [10, 10])
        self.assertEqual(result['equilibrium_residuals'][0]['best_response_max_abs_error'], 0)

    def test_missing_or_empty_identifiers_name_the_column_and_row(self):
        three = dict(prices=[10., 10., 10.], shares=[.5, .5, .1], market_ids=['a', 'a', None],
                     firm_ids=list('xyz'), product_ids=list('pqr'))
        for column, bad in (('market_ids', None), ('market_ids', float('nan')), ('market_ids', ''),
                            ('firm_ids', ' '), ('product_ids', None)):
            frame = pd.DataFrame({**three, 'market_ids': ['a', 'a', 'a']})
            frame[column] = frame[column].astype(object)
            frame.loc[2, column] = bad
            with self.subTest(column=column, bad=bad), self.assertRaisesRegex(ValueError, f'{column}: row 2'):
                equity_io.conditional_logit(frame, -1, {'costs': [8., 8., 9.]})
        with self.assertRaisesRegex(ValueError, 'market_ids: row 2'):
            equity_io.conditional_logit(pd.DataFrame(three), -1)

    def test_counterfactual_ownership_with_missing_firm_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'firm_ids: row 1'):
            equity_io.conditional_logit(conditional_frame(), -1, {'product_changes': {'firm_ids': ['x', None]}})

    def test_fit_rejects_missing_market_id_before_estimation(self):
        rows = [dict(market_ids=m, product_ids=p, firm_ids=f, prices=10., shares=.3, market_size=100.,
                     demand_instruments0=1.) for m, p, f in (('a', 'p', 'x'), ('a', 'q', 'y'), (None, 'r', 'z'))]
        spec = {'products': rows, 'sources': [{'kind': 'synthetic', 'description': 'controlled inputs'}]}
        with self.assertRaisesRegex(ValueError, 'market_ids: row 2'):
            equity.fit(spec)


class InvestmentLots(unittest.TestCase):
    def target(self, maximum, owned=0, budget=100):
        terms = {'held_shares': owned, 'tax_basis_per_share': 10, 'cash_budget': budget, 'max_position_shares': maximum,
                 'lot_size': 5, 'taxes': {'dividend_rate': 0, 'capital_gain_rate': 0, 'capital_loss_credit_rate': 0,
                                          'deduct_selling_costs': False, 'capitalize_buying_costs': False},
                 'fees': {'buy_rate': 0, 'sell_rate': 0, 'buy_fixed': 0, 'sell_fixed': 0},
                 'alternative': {'currency': 'USD', 'horizon_years': 1, 'annual_after_tax_return': 0, 'source': 'x'}}
        valuation = {'investment_return': {'distributions': [0.], 'exit_price': 20.}, 'current_price': 10.,
                     'currency': 'USD', 'as_of': '2026-01-01'}
        return equity.investment_decision(terms, valuation)['target_shares']

    def test_target_is_a_lot_multiple_when_the_limit_is_just_below_a_lot(self):
        self.assertEqual(self.target(9.9999999995), 5)
        self.assertEqual(self.target(10), 10)
        self.assertEqual(self.target(10.0000000001), 10)
        self.assertEqual(self.target(7), 5)
        self.assertEqual(self.target(11, owned=2), 7)


class SupportBinding(unittest.TestCase):
    def test_airline_summary_records_the_support_csv_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            pd.DataFrame(dict(TkCarrier=['AA', 'DL'], Passengers=[10, 10], OriginCityMarketID=[1, 1],
                              DestCityMarketID=[2, 2], flown_miles=[500., 500.])).to_csv(
                directory / 'db1b-market-2025q2.csv', index=False)
            rows = [dict(market_ids='1-2-2025Q2', firm_ids=f, price=10., share=.5, unit_cost=8., quantity=10.,
                         revenue=100., gross_profit=20.) for f in ('AA', 'DL')]
            support = equity_airline_case.support_tables({'baseline': {'products': rows}}, directory,
                                                         {'anderson_rubin': {'interval': [-2., -1.]}})
            path = directory / 'airline-baseline-2025q2-ar_interval-valid.csv'
            self.assertEqual(support['support_csv_sha256']['ar_interval'], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_company_refuses_a_support_csv_from_another_airline_run(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            csv = directory / 'airline-baseline-2025q2-ar_interval-valid.csv'
            csv.write_text('market_ids,firm_ids\n1-2-2025Q2,AA\n')
            summary = directory / 'airline-case-summary.json'
            summary.write_text(json.dumps({'support_csv_sha256': hashlib.sha256(b'older file').hexdigest()}))
            with self.assertRaisesRegex(ValueError, 'does not belong to the support CSV'):
                equity_company_case.structural_news(directory, {})
            summary.write_text(json.dumps({}))
            with self.assertRaisesRegex(ValueError, 'does not belong to the support CSV'):
                equity_company_case.structural_news(directory, {})
            summary.write_text(json.dumps({'support_csv_sha256': hashlib.sha256(csv.read_bytes()).hexdigest()}))
            with self.assertRaisesRegex(ValueError, 'flown miles'):
                equity_company_case.structural_news(directory, {})


class AtomicWrites(unittest.TestCase):
    def test_failed_write_leaves_the_previous_file_and_no_partial(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'out.json'
            equity.write_json(target, {'a': 1})
            with self.assertRaises(TypeError):
                equity.write_json(target, {'a': object()})
            self.assertEqual(json.loads(target.read_text()), {'a': 1})
            self.assertEqual([p.name for p in Path(directory).iterdir()], ['out.json'])
            with mock.patch('equity.os.replace', side_effect=OSError('interrupted')):
                with self.assertRaises(OSError):
                    equity.atomic_write(target, b'{"a": 2}')
            self.assertEqual(json.loads(target.read_text()), {'a': 1})
            self.assertEqual([p.name for p in Path(directory).iterdir()], ['out.json'])

    def test_company_source_cache_rejects_partial_files(self):
        class Response:
            def __init__(self, data):
                self.data = data
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                return False
            def read(self):
                return self.data
        good = b'{"chart": {"result": []}}'
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            path = directory / 'luv-price-20251031.json'
            path.write_bytes(good[:10])
            with mock.patch.object(equity_company_case, 'urlopen', return_value=Response(good)) as fetch:
                data = equity_company_case.source_bytes('price', path.name, 'https://example.test/x', directory)
                self.assertEqual((data, path.read_bytes(), fetch.call_count), (good, good, 1))
                equity_company_case.source_bytes('price', path.name, 'https://example.test/x', directory)
                self.assertEqual(fetch.call_count, 1)
            path.unlink()
            with mock.patch.object(equity_company_case, 'urlopen', return_value=Response(good[:10])):
                with self.assertRaises(ValueError):
                    equity_company_case.source_bytes('price', path.name, 'https://example.test/x', directory)
            self.assertEqual(list(directory.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
