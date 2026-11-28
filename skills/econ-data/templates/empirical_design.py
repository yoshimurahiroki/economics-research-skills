"""Design records for synthetic district experiments and policy adoption."""

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from sklearn.linear_model import Lasso, LinearRegression, LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


SEED = 1709
BALANCE_FIELDS = ['prior_wage', 'prior_hours', 'prior_placement', 'prior_hours_squared']
# Design parameters. A study in another field states its own pre-period, strata, bands, caliper and cohorts.
MATCH = {'baseline_before': 4, 'stratum_size': 4, 'breaks': [3, 6], 'bands': ['low', 'middle', 'high'],
         'caliper': .35, 'neighbors': 2}
TRIAL = {'baseline_period': 0, 'stratum_size': 4, 'assigned_per_stratum': 2}
COHORTS = {0: 0, 1: 5, 2: 0, 3: 7, 4: 0, 5: 5, 6: 0, 7: 7}


def balance(d, weights):
    diagnostics, distributions = {}, []
    for name in BALANCE_FIELDS:
        values = np.sort(d[name].unique())
        groups = []
        for z in (1, 0):
            group = d.loc[d.treated.eq(z)]
            use = group.id.map(weights).fillna(0).gt(0)
            y = group.loc[use, name].to_numpy()
            w = group.loc[use, 'id'].map(weights).to_numpy()
            mean = np.average(y, weights=w)
            cdf = [float(w[y <= v].sum() / w.sum()) for v in values]
            quantiles = [float(values[np.searchsorted(cdf, q)]) for q in (.25, .5, .75)]
            groups.append({'mean': float(mean), 'sd': float(np.sqrt(np.average((y - mean)**2, weights=w))),
                           'quantiles': quantiles, 'cdf': cdf, 'min': float(y.min()), 'max': float(y.max())})
        treated, control = groups
        scale = float(d.loc[d.treated.eq(1), name].std(ddof=0))
        difference = treated['mean'] - control['mean']
        diagnostics[name] = {'treated': treated, 'control': control, 'reference_sd': scale,
            'smd': difference / scale if scale > 0 else None,
            'variance_ratio': (treated['sd'] / control['sd'])**2 if control['sd'] > 0 else None,
            'ks_distance': float(np.max(np.abs(np.subtract(treated['cdf'], control['cdf']))))}
        distributions.extend({'field': name, 'x': float(value), 'treated': t, 'control': c}
                             for value, t, c in zip(values, treated['cdf'], control['cdf']))
    weight_summary = {}
    for z in (1, 0):
        positive = np.array([weights.get(identity, 0.) for identity in d.loc[d.treated.eq(z), 'id']])
        weight_summary[str(z)] = {'n': int((positive > 0).sum()), 'max': float(positive.max()),
            'sum': float(positive.sum()), 'ess': float(positive.sum()**2 / (positive @ positive))}
    return {'covariates': diagnostics, 'distributions': distributions, 'weight_summary': weight_summary}


