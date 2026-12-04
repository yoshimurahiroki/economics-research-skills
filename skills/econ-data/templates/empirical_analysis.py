"""Worked analysis of synthetic regional employment and monthly sales."""

import argparse
import itertools
import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from patsy import build_design_matrices
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.tsa.ar_model import AutoReg


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from research_data import describe, digest, transform_table, write_json


SEED = 1709
KNOT = 5.0
LEVEL = .95
Z = stats.norm.ppf((1 + LEVEL) / 2)
WAGE = 'hourly wage, 2020 yen'
REGISTRY = 'regional-empirical-analysis'


def employment():
    rng = np.random.default_rng(SEED)
    d = pd.DataFrame(list(itertools.product(range(8), range(12))), columns=['district', 'month'])
    d['id'] = [f'{g:02d}-{t:02d}' for g, t in zip(d.district, d.month)]
    d = d.loc[~((d.district == 0) & (d.month == 2))].set_index('id', drop=False)
    d['program'] = (d.district % 2).astype(int)
    d['prior'] = (d.month % 2).astype(int)
    d['group'] = d.program.map({0: 'Comparison', 1: 'Training'})
    d['wave'] = np.where(d.month < 8, 'baseline', 'follow-up')
    d['weight'] = 1 + d.district % 3
    d['x'] = (d.month + d.district) % 10
    d['capacity'] = 20 + 2 * d.x + rng.integers(0, 6, len(d))
    d['wait'] = 30 - d.x + rng.integers(0, 9, len(d))
    # The program starts in month 4: earlier months carry no program effect.
    d['started'] = (d.program * d.month.ge(4)).astype(int)
    d['wage'] = 18 + .35 * d.x + .12 * d.x**2 + 1.1 * d.district + d.started * d.x + rng.normal(0, 2, len(d))
    d['income'] = d.wage * np.where(d.x == 0, 0, 40)
    d['benefit'] = d.x - 5
    d['placed'] = rng.binomial(1, 1 / (1 + np.exp(1 - .22 * d.x - .45 * d.started)))
    d['exposure'] = 4 + d.x
    d['visits'] = rng.poisson(d.exposure * np.exp(-1 + .09 * d.x))
    d.loc['00-00', ['exposure', 'visits']] = 0
    d.loc[['00-01', '01-02', '05-09'], 'capacity'] = np.nan
    d.loc['06-10', 'placed'] = np.nan
    d['event_code'] = d.placed.map({0: 'N', 1: 'Y'}).fillna('U')
    return d


def variables(d):
    fields = list(d)
    steps = [
        {'op': 'category', 'input': 'event_code', 'output': 'event_status',
         'mapping': {'N': 'No event', 'Y': 'Event', 'U': None}},
        {'op': 'indicator', 'input': 'event_status', 'output': 'event', 'values': ['Event']},
        {'op': 'indicator', 'input': 'wave', 'output': 'training_window', 'values': ['baseline']},
        {'op': 'category', 'input': 'x', 'output': 'hours_band', 'breaks': [0, 5, 10],
         'labels': ['0–4', '5–9'], 'right': False, 'include_lowest': True},
        {'op': 'arithmetic', 'inputs': ['wait', -1], 'output': 'short_wait', 'function': 'multiply'},
        *[{'op': 'standardize', 'input': name, 'output': name + '_z', 'ddof': 0,
           'reference': [{'column': 'wave', 'op': 'in', 'values': ['baseline']}]}
          for name in ('capacity', 'short_wait')],
        {'op': 'index', 'inputs': ['capacity_z', 'short_wait_z'], 'output': 'service_index',
         'weights': [1, 1], 'normalize': True, 'on_invalid': 'missing'},
        {'op': 'ratio', 'numerator': 'visits', 'denominator': 'exposure', 'output': 'visit_rate',
         'on_invalid': 'missing'},
        {'op': 'real', 'input': 'income', 'deflator': 125, 'base': 100, 'output': 'income_real'},
        {'op': 'arithmetic', 'inputs': ['benefit', 5], 'function': 'divide', 'output': 'benefit_scaled'},
        {'op': 'ihs', 'input': 'benefit_scaled', 'output': 'benefit_ihs'},
        {'op': 'baseline', 'input': 'wage', 'output': 'wage_index', 'by': ['district'],
         'time': 'month', 'frequency': 'M', 'period': '2024-01', 'mode': 'index'},
    ]
    input_rows = d.assign(month=pd.period_range('2024-01', periods=12, freq='M').astype(str).take(d.month))
    definitions = {
        'wage': {'unit': WAGE, 'role': 'outcome', 'timing': {'measurement_window': 'calendar month'},
                 'measurement': {'price_base': '2020', 'scale': 'level', 'label_ja': '時給（2020年円）',
                                 'unit_ja': '2020年円'},
                 'source_fields': ['wage']},
        'program': {'unit': 'indicator', 'role': 'treatment', 'source_fields': ['program'],
                    'measurement': {'reference': '比較群', 'label_ja': '研修群（比較群基準）'}},
        'capacity': {'unit': 'places', 'role': 'covariate', 'causal_role': 'pretreatment_time_varying',
                     'timing': {'measurement_window': 'start of month', 'available_before': 'training'},
                     'rationale': 'Capacity measures available service slots',
                     'measurement': {'label_ja': '利用枠'}},
        'x': {'unit': 'training hours', 'source_fields': ['x'], 'measurement': {'label_ja': '研修時間'}},
        'service_index': {'unit': 'baseline standard deviations', 'role': 'covariate',
                          'measurement': {'scale': 'mean of two standardized components',
                                          'reference': 'months 0–7', 'missing': 'complete components'},
                          'inputs': ['capacity_z', 'short_wait_z']},
    }
    units = {
        'event_code': 'source code', 'event_status': 'event label', 'event': 'event indicator',
        'wave': 'training or evaluation window', 'training_window': 'sample indicator',
        'x': 'training hours', 'hours_band': 'training hour interval', 'wait': 'minutes',
        'short_wait': 'minutes', 'capacity_z': 'standard deviations', 'short_wait_z': 'standard deviations',
        'visits': 'visits', 'exposure': 'exposure hours', 'visit_rate': 'visits per exposure hour',
        'income': 'yen', 'income_real': '2020 yen', 'benefit': 'yen', 'benefit_scaled': 'units of five yen',
        'benefit_ihs': 'asinh units', 'district': 'district code', 'month': 'calendar month',
        'wage_index': 'January 2024 = 100',
    }
    for name, unit in units.items():
        definitions.setdefault(name, {'unit': unit, 'source_fields': [name] if name in fields else []})
    meanings = {'capacity': 'Service slots before training', 'wage': 'Hourly wage in 2020 yen',
                'service_index': 'Equal-weight mean of baseline-standardized capacity and reversed wait',
                'event': 'Recorded hiring outcome during the calendar month', 'program': 'Training group indicator'}
    for name, definition in definitions.items():
        definition['version'] = 'synthetic-v1'
        definition['definition'] = meanings.get(name, definition['unit'])
    _, transformed, operations, _ = transform_table(
        fields, input_rows.to_dict('records'), steps, definitions, {name: [name] for name in fields}
    )
    result = transformed.set_index('id', drop=False)
    result['month'] = d.month
    result['hours_log_positive'] = np.log(result.x.mask(result.x.eq(0), 5) / 5)
    result['hours_zero'] = result.x.eq(0).astype(float).mask(result.x.isna())
    result['benefit_ihs_derivative'] = 1 / np.hypot(5, result.benefit)
    result['benefit_inverse'] = 5 * np.sinh(result.benefit_ihs)
    matrix = result[['capacity_z', 'short_wait_z']]
    train = matrix.loc[d.wave.eq('baseline')].dropna()
    center = train.mean()
    _, singular, basis = np.linalg.svd(train - center, full_matrices=False)
    loading = basis[0] * np.copysign(1, basis[0, 0])
    result['service_pc'] = (matrix - center) @ loading
    b, x0, x1 = .20, 5, 10
    finite = {'coefficient': b, 'x0': x0, 'x1': x1, 'level_level': b * (x1 - x0),
              'log_level': math.expm1(b * (x1 - x0)), 'level_log': b * math.log(x1 / x0),
              'log_log': math.expm1(b * math.log(x1 / x0)), 'binary_log': math.expm1(b)}
    factors = [np.exp([-0.1, .1]).mean(), np.exp([-.3, .3]).mean()]
    finite['smearing_factors'] = factors
    finite['arithmetic_mean_ratio'] = math.exp(b) * factors[1] / factors[0]
    return result, {'operations': operations, 'definitions': definitions, 'finite': finite,
                    'pca': {'center': center.tolist(), 'loading': loading.tolist(),
                            'training_ids': train.index.tolist(), 'singular_values': singular.tolist()},
                    'coding': {'categories': ['Comparison', 'Training'], 'reference': 'Comparison',
                               'event_codes': {'Y': 1, 'N': 0, 'U': None}, 'zero_reference': 5,
                               'asinh_scale': 5, 'index_month': '2024-01'}}


