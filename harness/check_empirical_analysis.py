"""Verify the worked empirical analysis from the research profile to its figures."""

from concurrent.futures import ThreadPoolExecutor
import json
import math
from copy import deepcopy
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
from PIL import Image
from scipy.stats import t
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.sandwich_covariance import cov_cluster, cov_cluster_2groups

import research_artifacts as artifacts
from project_board import verification_key
from research_task import validate_board
from state import load_task_context


ROOT = Path(__file__).resolve().parents[1]
PROJECT = Path('skills/econ-data/templates/research-project.json')
STORE = '.agents/state/empirical-check.json'


def read(path):
    return json.loads(path.read_bytes())


def copy_profile_inputs(root, project, profile):
    selected = project['profiles'][profile]['stages']
    files = {name for stage in project['stages'] if stage['id'] in selected for name in stage['inputs']}
    for file in sorted(files | {str(PROJECT)}):
        target = root / file
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / file, target)


def run_project(root, *, profile='empirical-analysis'):
    cmd = [sys.executable, str(ROOT / 'harness/research.py'), '--root', str(root), '--store', STORE,
           '--profile', profile, str(PROJECT)]
    run = subprocess.run(cmd, capture_output=True, text=True)
    if run.returncode:
        store = root / STORE
        tasks = read(store).get('tasks', {}) if store.exists() else {}
        logs = [task.get('outputs', {}).get('research:execution', {}).get('value', {}).get('log', '')
                for task in tasks.values() if task['status'] == 'failed']
        raise AssertionError(run.stdout + run.stderr + '\n'.join(logs))
    return json.loads(run.stdout)


def check_variables(d, result):
    assert len(d) == 95 and d.index.is_unique
    reference = d.loc[d.wave.eq('baseline')]
    for col in ('capacity', 'short_wait'):
        np.testing.assert_allclose(d[col + '_z'], (d[col] - reference[col].mean()) / reference[col].std(ddof=0))
    pca = result['pca']
    indicators = d[['capacity_z', 'short_wait_z']]
    assert pca['training_ids'] == reference.dropna(subset=['capacity']).index.tolist()
    assert pca['loading'][0] > 0
    np.testing.assert_allclose(d.service_pc, (indicators - pca['center']) @ pca['loading'])
    np.testing.assert_allclose(d.service_index, indicators.mean(axis=1, skipna=False))
    np.testing.assert_allclose(d.benefit_ihs, np.arcsinh(d.benefit / 5))
    np.testing.assert_allclose(d.benefit_inverse, d.benefit)
    np.testing.assert_allclose(d.benefit_ihs_derivative, 1 / np.sqrt(d.benefit**2 + 25))
    np.testing.assert_allclose(d.income_real, .8 * d.income)
    np.testing.assert_allclose(d.visit_rate, d.visits / d.exposure.replace(0, np.nan))
    assert d.loc['06-10', 'event_code'] == 'U' and pd.isna(d.loc['06-10', 'event'])
    assert d.loc[d.x.eq(0), 'hours_log_positive'].eq(0).all()
    assert d.loc[d.month.eq(0), 'wage_index'].eq(100).all()
    assert d.loc[d.x.eq(5), 'hours_band'].eq('5–9').all()
    assert d.training_window.eq(d.wave.eq('baseline')).all()
    assert result['definitions']['capacity']['timing']['available_before'] == 'training'
    finite = result['finite']
    b, x0, x1 = (finite[key] for key in ('coefficient', 'x0', 'x1'))
    np.testing.assert_allclose([finite[key] for key in ('level_level', 'log_level', 'level_log', 'log_log', 'binary_log')],
                               [b*(x1-x0), np.exp(b*(x1-x0))-1, b*np.log(x1/x0), (x1/x0)**b-1, np.exp(b)-1])
    assert math.isclose(finite['arithmetic_mean_ratio'],
                        math.exp(b) * np.cosh(.3) / np.cosh(.1))


def check_descriptive(d, result, fit):
    population = result['population']
    assert population['sample']['row_ids'] == d.index.tolist()
    assert result['fitted']['sample']['row_ids'] == fit['fits']['adjusted']['ids']
    assert result['baseline']['sample']['row_ids'] == d.loc[d.wave.eq('baseline')].index.tolist()
    for table in ('population', 'fitted', 'baseline'):
        summary = result[table]
        selected = d.loc[summary['sample']['row_ids']]
        for record in summary['display']['rows']:
            group = selected if record['group_role'] == 'full' else selected.loc[selected.group.eq(record['group'])]
            variable = record['variable']
            good = group[variable].dropna()
            expanded = np.repeat(good.to_numpy(), group.loc[good.index, 'weight'].to_numpy())
            assert record['n'] == len(good) and record['weight_sum'] == len(expanded)
            np.testing.assert_allclose([record['mean'], record['sd'], record['median'], record['min'],
                                        record['max'], record['q10'], record['q90']],
                                       [expanded.mean(), expanded.std(ddof=1), np.median(expanded),
                                        expanded.min(), expanded.max(), *np.quantile(expanded, [.1, .9])])
    plots = population['display']['distributions']['wage']
    for group in ('Comparison', 'Training'):
        histogram = [row for row in plots['histogram']['rows'] if row['group'] == group]
        sample = d.loc[d.group.eq(group)]
        assert sum(row['count'] for row in histogram) == sample.weight.sum()
        assert math.isclose(sum(row['density'] * (row['bin_high'] - row['bin_low']) for row in histogram), 1)
        ecdf = [row for row in plots['ecdf']['rows'] if row['group'] == group]
        for point in ecdf:
            assert math.isclose(point['value'], sample.loc[sample.wage.le(point['x']), 'weight'].sum() / sample.weight.sum())
        density = [row for row in plots['density']['rows'] if row['group'] == group]
        assert math.isclose(np.trapezoid([row['value'] for row in density], [row['x'] for row in density]), 1, abs_tol=1e-4)
        box, = [row for row in plots['box']['rows'] if row['group'] == group]
        assert box['ymin'] <= box['lower'] <= box['middle'] <= box['upper'] <= box['ymax']
    for bins in result['histograms']:
        assert sum(bins['counts']) == bins['weight_total']
    cells = result['crosstab']['cells']
    assert sum(row['n'] for row in cells) == len(d)
    assert sum(row['n'] for row in cells if row['status'] == 'Missing') == 1
    for key, dimension, levels in [('row', 'group', ('Comparison', 'Training')), ('column', 'status', ('Event', 'No event'))]:
        for level in levels:
            for suffix in ('n', 'weight'):
                assert math.isclose(sum(row[f'{key}_share_{suffix}'] or 0 for row in cells if row[dimension] == level), 1)
    for period in result['crosstab']['period_totals']:
        assert math.isclose(period['overall_component'], d.loc[d.wave.eq(period['wave']), 'event'].mean())
    common = result['correlations']['common']
    assert all(row['ids'] == common[0]['ids'] for row in common)
    assert len({row['n'] for row in result['correlations']['pairwise']}) > 1
    for pair in result['correlations']['pairwise']:
        subset = d.loc[pair['ids'], [pair['x'], pair['y']]]
        assert len(subset) == pair['n']
        assert math.isclose(np.corrcoef(subset.to_numpy().T)[0, 1], pair['pearson'])
    panel = result['panel']
    assert sum(panel['periods_per_entity']) == panel['observations'] == len(d)
    assert (panel['entities'], panel['periods']) == (8, 12)