def match(d, parameters=MATCH):
    annual = d.loc[d.month < parameters['baseline_before']].copy()
    annual = annual.rename(columns={'wage': 'prior_wage', 'x': 'prior_hours', 'placed': 'prior_placement'})
    annual = annual.assign(treated=annual.program, region=annual.district // parameters['stratum_size'],
                           prior_hours_squared=annual.prior_hours**2)
    annual['cem'] = pd.cut(annual.prior_hours, [-np.inf, *parameters['breaks'], np.inf], right=False, labels=parameters['bands'])
    propensity_model = make_pipeline(StandardScaler(), LogisticRegression())
    propensity_model.fit(annual[BALANCE_FIELDS], annual.treated)
    annual['score'] = propensity_model.predict_proba(annual[BALANCE_FIELDS])[:, 1]
    support = []
    cem_weights = {}
    for (region, band), group in annual.groupby(['region', 'cem'], observed=True):
        treated, control = group.loc[group.treated.eq(1)], group.loc[group.treated.eq(0)]
        retained = not treated.empty and not control.empty
        support.append({'region': int(region), 'band': band, 'treated_ids': treated.id.tolist(),
                        'control_ids': control.id.tolist(), 'retained': retained})
        if retained:
            cem_weights.update(dict.fromkeys(treated.id, 1.))
            cem_weights.update(dict.fromkeys(control.id, len(treated) / len(control)))
    neighbors, weights = [], {}
    caliper, k = parameters['caliper'], parameters['neighbors']
    for row in annual.loc[annual.treated.eq(1)].itertuples():
        controls = annual.loc[annual.region.eq(row.region) & annual.treated.eq(0)].copy()
        controls['distance'] = (controls.score - row.score).abs()
        selected = controls.loc[controls.distance <= caliper].reset_index(drop=True).sort_values(
            ['distance', 'id']).head(k)
        if selected.empty:
            continue
        weights[row.id] = 1.
        for partner in selected.itertuples():
            weight = 1 / len(selected)
            weights[partner.id] = weights.get(partner.id, 0.) + weight
            neighbors.append({'treated': row.id, 'control': partner.id, 'distance': partner.distance, 'weight': weight})

    def design(weights):
        excluded = sorted(set(annual.id) - weights.keys())
        return {'weights': weights, 'excluded_ids': excluded,
                'estimand': 'ATT among retained treated district-months',
                'analysis_input': [{'id': row.id, 'district': int(row.district), 'treated': int(row.treated),
                                    'weight': weights[row.id]} for row in annual.itertuples() if row.id in weights],
                'balance': balance(annual, weights)}

    return {'data': annual[['id', 'region', 'treated', 'score', *BALANCE_FIELDS]].to_dict('records'),
            'unadjusted': balance(annual, dict.fromkeys(annual.id, 1.)),
            'cem': {**design(cem_weights), 'strata': support, 'breaks': parameters['breaks'], 'right_closed': False},
            'propensity': {**design(weights), 'pairs': neighbors, 'caliper': caliper, 'neighbors': k,
                           'replacement': True, 'tie_break': 'distance, then control ID'}}


def trial(d, design=TRIAL):
    roster = d.loc[d.month.eq(design['baseline_period']), ['district', 'wage']].sort_values('district').reset_index(drop=True)
    roster = roster.rename(columns={'wage': 'baseline'})
    roster['stratum'] = roster.district // design['stratum_size']
    rng = np.random.default_rng(SEED)
    assigned = [int(district) for _, group in roster.groupby('stratum') for district in rng.permutation(group.district)[:design['assigned_per_stratum']]]
    assignment = roster[['district', 'stratum']].assign(z=roster.district.isin(assigned).astype(int))
    receipt = assignment[['district']].assign(received=assignment.z * (assignment.district % 3 != 0))
    exposure = receipt[['district']].assign(neighbor_received=receipt.received.shift(1, fill_value=0),)
    complete = roster.merge(assignment, on=['district', 'stratum'], validate='one_to_one').merge(
        receipt, on='district', validate='one_to_one').merge(exposure, on='district', validate='one_to_one')
    tracking = complete[['district', 'baseline']].assign(y=complete.baseline + 2*complete.received + .1*complete.district,
        survey_observed=complete.district.ne(2)).drop(columns='baseline')
    complete = complete.merge(tracking, on='district', validate='one_to_one')
    means = complete.groupby('z')[['baseline', 'y', 'received', 'neighbor_received', 'survey_observed']].mean()
    itt = float(means.y.diff().iloc[-1])
    first_stage = float(means.received.diff().iloc[-1])
    fitted = smf.ols('y ~ z + C(stratum)', complete).fit(cov_type='HC2')
    flow = [{'z': int(z), 'assigned': len(g), 'received': int(g.received.sum()),
             'registry_observed': int(g.y.notna().sum()), 'survey_observed': int(g.survey_observed.sum())}
             for z, g in complete.groupby('z')]
    rd = pd.DataFrame({'running': np.arange(-4., 5.)})
    rd['outcome'] = 20 + rd.running * .5 + 2 * rd.running.ge(0)
    rd['baseline'] = 17 + rd.running * .1
    rd['receipt'] = np.where(rd.running.ge(0), .75, .25)
    rd = rd.loc[rd.running.abs().le(3)].copy()
    rd['side'] = np.where(rd.running.lt(0), 'left', 'right')
    return {'seed': SEED, 'assignment_unit': 'district', 'assignment': assignment.to_dict('records'),
            'receipt': receipt.to_dict('records'), 'exposure': exposure.to_dict('records'),
            'tracking': tracking.to_dict('records'), 'flow': flow, 'itt': itt,
            'adjusted_itt': float(fitted.params.z), 'adjusted_se': float(fitted.bse.z),
            'means': means.reset_index().to_dict('records'),
            'first_stage': first_stage, 'wald': itt / first_stage,
            'rd_support': {'cutoff': 0, 'bandwidth': 3, 'rows': rd.to_dict('records')}}