def rows(frame):
    return frame.astype(object).where(frame.notna(), None).to_dict('records')


def coefficients(fit, covariance=None):
    if covariance is None:
        covariance = fit.cov_params().to_numpy()
    quantile = stats.t.ppf((1 + LEVEL) / 2, fit.df_resid) if fit.use_t else Z
    se = [math.sqrt(value) if value >= 0 else None for value in covariance.diagonal()]
    intervals = [[beta - quantile * error, beta + quantile * error] if error is not None else [None, None]
                 for beta, error in zip(fit.params, se)]
    reference = stats.t(df=fit.df_resid) if fit.use_t else stats.norm()
    pvalues = [float(2 * reference.sf(abs(beta / error))) if error and error > 0 else None
               for beta, error in zip(fit.params, se)]
    return {'formula': fit.model.formula, 'ids': list(fit.model.data.row_labels),
            'terms': list(fit.params.index), 'beta': fit.params.tolist(),
            'covariance': covariance.tolist(), 'cov_type': fit.cov_type,
            'n': int(fit.nobs), 'intervals': intervals, 'se': se, 'pvalues': pvalues, 'confidence_level': LEVEL}


def margins(fit, scenarios, weights, *, offset=None, covariance=None):
    """Average a linear combination of predictions over the same IDs."""
    design = fit.model.data.model_spec
    beta = fit.params.to_numpy()
    jacobian = np.zeros_like(beta)
    effects = np.zeros(len(weights))
    for multiplier, sample in scenarios:
        matrix = np.asarray(build_design_matrices([design], sample)[0])
        eta = matrix @ beta
        if offset is not None:
            eta = eta + offset
        if hasattr(fit.model, 'family'):
            link = fit.model.family.link
            predicted, slope = link.inverse(eta), link.inverse_deriv(eta)
        else:
            predicted, slope = eta, np.ones_like(eta)
        effects += multiplier * predicted
        jacobian += multiplier * np.average(slope[:, None] * matrix, axis=0, weights=weights)
    estimate = float(np.average(effects, weights=weights))
    if covariance is None:
        covariance = fit.cov_params().to_numpy()
    variance = jacobian @ covariance @ jacobian
    if variance < -1e-12:
        raise ValueError('Adopted covariance produced a negative contrast variance')
    se = math.sqrt(max(0, variance))
    return {'value': estimate, 'se': se, 'lower': estimate - Z * se, 'upper': estimate + Z * se,
            'gradient': jacobian.tolist()}


