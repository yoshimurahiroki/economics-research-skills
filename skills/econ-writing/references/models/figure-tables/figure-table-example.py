"""Synthetic employment and occupational choice exhibits."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np


FIGURES = ('fig-trend', 'fig-choices', 'fig-composition', 'fig-wages', 'fig-hours',
           'fig-hours-dense', 'fig-coefficients', 'fig-event', 'fig-regions')
TABLE = 'tab-regression'
MODEL = 'skills/econ-writing/references/models/figure-tables'
WAGES = [4, 2, 2, 7, 7, 8, 10, 12, 20, 21, 30]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def saved_block(identity, kind, rows, **metadata):
    kinds = {'line': 'time_series', 'bar': 'group_comparison', 'histogram': 'distribution',
             'scatter': 'figure', 'hexbin': 'figure', 'geo': 'geo'}
    if kind != 'regression' and kind != 'table1':
        metadata['coordinate_type'] = kind
    return {'figure_id': identity, 'kind': kinds.get(kind, kind), 'rows': rows, 'metadata': metadata}


def choices(sample):
    categories = ['Job search', 'Training', 'Employment']
    matrix = np.array([[0, 1, 0], [1, 0, 0], [1, 0, 0], [0, 0, 1], [0, 0, 1], [1, 0, 0]])
    if sample == 'eligible':
        matrix = matrix[:4]
    elif sample != 'all':
        raise ValueError('select all or eligible')
    counts = matrix.sum(axis=0).tolist()
    denominator = len(matrix)
    rows = [{'category': category, 'count': count, 'denominator': denominator, 'value': count / denominator}
            for category, count in zip(categories, counts)]
    blocks = {'frequency': saved_block('fig-choices', 'bar', rows[::-1], category_order=categories,
                                       denominator_definition=sample + ' respondents', unit='share', n=denominator)}
    by_group = {'control': matrix[::2], 'treated': matrix[1::2]}
    rows = [{'category': group, 'component': category, 'count': count, 'denominator': len(subset),
             'value': count / len(subset)}
            for group, subset in by_group.items()
            for category, count in zip(categories, subset.sum(axis=0).tolist())]
    blocks['composition'] = saved_block('fig-composition', 'bar', rows[::-1], stacked=True,
        category_order=list(by_group), component_order=categories, denominator_definition=sample + ' respondents per group',
        unit='share', n=denominator)
    return blocks


def wages(edges):
    values = WAGES
    if not all(low < high for low, high in zip(edges, edges[1:])) or not edges[0] <= min(values) <= max(values) <= edges[-1]:
        raise ValueError('use ordered edges covering all wages')
    counts, limits = np.histogram(values, bins=edges)
    rows = [{'bin_low': lo, 'bin_high': hi, 'count': count}
            for lo, hi, count in zip(limits.tolist(), limits[1:].tolist(), counts.tolist())]
    return saved_block('fig-wages', 'histogram', rows, n=len(values), n_missing=0, weight='unit weights',
                       closure='left-last-closed', unit='workers per wage unit', outcome_unit='dollars per hour')


def employment_paths():
    return saved_block('fig-trend', 'line', [
        {'series': series, 'period': year, 'value': value, 'n': 80 if value is not None else 0}
        for series, points in {
            'control': [(2018, .51), (2019, .52), (2021, .53), (2022, .54), (2023, None), (2024, .55), (2025, .56)],
            'treated': [(2018, .50), (2019, .51), (2020, .51), (2021, .56), (2022, .57), (2024, .59), (2025, .60)],
        }.items()
        for year, value in points], period_step=1, calendar_frequency='annual', unit='proportion')


def hours_pair_blocks(seed):
    from matplotlib.figure import Figure

    rows = [{'pair_id': f'worker-{i}', 'x': x, 'y': y}
            for i, (x, y) in enumerate([(8, 19.2), (12, 22.4), (17, None), (20, 25.1), (24, 25.9), (32, 28.4)])]
    n = sum(row['y'] is not None for row in rows)
    scatter = saved_block('fig-hours', 'scatter', rows, n=n)
    rng = np.random.default_rng(seed=seed)
    x = rng.uniform(0, 40, 5_000)
    y = 12 + .55 * x + rng.uniform(-6, 6, len(x))
    extent = [0, 40, 0, 50]
    grid = [28, 16]
    bins = Figure().subplots().hexbin(x, y, gridsize=tuple(grid), extent=extent, mincnt=1)
    vertices = bins.get_paths()[0].vertices
    rows = [{'x': float(center[0]), 'y': float(center[1]), 'count': int(count),
             'geometry': json.dumps((vertices + center).tolist())}
            for center, count in zip(bins.get_offsets(), bins.get_array())]
    dense = saved_block('fig-hours-dense', 'hexbin', rows, n=len(x), grid=grid, extent=extent,
                        weight='unit weights', seed=seed)
    return scatter, dense


def estimates(level):
    # Retained cluster-bootstrap draws from the synthetic estimator.
    draws = np.array([-.041, -.025, -.012, .002, .018, .032, .070, .123, .164])
    tail = (1 - level) / 2
    spec = {'confidence_level': level, 'interval_type': 'Pointwise percentile bootstrap',
            'specification': 'District and year fixed effects', 'cluster': 'District',
            'n': 2400, 'n_clusters': 24, 'unit': 'percentage points', 'sample': 'Workers, 2018–2025',
            'fixed_effects': ['District', 'Year'], 'outcome': 'Employment'}

    def row(effect, scale, **keys):
        replicate = (effect + scale * draws) * 100
        lo, hi = np.quantile(replicate, [tail, 1 - tail], method='linear')
        return {**keys, 'estimate': effect * 100, 'se': float(replicate.std(ddof=1)),
                'lower': float(lo), 'upper': float(hi)}

    coefficients = [row(.048, .6, term='training'), row(.025, .4, term='credit')]
    events = [row(-.01, .5, event_time=-2, role='estimate'),
              {'event_time': -1, 'role': 'reference', 'estimate': None, 'lower': None, 'upper': None},
              row(.041, .45, event_time=0, role='estimate'), row(.058, .6, event_time=1, role='estimate')]
    return {'coefficients': saved_block('fig-coefficients', 'coefficient', coefficients, **spec),
            'event': saved_block('fig-event', 'event_study', events, reference_event_time=-1, treatment_event_time=0, **spec),
            'regression': saved_block(TABLE, 'regression', coefficients, **spec)}


def regions():
    rates = {'001': (25, 70), '002': (42, 95), '004': (12, 48)}
    rows = [{'district_code': code, 'count': employed, 'denominator': workers, 'value': employed / workers}
            for code, (employed, workers) in rates.items()]
    block = saved_block('fig-regions', 'geo', rows, unit='share', denominator_definition='Surveyed workers per district')
    boundaries = [{'district_code': code, 'geometry': {'type': 'Polygon',
                   'coordinates': [[[x, 0], [x + 900, 0], [x + 900, 900], [x, 900], [x, 0]]]}}
                  for x, code in zip((0, 900, 1800), ('001', '002', '003'))]
    block['boundary'] = {'geographic_key': 'district_code', 'boundary_version': 'district-grid-2025-v1',
                         'crs': 'Local projected grid, metres', 'rows': boundaries}
    return block


def compute(path, output):
    config = read(path)
    level = config['confidence_level']
    if not 0 < level < 1:
        raise ValueError('confidence level must lie within (0, 1)')
    scatter, dense = hours_pair_blocks(config['scatter_seed'])
    displays = {'trend': employment_paths(), **choices(config['choice_sample']),
                'wages': wages(config['wage_edges']), 'hours': scatter, 'hours-dense': dense,
                'regions': regions(), **estimates(level)}
    descriptive = {'figure_id': 'tab-descriptive', 'kind': 'table1', 'rows': [
        {'variable': label, 'sample': sample, 'n': len(sample_values), 'denominator': len(sample_values),
         'mean': float(np.mean(sample_values)), 'sd': float(np.std(sample_values, ddof=1)),
         'min': min(sample_values), 'median': float(np.median(sample_values)), 'max': max(sample_values), 'unit': unit}
        for label, sample, unit, sample_values in (
            ('Hourly wage', 'Eligible workers', 'dollars per hour', WAGES),
            ('Hours of training', 'Surveyed workers', 'hours', [row['x'] for row in scatter['rows']]))]}
    records = {'employment-worked-example': {'source_result': {'schema': 'ers-employment-results-v1',
               'computation': config, 'displays': {**displays, 'descriptive': descriptive}}}}
    write(output, {'schema': 'research-artifact-registry-v1', 'records': records})


def publish(root, registry, display_path, directory, selection=None):
    sys.path.insert(0, str(root / 'harness'))
    from research_artifacts import export_gallery_exhibit, gallery_registry

    _, saved = gallery_registry(root, registry)
    specs = read(display_path)
    figure_ids = selection or FIGURES
    for preset, extension, document in (('paper', 'pdf', 'paper'), ('projection', 'svg', 'slides')):
        target = directory / preset
        for figure_id in figure_ids:
            item = saved['items'][figure_id]
            spec = {**specs[figure_id], 'preset': preset}
            export_gallery_exhibit(item, target, spec)
        export_gallery_exhibit(saved['items'][TABLE], target, specs[TABLE])
        qmd = ['---', 'title: "雇用と職業選択"', 'lang: ja']
        if preset == 'paper':
            qmd += ['format:', '  pdf:', '    pdf-engine: lualatex', '    CJKmainfont: Noto Sans CJK JP',
                    '    geometry: margin=1in', 'header-includes:', '  - \\usepackage{booktabs}']
        else:
            qmd += ['format:', '  revealjs:', '    width: 1280', '    height: 720']
        qmd += ['---', '']
        for figure_id in figure_ids:
            title = specs[figure_id]['title']
            if preset == 'projection':
                qmd += [f'## {title}', '', f'![]({figure_id}.{extension})' + '{width=100% fig-alt="' + title + '"}', '']
            else:
                qmd += [f'![{title}]({figure_id}.{extension})' + f'{{#{figure_id} width=6.3in}}', '']
        if preset == 'paper':
            qmd += ['```{=latex}', r'\input{tab-regression.tex}', '```']
        else:
            qmd += [f"## {specs[TABLE]['title']}", '', '```{=html}', (target / 'tab-regression.html').read_text(encoding='utf-8'), '```']
        (target / (document + '.qmd')).write_text('\n'.join(qmd) + '\n', encoding='utf-8')


def manifest(python, figure_ids=FIGURES):
    script = MODEL + '/figure-table-example.py'
    config = MODEL + '/figure-table-compute.json'
    display = MODEL + '/figure-table-display.json'
    harness_inputs = ['harness/research_artifacts.py', 'harness/research_evidence.py', 'harness/paragraph.py',
                      'harness/state.py', 'harness/local_checks.py']
    outputs = {'paper': 'paper/paper.qmd', 'slides': 'projection/slides.qmd'}
    for medium in ('paper', 'projection'):
        for figure_id in figure_ids:
            for name, extension in [('pdf', 'pdf'), ('svg', 'svg'), ('png', 'png'), ('coordinates', 'coordinates.json')]:
                outputs[f'{medium}-{figure_id}-{name}'] = f'{medium}/{figure_id}.{extension}'
        for extension in ('html', 'tex'):
            outputs[f'{medium}-{TABLE}-{extension}'] = f'{medium}/{TABLE}.{extension}'
    return {'pipeline': 'employment-exhibits', 'stages': [
        {'id': 'compute', 'inputs': [script, config, 'pixi.lock'], 'depends': {}, 'outputs': {'result': 'result.json'},
         'argv': [python, '{root}/' + script, 'compute', '{root}/' + config, '{out:result}']},
        {'id': 'coordinates', 'inputs': harness_inputs, 'depends': {'compute': ['result']},
         'outputs': {'gallery': 'gallery.json'},
         'argv': [python, '{root}/harness/research_artifacts.py', 'gallery', 'register', '--root', '{root}',
                  '--registry', '{dep:compute:result}', '--output', '{out:gallery}', '--no-render']},
        {'id': 'display', 'inputs': [script, display, 'pixi.lock', *harness_inputs], 'depends': {'coordinates': ['gallery']},
         'outputs': outputs,
         'argv': [python, '{root}/' + script, 'publish', '{root}', '{dep:coordinates:gallery}',
                  '{root}/' + display, '{out:paper}', *figure_ids]},
    ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    cmd = commands.add_parser('compute')
    cmd.add_argument('config', type=Path)
    cmd.add_argument('output', type=Path)
    cmd = commands.add_parser('publish')
    cmd.add_argument('root', type=Path)
    cmd.add_argument('registry', type=Path)
    cmd.add_argument('display', type=Path)
    cmd.add_argument('paper', type=Path)
    cmd.add_argument('figure_ids', nargs='*', choices=FIGURES)
    cmd = commands.add_parser('manifest')
    cmd.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.command == 'compute':
        compute(args.config, args.output)
    elif args.command == 'manifest':
        write(args.output, manifest(sys.executable))
    else:
        publish(args.root, args.registry, args.display, args.paper.parent.parent, args.figure_ids)


if __name__ == '__main__':
    main()