def cluster_score_covariance(fit, codes, *, corrected=True):
    """Independent OLS score-sum calculation for the official covariance calls."""
    x = np.asarray(fit.model.exog)
    u = np.asarray(fit.resid)
    groups = np.unique(codes)
    bread = np.linalg.inv(x.T @ x)
    scores = np.array([x[codes == g].T @ u[codes == g] for g in groups])
    covariance = bread @ scores.T @ scores @ bread
    if corrected:
        n, k = x.shape
        g = len(groups)
        covariance *= g / (g - 1) * (n - 1) / (n - k)
    return covariance


def partial_leverage(x, j, codes):
    """Coefficient-specific information in an unweighted, full-rank OLS design."""
    z = np.delete(x, j, axis=1)
    residual = x[:, j] - z @ np.linalg.lstsq(z, x[:, j], rcond=None)[0]
    denominator = residual @ residual
    assert denominator > 0
    shares = np.array([np.sum(residual[codes == g] ** 2) / denominator for g in np.unique(codes)])
    assert math.isclose(shares.sum(), 1)
    return shares, 1 / (shares @ shares)


def check_cluster_contract(d, result):
    """Reconstruct A6 covariance and diagnostics from the adopted fitted sample."""
    cluster = result['cluster']
    saved = result['fits']['clustered']
    common = d.loc[cluster['ids']]
    assert common.index.tolist() == saved['ids']
    assert cluster['finite_sample_correction']
    fit = smf.ols(saved['formula'], common).fit()
    assert fit.model.data.row_labels.tolist() == saved['ids']
    assert fit.model.exog_names == saved['terms']
    np.testing.assert_allclose(fit.params, saved['beta'])
    district = common.district.to_numpy()
    month = common.month.to_numpy()
    cell = pd.factorize(pd.MultiIndex.from_arrays([district, month]))[0]
    x = fit.model.exog
    j = saved['terms'].index('x:program')
    covariances = []
    expected = [(8, 10, 12, 11.50, 12, 7.97),
                (12, 6, 8, 7.67, 8, 11.21),
                (92, 1, 1, 1.00, 1, 52.83)]
    hats = np.einsum('ij,jk,ik->i', x, np.linalg.inv(x.T @ x), x)
    for codes, target in zip((district, month, cell), expected):
        official = cov_cluster(fit, codes, use_correction=True)
        np.testing.assert_allclose(official, cluster_score_covariance(fit, codes), atol=1e-12)
        covariances.append(official)
        groups, sizes = np.unique(codes, return_counts=True)
        shares, effective = partial_leverage(x, j, codes)
        leverages = [hats[codes == g].sum() for g in groups]
        assert math.isclose(sum(leverages), x.shape[1])
        assert len(shares) == len(groups)
        assert (len(groups), sizes.min(), sizes.max(), round(sizes.mean(), 2),
                np.median(sizes), round(effective, 2)) == target
        assert sizes.sum() == saved['n']
    assert common.groupby('district').program.nunique().eq(1).all()
    assert common.groupby('district').program.first().value_counts().to_dict() == {0: 4, 1: 4}
    both, first, second = cov_cluster_2groups(fit, district, month, use_correction=True)
    np.testing.assert_allclose(first, covariances[0])
    np.testing.assert_allclose(second, covariances[1])
    np.testing.assert_allclose(both, covariances[0] + covariances[1] - covariances[2], atol=1e-12)
    np.testing.assert_allclose(both, cluster['raw_covariance'], atol=1e-12)

    # Singleton intersection equals HC1 in the example; nesting collapses to the coarser region.
    np.testing.assert_allclose(covariances[2], fit.cov_HC1, atol=1e-12)
    region = district // 2
    nested, _, coarse = cov_cluster_2groups(fit, district, region, use_correction=True)
    np.testing.assert_allclose(nested, coarse, atol=1e-12)
    np.testing.assert_allclose(coarse, cluster_score_covariance(fit, region), atol=1e-12)
    # Conventional one-way reference: same fitted coefficient and corrected covariance, t(G-1).
    one_way = fit.get_robustcov_results(cov_type='cluster', groups=district, use_t=True,
                                        use_correction=True, df_correction=True)
    assert one_way.df_resid_inference == len(np.unique(district)) - 1
    np.testing.assert_allclose(one_way.params, fit.params)
    np.testing.assert_allclose(one_way.cov_params(), covariances[0])
    critical = t.ppf(.975, one_way.df_resid_inference)
    np.testing.assert_allclose(one_way.conf_int(), np.column_stack(
        [one_way.params - critical * one_way.bse, one_way.params + critical * one_way.bse]))

    # The saved two-way joint Wald calculation uses the projected covariance.
    r = np.eye(len(saved['terms']))[[j, saved['terms'].index('x:prior')]]
    rvrt = r @ np.asarray(saved['covariance']) @ r.T
    assert np.linalg.matrix_rank(rvrt) == r.shape[0] == 2
    rb = r @ np.asarray(saved['beta'])
    assert math.isclose(result['groups']['joint_wald']['statistic'], rb @ np.linalg.solve(rvrt, rb))


