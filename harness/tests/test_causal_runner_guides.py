"""J7: native estimation contracts from the causal-design guides.

All datasets here are synthetic; the prescription outcomes model a study of
changes in prescribing behavior, and the panel models a regional intervention.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import f as f_distribution, permutation_test
from statsmodels.sandbox.regression.gmm import IV2SLS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
import research_causal as causal
from research_data import companion_command


def run_fit(frame, method, *, regressors=(), endogenous=(), instruments=(),
            inference=None, options=None, outcome='prescriptions'):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory)
        data, spec_path = path / 'sample.csv', path / 'spec.json'
        frame.to_csv(data, index=False)
        spec = dict(data=str(data), id='id', outcome=outcome, regressors=list(regressors),
                    endogenous=list(endogenous), instruments=list(instruments),
                    population='synthetic study observations', period='study period',
                    unit='prescriptions per 100 patients',
                    estimand='adopted effect of intervention', identification='adopted study design',
                    assignment='synthetic assignment',
                    inference=inference or {'type': 'robust'}, method=method,
                    options=options or {})
        spec_path.write_text(json.dumps(spec), encoding='utf-8')
        return causal.run(spec, spec_path)


def iv_frame():
    rng = np.random.default_rng(20261127)
    n, clusters = 240, 24
    cluster = np.repeat(np.arange(clusters), n // clusters)
    x, z, z2 = rng.normal(size=(3, n))
    d = .8*z + .5*z2 + x + rng.normal(size=n)
    y = -1.5*d + .4*x + np.repeat(rng.normal(size=clusters), n//clusters) + rng.normal(size=n)
    return pd.DataFrame(dict(id=[f'p{i}' for i in range(n)], clinic=cluster,
                             x=x, z=z, z2=z2, d=d, prescriptions=y))


def iv_gmm(frame, clustered=True):
    return run_fit(frame, 'iv_gmm', regressors=['x'], endogenous=['d'],
                   instruments=['z', 'z2'], inference=(
                       {'type': 'cluster', 'cluster': 'clinic'} if clustered else {'type': 'robust'}))


def prescribing_curve():
    x = np.linspace(-2, 2, 401)
    assigned = x >= 0
    y = 12 - 3*assigned + .4*x + np.where(assigned, 1.8, -.7)*x**2
    y += .15*np.sin(13*x) + .1*np.cos(31*x)
    return pd.DataFrame(dict(id=np.arange(x.size), score=x, prescriptions=y))


class CausalRunnerGuides(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('linearmodels'), 'linearmodels is unavailable')
    def test_h5_cluster_gmm_matches_native_weight_covariance_and_j(self):
        from linearmodels.iv import IVGMM

        frame = iv_frame()
        frame.loc[1, 'prescriptions'] = np.nan
        for clustered in (True, False):
            with self.subTest(clustered=clustered):
                result = iv_gmm(frame, clustered)
                complete = frame.dropna()
                X = sm.add_constant(complete[['x']])
                kwargs = {'clusters': complete.clinic} if clustered else {}
                kind = 'clustered' if clustered else 'robust'
                official = IVGMM(complete.prescriptions, X, complete[['d']],
                                 complete[['z', 'z2']], weight_type=kind, **kwargs
                                 ).fit(cov_type=kind, debiased=True, **kwargs)
                names = list(official.params.index)
                np.testing.assert_allclose([result['coefficients'][k] for k in names],
                                           official.params, rtol=1e-9)
                np.testing.assert_allclose([[result['covariance'][k][j] for j in names] for k in names],
                                           official.cov, rtol=1e-8, atol=1e-10)
                diag = result['diagnostics']
                self.assertEqual(diag['weight_type'], kind)
                self.assertEqual(diag['cov_type'], kind)
                self.assertAlmostEqual(diag['j_statistic'], official.j_stat.stat)
                self.assertEqual(diag['j_degrees_of_freedom'], official.j_stat.df)
                self.assertEqual(diag['moment_count'], 4)
                self.assertEqual(result['sample']['included_ids'], complete.id.tolist())
                self.assertEqual(result['sample']['excluded_incomplete_ids'], ['p1'])
                if clustered:
                    self.assertEqual(diag['cluster_count'], complete.clinic.nunique())
                    self.assertEqual(diag['moment_covariance_rank'], 4)

    @unittest.skipUnless(importlib.util.find_spec('linearmodels'), 'linearmodels is unavailable')
    def test_h5_gmm_rejects_insufficient_cluster_moment_rank(self):
        frame = iv_frame()
        with self.assertRaisesRegex(ValueError, 'cluster|moment'):
            iv_gmm(frame.assign(clinic=frame.clinic % 4))
        # Identical observations across independent clinic labels give the
        # same cluster moment sums; G is sufficient but their rank is not.
        block = frame.iloc[:10].copy()
        copies = pd.concat([block.assign(id=[f'{g}-{i}' for i in range(len(block))], clinic=g)
                            for g in range(8)], ignore_index=True)
        with self.assertRaisesRegex((ValueError, ArithmeticError), 'rank|moment'):
            iv_gmm(copies)

    @unittest.skipUnless(importlib.util.find_spec('linearmodels'), 'linearmodels is unavailable')
    def test_h2_ar_confidence_sets_remain_sets_for_weak_and_strong_iv(self):
        i = np.arange(64)
        z, z2, e_d, e_y = [(-1.)**((i >> s) & 1) for s in range(4)]
        cases = [
            ('bounded', z+e_d, 2*(z+e_d)+e_y, ['z']),
            ('rays', .05*z+e_d, 2*z+e_y, ['z']),
            ('line', .05*z+e_d, .06*z+e_y, ['z']),
            ('empty', z+e_d, z2+e_y, ['z', 'z2']),
        ]
        for expected, d, y, instruments in cases:
            with self.subTest(shape=expected):
                frame = pd.DataFrame(dict(id=i, z=z, z2=z2, d=d, prescriptions=y))
                result = run_fit(frame, 'iv_ar', endogenous=['d'], instruments=instruments,
                                 inference={'type': 'homoskedastic'}, options={'alpha': .05})
                intervals = result['diagnostics']['anderson_rubin']['intervals']
                self.assertEqual(result['inference']['confidence_sets']['d'], intervals)
                stage = result['diagnostics']['first_stage']
                if len(instruments) == 1:
                    self.assertAlmostEqual(stage['f_statistic'],
                                           (stage['coefficients']['z']/stage['standard_errors']['z'])**2)
                if expected == 'bounded':
                    self.assertEqual(len(intervals), 1)
                    self.assertTrue(all(v is not None for v in intervals[0].values()))
                elif expected == 'rays':
                    self.assertEqual(len(intervals), 2)
                    self.assertIsNone(intervals[0]['lower'])
                    self.assertIsNone(intervals[1]['upper'])
                elif expected == 'line':
                    self.assertEqual(intervals, [{'lower': None, 'upper': None}])
                else:
                    self.assertEqual(intervals, [])
                    self.assertEqual(result['display']['rows'][0]['set_type'], 'empty')
                # Independent null F tests determine membership, not the
                # observed first-stage threshold or the Wald interval.
                X = sm.add_constant(frame[instruments])
                k, df = len(instruments), len(frame) - len(instruments) - 1
                critical = float(f_distribution.ppf(.95, k, df))
                self.assertAlmostEqual(result['diagnostics']['anderson_rubin']['f_critical'], critical)
                self.assertEqual([str(v) for v in result['sample']['included_ids']],
                                 [str(v) for v in frame.id])
                # Endpoints solve the quadratic in beta recovered from the
                # restricted and unrestricted residual sums of squares.
                def inequality(beta):
                    response = y - beta*d
                    return (sm.OLS(response, np.ones((len(frame), 1))).fit().ssr
                            - sm.OLS(response, X).fit().ssr*(1 + k*critical/df))
                minus, zero, plus = [inequality(b) for b in (-1., 0., 1.)]
                qa, qb = (plus + minus)/2 - zero, (plus - minus)/2
                roots = np.roots([qa, qb, zero])
                if np.all(np.isreal(roots)):
                    low, high = sorted(roots.real)
                    expected_sets = ([(low, high)] if qa > 0 else [(None, low), (high, None)])
                    self.assertEqual(len(intervals), len(expected_sets))
                    for actual, (lo, hi) in zip(intervals, expected_sets):
                        for end, value in (('lower', lo), ('upper', hi)):
                            if value is None:
                                self.assertIsNone(actual[end])
                            else:
                                self.assertAlmostEqual(actual[end], value)
                if len(instruments) == 1:
                    # Reduced form = first stage x IV coefficient on the same sample.
                    first = sm.OLS(frame.d, X).fit()
                    reduced = sm.OLS(frame.prescriptions, X).fit()
                    native = IV2SLS(frame.prescriptions, np.column_stack((np.ones(len(frame)), frame.d)), X).fit()
                    self.assertAlmostEqual(reduced.params['z'], first.params['z']*native.params.iloc[-1])
                    self.assertAlmostEqual(native.params.iloc[-1], result['coefficients']['d'])
                else:
                    with self.assertRaisesRegex(ValueError, 'one endogenous'):
                        run_fit(frame, 'iv_ar', endogenous=['d', 'z2'], instruments=['z', 'unused'],
                                inference={'type': 'homoskedastic'}, options={'alpha': .05})
                for b in (-100., -2., 0., 2., 100.):
                    fit = sm.OLS(y-b*d, X).fit()
                    inside = any((r['lower'] is None or r['lower'] <= b)
                                 and (r['upper'] is None or b <= r['upper']) for r in intervals)
                    self.assertEqual(inside, fit.f_pvalue >= .05)

    @unittest.skipUnless(importlib.util.find_spec('linearmodels'), 'linearmodels is unavailable')
    def test_h2_ar_set_is_invariant_to_rescaling_outcome_and_endogenous_variable(self):
        # C15: an absolute tolerance floor of 1 turned a nonempty AR set into [] when Y and D were multiplied by 1e-8.
        rng = np.random.default_rng(42)
        z = rng.normal(size=100)
        d = .6*z + rng.normal(size=100)
        y = 2*d + rng.normal(size=100)
        sets = []
        for scale in (1., 1e-8, 1e8):
            frame = pd.DataFrame(dict(id=range(100), z=z, d=d*scale, prescriptions=y*scale))
            result = run_fit(frame, 'iv_ar', endogenous=['d'], instruments=['z'],
                             inference={'type': 'homoskedastic'}, options={'alpha': .05})
            sets.append(result['diagnostics']['anderson_rubin']['intervals'])
        self.assertEqual(len(sets[0]), 1)
        for other in sets[1:]:
            self.assertEqual(len(other), 1)
            for end in ('lower', 'upper'):
                self.assertAlmostEqual(other[0][end], sets[0][0][end], places=6)

    @unittest.skipUnless(importlib.util.find_spec('linearmodels'), 'linearmodels is unavailable')
    def test_h2_shift_share_keeps_complete_share_contract(self):
        frame = iv_frame()
        rng = np.random.default_rng(18)
        frame['s1'] = rng.uniform(.1, .9, len(frame))
        frame['s2'] = 1-frame.s1
        frame['d'] += 3*frame.s1
        opts = dict(regressors=['x'], endogenous=['d'],
                    options={'shares':['s1','s2'], 'shocks':[1., 3.]})
        result = run_fit(frame, 'shift_share', **opts)
        self.assertEqual(result['sample']['included_ids'], frame.id.tolist())
        frame['s2'] *= .8
        with self.assertRaisesRegex(ValueError, 'sum to one.*total share'):
            run_fit(frame, 'shift_share', **opts)

    def test_h1_generalized_synth_rejects_staggered_starts(self):
        rows = []
        for unit, start in [('never', 99), ('A', 6), ('B', 7)]:
            for t in range(1, 11):
                rows.append(dict(id=f'{unit}-{t}', region=unit, time=t,
                                 treated=int(t >= start), prescriptions=t+int(t >= start)))
        with self.assertRaisesRegex(ValueError, 'common absorbing treatment start'):
            run_fit(pd.DataFrame(rows), 'generalized_synth',
                    inference={'type': 'gsynth'}, options=dict(entity='region',
                    time='time', treatment='treated', factors=1, bootstraps=40, seed=1))

    def test_h3_local_randomization_separates_point_interval_and_sharp_null(self):
        frame = pd.DataFrame(dict(id=list('abcdefgh'),
            score=[-2, -.7, -.4, -.2, .2, .4, .7, 2],
            prescriptions=[30, 11, 12, 10, 7, 8, 9, 1]))
        result = run_fit(frame, 'rdd_localrand', regressors=['score'],
                         inference={'type': 'randomization'},
                         options=dict(running='score', cutoff=0, bandwidth=1, permutations=1000, seed=31))
        window = frame[frame.score.abs() <= 1]
        assignment = (window.score >= 0).astype(int).rename('assignment')
        fit = sm.OLS(window.prescriptions, sm.add_constant(assignment)).fit(cov_type='HC1')
        official = permutation_test((window.loc[assignment.eq(1), 'prescriptions'],
                                     window.loc[assignment.eq(0), 'prescriptions']),
                                    lambda x, y: np.mean(x)-np.mean(y),
                                    n_resamples=1000, alternative='two-sided', rng=np.random.default_rng(31))
        np.testing.assert_allclose(result['inference']['confidence_intervals']['assignment'],
                                   fit.conf_int().loc['assignment'])
        self.assertAlmostEqual(result['coefficients']['assignment'], -3.)
        self.assertAlmostEqual(result['diagnostics']['randomization_test']['p_value'], official.pvalue)
        self.assertEqual(result['diagnostics']['randomization_test']['actual_permutations'], 20)
        self.assertEqual(result['sample']['excluded_outside_window_ids'], ['a', 'h'])
        randomization = result['diagnostics']['randomization_test']
        self.assertEqual((randomization['treated'], randomization['control']), (3, 3))
        self.assertIn('complete randomization', randomization['assignment'])
        self.assertIn('HC1', result['inference']['interval_type'])
        self.assertEqual(result['inference']['randomization_test_ref'], 'diagnostics.randomization_test')

    @unittest.skipUnless(importlib.util.find_spec('rdrobust'), 'Python rdrobust is unavailable')
    def test_h3_rd_conventional_and_rbc_match_native_rows(self):
        from rdrobust import rdrobust

        frame = prescribing_curve()
        result = run_fit(frame, 'rdd_sharp', regressors=['score'],
                         inference={'type': 'rdrobust'}, options=dict(
                             running='score', cutoff=0, bandwidth='mserd'))
        official = rdrobust(frame.prescriptions.to_numpy(), frame.score.to_numpy(),
                            c=0, p=1, q=2, kernel='tri', bwselect='mserd', vce='nn', all=True)
        diag = result['diagnostics']
        self.assertAlmostEqual(diag['conventional_estimate'], float(official.coef.loc['Conventional'].iloc[0]))
        self.assertAlmostEqual(diag['conventional_se'], float(official.se.loc['Conventional'].iloc[0]))
        self.assertAlmostEqual(diag['rbc_center'], float(official.coef.loc['Robust'].iloc[0]))
        self.assertAlmostEqual(result['coefficients']['treatment_effect'], float(official.coef.loc['Robust'].iloc[0]))
        self.assertAlmostEqual(result['standard_errors']['treatment_effect'], float(official.se.loc['Robust'].iloc[0]))
        self.assertAlmostEqual(result['inference']['p_values']['treatment_effect'],
                               float(official.pv.loc['Robust'].iloc[0]))
        np.testing.assert_allclose(result['inference']['confidence_intervals']['treatment_effect'],
                                   official.ci.loc['Robust'])
        self.assertEqual(diag['effective_counts'], list(official.N_h))
        self.assertAlmostEqual(diag['bandwidths']['left'], float(official.bws.loc['h', 'left']))
        self.assertAlmostEqual(diag['bias_bandwidths']['right'], float(official.bws.loc['b', 'right']))

    @unittest.skipUnless(importlib.util.find_spec('rdrobust'), 'Python rdrobust is unavailable')
    def test_h3_fuzzy_rd_receipt_discontinuity_matches_same_bandwidth(self):
        from rdrobust import rdrobust

        frame=prescribing_curve()
        rng=np.random.default_rng(17)
        # Receipt occurs on both sides of the eligibility threshold.
        frame['received']=(rng.random(len(frame)) < np.where(frame.score>=0,.8,.2)).astype(int)
        opts=dict(running='score',cutoff=0,bandwidth=.8,treatment='received')
        result=run_fit(frame,'rdd_fuzzy',regressors=['score'],
                       inference={'type':'rdrobust'},options=opts)
        fit=rdrobust(frame.prescriptions.to_numpy(),frame.score.to_numpy(),
                     fuzzy=frame.received.to_numpy(),c=0,p=1,q=2,kernel='tri',
                     bwselect='mserd',h=.8,vce='nn',all=True)
        diag=result['diagnostics']
        first=diag['first_stage']
        self.assertAlmostEqual(first['conventional_estimate'],float(fit.tau_T.loc['Conventional'].iloc[0]))
        self.assertAlmostEqual(first['rbc_se'],float(fit.se_T.loc['Robust'].iloc[0]))
        self.assertEqual(first['bandwidths'],diag['bandwidths'])
        self.assertEqual(first['effective_counts'],diag['effective_counts'])
        self.assertAlmostEqual(diag['outcome_discontinuity']['conventional_estimate'],
                               float(fit.tau_cl[1]-fit.tau_cl[0]))
        self.assertAlmostEqual(diag['conventional_estimate'],
                               diag['outcome_discontinuity']['conventional_estimate']/first['conventional_estimate'])
        self.assertGreater(diag['side_receipt_rates']['left'],0)
        self.assertLess(diag['side_receipt_rates']['right'],1)

    @unittest.skipUnless(importlib.util.find_spec('pysyncon'), 'pysyncon is unavailable')
    def test_h4_scm_gap_and_validation_difference_fixed_v(self):
        def fit(extra):
            rows = []
            for t in range(1, 13):
                a, b = t+2, 2*t+3
                gap = 0 if t <= 4 else 1+.1*(t%2) if t <= 8 else 3+.2*(t%2)+extra
                for unit, y in [('A', a), ('B', b), ('T', .25*a+.75*b+gap)]:
                    rows.append(dict(id=f'{unit}-{t}', region=unit, time=t, prescriptions=y))
            frame = pd.DataFrame(rows)
            return run_fit(frame, 'synthetic_control', regressors=['time'],
                           inference={'type': 'synthetic_holdout'},
                           options=dict(entity='region', time='time', treated='T', training_end=4, pre_end=8)), frame

        first, frame = fit(0)
        changed, _ = fit(2)
        diag = first['diagnostics']
        weights = diag['donor_weights']
        self.assertAlmostEqual(sum(weights.values()), 1)
        self.assertGreaterEqual(min(weights.values()), -1e-7)
        np.testing.assert_allclose(list(weights.values()), list(changed['diagnostics']['donor_weights'].values()))
        wide = frame.pivot(index='time', columns='region', values='prescriptions')
        gap = wide.T.loc['T'].to_numpy()-wide[list(weights)].to_numpy() @ np.array(list(weights.values()))
        np.testing.assert_allclose([r['estimate'] for r in first['displays']['scm_gap']['rows']], gap)
        self.assertAlmostEqual(diag['post_mean_gap'], float(np.mean(gap[8:])))
        self.assertAlmostEqual(diag['validation_mean_gap'], float(np.mean(gap[4:8])))
        self.assertAlmostEqual(diag['validation_adjusted_post_mean_gap'], float(np.mean(gap[8:])-np.mean(gap[4:8])))
        self.assertAlmostEqual(first['coefficients']['post'], diag['validation_adjusted_post_mean_gap'])
        self.assertAlmostEqual(changed['coefficients']['post']-first['coefficients']['post'], 2.)
        validation_rmspe = float(np.sqrt(np.mean(np.square(gap[4:8]))))
        self.assertAlmostEqual(diag['validation_rmspe'], validation_rmspe)
        self.assertAlmostEqual(changed['diagnostics']['validation_rmspe'], validation_rmspe)
        # A fit threshold of 0.5 outcome units fails in both runs, whatever
        # the post-period gap.
        self.assertGreater(validation_rmspe, .5)
        self.assertEqual(first['displays']['scm_gap']['metadata']['interval_type'], 'none')
        self.assertIn('HC1', diag['inference'])

    @unittest.skipUnless(importlib.util.find_spec('doubleml'), 'DoubleML is unavailable')
    def test_h4_dml_repeated_cluster_splits_and_fixed_nuisance_learners(self):
        frame = iv_frame()
        options = dict(treatment='d', score='partialling out', n_folds=3, n_rep=3,
                       seed=17, learners={'ml_l': {'type':'linear'}, 'ml_m': {'type':'ridge', 'params':{'alpha':.25}}})
        args = dict(regressors=['x'], inference={'type':'cluster','cluster':'clinic'}, options=options)
        first = run_fit(frame, 'dml_plr', **args)
        second = run_fit(frame, 'dml_plr', **args)
        diag = first['diagnostics']
        self.assertEqual(diag['n_rep'], 3)
        self.assertEqual(diag['folds_per_cluster'], 3)
        self.assertEqual(np.asarray(diag['all_coef']).shape, (1, 3))
        self.assertEqual(np.asarray(diag['all_se']).shape, (1, 3))
        self.assertEqual(diag['effective_learners']['ml_m']['params']['alpha'], .25)
        self.assertNotEqual(diag['effective_learners']['ml_l']['class'], diag['effective_learners']['ml_m']['class'])
        self.assertEqual(first['folds'], second['folds'])
        np.testing.assert_allclose(diag['all_coef'], second['diagnostics']['all_coef'])
        np.testing.assert_allclose(diag['all_se'], second['diagnostics']['all_se'])
        clusters = frame.set_index('id').clinic
        for repetition in first['folds']:
            test_ids = []
            for fold in repetition:
                self.assertFalse(set(fold['train_ids']) & set(fold['test_ids']))
                self.assertFalse(set(clusters.loc[fold['train_ids']]) & set(clusters.loc[fold['test_ids']]))
                test_ids.extend(fold['test_ids'])
            self.assertCountEqual(test_ids, frame.id)
        prediction = np.asarray(diag['nuisance_predictions']['ml_l'])
        self.assertEqual(prediction.shape, (len(frame), 3, 1))
        self.assertTrue(np.isfinite(prediction).all())
        theta = np.asarray(diag['all_coef'])[0]
        se = np.asarray(diag['all_se'])[0]
        self.assertAlmostEqual(first['coefficients']['d'], np.median(theta))
        self.assertAlmostEqual(first['standard_errors']['d'],
                               (np.median(theta+1.96*se)-np.median(theta))/1.96)

    def test_r_native_result_extraction_contracts(self):
        """Exercise the extractors against the pinned native result shapes."""
        try:
            command = companion_command('r')
        except ValueError as exc:
            self.skipTest(str(exc))
        code = """