def nonlinearity(d, simple, quadratic):
    formula = 'wage ~ x * program + hinge * program'
    hinge = smf.ols(formula, d.assign(hinge=(d.x - KNOT).clip(lower=0))).fit(cov_type='HC3')
    basis = f'bs(x, knots=({KNOT},), degree=3, lower_bound=0, upper_bound=9)'
    spline = smf.ols(f'wage ~ {basis} * program', d).fit(cov_type='HC3')
    linear_log = smf.ols('wage ~ np.log1p(x) * program', d).fit(cov_type='HC3')
    support = d.groupby('program').x.agg(['min', 'max', 'size'])
    grid = np.linspace(support['min'].max(), support['max'].min(), 19)
    curve = []
    for kind, fit in [('linear', simple), ('log1p', linear_log), ('quadratic', quadratic),
                      ('hinge', hinge), ('spline', spline)]:
        for x in grid:
            base = pd.DataFrame({'x': [x], 'hinge': [max(0, x - KNOT)], 'program': [0]})
            other = base.assign(program=1)
            for series, targets in [
                ('Comparison', [(1, base)]), ('Training', [(1, other)]),
                ('Training difference', [(1, other), (-1, base)]),
            ]:
                curve.append({'model': kind, 'series': series, 'x': float(x), **margins(fit, targets, [1])})
    point = pd.DataFrame({'x': [5.], 'program': [0], 'hinge': [0.]})
    derivative = margins(quadratic, [(500, point.assign(x=5.001)), (-500, point.assign(x=4.999))], [1])
    finite = margins(quadratic, [(1, point.assign(x=6)), (-1, point)], [1])
    turning = -quadratic.params['x'] / (2 * quadratic.params['I(x ** 2)'])
    return {'curves': curve, 'quadratic': {'slope_5': derivative, 'difference_5_to_6': finite,
             'turning_point': turning}, 'basis': {'formula': basis, 'knots': [KNOT], 'degree': 3,
             'boundary': [0, 9]}, 'hinge': {'knot': KNOT, 'n_left': int(d.x.le(KNOT).sum()),
             'n_right': int(d.x.gt(KNOT).sum()), 'slopes': [
                 float(hinge.params.x), float(hinge.params.x + hinge.params.hinge)]},
            'support': support.reset_index().to_dict('records'), 'fits': {
                'hinge': coefficients(hinge), 'spline': coefficients(spline), 'log1p': coefficients(linear_log)}}


def group_inference(d, cluster_fit, cluster_covariance):
    independent = d.groupby(['district', 'program'], as_index=False).wage.mean()
    left, right = (independent.loc[independent.program.eq(group), 'wage'] for group in (1, 0))
    welch = stats.ttest_ind(left, right, equal_var=False)
    paired = d.pivot(index='district', columns='month', values='wage')[[0, 1]].dropna()
    paired_test = stats.ttest_rel(paired[1], paired[0])
    rng = np.random.default_rng(SEED)
    strata = [sorted(sample.district.unique()) for _, sample in d.groupby('program')]
    blocks = {district: sample for district, sample in d.groupby('district')}
    draws, samples = [], []
    for _ in range(99):
        selected = np.concatenate([rng.choice(stratum, size=len(stratum)) for stratum in strata])
        sample = pd.concat([blocks[key] for key in selected], ignore_index=True)
        sample = sample.dropna(subset=['capacity'])
        base = smf.ols('wage ~ x + program', sample).fit()
        adjusted = smf.ols('wage ~ x + program + capacity', sample).fit()
        draws.append(float(adjusted.params.x - base.params.x))
        samples.append(selected.tolist())
    joint = cluster_fit.wald_test('x:program = 0, x:prior = 0', cov_p=cluster_covariance, scalar=True)
    p = [float(welch.pvalue), float(paired_test.pvalue)]
    return {'welch': {'unit': 'district mean wage', 'estimate': float(left.mean() - right.mean()), 'n': [len(left), len(right)],
                      'ci': list(welch.confidence_interval())},
            'paired': {'estimate': float((paired[1] - paired[0]).mean()), 'n': len(paired),
                       'ids': paired.index.tolist(), 'ci': list(paired_test.confidence_interval())},
            'cluster_bootstrap': {'units': 'district', 'strata': 'program', 'seed': SEED, 'draws': draws,
                                  'sampled_clusters': samples, 'ci': np.quantile(draws, [.025, .975]).tolist()},
            'joint_wald': {'terms': ['x:program', 'x:prior'], 'statistic': float(joint.statistic),
                           'p': float(joint.pvalue)},
            'holm': {'family': ['welch', 'paired'], 'p': p, 'adjusted': multipletests(p, method='holm')[1].tolist()}}


