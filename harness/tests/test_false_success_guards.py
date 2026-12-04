"""Runs that name the wrong estimand, model or input fail instead of exiting 0."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
import equity
import research_causal as causal
import research_data as data
import research_dsge as dsge
import research_macro_extended as macro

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
            self.assertEqual(result['diagnostics']['terms'], PRE + POST)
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

    def test_algorithm_is_validated_per_model_before_solving(self):
        for model, algorithm in (('stochastic_rbc', 'nonexistent'), ('hank_one_asset', 'dolo_time_iteration'),
                                 ('dolo_yaml', 'nonexistent')):
            with self.subTest(model=model, algorithm=algorithm):
                with self.assertRaisesRegex(ValueError, 'options.algorithm'):
                    dsge.solve({'model': model, 'options': {'algorithm': algorithm}})
        # The documented RBC + dolo_time_iteration path passes validation and reaches the Dolo solver.
        with patch.object(dsge, 'solve_dolo', return_value='dolo') as solver:
            self.assertEqual(dsge.solve({'model': 'stochastic_rbc', 'options': {'algorithm': 'dolo_time_iteration'}}), 'dolo')
            solver.assert_called_once()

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


class TextColumnsKeepCountryCode(unittest.TestCase):
    def test_na_is_a_value_in_declared_text_columns_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'table.csv'
            path.write_text('country,value\nNA,1\nUS,NA\n')
            frame = data.read_frame(path, string_columns=['country'])
            self.assertEqual(frame['country'].tolist(), ['NA', 'US'])
            self.assertEqual(int(frame['value'].isna().sum()), 1)


class PanelCalendar(unittest.TestCase):
    ROWS = {'id': ['a', 'a', 'b', 'b'], 'year': [2020, 2022, 2020, 2022]}

    def panel(self, **changes):
        import pandas as pd
        panel = {'entity': 'id', 'time': 'year', 'balanced': True,
                 'calendar': {'start': 2020, 'end': 2022, 'frequency': 'Y'}}
        panel.update(changes)
        return data.panel_balance(pd.DataFrame(self.ROWS), panel)

    def test_gap_in_every_entity_is_not_balanced(self):
        with self.assertRaisesRegex(ValueError, 'missing declared entity-time cells'):
            self.panel()
        result = self.panel(balanced=False)
        self.assertFalse(result['balanced'])
        self.assertEqual(result['periods'], ['2020', '2021', '2022'])
        with self.assertRaisesRegex(ValueError, 'outside the declared calendar'):
            self.panel(calendar={'start': 2020, 'end': 2021, 'frequency': 'Y'})

    def test_without_calendar_the_observed_periods_decide(self):
        import pandas as pd
        result = data.panel_balance(pd.DataFrame(self.ROWS), {'entity': 'id', 'time': 'year', 'balanced': True})
        self.assertEqual((result['balanced'], result['periods']), (True, [2020, 2022]))


class OlgJacobianMethod(unittest.TestCase):
    def spec(self, directory, **changes):
        path = Path(directory) / 'productivity.csv'
        text = 't,z\n' + ''.join(f'{t},{0.5 ** t}\n' for t in range(8))
        path.write_text(text)
        spec = {'model': 'olg',
                'parameters': {'alpha': .33, 'beta': .96, 'delta': .08, 'household_weights': [.5, .5],
                               'household_efficiency': [.8, 1.2], 'firm_labor_shares': [.5, .5],
                               'firm_productivity': [.9, 1.1]},
                'observations': {'type': 'synthetic log productivity', 'source': 'controlled inputs', 'path': 'productivity.csv',
                                 'sha256': hashlib.sha256(text.encode()).hexdigest(), 'period_column': 't', 'value_column': 'z'},
                'baseline': {'markup': 1.1, 'collateral_income_limit': .8, 'government_share': .1},
                'scenario': {'markup': 1.1, 'collateral_income_limit': .8, 'government_share': .15},
                'horizon': 4, 'technology_shock': .01}
        spec.update(changes)
        return spec

    def test_default_runs_only_the_analytic_jacobian(self):
        with tempfile.TemporaryDirectory() as directory:
            result = macro.solve(self.spec(directory), Path(directory))
            self.assertNotIn('analytic_max_abs_error', result['sequence_space_jacobian'])
            self.assertNotIn('sequence_jacobian', result['provenance'])
            self.assertEqual(len(result['sequence_space_jacobian']['output_to_log_productivity']), 4)


class TerminalConditionDiagnostics(unittest.TestCase):
    def frame(self, periods):
        import pandas as pd
        return pd.DataFrame({'period': periods, 'wealth': [2.] * len(periods), 'consumption': [2.] * len(periods)})

    def test_no_final_period_survivor_gives_zero_errors(self):
        for solver in ('grid_search', 'other'):
            alive = self.frame([0, 1])
            result = macro.terminal_condition_diagnostics(alive, np.array([.5, .5]), 4, solver,
                                                          {'consumption_grid': [0., 1., 2.]})
            self.assertEqual(result, (0, 0., 0.))

    def test_final_period_survivors_are_measured(self):
        alive = self.frame([0, 2, 2])
        result = macro.terminal_condition_diagnostics(alive, np.array([.5, .25, -.5]), 4, 'other', {})
        self.assertEqual(result, (2, .5, .5))
        grid = macro.terminal_condition_diagnostics(alive, np.array([.5, .25, -.5]), 4, 'grid_search',
                                                    {'consumption_grid': [0., 1., 2.]})
        self.assertEqual(grid, (2, .5, 0.))


if __name__ == '__main__':
    unittest.main()
