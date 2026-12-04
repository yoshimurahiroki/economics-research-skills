"""Baker et al. (2026), Sections 3.3 and 5: group-time design defaults."""
import copy
import fcntl
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-design/scripts'))
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
import research_causal as causal
import research_design as design


class DidDefaults(unittest.TestCase):
    def test_event_study_defaults_and_explicit_choices(self):
        options = {}
        resolved = causal._did_options(options, 5)
        self.assertEqual(options, {})
        self.assertEqual(resolved['base_period'], 'universal')
        self.assertTrue(resolved['bstrap'])
        self.assertTrue(resolved['cband'])
        self.assertEqual(resolved['seed'], 0)
        self.assertTrue(resolved['aggregation']['na.rm'])
        legacy = causal._did_options({'base_period':'varying','bstrap':False,
                                     'cband':False,'aggregation':{'na.rm':False}}, 5)
        self.assertEqual(legacy['base_period'], 'varying')
        self.assertFalse(legacy['bstrap'])
        self.assertFalse(legacy['cband'])
        self.assertFalse(legacy['aggregation']['na.rm'])
        simple = causal._did_options({'aggregation':{'type':'simple'}}, 5)
        self.assertEqual(simple['base_period'], 'varying')
        self.assertFalse(simple['cband'])
        self.assertFalse(causal._did_options({}, 2)['cband'])

    def request(self):
        return dict(question='Effect of adoption',estimand='ATT',identification='parallel trends',
            design='did',outcome_scale='level',data_structure='panel',
            treatment_pattern='absorbing_staggered',dependence='clustered',
            options={'entity':'county','time':'t','cohort':'g'},
            conditions={'parallel_trends_assumption':'PT-GT-NYT'},
            inference={'framework':'sampling','clusters':['state']})

    def select(self, request):
        return design._select_method(request)['method_selection']

    def test_aggregation_selects_the_target(self):
        request = self.request()
        request['target'] = {'kind':'att'}
        selection = self.select(request)
        implementation = selection['official_implementation']
        self.assertTrue(any('target.aggregation' in field for field in implementation['unbound_inputs']))
        for kind in ('simple','group','dynamic','calendar'):
            request['target']['aggregation'] = kind
            implementation = self.select(request)['official_implementation']
            self.assertEqual(implementation['options']['aggregation']['type'], kind)
        request['target'] = {'kind':'event_time_att'}
        self.assertEqual(self.select(request)['official_implementation']['options']['aggregation']['type'], 'dynamic')

    def test_parallel_trends_selects_comparisons(self):
        request = self.request()
        request['target'] = {'kind':'event_time_att'}
        self.assertEqual(self.select(request)['official_implementation']['options']['control_group'], 'notyettreated')
        request['conditions']['parallel_trends_assumption'] = 'PT-GT-NEV'
        self.assertEqual(self.select(request)['official_implementation']['options']['control_group'], 'nevertreated')
        for method in ('imputation','two_stage'):
            request['conditions']['estimator'] = method
            with self.assertRaisesRegex(ValueError, 'PT-GT-ALL'):
                self.select(request)
        request['conditions']['parallel_trends_assumption'] = 'PT-GT-ALL'
        self.assertEqual(self.select(request)['selected_method'], 'did2s')

    def test_inference_framework_and_native_clusters(self):
        request = self.request()
        request['target'] = {'kind':'event_time_att'}
        for framework in ('sampling','design','model'):
            request['inference']['framework'] = framework
            selection = self.select(request)
            self.assertEqual(selection['inference']['framework'], framework)
            self.assertEqual(selection['inference']['independent_cluster_columns'], ['state'])
            options = selection['official_implementation']['options']
            self.assertEqual(options['clustervars'], ['state'])
            self.assertEqual(options['aggregation']['clustervars'], ['state'])
        del request['inference']['framework']
        selection = self.select(request)
        self.assertTrue(any('inference.framework' in field for field in selection['official_implementation']['unbound_inputs']))


class DidNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research_data import companion_command
        try:
            probe = subprocess.run([*companion_command('r'), '-e',
                                    'quit(status=if(requireNamespace("did",quietly=TRUE) && packageVersion("did") >= "2.5.1") 0 else 1)'],
                                   capture_output=True, cwd=ROOT)
        except ValueError as exc:
            raise unittest.SkipTest(str(exc))
        if probe.returncode:
            raise unittest.SkipTest('Native did >= 2.5.1 is unavailable')

    def fixture(self, directory, *, all_treated=False, incomplete=False):
        import numpy as np
        import pandas as pd
        rng = np.random.default_rng(2026)
        rows = []
        for i in range(100):
            g = (1, 3, 4, 6, 0 if not all_treated else 6)[i//20]
            for t in range(1,7):
                if incomplete and i == 25 and t == 2:
                    continue
                y = i/20 + t/10 + (1+t-g if g and t>=g else 0) + rng.normal()
                rows.append({'id':f'{i}-{t}','entity':i,'time':t,'cohort':g,'y':y})
        path = directory / 'panel.csv'
        pd.DataFrame(rows).to_csv(path, index=False)
        spec = {'data':str(path),'id':'id','outcome':'y','regressors':[],
                'endogenous':[],'instruments':[],'population':'observed cohorts','period':'1-6',
                'unit':'outcome units','estimand':'ATT by event time','identification':'parallel untreated trends',
                'assignment':'cohort adoption','inference':{'type':'did'},'method':'staggered_did',
                'options':{'entity':'entity','time':'time','cohort':'cohort','control_group':'notyettreated'}}
        spec_path = directory/'spec.json'
        spec_path.write_text('{}')
        return spec, spec_path

    def test_example_skeleton_filled_with_columns_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            spec, path = self.fixture(Path(directory))
            skeleton = causal.example_spec('staggered_did')
            self.assertEqual(set(skeleton) - {'_permitted_options', '_run'}, set(spec))
            self.assertEqual(set(skeleton['options']), set(spec['options']))
            filled = {key: value for key, value in skeleton.items() if not key.startswith('_')}
            filled.update({key: spec[key] for key in spec if key != 'options'})
            filled['options'] = {key: spec['options'][key] for key in skeleton['options']}
            self.assertTrue(causal.run(filled, path)['coefficients'])
        with self.assertRaises(ValueError):
            causal.example_spec('honest_did')

    def test_native_defaults_and_fixed_event_population(self):
        with tempfile.TemporaryDirectory() as directory:
            spec, path = self.fixture(Path(directory))
            result = causal.run(spec, path)
            diag = result['diagnostics']
            self.assertEqual(diag['base_period'], 'universal')
            self.assertEqual(diag['seed'], 0)
            self.assertIn('simultaneous', diag['interval_families'])
            self.assertIn('pointwise', diag['interval_families'])
            self.assertEqual(result['inference']['simultaneous_confidence_intervals'], diag['interval_families']['simultaneous'])
            self.assertEqual(result['inference']['pointwise_confidence_intervals'], diag['interval_families']['pointwise'])
            self.assertNotIn('event_m1', result['coefficients'])
            self.assertIn(1, diag['omitted_cohorts'])
            fixed = copy.deepcopy(spec)
            fixed['options'].update(bstrap=False,cband=False,
                aggregation={'type':'dynamic','fixed_event_window':True,'min_e':-2,'max_e':2})
            res = causal.run(fixed, path)
            comp = res['diagnostics']['aggregation_components']
            self.assertEqual([c['index'] for c in comp], [-2,-1,0,1,2])
            self.assertTrue(all(c['cohorts'] == comp[0]['cohorts'] for c in comp))
            self.assertTrue(all(c['weights'] == comp[0]['weights'] for c in comp))
            self.assertEqual(comp[0]['cohorts'], [3,4])
            self.assertEqual(res['diagnostics']['interval_families'].keys(), {'pointwise'})

    def test_incomplete_panel_requires_an_adopted_choice(self):
        with tempfile.TemporaryDirectory() as directory:
            spec, path = self.fixture(Path(directory), incomplete=True)
            with self.assertRaisesRegex(ValueError, 'explicit allow_unbalanced_panel'):
                causal.run(spec, path)
            spec['options'].update(allow_unbalanced_panel=False,bstrap=False,cband=False)
            result = causal.run(spec, path)
            coverage = result['diagnostics']['population_coverage']
            self.assertEqual(coverage['observation_design'], 'continuing_unit_panel')
            self.assertNotEqual(coverage['eligible'], coverage['fitted'])
            spec['options']['allow_unbalanced_panel'] = True
            result = causal.run(spec, path)
            self.assertEqual(result['diagnostics']['population_coverage']['observation_design'], 'unbalanced_panel')

    def test_no_comparison_after_last_adoption(self):
        with tempfile.TemporaryDirectory() as directory:
            spec, path = self.fixture(Path(directory), all_treated=True)
            spec['options'].update(bstrap=False,cband=False)
            result = causal.run(spec, path)
            diag = result['diagnostics']
            self.assertIn(6, diag['omitted_cohorts'])
            self.assertIn({'group':3,'time':6}, diag['omitted_cells'])
            self.assertFalse(any(c['time'] == 6 and c['role'] == 'att'
                                 for c in diag['group_time']['cells'] if c['estimate'] is not None))


class RunnerMemoryAdmission(unittest.TestCase):
    # Parallel physician-level runs (4.7 GB each) restarted the 31 GB VM (2026-12-01).
    def test_run_waits_for_free_memory_and_times_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            meminfo, now = Path(tmp) / 'meminfo', [0.0]
            meminfo.write_text('MemTotal: 32000000 kB\nMemAvailable: 1000000 kB\n')
            def wait(seconds):
                now[0] += seconds
                meminfo.write_text('MemTotal: 32000000 kB\nMemAvailable: 9000000 kB\n')
            env = {'ERS_RUNNER_MEM_LOCK': str(Path(tmp) / 'a.lock'), 'ERS_RUNNER_ADMIT_HOLD': '0'}
            self.assertIsNotNone(causal.admit_memory(env, meminfo=meminfo, sleep=wait, clock=lambda: now[0]))
            self.assertEqual(now[0], 15)
            meminfo.write_text('MemTotal: 32000000 kB\nMemAvailable: 1000 kB\n')
            env.update(ERS_RUNNER_MEM_LOCK=str(Path(tmp) / 'b.lock'), ERS_RUNNER_ADMIT_TIMEOUT='30')
            with self.assertRaises(ValueError):
                causal.admit_memory(env, meminfo=meminfo, sleep=lambda s: now.__setitem__(0, now[0] + s),
                                    clock=lambda: now[0])
            self.assertIsNone(causal.admit_memory({}, meminfo=Path(tmp) / 'missing'))

    def test_waiting_on_another_runners_lock_is_bounded_by_the_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            meminfo, now = Path(tmp) / 'meminfo', [0.0]
            meminfo.write_text('MemTotal: 32000000 kB\nMemAvailable: 9000000 kB\n')
            lock_path = Path(tmp) / 'c.lock'
            env = {'ERS_RUNNER_MEM_LOCK': str(lock_path), 'ERS_RUNNER_ADMIT_HOLD': '0', 'ERS_RUNNER_ADMIT_TIMEOUT': '40'}
            other = open(lock_path, 'w')
            fcntl.flock(other, fcntl.LOCK_EX)
            try:
                with self.assertRaisesRegex(ValueError, 'memory lock'):
                    causal.admit_memory(env, meminfo=meminfo, sleep=lambda s: now.__setitem__(0, now[0] + s),
                                        clock=lambda: now[0])
                self.assertEqual(now[0], 40)
                # The holder releases during the wait: the run is admitted after one poll.
                now[0] = 0.0
                def release(seconds):
                    now[0] += seconds
                    fcntl.flock(other, fcntl.LOCK_UN)
                self.assertIsNotNone(causal.admit_memory(env, meminfo=meminfo, sleep=release, clock=lambda: now[0]))
                self.assertEqual(now[0], 15)
            finally:
                other.close()


class HonestBreakdown(unittest.TestCase):
    # Two packages used two definitions of the breakdown value (S30f report.py, paper appendix D.3).
    def test_smallest_grid_value_containing_zero(self):
        rows = [{'Mbar': m, 'lb': lb, 'ub': ub} for m, lb, ub in
                ((1, -0.1, 0.3), (0, 0.05, 0.2), (0.5, 0.01, 0.25), (2, -0.4, 0.5))]
        out = causal.honest_breakdown(rows)
        self.assertEqual((out['parameter'], out['value'], out['largest_excluding_zero'], out['grid_max']),
                         ('Mbar', 1.0, 0.5, 2.0))
        self.assertEqual(causal.honest_breakdown([{'M': 0, 'lb': -1, 'ub': 1}])['value'], 0.0)
        never = causal.honest_breakdown([{'M': 0, 'lb': 1, 'ub': 2}, {'M': 1, 'lb': 0.5, 'ub': 3}])
        self.assertEqual((never['value'], never['largest_excluding_zero']), (None, 1.0))


if __name__ == '__main__':
    unittest.main()