def models(d):
    baseline = smf.ols('wage ~ x + program', d).fit(cov_type='HC3')
    common = d.dropna(subset=['capacity'])
    same = smf.ols(baseline.model.formula, common).fit(cov_type='HC3')
    adjusted = smf.ols('wage ~ x + program + capacity', common).fit(cov_type='HC3')
    simple = smf.ols('wage ~ x * program', d).fit(cov_type='HC3')
    quad = smf.ols('wage ~ x * program + I(x ** 2)', d).fit(cov_type='HC3')
    cluster = smf.ols('wage ~ x * program + x * prior', common).fit(
        cov_type='cluster', cov_kwds={'groups': common[['district', 'month']].to_numpy()})
    raw_covariance = cluster.cov_params().to_numpy()
    eigenvalues, eigenvectors = np.linalg.eigh(raw_covariance)
    cluster_covariance = (eigenvectors * eigenvalues.clip(min=0)) @ eigenvectors.T
    nonlinear = nonlinearity(d, simple, quad)
    ordinary = smf.ols(quad.model.formula, d).fit()
    influence = ordinary.get_influence()
    cook = influence.cooks_distance[0]
    extreme_id = d.index[int(np.argmax(cook))]
    alternative = smf.ols(quad.model.formula, d.drop(index=extreme_id)).fit(cov_type='HC3')
    binary = d.dropna(subset=['event'])
    train = binary.loc[binary.wave.eq('baseline')]
    evaluation = binary.loc[binary.wave.eq('follow-up')]
    formula = 'event ~ x * program + program * prior + I(x ** 2)'
    logit = smf.glm(formula, train, family=sm.families.Binomial()).fit(cov_type='HC3')
    lpm = smf.ols(formula, train).fit(cov_type='HC3')
    candidates = {(a, b): evaluation.assign(program=a, prior=b) for a, b in itertools.product((0, 1), repeat=2)}
    weighted = evaluation.weight
    contrast = margins(logit, [(1, evaluation.assign(program=1)), (-1, evaluation.assign(program=0))], weighted)
    interaction = margins(logit, [((-1)**(a + b), sample) for (a, b), sample in candidates.items()], weighted)
    eps = .0001
    ame = margins(logit, [(1 / (2 * eps), evaluation.assign(x=evaluation.x + eps)),
                          (-1 / (2 * eps), evaluation.assign(x=evaluation.x - eps))], weighted)
    probability = logit.predict(evaluation)
    calibration = evaluation.assign(probability=probability, bin=pd.cut(probability, [0, .4, .6, 1], include_lowest=True))
    calibration = calibration.groupby('bin', observed=True).agg(
        x=('probability', 'mean'), value=('event', 'mean'), n=('event', 'size'))
    calibration['x_low'] = [max(0, interval.left) for interval in calibration.index]
    calibration['x_high'] = [interval.right for interval in calibration.index]
    calibration = calibration.reset_index(drop=True)
    counts = d.loc[d.exposure.gt(0)]
    poisson = smf.glm('visits ~ x + program', counts, family=sm.families.Poisson(),
                      offset=np.log(counts.exposure)).fit(cov_type='HC3')
    # Same reference model, with the other category as its intercept.
    ref_formula = 'wage ~ x * C(group, Treatment(reference="{}"))'
    relevel = [smf.ols(ref_formula.format(g), d).fit() for g in ('Comparison', 'Training')]
    group_fit = smf.glm('event ~ x + C(district)', train, family=sm.families.Binomial()).fit()
    fits = {'baseline': baseline, 'common_baseline': same, 'adjusted': adjusted, 'simple': simple,
            'quadratic': quad, 'logit': logit, 'lpm': lpm, 'poisson': poisson,
            'district_logit': group_fit}
    diagnostic_rows = d.assign(fitted=ordinary.fittedvalues, residual=ordinary.resid,
                               leverage=influence.hat_matrix_diag, cook=cook)
    contrast_district = np.zeros(len(cluster.params))
    contrast_district[list(cluster.params.index).index('x:program')] = 1
    fixed_effect_groups = train.groupby('district').event.nunique()
    selected_fe = train.loc[train.district.isin(fixed_effect_groups[fixed_effect_groups.gt(1)].index)]
    return {'fits': {**{name: coefficients(fit) for name, fit in fits.items()},
                     'clustered': coefficients(cluster, cluster_covariance)},
            'relevel': {'levels': ['Comparison', 'Training'], 'terms': [list(fit.params.index) for fit in relevel],
                        'n': d.groupby('group').size().to_dict(),
                        'maximum_prediction_change': float(abs(relevel[0].fittedvalues - relevel[1].fittedvalues).max())},
            'nonlinear': nonlinear, 'diagnostics': {
                'wage': rows(diagnostic_rows[
                    ['id', 'district', 'month', 'x', 'fitted', 'residual', 'leverage', 'cook']]),
                'vif': {name: variance_inflation_factor(ordinary.model.exog, i)
                        for i, name in enumerate(ordinary.model.exog_names) if name != 'Intercept'},
                'largest_cook_id': extreme_id, 'sensitivity_fit': coefficients(alternative),
                'r_squared': float(ordinary.rsquared), 'converged': bool(logit.converged),
                'constant_event_districts': fixed_effect_groups[fixed_effect_groups.eq(1)].index.tolist(),
                'conditional_fe_candidate_ids': selected_fe.index.tolist(),
                'lpm_outside': int((~lpm.predict(evaluation).between(0, 1)).sum()),
                'zero_exposure_ids': d.loc[d.exposure.eq(0), 'id'].tolist()},
            'binary': {'training_ids': train.id.tolist(), 'evaluation_ids': evaluation.id.tolist(),
                       'event_rate': float(train.event.mean()), 'predictions': rows(evaluation.assign(probability=probability)[
                           ['id', 'event', 'probability']]), 'calibration': rows(calibration),
                       'brier': float(np.mean((probability - evaluation.event)**2)),
                       'standardization': {'ids': evaluation.id.tolist(), 'weights': weighted.tolist()},
                       'cells': {f'{a}{b}': margins(logit, [(1, sample)], weighted)
                                 for (a, b), sample in candidates.items()},
                       'program_difference': contrast, 'program_prior_interaction': interaction, 'slope': ame,
                       'representative_profile': margins(logit, [(1, pd.DataFrame({
                           'x': [evaluation.x.mean()], 'program': [1], 'prior': [0]}))], [1])},
            'poisson': {'offset': 'log(exposure)', 'evaluation_exposure': 10,
                        'contrast': margins(poisson, [(1, evaluation.assign(program=1)), (-1, evaluation.assign(program=0))],
                                            weighted, offset=math.log(10))},
            'cluster': {'columns': ['district', 'month'], 'counts': common[['district', 'month']].nunique().to_dict(),
                        'ids': common.id.tolist(), 'finite_sample_correction': True,
                        'raw_covariance': raw_covariance.tolist(), 'raw_eigenvalues': eigenvalues.tolist(),
                        'covariance_adjustment': 'nonnegative eigenvalue projection',
                        'program_slope_difference': margins(
                            cluster, [(1, pd.DataFrame({'x': [1], 'program': [1], 'prior': [0]})),
                                      (-1, pd.DataFrame({'x': [0], 'program': [1], 'prior': [0]})),
                                      (-1, pd.DataFrame({'x': [1], 'program': [0], 'prior': [0]})),
                                      (1, pd.DataFrame({'x': [0], 'program': [0], 'prior': [0]}))], [1], covariance=cluster_covariance),
                        'contrast_vector': contrast_district.tolist()},
            'groups': group_inference(d, cluster, cluster_covariance)}


def cross_tab(d):
    groups = ['Comparison', 'Training']
    status = ['No event', 'Event', 'Missing']
    levels = pd.MultiIndex.from_product([groups, status], names=['group', 'status'])
    table = (d.assign(status=d.event_status.fillna('Missing')).groupby(['group', 'status'])
             .weight.agg(n='size', weight='sum').reindex(levels, fill_value=0).reset_index())
    observed = table.loc[table.status.ne('Missing')]
    for key in ('n', 'weight'):
        table['row_' + key] = table.group.map(observed.groupby('group')[key].sum())
        table['column_' + key] = table.status.map(table.groupby('status')[key].sum())
        table['total_' + key] = observed[key].sum()
        for direction in ('row', 'column', 'total'):
            den = table[direction + '_' + key]
            table[direction + '_share_' + key] = (table[key] / den.where(den.gt(0))).where(table.status.ne('Missing'))
    wave = d.dropna(subset=['event']).groupby(['wave', 'group']).agg(n=('event', 'size'), event=('event', 'mean'))
    wave['composition'] = wave.n / wave.groupby(level='wave').n.transform('sum')
    wave['overall_component'] = wave.event * wave.composition
    base = wave.loc['baseline', 'composition']
    wave['standardized_component'] = wave.event * wave.index.get_level_values('group').map(base)
    return {'cells': rows(table), 'composition': rows(wave.reset_index()),
            'period_totals': rows(wave.groupby(level='wave')[['overall_component', 'standardized_component']].sum().reset_index())}


