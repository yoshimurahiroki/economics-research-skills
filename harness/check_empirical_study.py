"""Verify the district study's calculation and publication contracts."""

import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from joblib import load
import numpy as np
import pandas as pd
from shapely.geometry import shape

import research_artifacts as artifacts
import slop
from check_empirical_analysis import PROJECT, ROOT, copy_profile_inputs, read, run_project


TEMPLATES = ROOT / 'skills/econ-data/templates'
sys.path.insert(0, str(TEMPLATES))

from empirical_prediction import features, prediction_panel


def check_prediction(data, result, native_path):
    raw = data
    data = prediction_panel(raw)
    actual = raw.set_index(['district', 'month']).wage
    assert all(row.wage == actual.loc[(row.district, row.month + 2)] for row in data.itertuples())
    contract = result['contract']
    train, test = (data.loc[contract[k]] for k in ('training', 'test'))
    assert not set(train.district) & set(test.district)
    assert train.month.max() + contract['horizon'] <= test.month.min()
    assert all(row['feature_at'] <= row['month'] and row['label_at'] == row['month'] + 2
               for row in contract['availability'])
    for identity, split in contract['alternatives'].items():
        tr, va = (data.loc[split[name]] for name in ('train', 'evaluation'))
        if identity.startswith('group'):
            col = identity.split('_')[-1]
            assert not set(tr[col]) & set(va[col])
        else:
            assert tr.month.max() + 2 <= va.month.min() and set(tr.district) & set(va.district)
    regression = result['regression']
    for name, rows in regression['comparison'].items():
        sq, absolute, asymmetric = [], [], []
        for fold, adopted in zip(rows['folds'], contract['folds']):
            assert fold['training_ids'] == adopted['training'] and fold['evaluation_ids'] == adopted['validation']
            fitted, evaluated = (data.loc[fold[key]] for key in ('training_ids', 'evaluation_ids'))
            assert not set(fitted.district) & set(evaluated.district)
            assert fitted.month.min() >= adopted['window'][0] - adopted['lookback']
            assert fitted.month.max() + 2 <= evaluated.month.min()
            assert not set(fitted.id) & set(test.id)
            if 'impute' in fold['parameters']:
                assert np.isclose(fold['parameters']['impute'][1], np.nanmedian(np.log1p(fitted.capacity)))
                assert fold['parameters']['levels'] == [['local']]
                assert len(fold['parameters']['knots']) == 7 and len(fold['parameters']['pca'][0]) == 2
                assert all('constant' not in col and 'id' not in col for col in fold['feature_names'])
            if name == 'log_hours':
                assert np.isclose(fold['smearing'], np.exp(fold['log_residuals']).mean())
                assert np.allclose([r['prediction'] for r in fold['rows']],
                                   np.exp(fold['log_prediction']) * fold['smearing'])
                assert np.allclose(fold['prediction_interval'],
                    np.exp(np.asarray(fold['log_prediction'])[:, None] + fold['log_error_quantiles']))
            for row in fold['rows']:
                err = data.loc[row['id'], 'wage'] - row['prediction']
                sq.append(err**2)
                absolute.append(abs(err))
                asymmetric.append(max(2*err, -err))
        assert np.isclose(rows['pooled']['rmse'], np.mean(sq)**.5)
        assert np.isclose(rows['pooled']['mae'], np.mean(absolute))
        assert np.isclose(rows['pooled']['asymmetric'], np.mean(asymmetric))
    assert regression['selected'] == min(regression['comparison'],
        key=lambda name: (regression['comparison'][name]['pooled']['rmse'], name))
    assert regression['test']['evaluation_ids'] == contract['test']
    assert len(regression['forest_explanation']['partial_dependence']) == 3
    assert regression['forest_explanation']['permutation_mse_difference'].keys() >= {'hours', 'capacity'}
    assert sum(row['n'] for row in regression['forest_explanation']['district_loss'].values()) == len(contract['folds'][0]['validation'])
    models = load(native_path)
    prep, fit, members = models['regression']
    predicted = fit.predict(prep.transform(features(test, members)))
    if regression['selected'] == 'log_hours':
        predicted = np.exp(predicted) * regression['test']['smearing']
    assert np.allclose([row['prediction'] for row in regression['test']['rows']], predicted)
    classification = result['classification']
    selected = classification['validation'][classification['selected']]['thresholds']
    evaluation = classification['test']
    assert evaluation['decision']['cost'] == evaluation['decision']['fp'] + 3*evaluation['decision']['fn']
    assert evaluation['calibrated_cost_threshold'] == .25
    assert evaluation['threshold'] == min(float(t) for t, v in selected.items()
                                          if v['cost'] == min(r['cost'] for r in selected.values()))
    actual = np.asarray(evaluation['truth'])
    probability = np.asarray(evaluation['probability'])[:, evaluation['class_order'].index(1)]
    assert np.array_equal(probability > evaluation['threshold'], evaluation['decision']['labels'])
    assert np.isclose(np.mean((actual-probability)**2), evaluation['probability_brier'])
    assert sum(row['n'] for row in evaluation['calibration']) == len(actual)
    if len(set(actual)) == 2:
        assert evaluation['roc'][0]['fpr'] == 0 and evaluation['roc'][-1]['tpr'] == 1
    else:
        assert evaluation['roc_auc'] is None and evaluation['roc'] == []
    assert len(evaluation['selected_ids']) <= evaluation['capacity']
    for fold in classification['validation']['balanced_logit']['folds']:
        assert len(fold['estimation_ids']) >= len(fold['training_ids'])
        assert set(fold['estimation_ids']) == set(fold['training_ids'])
    multi = classification['multiclass']
    assert set(multi['by_class']) == {'low', 'middle', 'high'}
    assert sum(row['tp']+row['fn'] for row in multi['by_class'].values()) == len(multi['truth'])