def check_prescription_did_clusters():
    """A balanced prescription-policy panel and a sole-treated-district design."""
    districts = np.repeat(np.arange(8), 4)
    dates = np.tile(np.arange(4), 8)
    panel = pd.DataFrame({'district': districts, 'month': dates})
    panel['policy'] = ((districts % 2 == 1) & (dates >= 2)).astype(float)
    panel['prescriptions'] = 20 + districts + dates - 2 * panel.policy + (districts * dates % 5)

    # Same within and explicit fixed-effect coefficients and covariance with the same correction.
    explicit = smf.ols('prescriptions ~ policy + C(district) + C(month)', panel).fit()
    outcome = panel.prescriptions.to_numpy()
    treatment = panel.policy.to_numpy()
    index = explicit.model.exog_names.index('policy')
    x = explicit.model.exog
    fe = np.delete(x, index, axis=1)
    partial = lambda value: value - fe @ np.linalg.lstsq(fe, value, rcond=None)[0]
    within = sm.OLS(partial(outcome), partial(treatment)).fit()
    np.testing.assert_allclose(within.params[0], explicit.params.policy)
    explicit_v = cov_cluster(explicit, districts, use_correction=False)[index, index]
    within_v = cov_cluster(within, districts, use_correction=False)[0, 0]
    correction = 8 / 7
    np.testing.assert_allclose(explicit_v * correction, within_v * correction, atol=1e-12)
    # A full-covariance Wald test has insufficient rank even though the fitted design has full rank.
    full_cov = cov_cluster(explicit, districts)
    assert np.linalg.matrix_rank(full_cov, tol=1e-10) <= 7 < len(explicit.params)
    _, effective = partial_leverage(x, index, districts)
    assert math.isclose(effective, 8)

    # Identical cluster sizes with concentrated treatment variation give a smaller effective G.
    sole = panel.assign(policy=((districts == 0) & (dates >= 2)).astype(float))
    sole_fit = smf.ols('prescriptions ~ policy + C(district) + C(month)', sole).fit()
    sole_x = sole_fit.model.exog
    sole_index = sole_fit.model.exog_names.index('policy')
    _, sole_effective = partial_leverage(sole_x, sole_index, districts)
    assert sole_effective < 2
    omitted = sole.loc[sole.district.ne(0)]
    assert omitted.policy.eq(0).all()  # sole treated district removed: coefficient is unidentified
    singular = smf.ols('prescriptions ~ policy + C(district) + C(month)', omitted)
    assert np.linalg.matrix_rank(singular.exog) < singular.exog.shape[1]

    # Leave-one-district-out reprocesses the fixed effects on each estimation sample.
    leave_out, within_leave_out = [], []
    for g in np.unique(districts):
        subset = panel.loc[panel.district.ne(g)]
        reduced = smf.ols('prescriptions ~ policy + C(district) + C(month)', subset).fit()
        reduced_index = reduced.model.exog_names.index('policy')
        reduced_x = reduced.model.exog
        assert np.linalg.matrix_rank(reduced_x) == reduced_x.shape[1]
        other = np.delete(reduced_x, reduced_index, axis=1)
        y = reduced.model.endog
        p = reduced_x[:, reduced_index]
        y = y - other @ np.linalg.lstsq(other, y, rcond=None)[0]
        p = p - other @ np.linalg.lstsq(other, p, rcond=None)[0]
        leave_out.append(reduced.params.policy)
        within_leave_out.append(p @ y / (p @ p))
    np.testing.assert_allclose(leave_out, within_leave_out)
    cv3 = correction ** -1 * np.sum((np.asarray(leave_out) - explicit.params.policy) ** 2)
    independent_cv3 = (7 / 8) * np.sum((np.asarray(within_leave_out) - within.params[0]) ** 2)
    assert cv3 > 0 and math.isclose(cv3, independent_cv3)


def check_cluster_pairs(d, boot):
    """Reconstruct the saved pairs resamples with independent IDs for replicated districts."""
    blocks = dict(tuple(d.groupby('district')))
    duplicate_draw = False
    for sampled, saved in zip(boot['sampled_clusters'], boot['draws']):
        pieces = [blocks[g].assign(bootstrap_district=i) for i, g in enumerate(sampled)]
        sample = pd.concat(pieces, ignore_index=True)
        assert sample.bootstrap_district.nunique() == 8
        duplicate_draw |= len(set(sampled)) < 8
        for i, g in enumerate(sampled):
            assert sample.loc[sample.bootstrap_district.eq(i), 'month'].tolist() == blocks[g].month.tolist()
        common = sample.dropna(subset=['capacity'])
        assert common.bootstrap_district.nunique() == 8
        y = common.wage.to_numpy()
        base = np.column_stack([np.ones(len(common)), common.x, common.program])
        adjusted = np.column_stack([base, common.capacity])
        assert np.linalg.matrix_rank(adjusted) == adjusted.shape[1]
        difference = np.linalg.lstsq(adjusted, y, rcond=None)[0][1] - np.linalg.lstsq(base, y, rcond=None)[0][1]
        assert math.isclose(difference, saved, abs_tol=1e-10)
    assert duplicate_draw