def correlations(d, *, common):
    columns = ['wage', 'x', 'capacity', 'visit_rate']
    complete = d.dropna(subset=columns)
    output = []
    for a, b in itertools.combinations(columns, 2):
        paired = (complete if common else d)[[a, b]].dropna()
        x, y = paired[a], paired[b]
        output.append({'x': a, 'y': b, 'n': len(x), 'ids': paired.index.tolist(),
                       'pearson': stats.pearsonr(x, y).statistic,
                       'spearman': stats.spearmanr(x, y).statistic})
    return output


def descriptive(d, model, directory):
    path = directory / 'employment.csv'
    d.to_csv(path, index=False)
    estimate_path = directory / 'estimation.json'
    write_json(estimate_path, model)
    specification = {'engine': 'numeric', 'data': {'path': path.name, 'sha256': digest(path.read_bytes())},
        'row_id': 'id', 'population': 'Synthetic workforce offices, all calendar-month records',
        'entity': 'district', 'observation_unit': 'district-month', 'period': '2024-01 to 2024-12',
        'weights': {'kind': 'frequency', 'column': 'weight', 'normalization': 'none', 'variance': 'unbiased'},
        'quantiles': {'probabilities': [.1, .5, .9], 'method': 'quantile'},
        'variables': [{'name': 'wage', 'unit': WAGE}, {'name': 'income_real', 'unit': '2020 yen'},
                      {'name': 'event', 'unit': 'proportion'}],
        'group': {'column': 'group', 'levels': ['Comparison', 'Training'], 'missing': 'exclude'},
        'denominator': 'Observed records with positive frequency weight, by variable and group'}
    wage_distributions = {'histogram': {'breaks': [0, 20, 40, 60, 80], 'closed': 'left'},
                          'density': {'bw': 3, 'adjust': 1, 'n': 128}, 'ecdf': {}, 'box': {'coef': 1.5}}
    observed = describe({**specification, 'result_id': 'employment-population', 'specification': 'population',
                         'sample': {'id': 'all', 'policy': 'available-case'},
                         'distributions': {'wage': wage_distributions}}, directory, directory)
    fitted = describe({**specification, 'result_id': 'employment-fitted', 'specification': 'adjusted',
                        'sample': {'id': 'fitted-adjusted', 'policy': 'fitted',
                                   'ids_key': ['fits', 'adjusted', 'ids'],
                                   'result': {'path': estimate_path.name, 'sha256': digest(estimate_path.read_bytes())}}},
                       directory, directory)
    baseline = describe({**specification, 'result_id': 'employment-baseline', 'specification': 'baseline-description',
                         'sample': {'id': 'baseline', 'policy': 'available-case',
                                    'filters': [{'column': 'wave', 'values': ['baseline']}]}}, directory, directory)
    histograms = []
    for group, block in d.groupby('group', sort=True):
        for name, values, bins in [
            ('wage_coarse', block.wage, np.arange(0, 81, 20)),
            ('wage_fine', block.wage, np.arange(0, 81, 5)),
            ('positive_income_log', np.log(block.loc[block.income_real.gt(0), 'income_real']), np.arange(0, 10.5, .5)),
        ]:
            counts, edges = np.histogram(values, bins=bins, weights=block.weight.loc[values.index])
            histograms.append({'group': group, 'name': name, 'bins': edges.tolist(), 'counts': counts.tolist(),
                               'closure': 'left-last-closed', 'n': len(values), 'weight_total': int(counts.sum())})
    d = d.assign(wage_centered=d.wage - d.groupby('district').wage.transform('mean'),
                 x_centered=d.x - d.groupby('district').x.transform('mean'),
                 capacity_centered=d.capacity - d.groupby('district').capacity.transform('mean'),
                 visit_rate_centered=d.visit_rate - d.groupby('district').visit_rate.transform('mean'))
    centered = d.assign(**{name: d[name + '_centered'] for name in ('wage', 'x', 'capacity', 'visit_rate')})
    measures = d.groupby('group').agg(n=('id', 'size'), zero=('income', lambda v: v.eq(0).sum()),
                                       negative=('benefit', lambda v: v.lt(0).sum()),
                                       integer=('x', lambda v: v.mod(1).eq(0).sum()),
                                       missing_event=('event', lambda v: v.isna().sum()))
    measures['zero_share'] = measures.zero / measures.n
    return {'population': observed, 'fitted': fitted, 'baseline': baseline, 'crosstab': cross_tab(d),
            'histograms': histograms, 'value_audit': rows(measures.reset_index()),
            'correlations': {'pairwise': correlations(d, common=False),
                             'common': correlations(d, common=True),
                             'within': correlations(centered, common=False),
                             'scales': {'wage': WAGE, 'x': 'hours', 'capacity': 'places',
                                        'visit_rate': 'visits per exposure hour'}},
            'panel': {'observations': len(d), 'entities': d.district.nunique(), 'periods': d.month.nunique(),
                      'periods_per_entity': d.groupby('district').month.nunique().tolist(),
                      'wage_within_sd': d.wage_centered.std(ddof=1),
                      'wage_between_sd': d.groupby('district').wage.mean().std(ddof=1),
                      'entity_weighted_mean': d.groupby('district').wage.mean().mean(),
                      'record_weighted_mean': d.wage.mean()}}