def check_causal(result, root, outputs):
    matching = result['matching']
    score = {row['id']: row['score'] for row in matching['data']}
    assert set(matching['cem']['excluded_ids']) and set(matching['propensity']['pairs'][0]) == {
        'treated', 'control', 'distance', 'weight'}
    for pair in matching['propensity']['pairs']:
        assert np.isclose(pair['distance'], abs(score[pair['treated']]-score[pair['control']]))
        assert pair['distance'] <= matching['propensity']['caliper']
    for design in ('cem', 'propensity'):
        saved = matching[design]
        assert set(saved['weights']) | set(saved['excluded_ids']) == set(score)
        assert saved['balance']['covariates']['prior_wage']['reference_sd'] == matching['unadjusted']['covariates']['prior_wage']['reference_sd']
        for z, group in pd.DataFrame(saved['analysis_input']).groupby('treated'):
            w = group.weight
            assert np.isclose(saved['balance']['weight_summary'][str(z)]['ess'], w.sum()**2 / (w @ w))
        assert np.isclose(saved['balance']['weight_summary']['0']['sum'], saved['balance']['weight_summary']['1']['sum'])
        for row in saved['balance']['covariates'].values():
            assert np.isclose(row['ks_distance'], np.max(np.abs(np.subtract(row['treated']['cdf'], row['control']['cdf']))))
    trial = result['trial']
    assignment = pd.DataFrame(trial['assignment'])
    assert assignment.groupby('stratum').z.sum().tolist() == [2, 2]
    assert sum(row['assigned'] for row in trial['flow']) == sum(row['registry_observed'] for row in trial['flow']) == 8
    assert sum(row['survey_observed'] for row in trial['flow']) == 7
    assert np.isclose(trial['wald'] * trial['first_stage'], trial['itt'])
    assert {r['side'] for r in trial['rd_support']['rows']} == {'left', 'right'}
    panel = result['panel']
    assert len(panel['four_cells']) == 4 and np.isclose(panel['contrast'], panel['regression_contrast'])
    rows = {r['id']: r for r in panel['data']}
    assert sum(row['missing'] for row in panel['calendar']) == 1
    assert '00-03' not in {row['id'] for row in panel['first_differences']}
    for event in panel['support']:
        assert event['month']-event['cohort'] == event['event_time'] and event['reference'] == -1
        assert all(rows[i]['cohort'] == 0 or rows[i]['cohort'] > max(event['month'], event['cohort']-1)
                   for i in event['control_ids'])
    measurement = result['measurement']
    assert next(row for row in measurement['source'] if row['id'] == '06-01')['generated'] is None
    assert set(measurement['measurement_training_ids']).isdisjoint(measurement['measurement_evaluation_ids'])
    assert set(measurement['union']) == set().union(*measurement['selected'].values())
    assert abs(np.mean([r['score'] for r in measurement['scores']])) < 1e-10
    for fold in measurement['crossfit']:
        assert set(fold['training_ids']).isdisjoint(fold['assessment_ids'])
    policy = measurement['policy']
    assert len(policy['treated_ids']) <= policy['capacity']
    values = pd.DataFrame(policy['evaluation'])
    selected = values.id.isin(policy['treated_ids']).astype(int)
    assert np.isclose(((values.policy_y-policy['cost']*values.assigned) * selected.eq(values.assigned)).mean()
                      / policy['assign_probability'], policy['value'])
    synth = result['synthetic_control']
    fit = synth['adopted']
    actual = pd.read_csv(root / outputs['synthetic-panel']).pivot(index='time', columns='unit', values='y')
    weights = {int(u): w for u, w in fit['diagnostics']['donor_weights'].items()}
    assert min(weights.values()) >= -1e-7 and np.isclose(sum(weights.values()), 1)
    gaps = actual[2] - actual[list(weights)] @ list(weights.values())
    assert np.allclose(gaps, [r['gap'] for r in fit['diagnostics']['period_gap']])
    assert np.isclose(np.mean(gaps.iloc[4:8]**2)**.5, fit['diagnostics']['validation_rmspe'])
    assert set(synth['robustness']) == {'leave_one_out', 'placebo'}