def check_models(d, result):
    fits = result['fits']
    assert fits['baseline']['ids'] == d.index.tolist()
    assert fits['common_baseline']['ids'] == fits['adjusted']['ids'] == d.dropna(subset=['capacity']).index.tolist()
    assert result['relevel']['maximum_prediction_change'] < 1e-10
    nonlinear = result['nonlinear']
    beta = dict(zip(fits['quadratic']['terms'], fits['quadratic']['beta']))
    q = nonlinear['quadratic']
    assert math.isclose(q['slope_5']['value'], beta['x'] + 10*beta['I(x ** 2)'])
    assert math.isclose(q['difference_5_to_6']['value'], beta['x'] + 11*beta['I(x ** 2)'])
    assert math.isclose(q['turning_point'], -beta['x'] / (2*beta['I(x ** 2)']))
    lo, hi = nonlinear['hinge']['slopes']
    predicted = {(row['series'], row['x']): row['value'] for row in nonlinear['curves'] if row['model'] == 'hinge'}
    assert math.isclose((predicted['Comparison', 5] - predicted['Comparison', 4]) / 1, lo)
    assert math.isclose((predicted['Comparison', 6] - predicted['Comparison', 5]) / 1, hi)
    assert nonlinear['hinge']['n_left'] + nonlinear['hinge']['n_right'] == len(d)
    assert nonlinear['basis']['knots'] == [5]
    diagnostics = result['diagnostics']
    assert math.isclose(sum(row['leverage'] for row in diagnostics['wage']), len(beta))
    assert all(math.isclose(row['fitted'] + row['residual'], d.loc[row['id'], 'wage']) for row in diagnostics['wage'])
    assert max(diagnostics['wage'], key=lambda row: row['cook'])['id'] == diagnostics['largest_cook_id']
    assert diagnostics['converged'] and diagnostics['zero_exposure_ids'] == ['00-00']
    assert fits['poisson']['ids'] == d.loc[d.exposure.gt(0)].index.tolist()
    assert result['cluster']['counts'] == {'district': 8, 'month': 12}
    assert result['cluster']['ids'] == fits['clustered']['ids']
    contrast = result['cluster']['program_slope_difference']
    raw_cov = np.array(result['cluster']['raw_covariance'])
    adopted_cov = np.array(fits['clustered']['covariance'])
    eigenvalues = np.linalg.eigvalsh(raw_cov)
    np.testing.assert_allclose(eigenvalues, result['cluster']['raw_eigenvalues'], atol=1e-12)
    assert min(eigenvalues) < 0
    np.testing.assert_allclose(np.linalg.eigvalsh(adopted_cov), np.maximum(eigenvalues, 0), atol=1e-12)
    np.testing.assert_allclose(np.asarray(fits['clustered']['se'])**2, adopted_cov.diagonal(), atol=1e-12)
    check_cluster_contract(d, result)
    for contrast, fit in [(contrast, fits['clustered']), (q['slope_5'], fits['quadratic']),
                          (result['binary']['slope'], fits['logit']), (result['poisson']['contrast'], fits['poisson'])]:
        jac = np.array(contrast['gradient'])
        assert math.isclose(contrast['se']**2, jac @ np.array(fit['covariance']) @ jac, abs_tol=1e-12)
        assert contrast['lower'] <= contrast['value'] <= contrast['upper']
    binary = result['binary']
    assert set(binary['training_ids']).isdisjoint(binary['evaluation_ids'])
    predictions = pd.DataFrame(binary['predictions'])
    assert predictions.probability.between(0, 1).all()
    assert math.isclose(binary['brier'], np.mean((predictions.event - predictions.probability)**2))
    assert sum(row['n'] for row in binary['calibration']) == len(predictions)
    for cell in binary['calibration']:
        p = predictions.probability
        subset = predictions.loc[p.gt(cell['x_low']) & p.le(cell['x_high'])]
        assert cell['n'] == len(subset)
        assert math.isclose(cell['x'], subset.probability.mean())
        assert math.isclose(cell['value'], subset.event.mean())
    cells = {key: cell['value'] for key, cell in binary['cells'].items()}
    assert math.isclose(binary['program_prior_interaction']['value'], cells['11'] - cells['10'] - cells['01'] + cells['00'])
    assert binary['standardization']['ids'] == binary['evaluation_ids']
    groups = result['groups']
    boot = groups['cluster_bootstrap']
    assert len(boot['sampled_clusters']) == len(boot['draws']) == 99
    assert all(len(sample) == 8 and set(sample) <= set(range(8))
               and sum(district % 2 for district in sample) == 4 for sample in boot['sampled_clusters'])
    np.testing.assert_allclose(boot['ci'], np.quantile(boot['draws'], [.025, .975]))
    check_cluster_pairs(d, boot)
    assert groups['paired']['n'] == 8 and groups['welch']['n'] == [4, 4]
    assert all(p <= adjusted <= 1 for p, adjusted in zip(groups['holm']['p'], groups['holm']['adjusted']))