def exploratory_shape(d):
    # Quantiles supply candidate boundaries. Each tied x receives one bin.
    edges = np.unique(np.r_[d.x.min(), np.quantile(d.x, [.25, .5, .75]), d.x.max()])
    bins = pd.cut(d.x, edges, include_lowest=True)
    binned = []
    for group in ('All', *d.group.unique()):
        sample = d if group == 'All' else d.loc[d.group.eq(group)]
        for interval, cell in sample.groupby(bins, observed=True):
            binned.append({'group': group, 'bin': str(interval), 'n': len(cell), 'weight': int(cell.weight.sum()),
                           'low': float(interval.left), 'high': float(interval.right),
                           'x_min': int(cell.x.min()), 'x_max': int(cell.x.max()),
                           'x': np.average(cell.x, weights=cell.weight), 'value': np.average(cell.wage, weights=cell.weight),
                           'ids': cell.id.tolist()})
    smooth = []
    bandwidth = 3
    for group, sample in d.groupby('group'):
        for point in np.linspace(sample.x.min(), sample.x.max(), 37):
            distance = abs(sample.x - point) / bandwidth
            weight = (1 - distance.clip(upper=1)**3)**3 * sample.weight
            fit = sm.WLS(sample.wage, np.column_stack([np.ones(len(sample)), sample.x - point]), weights=weight).fit()
            smooth.append({'series': group, 'x': float(point), 'value': fit.params.iloc[0], 'n': int(weight.gt(0).sum())})
    adjusted = d.assign(
        x_within=d.x - d.groupby('district').x.transform(lambda v: np.average(v, weights=d.loc[v.index, 'weight'])),
        wage_within=d.wage - d.groupby('district').wage.transform(lambda v: np.average(v, weights=d.loc[v.index, 'weight'])),
    )
    controls = 'C(district) + C(month) + capacity'
    common = adjusted.dropna(subset=['capacity']).copy()
    for target in ('x', 'wage'):
        common[target + '_adjusted'] = smf.wls(f'{target} ~ {controls}', common, weights=common.weight).fit().resid
    slope = smf.wls('wage ~ x + ' + controls, common, weights=common.weight).fit().params.x
    residual_edges = np.unique(common.x_adjusted.quantile([0, .25, .5, .75, 1]))
    bins = pd.cut(common.x_adjusted, residual_edges, labels=False, include_lowest=True)
    residual_bins = []
    for bin_id, cell in common.groupby(bins):
        n_clusters = cell.district.nunique()
        value = np.average(cell.wage_adjusted, weights=cell.weight)
        lower, upper = None, None
        if n_clusters >= 2:
            fit = smf.wls('wage_adjusted ~ 1', cell, weights=cell.weight).fit(
                cov_type='cluster', cov_kwds={'groups': cell.district}, use_t=True)
            lower, upper = fit.conf_int(alpha=1 - LEVEL).loc['Intercept'].tolist()
        residual_bins.append({'bin': int(bin_id), 'x': np.average(cell.x_adjusted, weights=cell.weight), 'y': value,
                              'n': len(cell), 'weight_sum': int(cell.weight.sum()), 'n_clusters': int(n_clusters),
                              'lower': lower, 'upper': upper, 'ids': cell.id.tolist()})
    pairs = [(name, rows(frame[['id', 'group', x, y]].rename(columns={x: 'x', y: 'y'})))
             for name, frame, x, y in [('raw', d, 'x', 'wage'), ('within', adjusted, 'x_within', 'wage_within'),
                                       ('residual', common, 'x_adjusted', 'wage_adjusted')]]
    draw_ids = np.random.default_rng(SEED).choice(sorted(d.id), 24, replace=False).tolist()
    return {'pairs': dict(pairs), 'bins': binned, 'edges': edges.tolist(),
            'bin_definition': 'weighted means, quantile breaks, right-closed with minimum admitted',
            'residual_bins': residual_bins,
            'residual_bin_definition': {'breaks': residual_edges.tolist(), 'closure': 'right-first-closed',
                                        'weight': 'frequency', 'sample': 'common adjustment sample'},
            'smooth': smooth, 'smooth_definition': {'method': 'tricube local weighted linear', 'degree': 1,
                                                     'bandwidth': bandwidth},
            'projection': {'controls': controls, 'weight': 'weight', 'slope': slope},
            'drawing_subsample': {'seed': SEED, 'ids': sorted(draw_ids)}}


def monthly_sales():
    rng = np.random.default_rng(SEED)
    periods = pd.period_range('2020-01', periods=48, freq='M')
    index = np.arange(len(periods))
    activity = rng.normal(0, 1, len(periods))
    sales = (100 + 1.25 * index + 12 * np.cos(index * np.pi / 6) + 3 * activity
             + .8 * np.r_[0, activity[:-1]] + rng.normal(0, 2, len(periods)))
    return pd.DataFrame({'period': periods, 'sales': sales, 'activity': activity})


# Forecast design: horizon, seasonal period, rolling window, first forecast origin, and the release schedule
# as (lag in months, revision to the final value). Another study passes its own monthly series
# (columns `period`, `sales`, `activity`) and design.
FORECAST = {'horizon': 3, 'season': 12, 'rolling': 24, 'first_origin': 26, 'releases': [(0, -1.5), (2, 0)]}


def require_monthly(series):
    months = pd.Index(series.period)
    months = months if isinstance(months, pd.PeriodIndex) else pd.DatetimeIndex(months).to_period('M')
    if len(series) == 0 or not (np.diff(months.asi8) == 1).all():
        raise ValueError('The forecast series needs one row per month, in consecutive calendar order')


def latest_vintages(vintages, origin):
    """One value per period: the release with the latest release date available at the origin, whatever the list order."""
    return (vintages.loc[vintages.released.le(origin)].sort_values(['released', 't'], kind='stable')
            .drop_duplicates('t', keep='last').sort_values('t'))