p <- parse(file="skills/econ-data/scripts/research_causal.R")
for(e in p) {
    if(is.call(e) && identical(e[[1]],as.name('<-')) &&
       as.character(e[[2]])[1] %in% c('fect_result_fields','rdrobust_result_fields','iv_stage_fields'))
        eval(e)
}
# Three regions and three times; three treated cells and six untreated cells.
D <- matrix(c(0,1,1,0,0,0,0,0,1),3,3)
I <- matrix(1,3,3)
native <- list(time=0:2,count=c(1,2,1),att.avg=2.5,att.avg.unit=2.75,r.cv=0,
    D=D,I=I,II=1-D,id=c('a','b','c'),rawtime=1:3,
    rmCV=list(c(4L,5L)),estCV=list(5L),
    est.att=cbind('S.E.'=c(.1,.2,.2),'CI.lower'=c(-.2,1.6,2.6),
                  'CI.upper'=c(.2,2.4,3.4),'p.value'=c(.5,.03,.001)),
    att.bound=cbind(c(-.1,1.7,2.7),c(.1,2.3,3.3)))
tidy <- data.frame(time=native$time,estimate=c(0,2,3),std.error=c(.1,.2,.2))
a <- fect_result_fields(native,tidy,.95)
stopifnot(a$estimates$role[1]=='pre_diagnostic',
    a$estimates$event_time_zero_based[2]==0L,
    all(a$estimates$ci_low==native$est.att[,'CI.lower']),
    a$diagnostics$training_cells==6,a$diagnostics$treated_cells==3,
    a$diagnostics$mode=='main',a$diagnostics$att.avg!=a$diagnostics$att.avg.unit,
    identical(unlist(a$diagnostics$estCV[[1]]),5L))