def check_shape(d, result):
    assert len(result['pairs']['raw']) == len(d)
    group_bins = [row for row in result['bins'] if row['group'] == 'All']
    assert sorted(identity for row in group_bins for identity in row['ids']) == sorted(d.index)
    ties = {}
    for row in group_bins:
        subset = d.loc[row['ids']]
        assert row['n'] == len(subset) and row['weight'] == subset.weight.sum()
        for value in set(subset.x):
            assert value not in ties
            ties[value] = row['bin']
        assert math.isclose(row['value'], np.average(subset.wage, weights=subset.weight))
        assert math.isclose(row['x'], np.average(subset.x, weights=subset.weight))
    adjusted = pd.DataFrame(result['pairs']['residual']).set_index('id')
    weights = d.loc[adjusted.index, 'weight'].to_numpy()
    assert math.isclose(result['projection']['slope'], np.dot(weights * adjusted.x, adjusted.y) /
                        np.dot(weights * adjusted.x, adjusted.x), abs_tol=1e-12)
    breaks = result['residual_bin_definition']['breaks']
    membership = pd.cut(adjusted.x, breaks, labels=False, include_lowest=True)
    assert sum(row['n'] for row in result['residual_bins']) == len(adjusted)
    for row in result['residual_bins']:
        cell = adjusted.loc[membership.eq(row['bin'])]
        assert row['ids'] == cell.index.tolist()
        w = d.loc[cell.index, 'weight']
        assert row['weight_sum'] == w.sum()
        np.testing.assert_allclose([row['x'], row['y']], np.average(cell[['x', 'y']], axis=0, weights=w))
        clusters = (w * (cell.y - row['y'])).groupby(d.loc[cell.index, 'district']).sum()
        n = len(clusters)
        assert row['n_clusters'] == n
        se = np.sqrt(n / (n - 1) * (clusters**2).sum()) / w.sum()
        np.testing.assert_allclose([row['lower'], row['upper']], row['y'] + t.ppf([.025, .975], n - 1) * se)
    within = pd.DataFrame(result['pairs']['within']).set_index('id')
    for _, sample in d.groupby('district'):
        for column in ('x', 'y'):
            assert abs(np.dot(sample.weight.to_numpy(), within.loc[sample.index, column])) < 1e-10
    assert len(result['drawing_subsample']['ids']) == 24
    assert set(result['drawing_subsample']['ids']) <= set(d.index)
    band = result['smooth_definition']['bandwidth']
    for point in result['smooth']:
        sample = d.loc[d.group.eq(point['series'])]
        assert point['n'] == abs(sample.x - point['x']).lt(band).sum()
        weights = np.clip(1 - (abs(sample.x - point['x']) / band)**3, 0, 1)**3 * sample.weight
        design = np.stack([np.ones(len(sample)), sample.x - point['x']], axis=1)
        fit = np.linalg.lstsq(design * np.sqrt(weights.to_numpy())[:, None], sample.wage * np.sqrt(weights), rcond=None)[0]
        assert math.isclose(point['value'], fit[0], abs_tol=1e-10)


def check_forecast(result):
    calendar = result['calendar']
    cells = {(row['region_id'], pd.Period(row['month'], freq='M')): row for row in calendar}
    assert len(calendar) == 20
    assert cells['01', pd.Period('2024-03')]['row_observed'] is False
    assert cells['01', pd.Period('2024-04')]['events_lag'] is None
    for (region, period), row in cells.items():
        previous = cells.get((region, period - 1))
        if row['row_observed'] and previous:
            assert row['events_lag'] == previous['events']
        if row['events'] is not None and row['exposure'] is not None and row['exposure'] > 0:
            assert row['event_rate'] == row['events'] / row['exposure']
        else:
            assert row['event_rate'] is None
    lag = result['distributed_lag']
    r = np.array(lag['cumulative']['contrast'])
    assert math.isclose(lag['cumulative']['value'], r @ np.array(lag['fit']['beta']))
    assert math.isclose(lag['cumulative']['se']**2, r @ np.array(lag['fit']['covariance']) @ r)
    vintages = pd.DataFrame(result['vintages'])
    for snapshot in result['snapshots']:
        origin, window = snapshot['origin'], snapshot['window']
        expected = vintages.loc[vintages.released.le(origin)].groupby('t').last()
        expected = expected.tail(24) if window == 'rolling' else expected
        assert snapshot['training_periods'] == expected.index.tolist()
        assert snapshot['release_periods'] == expected.released.tolist()
        assert snapshot['values'] == expected.value.tolist()
    predicted = pd.DataFrame(result['predictions'])
    assert (predicted.origin + predicted.horizon == predicted.target).all()
    keys = ['origin', 'window', 'horizon']
    assert predicted.groupby(keys).model.nunique().eq(5).all()
    intervals = predicted.dropna(subset=['lower', 'upper'])
    assert (intervals.lower <= intervals.prediction).all() and (intervals.prediction <= intervals.upper).all()
    for row in result['scores']:
        same = predicted.loc[predicted.window.eq(row['window']) & predicted.horizon.eq(row['horizon'])]
        errors = same.loc[same.model.eq(row['model']), 'squared_error']
        seasonal = same.loc[same.model.eq('seasonal'), 'squared_error']
        assert len(errors) == len(seasonal) == row['n']
        assert math.isclose(row['rmse'], np.sqrt(errors.mean()))
        assert math.isclose(row['rmse_minus_seasonal'], np.sqrt(errors.mean()) - np.sqrt(seasonal.mean()), abs_tol=1e-12)