def panel(d, cohorts=COHORTS):
    d = d.assign(cohort=d.district.map(cohorts))
    d['event_time'] = d.month.sub(d.cohort).where(d.cohort.gt(0))
    d['announcement'] = d.cohort.sub(1).where(d.cohort.gt(0))
    d['exposed'] = d.cohort.gt(0) & d.month.ge(d.cohort)
    d['y'] = 20 + d.district + .4*d.month + 2*d.exposed + .1*d.x

    reference = 4
    comparison = d.loc[d.cohort.isin([0, 5])]
    coefficient_name = 'treated_cohort:post'

    def compare_period(month):
        pair = comparison.loc[comparison.month.isin([reference, month])].copy()
        pair['treated_cohort'] = pair.cohort.eq(5).astype(int)
        pair['post'] = pair.month.eq(month).astype(int)
        pair = pair.loc[pair.groupby('district').district.transform('size').eq(2)]
        fit = smf.ols('y ~ treated_cohort * post', pair).fit(cov_type='cluster', cov_kwds={'groups': pair.district})
        return pair, fit

    wave, check_fit = compare_period(5)
    cells = wave.groupby(['treated_cohort', 'post']).agg(mean=('y', 'mean'), n=('y', 'size'),
                                                         units=('district', 'nunique'))
    contrast = float(cells.loc[(1, 1), 'mean'] - cells.loc[(1, 0), 'mean']
                     - cells.loc[(0, 1), 'mean'] + cells.loc[(0, 0), 'mean'])
    event_rows = []
    for month in sorted(comparison.month.unique()):
        if month == reference:
            event_rows.append({'event_time': -1, 'role': 'reference', 'estimate': None, 'lower': None, 'upper': None})
            continue
        pair, fit = (wave, check_fit) if month == 5 else compare_period(month)
        ci = fit.conf_int().loc[coefficient_name]
        event_rows.append({'event_time': int(month) - 5, 'estimate': float(fit.params[coefficient_name]),
            'lower': float(ci.iloc[0]), 'upper': float(ci.iloc[1]), 'cohort': 5, 'cohort_weight': 1,
            'control_units': sorted(pair.loc[pair.cohort.eq(0), 'district'].unique().tolist()),
            'treated_units': sorted(pair.loc[pair.cohort.eq(5), 'district'].unique().tolist())})
    support = []
    for cohort, event in d.loc[d.cohort.gt(0)].groupby(['cohort', 'month']):
        g, t = map(int, cohort)
        reference, period = g - 1, t - g
        treated = set(d.loc[d.cohort.eq(g) & d.month.eq(reference), 'district']) & set(event.district)
        eligible = d.cohort.eq(0) | (d.cohort.gt(max(t, reference)) & d.cohort.ne(g))
        controls = d.loc[eligible & d.month.isin([reference, t])]
        common = sorted(set(controls.loc[controls.month.eq(reference), 'district'])
                        & set(controls.loc[controls.month.eq(t), 'district']))
        support.append({'cohort': g, 'month': t, 'event_time': period, 'reference': -1,
            'treated_units': sorted(treated), 'control_units': common,
            'treated_ids': event.loc[event.district.isin(treated), 'id'].tolist(),
            'control_ids': controls.loc[controls.district.isin(common), 'id'].tolist(),
            'status': 'supported' if treated and common else 'zero_support'})
    ordered = d.sort_values(['district', 'month'])
    grouped = ordered.groupby('district')
    y_lag = grouped.y.shift().where(grouped.month.diff().eq(1))
    within = ordered.x - grouped.x.transform('mean')
    periods = grouped.month.agg(['min', 'max', 'size'])
    periods['missing'] = periods['max'] - periods['min'] + 1 - periods['size']
    fe = smf.ols('y ~ exposed + C(district) + C(month)', d).fit(cov_type='cluster', cov_kwds={'groups': d.district})
    coefficient = fe.params['exposed[T.True]']
    roles = {'exposed': {'role': 'treatment', 'clock': 'implementation month'},
             'y': {'role': 'outcome', 'clock': 'district-month close'},
             'x': {'role': 'pre-period slope diagnostic', 'selected': False},
             'district': {'role': 'assignment_cluster', 'clock': 'roster'}}
    return {'data': d[['id', 'district', 'month', 'cohort', 'announcement', 'exposed', 'y', 'event_time']]
                   .astype(object).where(pd.notna(d), None).to_dict('records'),
            'four_cells': cells.reset_index().to_dict('records'), 'contrast': contrast,
            'regression_contrast': float(check_fit.params[coefficient_name]),
            'regression_se': float(check_fit.bse[coefficient_name]),
            'event': {'rows': event_rows, 'metadata': {
                'reference_event_time': -1, 'treatment_event_time': 0, 'confidence_level': .95,
                'interval_type': 'Pointwise district-clustered interval',
                'control_group': 'never-treated districts observed in both comparison months',
                'aggregation_weights': {'5': 1}}},
            'support': support, 'calendar': periods.reset_index().to_dict('records'),
            'within_sd': float(within.std(ddof=0)),
            'between_sd': float(grouped.x.mean().std(ddof=0)),
            'first_differences': [{'id': identity, 'y_lag': float(lag), 'change': float(y-lag)}
                                  for identity, y, lag in zip(ordered.id, ordered.y, y_lag) if pd.notna(lag)],
            'fixed_effects': {'estimate': float(coefficient), 'clusters': int(d.district.nunique()),
                              'se': float(fe.bse['exposed[T.True]'])},
            'estimand_and_controls': {'estimand': 'ATT for cohort 5 in its adoption month',
                'comparison': 'never-treated districts observed in both months 4 and 5', 'roles': roles},
            'did_options': {'entity': 'district', 'time': 'month', 'cohort': 'cohort',
                            'control_group': 'notyettreated', 'anticipation': 0, 'base_period': 'universal'}}