def check_spatial(root, data, result, outputs):
    geography = result['geography']
    assert geography['matches']['central'] == {'within': [], 'covered_by': ['01', '02'], 'intersects': ['01', '02']}
    assert geography['matches']['east_outside']['intersects'] == []
    assert geography['shape_repair']['repaired_valid'] and not geography['shape_repair']['original_valid']
    assert shape(geography['coverage_geometry']).is_valid
    assert geography['inside_only_area_m2'] < geography['coverage_area_m2'] < geography['clipped_area_before_union_m2']
    districts = geography['districts']
    assert np.isclose(geography['coverage_area_m2'], sum(r['covered_area_m2'] for r in districts), rtol=5e-6)
    assert np.isclose(geography['population_coverage'],
                      sum(r['population']*r['covered_area_m2']/r['area_m2'] for r in districts) / 400.)
    partitions = result['partitions']
    d = data.loc[data.month.le(7)]
    assert partitions['n'] == len(d)
    assert np.isclose(partitions['mean'], d.wage.mean()) and np.isclose(partitions['variance'], d.wage.var(ddof=0))
    assert np.allclose(partitions['quantiles'], d.wage.quantile([.05, .5, .95]))
    assert partitions['partitions']['period-02']['n'] == 0
    assert len({tuple(p['random_stream']['spawn_key']) for p in partitions['partitions'].values()}) == 3
    for part, record in partitions['partitions'].items():
        assert hashlib.sha256((root / outputs[part]).read_bytes()).hexdigest() == record['sha256']
        assert pd.read_parquet(root / outputs[part]).id.tolist() == record['ids']
    assert next(row['previous'] for row in partitions['lag'] if row['id'] == '01-02') == data.loc['01-01','wage']
    saved = result['query']
    qualified = data.capacity.ge(20) & data.month.ne(3)
    assert next(r for r in saved['rows'] if r['month'] == 3)['high_share'] is None
    for row in saved['rows']:
        observations = d.loc[d.month.eq(row['month'])]
        left = observations.loc[qualified.reindex(observations.index)]
        assert row['n_rows'] == len(observations) and row['n_score'] == len(left)
        assert row['n_districts'] == observations.district.nunique()
        assert row['high_count'] == left.capacity.ge(34).sum()
        assert np.isclose(row['high_share'], left.capacity.ge(34).mean()) if len(left) else row['high_share'] is None
    assert saved['pilot'] == saved['rows'][:2]
    assert saved['execution']['joins'][0]['unmatched_rows'] == int((~qualified).sum())
    timing = read(root / outputs['timing'])
    assert set(timing) == {'prepare', 'execute_and_collect'} and all(value > 0 for value in timing.values())