def check_figures(root, run, result):
    _, gallery = artifacts.gallery_registry(root, run['empirical-coordinates']['outputs']['gallery'])
    for identity, item in gallery['items'].items():
        saved = result['displays'][identity]['rows']
        coords = item['coordinate_table']
        assert coords['result_id'] == result['result_id']
        for mark in coords['rows']:
            if mark['mark'] == 'interval':
                row = saved[mark['source_rows'][0]]
                assert [mark['lower'], mark['upper']] == [row['lower'], row['upper']]
            if mark['mark'] == 'point':
                row = saved[mark['source_rows'][0]]
                assert mark['x'] == row.get('x', row.get('period')) and mark['y'] == row.get('value', row.get('y'))
            if mark['mark'] == 'segment' and identity == 'workforce-ecdf':
                left, right = [saved[i] for i in mark['source_rows']]
                assert mark['x'] == mark['x_end'] == right['x'] or mark['y'] == mark['y_end'] == left['value']
        if identity == 'regional-calendar':
            segments = [row for row in coords['rows'] if row['mark'] == 'segment' and row['series'] == '01']
            assert all(row['x_end'] - row['x'] == 1 and 3 not in (row['x'], row['x_end']) for row in segments)
        if identity == 'workforce-bins':
            assert coords['audit']['bin_definition'] == result['shape']['bin_definition']
        if identity == 'workforce-residual-bins':
            assert coords['audit']['projection'] == result['shape']['projection']
            assert coords['audit']['bin_definition'] == result['shape']['residual_bin_definition']
            points = [row for row in coords['rows'] if row['mark'] == 'point']
            assert sum(row['n'] for row in points) == len(result['shape']['pairs']['residual'])
        if identity == 'regional-event-rate':
            assert coords['audit']['denominator_unit'] == 'exposure unit'
            for point in (row for row in coords['rows'] if row['mark'] == 'point'):
                assert point['y'] == point['numerator'] / point['denominator']
            assert all(row['series'] != '03' for row in coords['rows'])
        if identity == 'workforce-spline':
            assert coords['audit']['basis'] == result['models']['nonlinear']['basis']
            assert coords['audit']['support'] == result['models']['nonlinear']['support']
        figures = run['empirical-figures']['outputs']
        assert coords == read(root / figures[identity + '-coordinates'])
        assert (root / figures[identity + '-pdf']).read_bytes().startswith(b'%PDF')
        assert '<svg' in (root / figures[identity + '-svg']).read_text()
        with Image.open(root / figures[identity + '-png']) as png:
            assert png.size == (1890, 1170)


def check_store_month():
    project = read(ROOT / PROJECT)
    with TemporaryDirectory(prefix='ers-store-month-') as directory:
        root = Path(directory)
        copy_profile_inputs(root, project, 'store-month')
        run = run_project(root, profile='store-month')
        assert all(stage['status'] == 'executed' for stage in run.values())
        assembled = run['store-assemble']['outputs']
        described = run['store-describe']['outputs']
        record = read(root / assembled['record'])
        panel = pd.read_csv(root / assembled['table']).set_index(['store_id', 'month'])
        assert panel.index.is_unique and len(panel) == record['table']['rows'] == 5
        for ref in record['inputs']:
            assert artifacts.state.digest(root / ref['path']) == ref['sha256']
        assert record['specification_sha256'] == artifacts.state.digest(root / assembled['spec'])
        assert record['definitions']['revenue_real']['measurement']['price_base'] == '2020-01'
        assert record['definitions']['revenue_lag1']['timing']['available_at'] == 'preceding monthly close'
        np.testing.assert_allclose(panel.revenue_real, [12800, 32400 / 1.02, 21600 / 1.04, 115200, 0])
        np.testing.assert_allclose(panel.revenue_lag1, [np.nan, 12800, np.nan, np.nan, 115200])
        np.testing.assert_allclose(panel.conversion_pct, [10, 16, 10, 20, 0])
        monthly = pd.read_csv(root / described['monthly']).set_index('month')
        assert monthly.index.tolist() == ['2020-01', '2020-02', '2020-04']
        np.testing.assert_allclose(monthly[['total_orders', 'total_visits', 'n_stores', 'mean_store_pct', 'pooled_pct']],
                                   [[19, 100, 2, 15, 19], [4, 100, 2, 8, 4], [2, 20, 1, 10, 10]])
        result = read(root / described['result'])
        assert result['variables'] == record['definitions']
        assert result['sample']['row_ids'] == panel.row_id.tolist()
        assert result['sample']['n_entities'] == 2
        assert result['display']['metadata']['units'] == {'revenue_real': 'JPY_2020_01', 'conversion_pct': 'percent'}
        ecdf = result['display']['distributions']['conversion_pct']['ecdf']['rows']
        assert [(row['x'], row['value']) for row in ecdf] == [(0, .2), (10, .6), (16, .8), (20, 1)]
        reused = run_project(root, profile='store-month')
        assert all(stage['status'] == 'reused' for stage in reused.values())
        cpi = root / PROJECT.parent / 'intake/store-prices.csv'
        cpi.write_text(cpi.read_text().replace('2020-02,102', '2020-02,120'))
        updated = run_project(root, profile='store-month')
        assert all(stage['status'] == 'executed' for stage in updated.values())
        revised = pd.read_csv(root / updated['store-assemble']['outputs']['table']).set_index(['store_id', 'month'])
        assert revised.loc[('A', '2020-02'), 'revenue_real'] == 27000
        assert (root / described['monthly']).read_bytes() == (root / updated['store-describe']['outputs']['monthly']).read_bytes()
    context, _ = load_task_context(ROOT, str(PROJECT.parent / 'intake/store-month-decisions.json'))
    assert {row['decision_id'] for row in context['adopted_decisions']} == {
        'store-month-conversion-denominator', 'store-month-revenue-clock'}


def check_empirical_sources():
    doc = ROOT / 'skills/econ-data/references/empirical-sources.md'
    content = doc.read_text()
    links = re.findall(r'^\[.+?\]: ([^\s#]+\.md)$', content, re.MULTILINE)
    assert links and all((doc.parent / path).is_file() for path in links), links