def measurement(d):
    d = d.copy()
    d['text'] = d.x.map(lambda x: f'Scheduled sessions {x}; status verified')
    d.loc['06-01', 'text'] = 'Scan damaged'
    d['image_id'] = d.id + '.png'
    x = d.text.str.extract(r'sessions (\d+)', expand=False).astype(float)
    d['generated'] = x * .9 + .15*d.district
    d['truth'] = d.x
    verify = d.loc[d.district.ge(4)].sort_values(['district', 'month']).copy()
    verify['level_error'] = verify.generated - verify.truth
    difference = verify.groupby('district')[['generated', 'truth']].diff()
    verify['change_error'] = difference.generated - difference.truth
    error = verify.groupby('district').agg(n_level=('level_error', 'count'), n_change=('change_error', 'count'),
        level_mae=('level_error', lambda s: s.abs().mean()), change_mae=('change_error', lambda s: s.abs().mean()))
    by_month = verify.groupby('month').level_error.agg(['count', 'mean']).reset_index()
    d['hours_squared'] = d.x**2
    allowed = ['x', 'hours_squared', 'prior']
    tr, ev = d.loc[d.district.lt(4)], d.loc[d.district.ge(4)]
    chosen = {}
    for target in ('wage', 'program'):
        lasso = make_pipeline(StandardScaler(), Lasso(alpha=.07)).fit(tr[allowed], tr[target])
        chosen[target] = [name for name, b in zip(allowed, lasso[-1].coef_) if b != 0]
    crossfit = []
    for train, assess in ((tr, ev), (ev, tr)):
        nuisance = {y: LinearRegression().fit(train[allowed], train[y]).predict(assess[allowed])
                    for y in ('wage', 'program')}
        residual_y, residual_d = (assess[y].to_numpy() - nuisance[y] for y in ('wage', 'program'))
        crossfit.append({'training_ids': train.id.tolist(), 'assessment_ids': assess.id.tolist(),
                         'outcome_residual': residual_y.tolist(), 'treatment_residual': residual_d.tolist()})
    ey = np.concatenate([f['outcome_residual'] for f in crossfit])
    ed = np.concatenate([f['treatment_residual'] for f in crossfit])
    theta = float((ey @ ed) / (ed @ ed))
    high = np.where(tr.x.ge(5), 'high', 'low')
    training = tr.assign(hours_group=high)
    group_means = training.groupby(['hours_group', 'program']).wage.mean().unstack()
    # The policy fixture uses a separate Bernoulli evaluation sample.
    rng = np.random.default_rng(SEED)
    holdout = ev.assign(assigned=rng.binomial(1, .5, len(ev)), hours_group=np.where(ev.x.ge(5), 'high', 'low'))
    holdout['policy_y'] = 20 + holdout.x * .2 + holdout.assigned * np.where(holdout.x.ge(5), 3., .5)
    cost, capacity = 1.5, 8
    gain = (group_means[1] - group_means[0] - cost).reindex(holdout.hours_group)
    ranked = sorted(zip(holdout.id, gain), key=lambda row: (-row[1], row[0]))
    treated = [identity for identity, value in ranked[:capacity] if value > 0]
    selected = holdout.id.isin(treated).astype(int)
    amount = (holdout.policy_y - cost * holdout.assigned) * holdout.assigned.eq(selected) / .5
    baseline = holdout.policy_y * holdout.assigned.eq(0) / .5
    scores = [{'id': identity, 'y_residual': float(y), 'd_residual': float(z), 'score': float(z*(y-theta*z))}
              for identity, y, z in zip([i for f in crossfit for i in f['assessment_ids']], ey, ed)]
    return {'model_version': 'sessions-extractor-v1', 'source': d[['id', 'image_id', 'text', 'truth', 'generated']]
                       .astype(object).where(pd.notna(d), None).to_dict('records'),
            'measurement_training_ids': tr.id.tolist(), 'measurement_evaluation_ids': ev.id.tolist(),
            'by_district': error.reset_index().to_dict('records'), 'by_month': by_month.to_dict('records'),
            'covariates': allowed, 'selected': chosen, 'union': sorted(set().union(*chosen.values())),
            'crossfit': crossfit, 'learner': 'LinearRegression', 'cluster': 'district',
            'theta': theta, 'scores': scores,
            'policy': {'capacity': capacity, 'cost': cost, 'treated_ids': treated,
                       'training_ids': tr.id.tolist(), 'evaluation_ids': ev.id.tolist(),
                       'rule_gain_by_group': (group_means[1] - group_means[0] - cost).to_dict(),
                       'assign_probability': .5, 'value': float(amount.mean()), 'baseline_value': float(baseline.mean()),
                       'evaluation': holdout[['id', 'assigned', 'policy_y']].to_dict('records')}}