def forecast(panel, series=None, design=FORECAST):
    # Release dates are monthly indices. The first release is available at the close of its month.
    series = monthly_sales() if series is None else series
    require_monthly(series)
    releases = design['releases']
    actual = series.sales.to_numpy()
    activity = series.activity.to_numpy()
    vintages = pd.DataFrame([{'t': t, 'released': t + lag, 'value': float(value + adjustment)}
                            for t, value in enumerate(actual) for lag, adjustment in releases])
    predictions, snapshots = [], []
    h_max, season = design['horizon'], design['season']
    for origin in range(design['first_origin'], len(actual) - h_max):
        available = latest_vintages(vintages, origin)
        for window in ('expanding', 'rolling'):
            train = available if window == 'expanding' else available.tail(design['rolling'])
            y = train.value.to_numpy()
            snapshots.append({'origin': origin, 'window': window, 'training_periods': train.t.tolist(),
                              'release_periods': train.released.tolist(), 'values': y.tolist()})
            trend = sm.OLS(y, sm.add_constant(train.t.to_numpy())).fit()
            ar = AutoReg(y, lags=1, trend='ct', seasonal=True, period=season).fit()
            ar_prediction = ar.get_prediction(start=len(y), end=len(y) + h_max - 1)
            ar_bounds = ar_prediction.conf_int(alpha=1 - LEVEL)
            for horizon in range(1, h_max + 1):
                target = origin + horizon
                trend_prediction = trend.get_prediction([[1, target]]).summary_frame(alpha=1 - LEVEL).iloc[0]
                direct = sm.OLS(y[horizon:], sm.add_constant(y[:-horizon])).fit()
                direct_prediction = direct.get_prediction([[1, y[-1]]]).summary_frame(alpha=1 - LEVEL).iloc[0]
                models = {'last': (y[-1], None, None),
                          'seasonal': (train.loc[train.t.eq(target - season), 'value'].item(), None, None),
                          'trend': (trend_prediction['mean'], trend_prediction.obs_ci_lower, trend_prediction.obs_ci_upper),
                          'ar_recursive': (ar_prediction.predicted_mean[horizon - 1], *ar_bounds[horizon - 1]),
                          'ar_direct': (direct_prediction['mean'], direct_prediction.obs_ci_lower, direct_prediction.obs_ci_upper)}
                for model, (prediction, lower, upper) in models.items():
                    predictions.append({'origin': origin, 'horizon': horizon, 'target': target, 'window': window,
                                        'model': model, 'prediction': prediction, 'lower': lower, 'upper': upper,
                                        'actual': actual[target]})
    scores = pd.DataFrame(predictions)
    scores['squared_error'] = (scores.prediction - scores.actual)**2
    loss = scores.groupby(['window', 'horizon', 'model']).squared_error.agg(n='size', rmse=lambda value: np.sqrt(value.mean()))
    first = loss.xs('seasonal', level='model').rmse
    loss['rmse_minus_seasonal'] = loss.rmse - loss.index.droplevel('model').map(first)
    distributed = series.assign(activity_lag=np.r_[np.nan, activity[:-1]], t=np.arange(len(series)),
                                calendar_month=series.period.dt.month)
    lag_fit = smf.ols('sales ~ activity + activity_lag + t + C(calendar_month)', distributed).fit(
        cov_type='HAC', cov_kwds={'maxlags': 3})
    r = np.zeros(len(lag_fit.params))
    r[[list(lag_fit.params.index).index(term) for term in ('activity', 'activity_lag')]] = 1
    response = lag_fit.t_test(r)
    first_panel = pd.read_csv(panel, dtype={'region_id': 'string'})
    reporting = first_panel.set_index(['region_id', 'month'])
    periods = pd.period_range(first_panel.month.min(), first_panel.month.max(), freq='M').astype(str)
    skeleton = pd.MultiIndex.from_product([sorted(first_panel.region_id.unique()), periods], names=reporting.index.names)
    calendar = reporting.reindex(skeleton).reset_index()
    calendar['row_observed'] = calendar.set_index(['region_id', 'month']).index.isin(reporting.index)
    calendar['event_rate'] = calendar.events / calendar.exposure.where(calendar.exposure.gt(0))
    return {'calendar': rows(calendar[['region_id', 'month', 'row_observed', 'events', 'exposure', 'status',
                                       'event_rate', 'events_lag', 'events_change', 'events_growth']]),
            'series': rows(series.assign(period=series.period.astype(str), change=series.sales.diff(),
                                       growth=100 * series.sales.pct_change())),
            'distributed_lag': {'fit': coefficients(lag_fit), 'max_lags': 3,
                                'residual_autocorrelation': [lag_fit.resid.autocorr(i) for i in range(1, 4)],
                                'district_calendar': 'calendar months',
                                'cumulative': {'value': response.effect.item(), 'se': response.sd.item(),
                                               'ci': response.conf_int().ravel().tolist(), 'contrast': r.tolist()}},
            'time_definition': {'frequency': 'monthly', 'first_month': str(series.period.iloc[0]),
                                'origin_information': 'all vintages released by month end',
                                'target': 'second-release monthly sales', 'release_lags': [lag for lag, _ in releases],
                                'season': season, 'rolling_periods': design['rolling']},
            'vintages': rows(vintages), 'snapshots': snapshots,
            'predictions': rows(scores), 'scores': rows(loss.reset_index())}


def figure(identity, plot, coordinates, x_label, y_label, **metadata):
    return {'figure_id': identity, 'kind': 'figure', 'title': y_label + ' by ' + x_label,
            'rows': coordinates, 'metadata': {'coordinate_type': plot, **metadata},
            'display': {'x_label': x_label, 'y_label': y_label}}


