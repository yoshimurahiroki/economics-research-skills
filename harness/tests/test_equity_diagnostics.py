"""The fixed-effect IV diagnostics live with the shared market models, not in one company case."""
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
import equity_io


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


if __name__ == '__main__':
    unittest.main()