def check_exploration(root, run):
    sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
    from exploration import HANDOFF, next_exploration, participation, product_change

    outputs = run['store-explore']['outputs']
    result = read(root / outputs['result'])
    sample = result['sample']
    trace = result['exploration']
    cuts = result['decomposition']
    assert trace['question_id'] == 'Q-001' and trace['mode'] == 'question-first'
    assert all(key in trace['question'] for key in ('成約率', '1月', '2月', '構成'))
    assert '暦月末' in trace['data_meaning'] and trace['grain'] == ['store_id', 'month']
    assert trace['outcome'] in result['variables']
    assert trace['outcome'] == 'conversion_pct' and trace['numerator'] == 'orders' and trace['denominator'] == 'visits'
    assert sample['n_observations'] == 5 and sample['n_entities'] == 2
    assert all(artifacts.state.digest(root / ref['path']) == ref['sha256'] for ref in result['provenance'].values())
    ecdf = result['displays']['univariate']['rows']
    upstream = read(root / run['store-describe']['outputs']['result'])
    assert ecdf == upstream['display']['distributions']['conversion_pct']['ecdf']['rows']
    summary = [row for row in result['display']['rows'] if row['variable'] == 'conversion_pct']
    assert [row['n'] for row in summary] == [5, 3, 2]
    np.testing.assert_allclose([row['median'] for row in summary], [10, 10, 10])
    assert all(key in summary[0] for key in ('q1', 'q5', 'q10', 'q25', 'q75', 'q90', 'q95', 'q99'))
    for item in result['display']['distributions']['conversion_pct']['histogram']['rows']:
        assert item['bin_low'] in range(0, 25, 5) and item['bin_high'] - item['bin_low'] == 5
    table = result['displays']['comparison']['rows']
    assert [(r['orders'], r['visits'], r['rate']) for r in table] == [(19, 100, 19), (4, 100, 4)]
    np.testing.assert_allclose([r['fixed_composition_rate'] for r in table], [19, 1.6])
    panel = result['displays']['panel']['rows']
    assert [(r['month'], r['n'], r['value']) for r in panel] == [
        ('2020-01', 2, 19), ('2020-01', 1, 10), ('2020-02', 2, 4), ('2020-02', 1, 16),
        ('2020-03', 0, None), ('2020-03', 0, None), ('2020-04', 1, 10), ('2020-04', 1, 10)]
    cells = result['displays']['conditional_rates']['rows']
    assert [(row['store'], row['bin_low'], row['bin_high'], row['n']) for row in cells] == [
        ('A', 0, 30, 3), ('B', 30, 100, 2)]
    np.testing.assert_allclose([(row['mean'], row['median']) for row in cells], [(12, 10), (10, 10)])

    for key in ('share0', 'share1'):
        assert math.isclose(sum(row[key] for row in cuts['rate']), 1)
    for period in {row['month'] for row in cuts['visit_shares']}:
        assert math.isclose(sum(row['share'] for row in cuts['visit_shares'] if row['month'] == period), 1)
    effects = [sum(row[key] for row in cuts['rate']) for key in ('rate_effect', 'composition_effect')]
    np.testing.assert_allclose(effects, [-.174, .024])
    assert math.isclose(sum(effects), (table[1]['rate'] - table[0]['rate']) / 100)
    for key in ('volume_change', 'revenue_change', 'participation_change'):
        split = cuts[key]
        assert math.isclose(split['left'] + split['right'], split['to'] - split['from'])
    assert math.isclose(cuts['revenue_change']['from'], 128000) and cuts['revenue_change']['to'] == 32400
    assert product_change(2, 3, 4, 5) == {'from': 6, 'to': 20, 'left': 8, 'right': 6}
    for row in cuts['totals'].values():
        assert math.isclose(row['subjects'] * row['mean'], row['total'])
    for row in cuts['bills'].values():
        assert math.isclose(row['orders'] * row['price'], row['revenue'])
        assert math.isclose(row['purchasing_stores'] * row['orders_per_purchasing_store'] * row['price'],
                            row['revenue'])
    for row in cuts['participation'].values():
        assert math.isclose(row['mean'], row['rate'] * row['intensity'])
    assert participation([0, 0])['intensity'] is None
    assert [(row['entity'], row['state'], row['contribution']) for row in cuts['entry_exit']] == [
        ('A', 'continuing', -2), ('B', 'exit', 0)]
    assert sum(row['contribution'] for row in cuts['entry_exit']) == cuts['totals']['2020-04']['total'] - table[1]['orders']
    variance = sum(row['within'] + row['between'] for row in cuts['variance'])
    assert math.isclose(variance, np.var([10, 16, 10, 20, 0]))
    assert all(math.isclose(sum(row['deviation'] for row in cuts['deviations'] if row['entity'] == group), 0, abs_tol=1e-12)
               for group in ('A', 'B'))
    assert math.isclose(sum(row['contribution'] for row in cuts['index'] if row['month'] == '2020-02'), 50 + 200 / 19)
    assert math.isclose(cuts['top_orders']['share'], 18 / 25)
    assert [row['quantile'] for row in cuts['quantiles']] == [.1, .25, .5, .75, .9]
    assert all(math.isclose(row['A'] - row['B'], row['difference']) for row in cuts['quantiles'])
    for dimension in ('row', 'column'):
        for level in {row[dimension] for row in cuts['reference']}:
            cells = [row for row in cuts['reference'] if row[dimension] == level]
            assert math.isclose(sum(row[dimension + '_share'] for row in cells), 1)
            assert math.isclose(sum(row['observed'] for row in cells), sum(row['expected'] for row in cells))
    assert next(r for r in cuts['reference'] if (r['row'], r['column']) == ('B', '2020-04'))['gap'] == -.4

    findings = artifacts.exploration_findings(result)
    assert set(findings) == {'F-001', 'F-002', 'F-003'}
    _, gallery = artifacts.gallery_registry(root, outputs['gallery'])
    for identity, finding in findings.items():
        item = gallery['items'][finding['artifact_id']]
        assert item['result_ids'] == [finding['result_id']] and identity in item['findings']
    marks = gallery['items']['fig-store-panel']['coordinate_table']['rows']
    assert [r['source_rows'] for r in marks if r['mark'] == 'segment'] == [[0, 2], [1, 3]]
    for field, value in [('artifact_id', 'table-missing'), ('result_id', 'wrong-result'), ('source_rows', [99])]:
        broken = deepcopy(result)
        broken['exploration']['findings']['F-001'][field] = value
        try:
            artifacts.exploration_findings(broken)
        except ValueError as error:
            assert 'F-001' in str(error)
        else:
            raise AssertionError(f'Finding resolution accepted {field}={value}')

    path = root / outputs['records']
    body = path.read_text()
    board = validate_board(body, path)
    ordered = (root / outputs['board']).read_text()
    assert ordered.index('H-001a') < ordered.index('H-002')
    assert '../result.json' in (root / outputs['sales-board']).read_text()
    assert sorted(row['仮説ID'] for row in board['仮説']) == sorted(trace['handoff']['hypothesis_ids'])
    assert all(row['判定条件'] and row['発見ID'] and row['検証状況'] for row in board['仮説'])
    issues = {row['ID']: row for row in board['論点']}
    assert min(board['ワークプラン'], key=lambda row: verification_key(row, issues))['ID'] == trace['handoff']['next']
    for before, after, error_key in [
        ('[F-003](result.json)', '—', 'board_exploration'),
        ('[F-003](result.json)', '[F-099](result.json)', 'board_exploration'),
    ]:
        try:
            validate_board(body.replace(before, after, 1), path)
        except ValueError as error:
            assert error_key in str(error)
        else:
            raise AssertionError('Board accepted incomplete evidence')
    rules = read(root / result['provenance']['rules']['path'])
    assert list(rules) == [f'D{i:02}' for i in range(1, 41)] and all(
        set(row) == {'observation', 'operation', 'comparison'} and all(row.values()) for row in rules.values())
    rounds = trace['rounds']
    known = {'F-001'}
    for record in rounds:
        inputs, outputs = record['input_finding_ids'], set(record['output_finding_ids'])
        assert set(inputs) <= known and not outputs & known and outputs <= set(findings)
        known.update(outputs)
        assert record['decision'] == next_exploration(rules, **{
            key: value for key, value in record.items() if key not in ('input_finding_ids', 'output_finding_ids', 'decision')})
    assert known == set(findings)
    assert [row['decision'].get('rule') for row in rounds] == ['D21', 'D28', None]
    assert rounds[-1]['decision'] == {'action': 'handoff', 'reason': 'complete'}
    assert next_exploration(rules, rounds[0]['candidates'], stagnant=2, limit=3)['rule'] == 'D21'
    assert next_exploration(rules, [], ready=['design'], stagnant=2)['reason'] == 'stagnant'
    assert next_exploration(rules, [], stagnant=3, limit=3)['action'] == 'prepare_handoff'
    assert next_exploration(rules, rounds[0]['candidates'], signal='new_pattern', ready=HANDOFF)['rule'] == 'D21'
    assert {signal: next_exploration(rules, [], signal=signal)['action'] for signal in (
        'measurement_erased', 'question_unformed', 'missing_observation', 'equivalent_can_acquire', 'equivalent'
    )} == {'measurement_erased': 'remeasure', 'question_unformed': 'define_question',
           'missing_observation': 'acquire', 'equivalent_can_acquire': 'acquire', 'equivalent': 'identify'}
    def score(rule, impact, duplication):
        return {'rule': rule, 'impact': impact, 'discrimination': 2, 'feasibility': 3, 'duplication': duplication}
    assert next_exploration(rules, [score('D21', 3, 2), score('D28', 2, 0)], method='score')['rule'] == 'D28'
    print('exploration: saved F-ID resolution, board hand-off, stop rules and decomposition identities passed')