def compute(panel, output):
    d, transformations = variables(employment())
    model = models(d)
    description = descriptive(d, model, output.parent)
    shape = exploratory_shape(d)
    timing = forecast(panel)
    common_data = {'sample': 'Synthetic district-months', 'period': '2024',
                   'population': 'Synthetic workforce offices', 'n': len(d)}
    plots = {
        'workforce-ecdf': figure('workforce-ecdf', 'step',
            [{'series': group, 'x': 0, 'value': 0} for group in ('Comparison', 'Training')]
            + [{**{key: row[key] for key in ('x', 'value', 'n')}, 'series': row['group']}
               for row in description['population']['display']['distributions']['wage']['ecdf']['rows']
               if row['group_role'] == 'group'],
            'Hourly wage (2020 yen)', 'Cumulative proportion', **common_data,
            weight='Frequency weights', specification='Weighted empirical distribution'),
        'workforce-spline': figure('workforce-spline', 'curve',
            [{key: row[key] for key in ('series', 'x', 'value', 'lower', 'upper')}
             for row in model['nonlinear']['curves'] if row['model'] == 'spline' and row['series'] != 'Training difference'],
            'Training hours', 'Hourly wage (2020 yen)', **common_data,
            confidence_level=LEVEL, interval_type='Pointwise mean confidence interval',
            weight='Equal district-month weights', basis=model['nonlinear']['basis'], support=model['nonlinear']['support'],
            specification='Cubic spline with knots at five hours'),
        'workforce-bins': figure('workforce-bins', 'scatter',
            [{'series': row['group'], 'pair_id': str(i), 'x': row['x'], 'y': row['value'], 'n': row['n']}
             for i, row in enumerate(shape['bins']) if row['group'] != 'All'],
            'Mean training hours', 'Mean hourly wage (2020 yen)',
            **{**common_data, 'n': sum(row['group'] != 'All' for row in shape['bins'])},
            weight='Frequency weights', bin_definition=shape['bin_definition']),
        'workforce-residual-bins': figure('workforce-residual-bins', 'scatter',
            [{key: row[key] for key in ('x', 'y', 'lower', 'upper', 'n', 'n_clusters', 'weight_sum')}
             | {'pair_id': str(row['bin'])} for row in shape['residual_bins']],
            'Mean training-hours residual', 'Mean hourly-wage residual (2020 yen)',
            **{**common_data, 'n': len(shape['residual_bins']), 'sample': 'Common adjustment sample'},
            bin_definition=shape['residual_bin_definition'], projection=shape['projection'],
            confidence_level=LEVEL, interval_type='Pointwise district-clustered interval with fixed projection'),
        'workforce-smooth': figure('workforce-smooth', 'curve', shape['smooth'], 'Training hours',
            'Local mean hourly wage (2020 yen)', **common_data,
            weight='Frequency weights', specification='Local linear regression, bandwidth three hours'),
        'workforce-calibration': figure('workforce-calibration', 'curve',
            [dict(row, series='Evaluation sample') for row in model['binary']['calibration']]
            + [{'x': x, 'value': x, 'series': 'Matched probability'} for x in (0., 1.)],
            'Average predicted probability', 'Observed event proportion',
            **{**common_data, 'sample': 'Follow-up records with observed events', 'n': len(model['binary']['evaluation_ids'])},
            weight='Equal district-month weights', specification='Bins 0, 0.4, 0.6, 1'),
    }
    for identity, subset, x_label, y_label, weight in (
        ('workforce-raw', 'raw', 'Training hours', 'Hourly wage (2020 yen)', 'Equal district-month weights'),
        ('workforce-within', 'within', 'Hours from district mean', 'Wage from district mean (2020 yen)', 'Frequency weights'),
        ('workforce-residual', 'residual', 'Training-hours residual', 'Hourly-wage residual (2020 yen)', 'Frequency weights'),
    ):
        points = [{'pair_id': row['id'], 'series': row['group'], 'x': row['x'], 'y': row['y']}
                  for row in shape['pairs'][subset]]
        plots[identity] = figure(identity, 'scatter', points, x_label, y_label,
                                **{**common_data, 'n': len(points)}, weight=weight,
                                specification=shape['projection']['controls'] if subset == 'residual' else subset)
    plots['workforce-diagnostic'] = figure('workforce-diagnostic', 'scatter', [
        {'pair_id': row['id'], 'x': row['fitted'], 'y': row['residual']}
        for row in model['diagnostics']['wage']], 'Fitted hourly wage (2020 yen)', 'Residual (2020 yen)',
        **common_data, specification='Quadratic wage regression')
    plots['regional-calendar'] = figure('regional-calendar', 'line', [
        {'series': row['region_id'], 'period': pd.Period(row['month'], freq='M').month, 'value': row['events'],
         'row_observed': row['row_observed']} for row in timing['calendar']],
        'Month of 2024', 'Events', sample='Four synthetic regions', period='January to May 2024',
        period_step=1)
    plots['regional-event-rate'] = figure('regional-event-rate', 'line', [
        {'series': row['region_id'], 'period': pd.Period(row['month'], freq='M').month,
         'value': row['event_rate'], 'numerator': row['events'], 'denominator': row['exposure'],
         'row_observed': row['row_observed'], 'status': row['status']} for row in timing['calendar']],
        'Month of 2024', 'Events per exposure unit', sample='Observed synthetic region-months',
        population='Four synthetic regions', period='January to May 2024',
        unit='events per exposure unit', denominator_unit='exposure unit', period_step=1)
    # Gallery attaches source-row offsets to each mark.
    saved = {'result_id': REGISTRY, 'specification': 'regional-empirical-v1',
             'variables': transformations, 'descriptive': description, 'models': model,
             'shape': shape, 'forecast': timing, 'displays': plots}
    write_json(output, saved)


def coordinates(root, source, destination):
    sys.path.insert(0, str(root / 'harness'))
    from research_artifacts import prepare_gallery_items, save_registry

    saved = json.loads(source.read_bytes())
    registry = {'schema': 'research-artifact-registry-v1',
                'records': {saved['result_id']: {'source_result': {'displays': saved['displays']}}}}
    registry['items'] = prepare_gallery_items(registry)
    save_registry(destination, registry)


def render(root, source, specification, directory):
    sys.path.insert(0, str(root / 'harness'))
    from research_artifacts import export_gallery_exhibit, gallery_registry

    _, registry = gallery_registry(root, source)
    settings = json.loads(specification.read_bytes())
    for name, display in settings.items():
        export_gallery_exhibit(registry['items'][name], directory, display)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='stage', required=True)
    for stage, arguments in (
        ('compute', ('panel', 'output')),
        ('coordinates', ('root', 'source', 'output')),
        ('render', ('root', 'source', 'specification', 'output')),
    ):
        command = commands.add_parser(stage)
        for name in arguments:
            command.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.stage == 'compute':
        args.output.parent.mkdir(parents=True, exist_ok=True)
        compute(args.panel, args.output)
    elif args.stage == 'coordinates':
        args.output.parent.mkdir(parents=True, exist_ok=True)
        coordinates(args.root, args.source, args.output)
    else:
        render(args.root, args.source, args.specification, args.output)


if __name__ == '__main__':
    main()
