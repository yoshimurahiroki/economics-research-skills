"""Run empirical-study producers and project their saved results into exhibits."""

import argparse
import json
from pathlib import Path
import sys

import pandas as pd

from empirical_analysis import coordinates, figure
from research_data import digest, write_json


# Result-to-exhibit contract. A study in another field replaces this mapping: the saved result key, the model
# labels, the focal estimate, and each scalar as (name, source, path into that source, unit).
# A unit is a literal or ('from', source, key).
STUDY = {
    'result_id': 'district-study-v1',
    'models': {'baseline': '全標本 OLS', 'common_baseline': '共通標本 OLS', 'adjusted': '共通標本 調整OLS'},
    'focal': {'model': '共通標本 調整OLS', 'term': 'program'},
    'population': '合成地区',
    'scalars': [
        ('training_coefficient', 'focal', ('estimate',), ('from', 'focal', 'unit')),
        ('training_ci_lower', 'focal', ('ci_low',), ('from', 'focal', 'unit')),
        ('training_ci_upper', 'focal', ('ci_high',), ('from', 'focal', 'unit')),
        ('sample_size', 'focal', ('n',), '地区月'),
        ('population_coverage', 'spatial', ('population_coverage',), '割合'),
        ('prediction_rmse', 'prediction', ('regression', 'test', 'metrics', 'rmse'), '2020年円'),
        ('did_contrast', 'causal', ('panel', 'contrast'), '2020年円'),
    ],
    'formats': {'sample_size': {'format': '.0f'}, 'population_coverage': {'scale': 100}},
}
RESULT_ID = STUDY['result_id']


def load(path):
    return json.loads(path.read_bytes())


def sample(path):
    data = pd.read_csv(path, dtype={'id': str}).sort_values('id')
    if data.id.duplicated().any() or data.id.isna().any():
        raise ValueError('Empirical study requires unique district-month IDs')
    return data.set_index('id', drop=False)


def result_rows(models, data, definitions, labels=STUDY['models']):
    outcome = definitions['wage']['measurement']
    reference = definitions['program']['measurement']['reference']
    output, manifest = [], {}
    for key, label in labels.items():
        fit = models['fits'][key]
        ids = fit['ids']
        retained = data.loc[ids]
        exclusions = sorted(set(data.id) - set(ids))
        manifest[key] = {'ids': ids, 'excluded': [{'id': identity, 'reason': '利用枠の欠測'} for identity in exclusions],
                         'formula': fit['formula'], 'covariance': fit['covariance'],
                         'reference': {'program': reference}, 'n': fit['n']}
        for term, estimate, se, interval, p in zip(fit['terms'], fit['beta'], fit['se'], fit['intervals'], fit['pvalues']):
            output.append({'term': term, 'model': label, 'outcome': outcome['label_ja'],
                'estimate': estimate, 'se': se, 'ci_low': interval[0], 'ci_high': interval[1],
                'p_value': p, 'unit': outcome['unit_ja'], 'n': fit['n'], 'n_units': int(retained.district.nunique()),
                'n_clusters': 0, 'outcome_mean': float(retained.wage.mean()),
                'sample': '合成地区月' if not exclusions else '利用枠観測地区月',
                'sample_policy': '全有効行' if not exclusions else f'{len(exclusions)}行で利用枠欠測',
                'fixed_effects': '定数項', 'controls': '研修時間・研修群' + ('・利用枠' if key == 'adjusted' else ''),
                'weights': '地区月等重み', 'estimator': 'OLS', 'covariance_type': fit['cov_type'],
                'specification': key, 'cluster': '観測単位', 'period': '2024年'})
    return output, manifest


def scalar_values(study, sources):
    """Resolve the study's scalar table against the named result sources."""
    def walk(value, path):
        for key in path:
            value = value[key]
        return value
    scalars = {}
    for name, source, path, unit in study['scalars']:
        if isinstance(unit, tuple):
            unit = sources[unit[1]][unit[2]]
        scalars[name] = {'value': walk(sources[source], path), 'unit': unit}
    return scalars