def check_exploration_profile(project):
    with TemporaryDirectory(prefix='ers-exploration-') as directory:
        root = Path(directory)
        copy_profile_inputs(root, project, 'exploration')
        check_exploration(root, run_project(root, profile='exploration'))


def check_analysis_profile(project):
    with TemporaryDirectory(prefix='ers-empirical-') as directory:
        root = Path(directory)
        copy_profile_inputs(root, project, 'empirical-analysis')
        run = run_project(root)
        assert all(stage['status'] == 'executed' for stage in run.values())
        outputs = run['empirical-compute']['outputs']
        saved = read(root / outputs['result'])
        assert saved['models'] == read(root / outputs['fit'])
        d = pd.read_csv(root / outputs['data']).set_index('id')
        check_variables(d, saved['variables'])
        check_descriptive(d, saved['descriptive'], saved['models'])
        check_models(d, saved['models'])
        check_shape(d, saved['shape'])
        check_forecast(saved['forecast'])
        check_figures(root, run, saved)


def main():
    project = read(ROOT / PROJECT)
    # The three profiles run in separate temporary projects, so they run side by side.
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(check_analysis_profile, project), pool.submit(check_store_month),
                pool.submit(check_exploration_profile, project)]
        for job in jobs:
            job.result()
    check_empirical_sources()
    check_prescription_did_clusters()
    print('cluster inference: one-way, crossed, nested, projected covariance, effective counts, rank, leave-out fixed effects and paired resampling passed')
    print('empirical analysis: variables, fitted descriptions, shape, covariance, calendar, vintage forecast, Gallery outputs passed')
    print('empirical workflows: store-month specifications, source index and decision records passed')

if __name__ == '__main__':
    main()