native$placeboTest <- TRUE
native$II[5] <- 0
b <- fect_result_fields(native,tidy,.95)
stopifnot(b$diagnostics$mode=='placebo',all(b$estimates$role=='diagnostic'),
    b$diagnostics$training_cells==5,a$diagnostics$training_cells==6)
# The conventional, bias-corrected and robust rows have distinct meanings.
rows <- c('Conventional','Bias-Corrected','Robust')
rd <- list(masspoints='adjust',M=c(12,13),coef=matrix(c(1.25,2.04,2.04),3,dimnames=list(rows,'coef')),
    se=matrix(c(.1,.1,.2),3,dimnames=list(rows,'se')),
    pv=matrix(c(.01,.01,.02),3,dimnames=list(rows,'pv')),
    ci=matrix(c(1,1.9,1.6,1.5,2.2,2.4),3,dimnames=list(rows,c('lower','upper'))))
r <- rdrobust_result_fields(rd)
stopifnot(r$conventional_estimate==1.25,r$bias_corrected_estimate==2.04,
    r$rbc_estimate==2.04,r$rbc_se==.2,all(r$rbc_confidence_interval==c(1.6,2.4)),
    identical(r$side_unique_counts,c(12,13)))
# First-stage F in the adopted cluster covariance agrees with the squared t.
stage <- list(F_stat=c(F.standard=4,F.robust=1,F.cluster=2,F.effective=2),
    p_iv=1L,est_fs=matrix(c(2,sqrt(2)),1,dimnames=list('Z',c('Coef','SE'))))