def displays(empirical, prediction, causal, spatial, data, sources, study=STUDY):
    definitions = empirical['variables']['definitions']
    estimates, model_samples = result_rows(empirical['models'], data, definitions, study['models'])
    labels = {'Intercept': '定数項', **{name: definitions[name]['measurement']['label_ja']
                                    for name in ('x', 'program', 'capacity')}}
    selected = next(row for row in estimates
                    if row['model'] == study['focal']['model'] and row['term'] == study['focal']['term'])
    matching = causal['matching']
    spatial_values = spatial['geography']
    synth = causal['synthetic_control']['adopted']
    reg = {'figure_id': 'district-wage-table', 'kind': 'regression', 'title': '研修と時給の回帰',
           'rows': estimates, 'metadata': {'unit': selected['unit'], 'confidence_level': .95},
           'display': {'model_column': 'model', 'term_labels': labels, 'digits': 2, 'show_ci': True,
               'formats': {'outcome_mean': '.2f', 'p_value': '.4f'},
               'statistic_rows': [{'field': key, 'label': label} for key, label in {
                   'sample': '標本', 'sample_policy': '標本の採用規則', 'estimator': '推定法', 'fixed_effects': '固定効果',
                   'controls': '統制変数', 'weights': '重み', 'covariance_type': '標準誤差方式', 'cluster': '推測単位',
                   'n': '観測数', 'n_units': '地区数', 'n_clusters': 'クラスタ数', 'outcome_mean': '時給平均',
                   'specification': '仕様ID'}.items()]}}
    point_rows = [{'term': row['term'], 'estimate': row['estimate'], 'lower': row['ci_low'], 'upper': row['ci_high']}
                  for row in estimates if row['model'] == selected['model'] and row['term'] != 'Intercept']
    coefficient = figure('district-wage-effects', 'coefficient', point_rows, '変数', selected['outcome'],
                         confidence_level=.95, interval_type='Pointwise HC3 interval',
                         sample=selected['sample'], weight=selected['weights'], n=selected['n'])
    coefficient['display']['term_labels'] = labels
    balance_plot = figure('district-match-balance', 'step',
        [{'x': row['x'], 'series': f'{label} {group}', 'value': row[group]}
         for design, label in [('unadjusted', '調整前'), ('cem', 'CEM'), ('propensity', '傾向スコア')]
         for row in (matching[design] if design == 'unadjusted' else matching[design]['balance'])['distributions']
         if row['field'] == 'prior_wage'
         for group in ('treated', 'control')], '事前時給（2020年円）', '累積割合',
                         sample='処置前の合成地区月')
    time_plot = figure('district-synthetic-path', 'line',
        [{'period': int(row['time']), 'series': row['component'], 'value': row['estimate']}
         for row in synth['display']['rows']]
        + [{'period': int(row['time']), 'series': 'gap', 'value': row['estimate']}
           for row in synth['displays']['scm_gap']['rows']], '月', '時給（2020年円）',
        period_step=1, sample='合成地区パネル')
    coverage = figure('district-station-coverage', 'geo', [
        {'region': row['region'], 'value': row['coverage_share'], 'denominator': row['area_m2'],
         'numerator': row['covered_area_m2']}
        for row in spatial_values['districts']], '経度', '緯度', unit='面積割合',
        period=spatial_values['population_year'], denominator_unit=spatial_values['area_unit'],
        breaks=[0, .25, .5, .75, 1])
    coverage['boundary'] = spatial_values['boundary']
    coverage['display']['color_label'] = '面積割合'
    classification = prediction['classification']['test']
    calibration = figure('district-prediction-calibration', 'curve', [
        {**row, 'x': row['predicted'], 'value': row['observed'], 'series': '最終評価'}
        for row in classification['calibration']]
        + [{'x': value, 'value': value, 'series': '予測と実測が一致'} for value in (0, 1)],
        '平均予測確率', '実測の採用率', n=len(classification['evaluation_ids']),
        sample='評価対象地区の将来月', calibration_bins=classification['calibration_bins'])
    event = causal['panel']['event']
    event_plot = figure('district-cohort-event', 'event_study',
        [{key: value for key, value in row.items() if key not in ('control_units', 'treated_units')}
         for row in event['rows']], '制度施行からの月数', '時給の変化（2020年円）', **event['metadata'],
        cohort_contributions=[{key: row[key] for key in ('event_time', 'treated_units', 'control_units', 'cohort_weight')}
                              for row in event['rows'] if 'cohort' in row])
    scalars = scalar_values(study, {'focal': selected, 'spatial': spatial_values,
                                    'prediction': prediction, 'causal': causal})
    return {'result_id': study['result_id'], 'source_files': sources, 'sample': model_samples,
            'contracts': {'variable_design': empirical['variables']['definitions'],
                'shape': {key: empirical['shape'][key] for key in ('bin_definition', 'projection')},
                'prediction': prediction['contract'], 'identification': causal['panel']['estimand_and_controls']},
            'statistics': scalars,
            'displays': {item['figure_id']: item
                         for item in (reg, coefficient, balance_plot, time_plot, coverage, calibration, event_plot)}}


