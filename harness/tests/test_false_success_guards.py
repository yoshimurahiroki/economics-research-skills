"""Runs that name the wrong estimand, model or input fail instead of exiting 0."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
import equity
import research_causal as causal
import research_dsge as dsge

SOURCE = json.loads((ROOT / 'harness/tests/fixtures/honest_did_source.json').read_text())
PRE = ['event_m3', 'event_m2']
POST = ['event_p0', 'event_p1', 'event_p2', 'event_p3']
TARGET = {'event_times': [0], 'weights': [1]}


def honest_options(**changes):
    options = {'pre_terms': PRE, 'post_terms': POST, 'restriction': 'smoothness', 'args': {'Mvec': [0, 0.2]},
               'target': TARGET, 'aggregation_population': 'event_time_specific'}
    options.update(changes)
    return options


class HonestBinding(unittest.TestCase):
    def test_event_order_target_and_population_bind(self):
        binding = causal._honest_binding(honest_options(), SOURCE)
        self.assertEqual(binding['pre_event_times'], [-3, -2])
        self.assertEqual(binding['post_event_times'], [0, 1, 2, 3])
        self.assertEqual(binding['reference_event_time'], -1)
        self.assertEqual(binding['l_vec'], [1, 0, 0, 0])
        self.assertEqual(binding['term_cohorts']['event_p3'], [3])

    def test_reversed_or_shuffled_terms_are_refused(self):
        for changes in ({'pre_terms': PRE[::-1], 'post_terms': POST[::-1]}, {'post_terms': POST[::-1]},
                        {'pre_terms': PRE[::-1]}, {'post_terms': ['event_p1', 'event_p0', 'event_p2', 'event_p3']}):
            with self.assertRaisesRegex(ValueError, 'increasing saved event times'):
                causal._honest_binding(honest_options(**changes), SOURCE)

    def test_gap_around_reference_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'constant step'):
            causal._honest_binding(honest_options(pre_terms=['event_m3']), SOURCE)

    def test_target_must_name_post_event_times_and_match_l_vec(self):
        with self.assertRaisesRegex(ValueError, 'options.target'):
            causal._honest_binding(honest_options(target={'event_times': [7], 'weights': [1]}), SOURCE)
        with self.assertRaisesRegex(ValueError, 'contradicts options.target'):
            causal._honest_binding(honest_options(args={'Mvec': [0], 'l_vec': [0, 0, 0, 1]}), SOURCE)
        average = honest_options(target={'event_times': [0, 1], 'weights': [0.5, 0.5]})
        self.assertEqual(causal._honest_binding(average, SOURCE)['l_vec'], [0.5, 0.5, 0, 0])

    def test_population_must_match_term_cohorts(self):
        with self.assertRaisesRegex(ValueError, 'aggregation_population cohorts'):
            causal._honest_binding(honest_options(aggregation_population={'cohorts': [3, 4]}), SOURCE)
        with self.assertRaisesRegex(ValueError, 'aggregation_population'):
            causal._honest_binding(honest_options(aggregation_population='any'), SOURCE)

    def test_coefficient_must_match_saved_event_study_row(self):
        source = copy.deepcopy(SOURCE)
        source['coefficients']['event_p0'] += 1
        with self.assertRaisesRegex(ValueError, 'disagrees with the saved event-study row'):
            causal._honest_binding(honest_options(), source)


class HonestNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research_data import companion_command
        try:
            probe = subprocess.run([*companion_command('r'), '-e',
                                    'quit(status=if(requireNamespace("HonestDiD",quietly=TRUE)) 0 else 1)'],
                                   capture_output=True, cwd=ROOT)
        except ValueError as exc:
            raise unittest.SkipTest(str(exc))
        if probe.returncode:
            raise unittest.SkipTest('HonestDiD is unavailable')

    def spec(self, directory, **changes):
        path = Path(directory) / 'source.json'
        path.write_text(json.dumps(SOURCE))
        spec = {'data': str(path), 'id': 'id', 'outcome': 'y', 'regressors': [], 'endogenous': [], 'instruments': [],
                'population': 'synthetic workers', 'period': '1-6', 'unit': 'employment points',
                'estimand': 'effect at event 0 with sensitivity', 'identification': 'parallel untreated trends',
                'assignment': 'subsidy adoption', 'inference': {'type': 'official'}, 'method': 'honest_did',
                'options': honest_options(**changes)}
        spec_path = Path(directory) / 'spec.json'
        spec_path.write_text('{}')
        return spec, spec_path

    def test_event_zero_interval_and_reversed_order(self):
        with tempfile.TemporaryDirectory() as directory:
            spec, path = self.spec(directory)
            result = causal.run(spec, path)
            first = result['display']['rows'][0]
            self.assertAlmostEqual(first['lb'], 1.563, places=3)
            self.assertAlmostEqual(first['ub'], 2.143, places=3)
            self.assertEqual(result['diagnostics']['binding']['pre_event_times'], [-3, -2])
            spec, path = self.spec(directory, pre_terms=PRE[::-1], post_terms=POST[::-1])
            with self.assertRaisesRegex(ValueError, 'increasing saved event times'):
                causal.run(spec, path)


class DsgeModelSelection(unittest.TestCase):
    def test_unknown_or_missing_model_is_refused(self):
        for model in ('nk_three_equation', None):
            spec = {'parameters': {'alpha': .33, 'beta': .96, 'delta': .08}}
            if model: spec['model'] = model
            with self.assertRaisesRegex(ValueError, 'unknown model'):
                dsge.solve(spec)

    def test_cli_exits_nonzero_with_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            spec = Path(directory) / 'spec.json'
            spec.write_text(json.dumps({'model': 'nk_three_equation'}))
            run = subprocess.run([sys.executable, str(ROOT / 'skills/econ-data/scripts/research_dsge.py'), 'run',
                                  str(spec), '--output', str(Path(directory) / 'out.json')], capture_output=True, text=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn('unknown model', run.stderr)


class CapexIdentity(unittest.TestCase):
    def spec(self, **forecast):
        row = {'ebit': 100, 'depreciation': 10, 'change_working_capital': 0, 'tax_rate': 0.2}
        row.update(forecast)
        return {'method': 'fcff', 'currency': 'USD', 'amount_unit': 1, 'share_unit': 1, 'diluted_shares': 100,
                'current_price': 10, 'market': 'synthetic issuer', 'as_of': '2026-01-01', 'price_as_of': '2026-01-01',
                'sources': [{'kind': 'synthetic', 'description': 'controlled inputs'}], 'discount_rate': 0.1,
                'forecasts': [row], 'terminal': {'growth': 0, 'roic': 0.15},
                'balance': {'cash': 50, 'operating_cash': 20, 'debt': 30}}

    def test_total_must_equal_components(self):
        self.assertEqual(equity.value(self.spec(capex=10))['fair_price'], 8.0)
        self.assertEqual(equity.value(self.spec(capex=10, maintenance_capex=5, growth_capex=5))['fair_price'], 8.0)
        self.assertEqual(equity.value(self.spec(maintenance_capex=5, growth_capex=5))['fair_price'], 8.0)
        with self.assertRaisesRegex(ValueError, 'contradicts maintenance_capex'):
            equity.value(self.spec(capex=110, maintenance_capex=5, growth_capex=5))


if __name__ == '__main__':
    unittest.main()
