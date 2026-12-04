"""Save ten dashboard displays from the P11 store-month example."""

import argparse
from collections import Counter
import csv
import hashlib
from decimal import Decimal
from itertools import product
import json
import math
from pathlib import Path
from statistics import mean, stdev
import sys

import numpy as np
from scipy.stats import linregress, t

RESULT = 'store-month-dashboard-v1'
PROJECT = 'store-month-dashboard'
POPULATION = '合成店舗月の観測店舗'
WEIGHT = '等ウェイト'
VISITS = '来店件数'
MONTHS = ['2020-01', '2020-02', '2020-03', '2020-04']
SAMPLES = {'original': 'P11の店舗月', 'expanded': '追加した店舗月'}
DIMENSIONS = {
    'group': ('店舗群', {'all': '全店', 'A': 'A店', 'B': 'B店'}),
    'period': ('期間', {'all': '全期間', 'jan-feb': '2020-01〜2020-02',
                          'feb-apr': '2020-02〜2020-04', 'jan': '2020-01'}),
    'region': ('地域', {'all': '全地域', '001': '地域001', '002': '地域002', '003': '地域003'}),
    'sample': ('標本', SAMPLES),
}


def axis(label, unit, domain, positions, labels=None, scale='linear'):
    return {'label': label, 'unit': unit, 'domain': domain, 'scale': scale,
            'ticks': [{'position': value, 'label': name} for value, name in
                      zip(positions, [str(v) for v in positions] if labels is None else labels)]}


def groups(*values):
    return ['store:' + group for group in values]


def period_label(selected):
    return MONTHS[0] + '〜' + MONTHS[-1] if selected == 'all' else DIMENSIONS['period'][1][selected]


def scope(identity, offsets, ctx, *, unit=None):
    return {'id': identity, 'source_rows': offsets, 'population': ctx['population'],
            'period': ctx['period'], 'denominator': ctx['denominator']['label'], 'unit': unit or ctx['unit'],
            'n_observations': ctx['n'], 'n_entities': ctx['n_entities']}


def context(rows, selected, unit, *, denominator=None):
    visits = VISITS if denominator is not None else '観測店舗月'
    sample = selected.get('sample', 'expanded' if unit == 'セル度数' else 'original')
    return {'sample_id': sample, 'sample_label': SAMPLES[sample], 'population': POPULATION,
            'period': period_label(selected.get('period', 'all')), 'unit': unit, 'weight': WEIGHT,
            'n': len(rows), 'n_entities': len({row['store_id'] for row in rows}),
            'denominator': {'value': len(rows) if denominator is None else denominator, 'label': visits, 'unit': '件'}}