v <- iv_stage_fields(stage,TRUE)
stopifnot(v$selected_first_stage_test=='F.cluster',abs(v$first_stage_t_squared-2)<1e-10)
"""
        proc = subprocess.run([*command, '-'], input=code, cwd=ROOT,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_h3_r_rd_native_rows_and_descriptive_bins(self):
        try:
            command = companion_command('r')
        except ValueError as exc:
            self.skipTest(str(exc))
        probe = subprocess.run([*command, '-e',
                                'quit(status=if(requireNamespace("rdrobust",quietly=TRUE)) 0 else 1)'],
                               cwd=ROOT, capture_output=True)
        if probe.returncode:
            self.skipTest('R rdrobust is unavailable')
        result = run_fit(prescribing_curve(), 'rdrobust_r',
                         inference={'type':'official'},
                         options=dict(running='score', args={'c':0,'bwselect':'mserd'}, plot={'nbins':[5,5]}))
        diag = result['diagnostics']
        self.assertNotAlmostEqual(diag['conventional_estimate'], result['coefficients']['treatment_effect'])
        self.assertAlmostEqual(diag['rbc_estimate'], result['coefficients']['treatment_effect'])
        self.assertAlmostEqual(diag['rbc_se'], result['standard_errors']['treatment_effect'])
        for row in result['displays']['rdd']['rows']:
            if row['component'] == 'points':
                self.assertTrue(row['bin_high'] <= 0 if row['side'] == 'left' else row['bin_low'] >= 0)

    def drdid_frame(self):
        rows = [dict(id=f'u{i}t{t}', unit=f'u{i}', period=t, treat=int(i < 3), y=float(i + t),
                     x=.5*i, w=1. + i) for i in range(6) for t in (0, 1)]
        frame = pd.DataFrame(rows)
        frame.loc[frame.id == 'u1t0', 'x'] = np.nan   # pre-period covariate missing
        frame.loc[frame.id == 'u2t1', 'y'] = np.nan   # post-period outcome missing
        return frame

    def run_drdid_with_stub(self, method):
        """Run the real R script against a minimal DRDID that rejects misaligned vectors."""
        try:
            command = companion_command('r')
        except ValueError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as directory:
            stub = Path(directory) / 'DRDID'
            (stub / 'R').mkdir(parents=True)
            (stub / 'DESCRIPTION').write_text('Package: DRDID\nVersion: 1.2.1\nTitle: Stub\n'
                                              'Description: Stub.\nLicense: GPL-3\n')
            (stub / 'NAMESPACE').write_text('export(drdid_panel)\nexport(drdid_rc)\n')
            (stub / 'R' / 's.R').write_text(
                'check <- function(n, ...) if(any(vapply(list(...), function(v) '
                'if(is.matrix(v)) nrow(v) else length(v), 1L) != n)) stop("stub: misaligned lengths")\n'
                'drdid_panel <- function(y1,y0,D,covariates=NULL,i.weights=NULL,boot=FALSE,inffunc=FALSE) {\n'
                '  check(length(D), y1, y0, covariates, i.weights)\n'
                '  list(ATT=mean(y1-y0),se=1,lci=-1,uci=1,att.inf.func=rep(0,length(D)),argu=list())}\n'
                'drdid_rc <- function(y,post,D,covariates=NULL,i.weights=NULL,boot=FALSE,inffunc=FALSE) {\n'
                '  check(length(D), y, post, covariates, i.weights)\n'
                '  list(ATT=mean(y),se=1,lci=-1,uci=1,att.inf.func=rep(0,length(D)),argu=list())}\n')
            library = Path(directory) / 'lib'
            library.mkdir()
            install = subprocess.run([str(Path(command[0]).with_name('R')), 'CMD', 'INSTALL', '-l', str(library), str(stub)],
                                     capture_output=True, text=True)
            if install.returncode:
                self.skipTest('cannot install the DRDID stub: ' + install.stderr[-200:])
            options = dict(time='period', pre=0, post=1, treatment='treat', columns={'i.weights': 'w'})
            if method == 'drdid_panel':
                options['entity'] = 'unit'
            old = os.environ.get('R_LIBS')
            os.environ['R_LIBS'] = str(library)
            try:
                return run_fit(self.drdid_frame(), method, regressors=['x'], outcome='y',
                               inference={'type': 'official'}, options=options)
            finally:
                if old is None:
                    del os.environ['R_LIBS']
                else:
                    os.environ['R_LIBS'] = old

    def test_drdid_panel_builds_complete_case_sample_before_model_matrix(self):
        result = self.run_drdid_with_stub('drdid_panel')
        diag = result['diagnostics']
        # u1 lacks a pre covariate and u2 lacks a post outcome; both entities leave together.
        self.assertEqual(sorted(diag['excluded_incomplete_ids']), ['u1t0', 'u1t1', 'u2t0', 'u2t1'])
        self.assertEqual(diag['excluded_incomplete_count'], 2)
        self.assertEqual(diag['observations'], 4)
        self.assertEqual(diag['entity_ids'], ['u0', 'u3', 'u4', 'u5'])
        self.assertEqual(result['sample']['included_ids'],
                         ['u0t0', 'u0t1', 'u3t0', 'u3t1', 'u4t0', 'u4t1', 'u5t0', 'u5t1'])

    def test_drdid_rc_drops_incomplete_rows_from_every_vector(self):
        result = self.run_drdid_with_stub('drdid_rc')
        diag = result['diagnostics']
        self.assertEqual(sorted(diag['excluded_incomplete_ids']), ['u1t0', 'u2t1'])
        self.assertEqual(diag['excluded_incomplete_count'], 2)
        self.assertEqual(diag['observations'], 10)
        self.assertEqual(len(result['sample']['included_ids']), 10)
        self.assertNotIn('u1t0', result['sample']['included_ids'])

    def test_sunab_reuses_the_saved_cohort_covariance_for_term_names(self):
        source = (ROOT / 'skills/econ-data/scripts/research_causal.R').read_text(encoding='utf-8')
        self.assertIn('diagnostics$cohort_covariance_terms <- rownames(diagnostics$cohort_covariance)', source)
        self.assertEqual(source.count('rownames(vcov(fit))'), 0)


class CliOutputProtection(unittest.TestCase):
    """C15: auxiliary inputs and side outputs are protected from the common JSON and from each other."""

    def run_cli(self, directory, spec, output='out.json'):
        (directory/'spec.json').write_text(json.dumps(spec), encoding='utf-8')
        return subprocess.run([sys.executable, str(ROOT/'skills/econ-data/scripts/research_causal.py'),
                               'run', str(directory/'spec.json'), '-o', str(directory/output)],
                              capture_output=True, text=True)

    def test_every_auxiliary_input_and_side_output_is_refused_before_estimation(self):
        cases = {
            'evaluation_data': ('marginaleffects', {'evaluation_data': 'aux.csv'}, 'aux.csv'),
            'adjacency': ('network_exposure', {'adjacency': 'aux.csv'}, 'aux.csv'),
            'weights': ('network_spillover', {'weights': 'aux.csv'}, 'aux.csv'),
            'model_dependencies': ('bayesian_model', {'model_dependencies': ['aux.csv']}, 'aux.csv'),
            'plot': ('continuous_did', {'plot': {'path': 'aux.csv'}}, 'aux.csv'),
            'native_output': ('fixed_effects_julia', {'native_output': 'aux.csv'}, 'aux.csv'),
        }
        for name, (method, options, target) in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                (directory/target).write_bytes(b'a,b\n1,2\n')
                done = self.run_cli(directory, {'method': method, 'data': 'data.csv', 'options': options}, output=target)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn('separate', done.stderr)
                self.assertEqual((directory/target).read_bytes(), b'a,b\n1,2\n')

    def test_outputs_must_differ_from_each_other_and_from_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            inputs, outputs = causal.spec_io_paths(
                {'method': 'continuous_did', 'data': 'd.csv',
                 'options': {'plot': {'path': 'p.pdf'}, 'native_output': 'n.rds', 'baseline_result': 'b.json'}},
                directory/'spec.json')
            self.assertEqual(inputs, {(directory/'d.csv').resolve(), (directory/'b.json').resolve()})
            self.assertEqual(outputs, [(directory/'n.rds').resolve(), (directory/'p.pdf').resolve()])
            done = self.run_cli(directory, {'method': 'continuous_did', 'data': 'd.csv',
                                            'options': {'plot': {'path': 'x.pdf'}, 'native_output': 'x.pdf'}})
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertIn('each other', done.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