def scalar_bindings(root, source, specification, study=STUDY):
    saved = load(source)
    quantities, bindings = {}, {}
    source_ref = {'path': source.relative_to(root).as_posix(), 'sha256': digest(source.read_bytes())}
    for key, statistic in saved['statistics'].items():
        quantities[key] = {'label': key, 'unit': statistic['unit'], 'population': study['population'],
            'saved': {**source_ref, 'keys': ['statistics', key, 'value'], 'unit_keys': ['statistics', key, 'unit']}}
        bindings[key] = {'quantity': key, 'format': '.2f', 'sign': 'unicode'}
    for key, settings in study['formats'].items():
        bindings[key].update(settings)
    write_json(specification, {'schema': 'ers-scalar-projection-v1', 'quantities': quantities, 'bindings': bindings})


def publish(root, specification, gallery_path, directory, theme, template):
    sys.path.insert(0, str(root / 'harness'))
    from research_artifacts import export_gallery_exhibit, gallery_registry, scalar_projection
    from state import save

    body, trace = scalar_projection(root, specification, template_path=template)
    (directory / 'findings.md').write_text(body, encoding='utf8')
    save(directory / 'findings.trace.json', trace)
    _, gallery = gallery_registry(root, gallery_path)
    styles = load(theme)
    for identity, item in gallery['items'].items():
        export_gallery_exhibit(item, directory, styles.get(identity))


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='stage', required=True)
    for command, names in (
        ('predict', ('data', 'output')), ('causal', ('data', 'output')), ('spatial', ('data', 'output')),
        ('results', ('root', 'data', 'empirical', 'prediction', 'causal', 'spatial', 'output')),
        ('coordinates', ('root', 'source', 'gallery', 'bindings')),
        ('publish', ('root', 'bindings', 'gallery', 'output', 'theme', 'template')),
    ):
        sub = commands.add_parser(command)
        for name in names:
            sub.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.stage == 'coordinates':
        coordinates(args.root, args.source, args.gallery)
        scalar_bindings(args.root, args.source, args.bindings)
        return
    if args.stage == 'publish':
        publish(args.root, args.bindings, args.gallery, args.output.parent, args.theme, args.template)
        return
    data = sample(args.data)
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.stage == 'predict':
        from empirical_prediction import prediction
        from joblib import dump

        result, trained = prediction(data)
        dump(trained, output.with_name('prediction-models.joblib'), compress=3)
    elif args.stage == 'causal':
        from empirical_design import match, measurement, panel, synthetic, trial

        result = {'matching': match(data), 'trial': trial(data), 'panel': panel(data),
                  'measurement': measurement(data), 'synthetic_control': synthetic(output.parent)}
    elif args.stage == 'spatial':
        from empirical_spatial import geography, partition, query

        reduced, timings = query(data, output.parent)
        result = {'geography': geography(), 'partitions': partition(data, digest(args.data.read_bytes()), output.parent),
                  'query': reduced}
        write_json(output.with_name('query-timing.json'), timings)
    else:
        sources = {key: {'path': path.relative_to(args.root).as_posix(), 'sha256': digest(path.read_bytes())}
                   for key, path in vars(args).items() if key in ('data', 'empirical', 'prediction', 'causal', 'spatial')}
        result = displays(load(args.empirical), load(args.prediction), load(args.causal), load(args.spatial), data, sources)
    write_json(output, result)


if __name__ == '__main__':
    main()