def check_publication(root, original):
    result = read(root / original['study-results']['outputs']['result'])
    for ref in result['source_files'].values():
        assert hashlib.sha256((root / ref['path']).read_bytes()).hexdigest() == ref['sha256']
    _, gallery = artifacts.gallery_registry(root, original['study-coordinates']['outputs']['gallery'])
    exhibits = original['study-exhibits']['outputs']
    body = (root / exhibits['findings']).read_text()
    trace = read(root / exhibits['trace'])
    assert artifacts.scalar_trace_binding(root, trace, body)
    estimate = result['statistics']['training_coefficient']['value']
    table = artifacts.gallery_regression_comparison([gallery['items']['district-wage-table']])['presentation']
    assert any(c['field'] == 'estimate' and c['base_value'] == estimate and c['displayed_value'] == f'{estimate:.2f}'
               for c in table['source_cells'])
    assert f'{estimate:.2f}'.replace('-', '−') in body
    coefficient = gallery['items']['district-wage-effects']['coordinate_table']
    assert any(row.get('y') == estimate for row in coefficient['rows'])
    definitions = result['contracts']['variable_design']
    regression = result['displays']['district-wage-table']
    assert {row['unit'] for row in regression['rows']} == {definitions['wage']['measurement']['unit_ja']}
    assert regression['display']['term_labels']['program'] == definitions['program']['measurement']['label_ja']
    assert result['sample']['adjusted']['reference']['program'] == definitions['program']['measurement']['reference']
    geo = gallery['items']['district-station-coverage']['coordinate_table']
    assert geo['audit']['boundary_version'] == 'synthetic-2024-v1'
    assert geo['audit']['crs'] == 'EPSG:4326' and geo['audit']['period'] == 2024
    assert geo['audit']['breaks'] == [0, .25, .5, .75, 1] and geo['audit']['closure'] == 'left-last-closed'
    for row in geo['rows']:
        assert len(row['source_rows']) == 1 and row['denominator'] > 0
        assert np.isclose(row['value'], row['numerator'] / row['denominator'])
    calibration = gallery['items']['district-prediction-calibration']['coordinate_table']
    saved_calibration = result['displays']['district-prediction-calibration']
    assert calibration['audit']['calibration_bins'] == saved_calibration['metadata']['calibration_bins']
    evaluated = [row for row in saved_calibration['rows'] if 'n' in row]
    assert sum(row['n'] for row in evaluated) == saved_calibration['metadata']['n']
    assert all(row['x_low'] <= row['x'] <= row['x_high'] for row in evaluated)
    event = gallery['items']['district-cohort-event']['coordinate_table']
    assert event['audit']['aggregation_weights'] == {'5': 1}
    assert all(row['cohort_weight'] == 1 and set(row['control_units']) <= {0, 2, 4, 6}
               for row in event['audit']['cohort_contributions'])
    at_adoption, = [row for row in event['rows'] if row['mark'] == 'point' and row['x'] == 0]
    assert np.isclose(at_adoption['y'], result['statistics']['did_contrast']['value'])
    assert all(row.get('x') != -1 for row in event['rows'] if row['mark'] in ('point', 'interval'))
    assert result['sample']['common_baseline']['ids'] == result['sample']['adjusted']['ids']
    assert len(result['sample']['adjusted']['excluded']) == 3
    theme = root / PROJECT.with_name('empirical-study-display.json')
    settings = read(theme)
    settings['district-wage-effects'] = {'x_label': '研修と利用枠'}
    theme.write_text(json.dumps(settings, ensure_ascii=False))
    updated = run_project(root, profile='district-study')
    assert all(r['status'] == ('executed' if name == 'study-exhibits' else 'reused') for name, r in updated.items())
    after = updated['study-exhibits']['outputs']
    for key in ('district-wage-effects-svg', 'district-wage-effects-coordinates', 'findings'):
        assert ((root / exhibits[key]).read_bytes() == (root / after[key]).read_bytes()) == (key != 'district-wage-effects-svg')
    for identity in ('district-station-coverage', 'district-prediction-calibration', 'district-cohort-event'):
        key = identity + '-coordinates'
        assert read(root / exhibits[key]) == read(root / after[key]) == gallery['items'][identity]['coordinate_table']
        assert (root / exhibits[identity + '-pdf']).read_bytes().startswith(b'%PDF')
    policy = slop.dictionary()
    source = root / exhibits['findings']
    hits = [(rule['id'], match.group(rule.get('group', 0))) for rule, match in
            slop.prose_matches(source.read_text(), policy, action='flag')]
    assert not hits, (source, hits)


def main():
    project = read(ROOT / PROJECT)
    with TemporaryDirectory(prefix='ers-district-study-') as directory:
        root = Path(directory)
        copy_profile_inputs(root, project, 'district-study')
        run = run_project(root, profile='district-study')
        assert all(stage['status'] == 'executed' for stage in run.values())
        data = pd.read_csv(root / run['empirical-compute']['outputs']['data']).set_index('id', drop=False)
        p, c, s = (run[f'study-{stage}']['outputs'] for stage in ('prediction', 'causal', 'spatial'))
        check_prediction(data, read(root / p['result']), root / p['fitted-models'])
        check_causal(read(root / c['result']), root, c)
        check_spatial(root, data, read(root / s['result']), s)
        check_publication(root, run)
    print('district study: fixed prediction folds, causal support, spatial and SQL totals, publication reuse passed')


if __name__ == '__main__':
    main()