def expanded_rows():
    rows = []
    for i, month in product(range(1250), range(4)):
        visits = 0 if (i + month) % 79 == 0 else 4 + (31 * i + 11 * month) % 93
        orders = min(visits, (7 * i + 5 * month + visits) % (1 + visits // 3))
        rows.append({'store_id': f'S{i+1:04d}', 'group': 'AB'[i % 2], 'region': f'{i % 4 + 1:03d}',
                     'month': MONTHS[month], 'visits': visits, 'orders': orders, 'revenue_yen': orders * (800 + i % 79)})
    return rows


def description(rows):
    def summarize(name, values, unit):
        good = [v for v in values if v is not None]
        qs = [{'probability': p, 'value': round(float(np.quantile(good, p)), 12)} for p in (.25, .5, .75)]
        return {'variable': name, 'n_total': len(values), 'n': len(good), 'n_missing': len(values) - len(good),
                'mean': round(mean(good), 12), 'sd': round(stdev(good), 12),
                'q25': qs[0]['value'], 'q50': qs[1]['value'], 'q75': qs[2]['value'], 'quantiles': qs, 'unit': unit}
    return [summarize('来店件数', [r['visits'] for r in rows], '件'),
            summarize('来店成約率', [100 * r['orders'] / r['visits'] if r['visits'] else None for r in rows], '％')]


def histogram(rows):
    current = [100 * r['orders'] / r['visits'] for r in rows if r['visits']]
    edges = [0, 5, 15, 30, 100]
    bins = []
    for low, high in zip(edges, edges[1:]):
        count = sum(low <= value and (value < high or value == high == edges[-1]) for value in current)
        bins.append(dict(bin_low=low, bin_high=high, count=count, width=high-low, density=count/(high-low)))
    return bins, len(rows) - len(current)


def group_estimates(rows):
    estimates = []
    for rank, key in enumerate(('A', 'B')):
        selected = [r for r in rows if r['group'] == key]
        orders, visits = (sum(r[field] for r in selected) for field in ('orders', 'visits'))
        value = orders / visits
        z = 1.959963984540054
        center = (value + z*z/(2*visits)) / (1 + z*z/visits)
        radius = z * math.sqrt((value*(1-value) + z*z/(4*visits))/visits) / (1 + z*z/visits)
        estimates.append(dict(pair_id=key, category=key, x=rank, y=value, value=value, series='control' if key == 'A' else 'treated',
                              lower=max(0, round(center-radius, 12)), upper=min(1, round(center+radius, 12)),
                              n=len(selected), count=orders, denominator=visits, group_keys=groups(key)))
    return estimates


def timeline(rows, group, period):
    months = {'all': MONTHS, 'jan-feb': MONTHS[:2], 'feb-apr': MONTHS[1:]}[period]
    saved = []
    for month in months:
        selected = [r for r in rows if r['month'] == month]
        visits = sum(r['visits'] for r in selected)
        orders = sum(r['orders'] for r in selected)
        saved.append(dict(series=group, period=MONTHS.index(month) + 600, period_label=month,
                          n=len(selected), numerator=orders, denominator=visits,
                          value=orders / visits if visits else None,
                          group_keys=groups(group) if group != 'all' else []))
    return saved


def cross_table(rows):
    keys = ['A店', 'B店', '追加店']
    outcomes = ['成約あり', '成約ゼロ']
    counts = Counter((r['group'] + '店', outcomes[r['orders'] == 0]) for r in rows)
    matrix = {(g, k): counts[g, k] if g != '追加店' else None for g, k in product(keys, outcomes)}
    margins = {'row': {g: sum(matrix[g, k] or 0 for k in outcomes) for g in keys},
               'column': {k: sum(matrix[g, k] or 0 for g in keys) for k in outcomes}, 'total': len(rows)}
    cells = []
    for (group, column), value in matrix.items():
        den = {'row': margins['row'][group], 'column': margins['column'][column], 'total': margins['total']}
        cells.append(dict(row=group, column=column, count=value,
                          **{f'{a}_denominator': n for a, n in den.items()},
                          **{f'{a}_rate': value/n if n and value is not None else None for a, n in den.items()},
                          group_keys=groups(group[0]) if group in ('A店', 'B店') else []))
    return cells, dict(row_order=keys, column_order=outcomes, margins=margins, weight=WEIGHT)


def hexagons(rows):
    from matplotlib.figure import Figure
    grid, extent = 8, [0, 100, 0, 40]
    plot = Figure().subplots().hexbin([r['visits'] for r in rows], [r['orders'] for r in rows],
                                     gridsize=grid, extent=extent, mincnt=1)
    shape = plot.get_paths()[0].vertices
    cells = []
    for (x, y), count in zip(plot.get_offsets(), plot.get_array()):
        ring = [[round(float(a), 10), round(float(b), 10)] for a, b in shape + [x, y]]
        cells.append(dict(x=round(float(x), 10), y=round(float(y), 10), count=int(count),
                          geometry=json.dumps(ring, separators=(',', ':'))))
    return cells, grid, extent


def geography(rows):
    regions, boundary = [], []
    for i in range(1, 5):
        name = f'{i:03d}'
        selected = [r for r in rows if r['region'] == name]
        orders, visits = (sum(r[k] for r in selected) for k in ('orders', 'visits'))
        regions.append(dict(region=name, numerator=orders, denominator=visits,
                            value=orders/visits if visits and i != 3 else None))
        if i < 4:
            offset = i - 1
            points = [[offset, 0], [offset+1, 0], [offset+1, 1], [offset, 1], [offset, 0]]
            boundary.append({'region': name, 'geometry': {'type': 'Polygon', 'coordinates': [points]}})
    return regions, {'geographic_key': 'region', 'boundary_version': 'store-squares-v1',
                     'crs': 'local-cartesian', 'rows': boundary}


def decomposition(p11):
    output = []
    for source in p11['displays']['decomposition']['rows']:
        group = source['group']
        for name, field in [('店舗内', 'rate_pp'), ('来店構成', 'composition_pp')]:
            output.append(dict(group=group, component=name, base_level=source['rate0'], level=source['rate1'],
                               base_share=source['share0'], share=source['share1'],
                               base_denominator=int(source['exposure0']), denominator=int(source['exposure1']),
                               contribution=round(source[field], 12), group_keys=groups(group)))
    comparison = p11['displays']['comparison']['rows']
    return output, dict(base_period=MONTHS[0], comparison_period=MONTHS[1], weight=VISITS,
                        base_rate=round(comparison[0]['rate'], 12), rate=round(comparison[1]['rate'], 12),
                        total_change=round(comparison[1]['rate'] - comparison[0]['rate'], 12),
                        rate_effect=round(sum(r['contribution'] for r in output if r['component'] == '店舗内'), 12))


def coefficients(rows):
    fit = linregress([r['visits'] for r in rows], [r['orders'] for r in rows])
    critical = float(t.ppf(.975, len(rows)-2))
    def interval(term, estimate, se):
        return dict(term=term, estimate=round(float(estimate), 12), lower=round(float(estimate-critical*se), 12),
                    upper=round(float(estimate+critical*se), 12), n=len(rows))
    return [interval('来店件数', fit.slope, fit.stderr), interval('定数', fit.intercept, fit.intercept_stderr)]


LABELS = dict(variable='変数', mean='平均', sd='標準偏差', n='有効N', n_missing='欠測N', n_total='対象N',
              q25='P25', q50='P50', q75='P75', unit='単位', row='店舗群', column='成約', count='件数',
              row_rate='行内率', column_rate='列内率', total_rate='全体率', row_denominator='行分母',
              column_denominator='列分母', total_denominator='全体分母', x='来店', y='成約',
              value='値', period_label='暦月', category='店舗群', lower='区間下端', upper='区間上端',
              denominator='分母', numerator='分子', bin_low='階級下端', bin_high='階級上端', width='幅', density='度数密度',
              term='項', estimate='係数', region='地域', group='店舗', component='成分', share='比較期シェア',
              base_share='基準期シェア', base_level='基準期の率', level='比較期の率', contribution='寄与',
              base_denominator='基準期の来店件数')



def result_title(kind, block, values):
    rows = block['rows']
    rules = {
        'descriptive': ('来店件数の平均は{{stat:value}}件', 0, 'mean', '件'),
        'time': ('冒頭月の来店成約率は{{stat:value}}', 0, 'value', '比率'),
        'crosstab': ('A店で成約のあった店舗月は{{stat:value}}件', 0, 'count', '件'),
        'coefficient': ('来店件数の係数は{{stat:value}}', 0, 'estimate', '件'),
    }
    if kind == 'scatter':
        rules[kind] = ('来店{{stat:value}}件の店舗月で成約が最も多い',
                       max(range(len(rows)), key=lambda i: rows[i]['y']), 'x', '件')
    if kind == 'hexbin':
        rules[kind] = ('最も観測が多いセルは{{stat:value}}件',
                       max(range(len(rows)), key=lambda i: rows[i]['count']), 'count', '件')
    if kind == 'map':
        peak = max((i for i, r in enumerate(rows) if r['value'] is not None), key=lambda i: rows[i]['value'])
        title = ('地域{{stat:value}}の来店成約率が最も高い' if values['region'] == 'all'
                 else 'この地域の来店成約率は{{stat:value}}')
        field = 'region' if values['region'] == 'all' else 'value'
        rules[kind] = (title, peak, field, '地域' if field == 'region' else '比率')
    if kind == 'histogram':
        peak = max(range(len(rows)), key=lambda i: rows[i]['density'])
        block['title'] = '度数密度は{{stat:low}}〜{{stat:high}}％の階級で最も高い'
        block['metadata']['dashboard']['cells'] = {
            end: {'source_path': ['rows', peak, 'bin_' + end], 'unit': '％'} for end in ('low', 'high')}
    if kind in rules:
        label, index, field, unit = rules[kind]
        block['title'] = label
        block['metadata']['dashboard']['cells']['value'] = {'source_path': ['rows', index, field], 'unit': unit}
        if field in ('estimate', 'value'):
            block['display']['formats'][field] = '.4f'


def worked(original, expanded, p11):
    panels, blocks = [], {}
    xy_visits = {'x': axis('来店', '件', [-7, 110], [0, 25, 50, 75, 100]),
                 'y': axis('成約', '件', [-5, 45], [0, 10, 20, 30, 40])}

    def panel(identity, kind, rule, question, dims, entries):
        slices = []
        for name, values, block in entries:
            result_title(kind, block, values)
            iid = identity + '-' + name
            blocks[iid] = {'figure_id': iid, **block}
            slices.append({'id': name, 'values': values, 'result_id': RESULT, 'item_id': iid})
        panels.append(dict(id=identity, type=kind, rule=rule, question=question, dimensions=dims,
                           slices=slices, default_slice=slices[0]['id']))

    def display(title, rows, values, ctx, meta, column_order='', plot='table', axes=None,
                cells=None, evidence=None, formats=None, notes=None, **extra):
        for row in rows:
            row.setdefault('group_keys', [])
        columns = list(dict.fromkeys(k for row in rows for k in row))
        selected_columns = column_order.split() or [name for name in columns if name != 'group_keys']
        definition = {'plot_type': plot, 'column_order': selected_columns, 'formats': formats or {}, 'notes': notes or [],
                      **extra}
        dashboard = {'context': ctx, 'axes': axes or {}, 'cells': cells or {},
                     'evidence_scopes': evidence if evidence is not None else
                     [scope(f'row-{i}', [i], ctx, unit=row.get('unit')) for i, row in enumerate(rows)]}
        return dict(kind='table' if plot == 'table' else 'figure', title=title, rows=rows,
                    columns=[dict(key=k, label=LABELS.get(k, k.replace('_', ' ')), unit='') for k in columns],
                    display=definition,
                    metadata={**meta, 'dashboard_slice': values, 'dashboard': dashboard,
                              **({'coordinate_type': plot} if plot != 'table' else {})})

    entries = []
    for sample, records in [('original', original), ('expanded', expanded)]:
        values = dict(sample=sample)
        ctx = context(records, values, '件・％')
        entries.append((sample, values, display('来店件数と成約率の平均と散らばり', description(records), values, ctx,
            dict(observation_unit='店舗月', quantile_convention='線形補間', weight=WEIGHT),
            'variable n_total n n_missing mean sd q25 q50 q75 unit', formats={f: '.2f' for f in ('mean','sd','q25','q50','q75')})))
    panel('description', 'descriptive', 'BK-09', '来店件数と成約率はどれほどばらつくか', ['sample'], entries)

    hist, missing = histogram(original)
    ctx = context(original, {}, '度数')
    ctx['n'] -= missing
    panel('distribution', 'histogram', 'G01', '成約率はどの率帯に集まるか', [], [
        ('original', {}, display('成約率が集まる率帯', hist, {}, ctx,
         dict(closure='left-last-closed', weight=WEIGHT, n=ctx['n'], denominator=len(original), n_missing=missing),
         plot='histogram', axes={'x': axis('成約率','％',[0,100],[0,5,15,30,100]),
                                'y': axis('度数密度','件／ポイント',[0,.4],[0,.1,.2,.3,.4])}))])

    group = group_estimates(original)
    ctx = context(original, {}, '比率', denominator=sum(r['visits'] for r in original))
    group_axes = {'x': axis('店舗', '店', [-.5,1.5], [0,1], ['A店','B店'], 'category'),
                  'y': axis('来店成約率','比率',[0,.4],[0,.1,.2,.3,.4])}
    group_meta = dict(category_order=['A','B'], n=len(group), confidence_level=.95, interval_type='Wilson区間', measure='rate')
    panel('groups', 'group', 'G05', '来店成約率の順位はどうなるか', [], [
        ('original', {}, display('A店の来店成約率はB店を上回る', group, {}, ctx, group_meta,
                                 plot='scatter', axes=group_axes, series='series',
                                 series_labels={'control': 'A店', 'treated': 'B店'}))])
    # A saved bar serves the R1/R9 zero-origin path in the same worked Gallery.
    panel('bars', 'group', 'G10', '来店成約率と区間はどれほどか', [], [
        ('original', {}, display('来店当たりの成約はA店で多い', group, {}, ctx, group_meta,
                                 plot='bar', axes=group_axes, orientation='horizontal'))])

    entries = []
    for group, periods in [('all', ('all','jan-feb','feb-apr')), ('A', ('all','feb-apr')), ('B', ('jan-feb',))]:
        for period in periods:
            values = dict(group=group, period=period)
            records = [r for r in original if group == 'all' or r['group'] == group]
            rows = timeline(records, group, period)
            months = {r['period_label'] for r in rows}
            valid = [r for r in records if r['month'] in months]
            ctx = context(valid, values, '比率', denominator=sum(r['visits'] for r in valid))
            entries.append((group + '-' + period, values, display('月ごとの来店成約率', rows, values, ctx,
                dict(period_step=1, institutions=[dict(position=601, label='制度開始', source='店舗月の作例')]),
                plot='line', axes={'x': axis('暦月','月',[600,603],list(range(600,604)),MONTHS),
                                  'y': axis('成約率','比率',[0,.25],[0,.05,.1,.15,.2,.25])},
                series='series', series_labels={group: '全店' if group == 'all' else group + '店'})))
    panel('timeline', 'time', 'G12', '成約率は月ごとにどう変わったか', ['group','period'], entries)

    rows, meta = cross_table(original)
    panel('cross', 'crosstab', 'G10', '成約のある店舗月はどの群に多いか', [], [
        ('original', {}, display('店舗群別の成約があった月とゼロだった月', rows, {}, context(original, {}, '店舗月'), meta,
            'row column count row_denominator row_rate column_denominator column_rate total_denominator total_rate',
            formats=dict.fromkeys(['row_rate','column_rate','total_rate'], '.2f')))])

    pairs = [dict(pair_id=r['store_id'] + '-' + r['month'], x=r['visits'], y=r['orders'], series=r['group'],
                  group_keys=groups(r['group'])) for r in original]
    panel('pairs', 'scatter', 'G07', '来店と成約はどう関係するか', [], [
        ('original', {}, display('店舗月ごとの来店件数と成約件数', pairs, {}, context(original, {}, '件'),
            dict(n=len(pairs), x_unit='来店件数', y_unit='成約件数'), plot='scatter', axes=xy_visits,
            series='series', series_labels={'A': 'A店', 'B': 'B店'}))])

    entries = []
    for group in ('all', 'A', 'B'):
        values = dict(group=group)
        records = [r for r in expanded if group == 'all' or r['group'] == group]
        cells, grid, extent = hexagons(records)
        for row in cells:
            row['group_keys'] = groups(group) if group != 'all' else []
        entries.append((group, values, display('来店件数と成約件数が集中する範囲', cells, values,
            context(records, values, 'セル度数'), dict(n=len(records), grid=grid, extent=extent, weight=WEIGHT),
            plot='hexbin', axes={**xy_visits, 'color': axis('セル度数','件',[0,1500],[0,100,300,600,1500])})))
    panel('concentration','hexbin','G07','追加店舗の来店と成約はどこに集中するか',['group'],entries)

    entries = []
    for region in ('all', '001', '002'):
        values = dict(region=region, sample='expanded')
        valid = [r for r in expanded if region == 'all' or r['region'] == region]
        rows, boundary = geography(valid)
        ctx = context(valid, values, '比率', denominator=sum(r['visits'] for r in valid))
        block = display('地域別の来店成約率', rows, values, ctx, dict(breaks=[0,.1,.2,.3,.4], measure='rate'),
            plot='geo', axes={'x': axis('','座標',[0,3],[]), 'y': axis('','座標',[0,1],[]),
                             'color': axis('成約率','比率',[0,.4],[0,.1,.2,.3,.4])})
        entries.append((region, values, {**block, 'boundary': boundary}))
    panel('regions','map','G21','来店成約率は地域ごとにどれほどか',['region','sample'], entries)

    original_period = [r for r in original if r['month'] in MONTHS[:2]]
    values = dict(period='jan-feb', sample='original')
    ctx = context(original_period, values, 'percentage points', denominator=sum(r['visits'] for r in original_period))
    rows, meta = decomposition(p11)
    ctx['weight'] = VISITS
    panel('conversion-change', 'decomposition', 'G18', '成約率の低下はどの成分に対応するか', ['period','sample'], [
        ('original-jan-feb', values, display('成約率は{{stat:change}}ポイント変化した', rows, values, ctx, meta,
            'group component base_share share base_level level base_denominator denominator contribution',
            cells={name: {'source_path': ['metadata', key], 'unit': unit}
                   for name, key, unit in [('change','total_change','ポイント'),('within','rate_effect','ポイント'),
                                           ('before','base_rate','％'),('after','rate','％')]},
            evidence=[scope('original-jan-feb-both-stores',list(range(4)),ctx),
                      *[scope(f'row-{i}',[i],ctx) for i in range(4)]],
            formats={'contribution': '.2f'},
            notes=['成約率は{{stat:before}}％から{{stat:after}}％へ低下し、店舗内の寄与は{{stat:within}}ポイントだった。']))])
    meta = dict(confidence_level=.95, interval_type='t区間', specification='成約件数を来店件数で回帰',
                cluster='店舗月を観測単位とする通常の標準誤差', n=len(expanded), unit='件')
    values = dict(sample='expanded')
    rows = coefficients(expanded)
    panel('coefficients', 'coefficient', 'coefficient', '来店件数に対応する成約件数の係数はいくらか', ['sample'], [
        ('expanded', values, display('来店件数の係数は正', rows, values, context(expanded, values, '件'), meta,
            plot='coefficient', axes={'x': axis('項','項',[-.5,1.5],[0,1],['来店件数','定数'],'category'),
                                      'y': axis('係数','件',[-1,1],[-1,-.5,0,.5,1])}))])
    blocks['coefficient-table'] = {'figure_id': 'coefficient-table', **display(
          '成約件数を来店件数で回帰した係数と区間', rows, values, context(expanded, values, '件'), meta,
          'term estimate lower upper n')}
    return panels, blocks


def verify_p11(record_path, p11_path):
    """The dashboard data record names the exact p11 result its numbers were read from."""
    recorded = json.loads(record_path.read_bytes()).get('p11_sha256')
    if recorded != hashlib.sha256(p11_path.read_bytes()).hexdigest():
        raise ValueError('The p11 result differs from the sha256 in the dashboard data record')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ('root', 'original', 'p11', 'gallery', 'record'):
        parser.add_argument(label, type=Path)
    parser.add_argument('--write-spec', type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.root / 'harness'))
    from research_artifacts import prepare_gallery_items, save_registry
    from state import content_hash, digest, save

    with args.original.open(encoding='utf-8', newline='') as stream:
        original = [{**{k: int(Decimal(row[k])) for k in ('visits','orders','revenue_yen')},
                     'store_id': row['store_id'], 'group': row['store_id'], 'month': row['month']}
                    for row in csv.DictReader(stream)]
    expanded = expanded_rows()
    p11_bytes = args.p11.read_bytes()
    p11_sha256 = hashlib.sha256(p11_bytes).hexdigest()
    save(args.record, {'schema': 'store-dashboard-data-v1', 'original': content_hash(original),
                       'expanded': content_hash(expanded), 'p11_sha256': p11_sha256,
                       'samples': {k: len(r) for k, r in zip(SAMPLES, (original, expanded))}})
    verify_p11(args.record, args.p11)
    data_version = digest(args.record)
    panels, blocks = worked(original, expanded, json.loads(p11_bytes))
    source_result = {'result_id': RESULT, 'provenance': {'data_record': {'sha256': data_version}}, 'displays': blocks}
    registry = {'schema': 'research-artifact-registry-v1', 'records': {RESULT: {'source_result': source_result}}}
    registry['items'] = prepare_gallery_items(registry)
    save_registry(args.gallery, registry)
    if args.write_spec:
        version = content_hash(source_result)
        for panel in panels:
            for slice_ in panel['slices']:
                slice_['result_version'] = version
        save(args.write_spec, {'schema': 'ers-dashboard-spec-v1', 'project_id': PROJECT, 'title': '店舗月の来店と成約',
            'language': 'ja', 'generated_at': '2026-11-20T00:00:00Z',
            'data': {'label': '店舗月の合成データ', 'version': data_version},
            'theme': {'preset': 'paper', 'font': 'analysis/dashboard/fonts/NotoSansCJK-Regular.ttc', 'face_index': 0,
                      'sha256': 'b76b0433203017ca80401b2ee0dd69350349871c4b19d504c34dbdd80541690a',
                      'license': 'analysis/dashboard/fonts/OFL.txt'},
            'dimensions': {k: {'label': label, 'options': [{'id': i, 'label': name} for i, name in options.items()]}
                           for k, (label, options) in DIMENSIONS.items()}, 'panels': panels})


if __name__ == '__main__':
    main()