def synthetic(output):
    from research_causal import run

    frame = pd.DataFrame([(unit, time, 20+time*.3 + (unit-1.5)*(1+time*.06) + .2*np.sin(time+unit)
                          + 2*(unit == 2 and time >= 8))
                          for unit in range(5) for time in range(12)], columns=['unit', 'time', 'y'])
    frame['id'] = [f'{u}-{t}' for u, t in zip(frame.unit, frame.time)]
    source = output / 'synthetic-control-panel.csv'

    def fit(target, donors, path):
        specification = {'method': 'synthetic_control', 'data': path.name, 'id': 'id', 'outcome': 'y',
            'regressors': ['time'], 'endogenous': [], 'instruments': [],
            'options': {'entity': 'unit', 'time': 'time', 'treated': str(target), 'training_end': 3, 'pre_end': 7},
            'inference': {'type': 'synthetic_holdout'}, 'population': 'Synthetic districts',
            'period': 'Months 0 through 11', 'unit': '2020 yen', 'estimand': 'Post-minus-holdout gap',
            'identification': 'Comparable pre-period paths and unexposed donors', 'assignment': 'District adoption in month 8'}
        frame.loc[frame.unit.isin([target, *donors])].to_csv(path, index=False)
        spec_path = path.with_suffix('.json')
        from research_data import write_json
        write_json(spec_path, specification)
        return run(specification, spec_path)

    donors = [0, 1, 3, 4]
    adopted = fit(2, donors, source)
    adopted['provenance']['data_path'] = source.name
    adopted['provenance']['spec_path'] = source.with_suffix('.json').name
    robustness = {}
    for operation in ('leave_one_out', 'placebo'):
        for donor in donors:
            candidate = [unit for unit in donors if unit != donor]
            target = 2 if operation == 'leave_one_out' else donor
            sensitivity_path = output / f'synthetic-{operation}-{donor}.csv'
            robustness.setdefault(operation, {})[str(donor)] = fit(target, candidate, sensitivity_path)['diagnostics']
            sensitivity_path.unlink()
            sensitivity_path.with_suffix('.json').unlink()
    return {'adopted': adopted, 'robustness': robustness}
