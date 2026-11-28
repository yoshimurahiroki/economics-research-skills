#!/usr/bin/env python3
"""Build and verify one offline dashboard from saved research results."""
from __future__ import annotations

import argparse
import base64
from bisect import bisect_right
from contextlib import contextmanager
from datetime import datetime
import hashlib
from html import escape
from html.parser import HTMLParser
import io
import json
import math
from pathlib import Path
import re
import os
import tempfile
import shlex
import string

import research_artifacts as p6
from research_evidence import lookup
import slop
import state

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = next((path for path in (ROOT / 'skills/econ-data/templates/dashboard/dashboard.html',
                                  Path(__file__).with_name('DASHBOARD.html')) if path.is_file()),
                ROOT / 'skills/econ-data/templates/dashboard/dashboard.html')
AXES = ('group', 'period', 'region', 'sample')
ID = re.compile(r'[A-Za-z0-9_-]+')
HASH = re.compile(r'[a-f0-9]{64}')
STAT = re.compile(r'\{\{stat:([A-Za-z][A-Za-z0-9_-]*)\}\}')
MIB = 1024 ** 2
RULES = {
    'descriptive': dict.fromkeys(('BK-09', 'OT-19', 'descriptive'), ('table',)),
    'histogram': dict.fromkeys(('G01', 'G04', 'histogram'), ('histogram',)),
    'group': {'G05': ('scatter',), 'G10': ('bar',), 'G26': ('bar',),
              'scatter': ('scatter',), 'bar': ('bar',)},
    'time': dict.fromkeys(('G12', 'G13', 'G14', 'G15', 'G16', 'line'), ('line',)),
    'crosstab': dict.fromkeys(('G10', 'G11'), ('table',)),
    'scatter': dict.fromkeys(('G07', 'scatter'), ('scatter',)),
    'hexbin': dict.fromkeys(('G07', 'hexbin'), ('hexbin',)),
    'map': dict.fromkeys(('G21', 'geo'), ('geo',)),
    'decomposition': dict.fromkeys(('G18', 'G19', 'G20'), ('table',)),
    'coefficient': {'coefficient': ('coefficient',), 'event_study': ('event_study',)},
}
ROW_FIELDS = {
    'descriptive': 'variable n_total n n_missing mean sd quantiles unit',
    'histogram': 'bin_low bin_high count width density',
    'group': 'category lower upper n denominator',
    'time': 'series period period_label value n denominator',
    'crosstab': 'row column count row_denominator column_denominator total_denominator row_rate column_rate total_rate',
    'scatter': 'pair_id x y',
    'hexbin': 'x y geometry count',
    'map': 'value numerator denominator',
    'decomposition': 'component group base_level level base_share share base_denominator denominator contribution',
    'coefficient': 'estimate lower upper',
}
BLOCK_FIELDS = {
    'descriptive': 'observation_unit quantile_convention weight',
    'histogram': 'closure weight n_missing n denominator',
    'group': 'category_order confidence_level interval_type',
    'time': 'period_step institutions',
    'crosstab': 'row_order column_order margins weight',
    'scatter': 'n x_unit y_unit',
    'hexbin': 'n grid extent weight',
    'map': 'breaks',
    'decomposition': 'base_period comparison_period total_change weight',
    'coefficient': 'confidence_level interval_type specification cluster n unit',
}
WORDS = {
    'ja': dict(data='データ版', command='再生成コマンド', filters='共通フィルター', contents='目次',
               dimensions='この図表に効く軸', fixed='固定', unsaved='未登録の組',
               changed='表示する値', sample='標本', period='期間', n='N', denominator='分母',
               unit='単位', weight='ウェイト', version='結果IDと版', missing='欠測', clear='強調を解除',
               highlight='強調する群', inspect='保存値', observation='観察', save='所見を保存',
               scope='選んだ対象に対応する保存範囲を選択してください。', license='書体のライセンス',
               unmatched='境界と照合できた地域の外にあるキー'),
    'en': dict(data='Data version', command='Rebuild command', filters='Filters', contents='Contents',
               dimensions='Filters for this panel', fixed='Fixed', unsaved='Unsaved combination',
               changed='Displayed values', sample='Sample', period='Period', n='N', denominator='Denominator',
               unit='Unit', weight='Weight', version='Result ID and version', missing='Missing', clear='Clear highlight',
               highlight='Highlight group', inspect='Saved values', observation='Observation', save='Save finding',
               scope='Select evidence with a saved scope.', license='Font license',
               unmatched='Region keys outside the saved boundaries'),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


@contextmanager
def rule(name):
    try:
        yield
    except (AttributeError, ValueError, TypeError, LookupError, OSError, OverflowError) as exc:
        if re.match(r'^(R(?:10|[1-9])|spec) ', str(exc)):
            raise
        raise ValueError(f'{name} {exc}') from exc


def sha(body):
    return hashlib.sha256(body).hexdigest()


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def read_json(raw):
    def pairs(entries):
        result = {}
        for key, value in entries:
            require(key not in result, f'duplicate property {key}')
            result[key] = value
        return result

    def invalid(value):
        raise ValueError(f'nonfinite number {value}')

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def embedded(value):
    return dumps(value).replace('<', r'\u003c').replace('>', r'\u003e').replace('&', r'\u0026')


def fields(obj, names, optional=''):
    names = set(names.split())
    require(isinstance(obj, dict), f'expected object with {sorted(names)}')
    extra = obj.keys() - names - set(optional.split())
    missing = names - obj.keys()
    require(not extra and not missing, f'properties missing {sorted(missing)}, extra {sorted(extra)}')


def text(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def integer(value):
    return type(value) is int and value >= 0


def unique(items, label):
    require(len(set(items)) == len(items), f'duplicate {label}')


def local_path(value):
    return (text(value) and '\\' not in value and not re.search(r'[\x00-\x1f]', value)
            and not re.match(r'^[A-Za-z][A-Za-z0-9+.-]*:', value)
            and not Path(value).is_absolute() and '..' not in Path(value).parts)


def cap(actual, maximum, label):
    require(actual <= maximum, f'R8 {label}: {actual} exceeds {maximum}')


def validate_spec(spec):
    with rule('spec'):
        fields(spec, 'schema project_id title language generated_at data theme dimensions panels')
        require(spec['schema'] == 'ers-dashboard-spec-v1', 'schema')
        require(ID.fullmatch(spec['project_id']) and text(spec['title']), 'project_id or title')
        require(spec['language'] in WORDS, 'language')
        stamp = spec['generated_at']
        require(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)', stamp),
                'generated_at must be a fixed UTC ISO 8601 timestamp')
        datetime.fromisoformat(stamp)
        data, theme = spec['data'], spec['theme']
        fields(data, 'version label')
        require(HASH.fullmatch(data['version']) and text(data['label']), 'data.version or data.label')
        fields(theme, 'font sha256 face_index license', 'preset')
        require(theme.get('preset', 'paper') in p6.PUBLICATION_PRESETS, 'theme.preset')
        require(HASH.fullmatch(theme['sha256']) and integer(theme['face_index']), 'theme.sha256 or theme.face_index')
        require(all(local_path(theme[key]) for key in ('font', 'license')), 'theme font and license paths')
        dimensions = spec['dimensions']
        fields(dimensions, '', ' '.join(AXES))
        values = {}
        for axis, definition in dimensions.items():
            fields(definition, 'label options')
            options = definition['options']
            require(text(definition['label']) and isinstance(options, list) and options, f'dimensions.{axis}')
            for option in options:
                fields(option, 'id label')
                require(ID.fullmatch(option['id']) and text(option['label']), f'dimensions.{axis} option')
            ids = [option['id'] for option in options]
            unique(ids, axis + ' option ID')
            values[axis] = set(ids)
        panels = spec['panels']
        require(isinstance(panels, list) and panels, 'panels must be a nonempty array')
        cap(len(panels), 50, 'panels')
        panel_ids = []
        for panel in panels:
            fields(panel, 'id type rule question dimensions default_slice slices')
            pid, dims, slices = panel['id'], panel['dimensions'], panel['slices']
            require(ID.fullmatch(pid) and text(panel['question']), 'panel id or question')
            panel_ids.append(pid)
            require(isinstance(dims, list) and dims == [axis for axis in AXES if axis in dims and axis in values],
                    f'{pid}.dimensions order or definition')
            require(isinstance(slices, list) and slices, f'{pid}.slices')
            cap(len(slices), 6, pid + ' slices')
            tuples, ids = [], []
            for slice_ in slices:
                fields(slice_, 'id values result_id result_version item_id')
                require(all(ID.fullmatch(slice_[key]) for key in ('id', 'result_id', 'item_id'))
                        and HASH.fullmatch(slice_['result_version']), f'{pid} slice ID or result_version')
                require(isinstance(slice_['values'], dict) and set(slice_['values']) == set(dims)
                        and all(slice_['values'][axis] in values[axis] for axis in dims), f'{pid} slice values')
                ids.append(slice_['id'])
                tuples.append(tuple(slice_['values'][axis] for axis in dims))
            unique(ids, pid + ' slice ID')
            unique(tuples, pid + ' slice tuple')
            require(panel['default_slice'] in ids, pid + '.default_slice')
        unique(panel_ids, 'panel ID')
        cap(sum(len(panel['slices']) for panel in panels), 300, 'total slices')
    return spec


def validate_scope(scope, rows):
    fields(scope, 'id source_rows population period denominator unit n_observations n_entities')
    offsets = scope['source_rows']
    require(ID.fullmatch(scope['id']) and isinstance(offsets, list) and offsets
            and all(integer(i) and i < len(rows) for i in offsets)
            and offsets == sorted(set(offsets)), 'evidence scope rows or ID')
    require(all(text(scope[key]) for key in ('population', 'period', 'denominator', 'unit'))
            and all(integer(scope[key]) for key in ('n_entities', 'n_observations'))
            and 0 < scope['n_entities'] <= scope['n_observations'], 'evidence scope definitions')


def context_values(block):
    dash = block['metadata']['dashboard']
    fields(dash, 'context axes cells evidence_scopes')
    context = dash['context']
    require('denominator' in context, 'R9 saved denominator note')
    fields(context, 'sample_id sample_label population period unit weight n n_entities denominator')
    require(all(text(context[key]) for key in ('sample_id', 'sample_label', 'population', 'period', 'unit', 'weight'))
            and all(integer(context[key]) for key in ('n', 'n_entities'))
            and context['n_entities'] <= context['n'], 'context fields')
    denominator = context['denominator']
    fields(denominator, 'value label unit')
    require(number(denominator['value']) and denominator['value'] >= 0
            and text(denominator['label']) and text(denominator['unit']), 'context.denominator')
    require(isinstance(dash['evidence_scopes'], list), 'evidence_scopes')
    for scope in dash['evidence_scopes']:
        validate_scope(scope, block['rows'])
    unique([scope['id'] for scope in dash['evidence_scopes']], 'scope ID')
    unique([tuple(scope['source_rows']) for scope in dash['evidence_scopes']], 'scope row set')
    return dash


def ratio(value, numerator, denominator):
    require(number(numerator) and number(denominator) and 0 <= numerator <= denominator, 'ratio counts')
    require((value is None if denominator == 0 else number(value) and
             math.isclose(value, numerator / denominator, abs_tol=1e-12)), 'saved numerator, denominator and rate')


def validate_geometry(kind, choice, block, coordinates, dash, rule_id):
    rows, meta = block['rows'], block['metadata']
    require(isinstance(rows, list) and rows, 'saved rows')
    required = BLOCK_FIELDS[kind].split()
    require(all(key in meta for key in required), f'{kind} metadata requires {required}')
    for row in rows:
        fields_needed = ROW_FIELDS[kind].split()
        require(all(key in row for key in fields_needed), f'{kind} row requires {fields_needed}')
        keys = row['group_keys']
        require(isinstance(keys, list) and all(re.fullmatch(r'[A-Za-z0-9_-]+:[A-Za-z0-9_-]+', k) for k in keys),
                'row.group_keys')
        unique(keys, 'row group key')
    if kind == 'descriptive':
        for row in rows:
            require(all(integer(row[k]) for k in ('n_total', 'n', 'n_missing'))
                    and row['n'] + row['n_missing'] == row['n_total'], 'descriptive valid and missing N')
            quantiles = row['quantiles']
            require(isinstance(quantiles, list) and quantiles and all(
                set(q) == {'probability', 'value'} and number(q['probability']) and 0 <= q['probability'] <= 1
                and (number(q['value']) or q['value'] is None) for q in quantiles), 'descriptive quantiles')
    if kind == 'histogram':
        require(integer(meta['n_missing']) and meta['n'] == sum(row['count'] for row in rows),
                'histogram count total and missing N')
    if kind == 'group':
        require(number(meta['confidence_level']) and 0 < meta['confidence_level'] < 1
                and text(meta['interval_type']), 'group interval definition')
        for row in rows:
            value = row['y' if choice == 'scatter' else 'value']
            require(integer(row['n']) and number(row['denominator']) and row['denominator'] >= 0
                    and all(number(row[k]) for k in ('lower', 'upper'))
                    and number(value) and row['lower'] <= row['upper'], 'group value, interval and N')
            for key in ('numerator', 'count'):
                if key in row:
                    ratio(value, row[key], row['denominator'])
    if kind == 'time':
        require(isinstance(meta['institutions'], list), 'time institutions')
        for row in rows:
            require(type(row['period']) is int and text(row['period_label']) and integer(row['n'])
                    and number(row['denominator']) and row['denominator'] >= 0, 'time period, N and denominator')
            if 'numerator' in row:
                ratio(row['value'], row['numerator'], row['denominator'])
        ticks = {t['position']: t['label'] for t in dash['axes']['x']['ticks']}
        require(all(ticks.get(r['period'], r['period_label']) == r['period_label'] for r in rows), 'saved month label')
    if kind == 'crosstab':
        row_ids, column_ids = meta['row_order'], meta['column_order']
        unique(row_ids, 'crosstab row')
        unique(column_ids, 'crosstab column')
        keys = [(r['row'], r['column']) for r in rows]
        require(len(keys) == len(set(keys)) and set(keys) == {(r, c) for r in row_ids for c in column_ids},
                'crosstab cell keys and ordered categories')
        margins = meta['margins']
        fields(margins, 'row column total')
        for axis, ids in (('row', row_ids), ('column', column_ids)):
            require(set(margins[axis]) == set(ids)
                    and all(math.isclose(margins[axis][key], sum((r['count'] or 0) for r in rows if r[axis] == key))
                            for key in ids), f'crosstab {axis} margins')
        require(math.isclose(margins['total'], sum(r['count'] or 0 for r in rows)), 'crosstab total margin')
        for row in rows:
            for axis in ('row', 'column', 'total'):
                saved = margins[axis] if axis == 'total' else margins[axis][row[axis]]
                require(row[axis + '_denominator'] == saved, 'crosstab ' + axis + ' denominator')
                if row['count'] is None:
                    require(row[axis + '_rate'] is None, 'crosstab missing cell')
                else:
                    ratio(row[axis + '_rate'], row['count'], saved)
            if rule_id == 'G11':
                require(number(row['independence_reference']), 'crosstab independence reference')
    if kind == 'scatter':
        require(text(meta['x_unit']) and text(meta['y_unit']), 'scatter coordinate units')
        if 'source_n' in meta or 'selection' in meta:
            require(integer(meta['source_n']) and meta['source_n'] >= meta['n'] and text(meta['selection']),
                    'scatter source sample and selection')
        require(meta['n'] <= 500 and meta.get('source_n', meta['n']) <= 500 and meta.get('point_display', True),
                'R2 scatter requires at most 500 finite pairs and point display')
    if kind in ('hexbin', 'map'):
        require('color' in dash['axes'], 'polygon color axis')
        key = block.get('boundary', {}).get('geographic_key')
        if kind == 'map':
            require(all(key in row and isinstance(row[key], str) for row in rows), 'map string region key')
            for row in rows:
                if row['value'] is not None and meta.get('measure') == 'rate':
                    ratio(row['value'], row['numerator'], row['denominator'])
        for mark in coordinates['rows']:
            if mark['mark'] == 'polygon':
                require(all(len(ring) >= 4 and ring[0] == ring[-1] and all(
                    len(point) >= 2 and all(map(number, point[:2])) for point in ring)
                            for ring in mark['geometry']), 'closed saved polygon rings')
    if kind == 'decomposition':
        require(math.isclose(sum(row['contribution'] for row in rows), meta['total_change'], abs_tol=1e-12),
                'decomposition contributions must sum to total change')
    if kind == 'coefficient':
        require(text(meta['specification']) and text(meta['cluster']) and integer(meta['n'])
                and text(meta['unit']), 'coefficient specification, cluster, N and unit')
    if coordinates:
        axes = dash['axes']
        require({'x', 'y'} <= axes.keys(), 'figure x and y axes')
        for axis, definition in axes.items():
            require(axis in ('x', 'y', 'color'), f'axis {axis}')
            fields(definition, 'label unit scale domain ticks')
            lo, hi = definition['domain']
            scale = definition['scale']
            require(isinstance(definition['label'], str) and text(definition['unit'])
                    and number(lo) and number(hi) and lo < hi and scale in ('linear', 'log', 'category')
                    and (scale != 'log' or lo > 0), axis + ' domain, scale or labels')
            positions = []
            for tick in definition['ticks']:
                fields(tick, 'position label')
                require(number(tick['position']) and lo <= tick['position'] <= hi and text(tick['label']),
                        axis + ' tick')
                positions.append(tick['position'])
            require(positions == sorted(set(positions)), axis + ' tick order')
        for axis, order in (('x', coordinates['axes'].get('ticks')),):
            if order is not None:
                require(axes[axis]['scale'] == 'category' and
                        [t['position'] for t in axes[axis]['ticks']] == list(range(len(order))), 'ordered category axis')
        if 'breaks' in meta:
            require([t['position'] for t in axes['color']['ticks']] == meta['breaks'], 'map class thresholds')
    else:
        require(dash['axes'] == {}, 'table axes must be empty')


def current_result(registry, result_id):
    """Follow the registry's superseded map to the result a dashboard should bind now."""
    chain = [result_id]
    while chain[-1] in registry.get('superseded', {}):
        chain.append(registry['superseded'][chain[-1]])
        require(len(chain) <= len(registry['records']) + 1, 'superseded results form a cycle')
    return chain[-1]


def require_current(registry, selected):
    rid, iid = selected['result_id'], selected['item_id']
    successor = current_result(registry, rid)
    if successor != rid:
        raise ValueError(f"spec {iid} result {rid} is superseded by {successor}; "
                         f"bind result_version {state.content_hash(registry['records'][successor]['source_result'])}")


def supersede(root, gallery, old, new):
    """Record that `new` replaces `old`, so dashboards still bound to `old` are refused."""
    path, _ = p6.gallery_registry(root, gallery)
    with state.locked(path):
        _, registry = p6.gallery_registry(root, path)
        require(old in registry['records'] and new in registry['records'] and old != new,
                'supersede needs two different saved results')
        require(current_result({**registry, 'superseded': {**registry.get('superseded', {}), old: new}}, new) == new,
                'superseded results form a cycle')
        registry.setdefault('superseded', {})[old] = new
        p6.save_registry(path, registry)
    return {'superseded': old, 'by': new}


def source_item(registry, selected):
    rid, iid = selected['result_id'], selected['item_id']
    require_current(registry, selected)
    with rule('spec'):
        require(rid in registry['records'] and iid in registry['items'], f'{iid} result or item outside Gallery')
        saved = registry['records'][rid]['source_result']
        require(state.content_hash(saved) == selected['result_version'], f'{iid} result_version outside Gallery')
        item = registry['items'][iid]
        reference = item['metadata']['display_source']
        require(reference['result_id'] == rid and item['result_ids'] == [rid], f'{iid} display_source')
        block = p6.gallery_source_block(registry, reference)
        require(block['metadata']['dashboard_slice'] == selected['values'], f'{iid} dashboard_slice values')
    return saved, item, block


def exact(value, missing):
    return missing if value is None else p6.gallery_cell(value, '', {})


def prose_gate(paragraphs):
    body = '\n\n'.join(dict.fromkeys(p for p in paragraphs if p.strip()))
    policy = slop.dictionary()
    policy = {**policy, 'sourced_block_quotes': True,
              'rules': [rule for rule in policy['rules'] if rule['action'] != 'review']}
    match = next(slop.prose_matches(body, policy), None)
    if match:
        definition, occurrence = match
        line = body.splitlines()[slop.line_number(body, occurrence.start()) - 1]
        raise ValueError(f"R10 {definition['id']}: {line[:160]}")
    rhythm = slop.ja_rhythm(body)
    require(not rhythm, f'R10 {rhythm[:1]}')


def saved_prose(value, dash, block, display):
    with rule('R5'):
        require(isinstance(value, str), 'result title and notes must be strings')
        parts = STAT.split(value)
        require(not any(re.search(r'\d|\{\{', literal) for literal in parts[::2]),
                'numbers in result titles and notes require saved cell references')
        for index in range(1, len(parts), 2):
            definition = dash['cells'][parts[index]]
            path = definition['source_path']
            saved = lookup(block, path, 'saved title or note cell')
            parts[index] = p6.gallery_cell(saved, str(path[-1]), display)
        return ''.join(parts)


def prepare_slice(spec, panel, selected, item, block, memo):
    rid, iid = selected['result_id'], selected['item_id']
    if (panel['type'], panel['rule'], iid) in memo:
        return memo[panel['type'], panel['rule'], iid]
    display, meta = item['display'], block['metadata']
    kind, choice = panel['type'], display['plot_type']
    with rule('R2'):
        require(choice in RULES[kind][panel['rule']], f'{iid} plot type and rule')
    with rule('R5'):
        dash = context_values(block)
        ctx = dash['context']
        require(ctx['sample_id'] == selected['values'].get('sample', ctx['sample_id']), 'sample_id and slice')
        columns = {col['key']: col for col in item['columns']}
        original = display.get('adopted_result_version', meta.get('adopted_result_version', selected['result_version']))
        require(original == selected['result_version'], f'{iid} adopted result version')
    with rule('R1'):
        coords = None
        if choice != 'table':
            require(item['metadata']['coordinate_type'] == choice == meta['coordinate_type'], 'P6 coordinate type')
            coords = p6.figure_coordinate_table({**item, 'rows': block['rows']}, block)
        validate_geometry(kind, choice, block, coords, dash, panel['rule'])
    with rule('R5'):
        for name, ref in dash['cells'].items():
            fields(ref, 'source_path unit')
            require(ID.fullmatch(name) and text(ref['unit']), 'cell name or unit')
            lookup(block, ref['source_path'], 'saved cell ' + name)
    with rule('R9'):
        preset = spec['theme'].get('preset', 'paper')
        require(p6.publication_preset({'preset': preset}) == p6.publication_preset({'preset': display.get('preset', preset),
                                                                                 'style': display.get('style')}),
                'Gallery and dashboard presets')
        if coords:
            for axis in ('x', 'y'):
                if axis + '_limits' in display:
                    require(display[axis + '_limits'] == dash['axes'][axis]['domain'], 'P6 and dashboard axis limits')
                if axis + '_scale' in display:
                    require(display[axis + '_scale'] == dash['axes'][axis]['scale'], 'P6 and dashboard axis scale')
            if coords['axes'].get('zero_baseline'):
                axis = dash['axes']['y']
                require(axis['scale'] == 'linear' and axis['domain'][0] <= 0 <= axis['domain'][1],
                        'bars require a linear axis containing zero')
        require(text(block['title']), 'empty saved result title')
    title = saved_prose(block['title'], dash, block, display)
    notes = display.get('notes', [])
    if isinstance(notes, str):
        notes = [notes]
    require(isinstance(notes, list), 'R5 saved notes')
    notes = [saved_prose(note, dash, block, display) for note in notes]
    lang = spec['language']
    words = WORDS[lang]
    source_cells, cell_indices, targets = [], {}, {}
    labels = {
        'group': words['highlight'], 'n': words['n'], 'denominator': words['denominator'],
        **{field: p6.GALLERY_LABELS.get(field, field) if lang == 'ja' else field.replace('_', ' ')
           for field in p6.GALLERY_LABELS},
        **{field: display.get('column_labels', {}).get(field, col['label']) for field, col in columns.items()},
    }
    prose = [title, *notes, *labels.values(), *[ctx[k] for k in ('sample_label', 'population', 'period', 'unit', 'weight')],
             ctx['denominator']['label'], ctx['denominator']['unit']]
    glyphs = []

    def cell(path, *, unit='', label=None):
        key = tuple(path)
        if key not in cell_indices:
            value = lookup(block, path, 'inspection cell')
            field = path[-1]
            displayed = exact(value, words['missing'])
            label = labels.get(field, str(field).replace('_', ' ')) if label is None else label
            source_cells.append({'source_path': path, 'display': displayed, 'unit': unit, 'label': label})
            prose.extend([label, unit])
            glyphs.append(displayed)
            if isinstance(value, str) and field not in ('geometry',):
                prose.append(value)
            cell_indices[key] = len(source_cells) - 1
        return cell_indices[key]

    definitions = {tuple(v['source_path']): v['unit'] for v in dash['cells'].values()}
    base = ['metadata', 'dashboard', 'context']
    context_refs = [cell([*base, 'n'], label=words['n']),
                    cell([*base, 'denominator', 'value'], label=ctx['denominator']['label'], unit=ctx['denominator']['unit'])]
    for path, unit in definitions.items():
        cell(list(path), unit=unit)

    def target(rows, refs=()):
        keys = sorted(set.intersection(*(set(block['rows'][i]['group_keys']) for i in rows))) if rows else []
        refs = list(dict.fromkeys(refs))
        identity = str(len(targets) + 1)
        targets[identity] = {'source_rows': rows, 'cells': refs, 'group_keys': keys}
        return identity

    def row_ref(index, field):
        row = block['rows'][index]
        path = ('rows', index, field)
        unit = definitions.get(path) or columns.get(field, {}).get('unit') or (
            row.get('unit', ctx['unit']) if field in ('estimate', 'lower', 'upper', 'value', 'y') else '')
        if field == 'x' and kind == 'scatter':
            unit = meta['x_unit']
        if field == 'denominator':
            unit = ctx['denominator']['unit']
        return cell(list(path), unit=unit)

    vertices = sum(len(ring) for mark in coords['rows'] if mark['mark'] == 'polygon'
                   for ring in mark['geometry']) if coords else 0
    cap(vertices, 100000, iid + ' polygon vertices')
    if coords:
        body = render_figure(spec, kind, item, block, dash, coords, cell, row_ref, target, prose)
    else:
        view = p6.gallery_projection({**item, 'title': block['title'], 'rows': [{'result_id': rid, **r} for r in block['rows']]})
        headings = ''.join(f'<th scope="col">{escape(col["label"] + (" (" + col["unit"] + ")" if col["unit"] else ""))}</th>'
                           for col in view['columns'])
        lines = []
        for index in view['row_indices']:
            row = block['rows'][index]
            cells = []
            for column in view['columns']:
                field = column['key']
                ref = row_ref(index, field)
                detail = [row_ref(index, key) for key in row if key == 'n' or key.endswith('denominator')]
                identity = target([index], [ref, *detail])
                label = (words['missing'] if row[field] is None else p6.gallery_cell(row[field], field, display))
                cells.append(f'<td tabindex="0" data-target="{identity}">{escape(label)}</td>')
            lines.append('<tr>' + ''.join(cells) + '</tr>')
        footer = ''
        if kind == 'crosstab':
            for axis, ids in [('row', meta['row_order']), ('column', meta['column_order']), ('total', ['total'])]:
                for key in ids:
                    path = ['metadata', 'margins', axis] + ([] if axis == 'total' else [key])
                    ref = cell(path, unit=ctx['denominator']['unit'], label=f'{words["denominator"]} {key}')
                    identity = target([], [ref])
                    footer += (f'<li tabindex="0" data-target="{identity}">'
                               f'{escape(source_cells[ref]["label"])}: {escape(source_cells[ref]["display"])}</li>')
            footer = f'<ul class="margins">{footer}</ul>'
        body = f'<table><thead><tr>{headings}</tr></thead><tbody>{"".join(lines)}</tbody></table>{footer}'
    cap(len(targets), 2000, iid + ' targets')
    entry = {'title': title, 'notes': notes, 'context': ctx, 'axes': dash['axes'],
             'audit': coords['audit'] if coords else {}, 'coordinate_axes': coords['axes'] if coords else {},
             'targets': targets, 'cells': source_cells, 'context_refs': context_refs,
             'evidence_scopes': dash['evidence_scopes'], 'block_key': item['metadata']['display_source']['key'],
             'plot_type': choice}
    value = entry, body, prose, glyphs, vertices
    memo[kind, panel['rule'], iid] = value
    return value


def fmt(value):
    return format(value, '.8f').rstrip('0').rstrip('.') or '0'


def render_figure(spec, kind, item, block, dash, coords, cell, row_ref, target, prose):
    display, meta = item['display'], block['metadata']
    width, height, size = p6.PUBLICATION_PRESETS[spec['theme'].get('preset', 'paper')]
    width, height = width * 96, height * 96
    size *= 96 / 72
    padding = (size * 5.0, size * 1.8, size * 2.5, size * 4.0)
    left, top, right, bottom = padding[0], padding[1], width - padding[2], height - padding[3]
    axes = dash['axes']
    horizontal = coords['axes'].get('horizontal', False) or display.get('orientation') == 'horizontal'
    map_plot = kind == 'map'
    if map_plot:
        dx = axes['x']['domain'][1] - axes['x']['domain'][0]
        dy = axes['y']['domain'][1] - axes['y']['domain'][0]
        scale = min((right - left) / dx, (bottom - top) / dy)
        right, bottom = left + scale * dx, top + scale * dy

    def fraction(axis, value):
        domain = axes[axis]['domain']
        with rule('R1'):
            require(number(value) and domain[0] - 1e-12 <= value <= domain[1] + 1e-12
                    and (axes[axis]['scale'] != 'log' or value > 0), f'{axis} mark outside saved domain: {value}')
            lo, hi = domain
            if axes[axis]['scale'] == 'log':
                value, lo, hi = math.log(value), math.log(lo), math.log(hi)
        return (value - lo) / (hi - lo)

    def xy(x, y):
        xp, yp = fraction('x', x), fraction('y', y)
        if horizontal:
            xp, yp = yp, 1 - xp
        return left + (right - left) * xp, bottom - (bottom - top) * yp

    def pairs(points):
        return ' '.join(','.join(map(fmt, xy(*point[:2]))) for point in points)

    def line(start, end, attrs=''):
        x1, y1 = map(fmt, start)
        x2, y2 = map(fmt, end)
        return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" {attrs}/>'

    def label(x, y, value, attrs=''):
        prose.append(value)
        return f'<text x="{fmt(x)}" y="{fmt(y)}" {attrs}>{escape(value)}</text>'

    marks = coords['rows']
    series = list(dict.fromkeys(m['series'] for m in marks if 'series' in m))
    order = list(dict.fromkeys([*display.get('series_order', []), *series]))
    bounds = [t['position'] for t in axes.get('color', {}).get('ticks', [])]
    palette = []
    if 'color' in axes:
        from matplotlib import colormaps, colors
        palette = [colors.to_hex(colormaps['viridis'](i / max(1, len(bounds) - 2)))
                   for i in range(max(1, len(bounds) - 1))]
    style = {}
    for group in order:
        color, shape, dash_pattern = p6.figure_style(group, series.index(group) if group in series else 0)
        color = display.get('colors', {}).get(group, color)
        with rule('R9'):
            require(re.fullmatch(r'#[0-9A-Fa-f]{6}', color), 'P6 series color must be six-digit hex')
        style[group] = color, shape, dash_pattern
    display_groups = display.get('visible_series', order)
    dash_patterns = {'--': '7 4', '-.': '7 3 2 3', ':': '2 4', '-': 'none'}
    pieces = []
    xlo, xhi = axes['x']['domain']
    ylo, yhi = axes['y']['domain']
    fields_by_kind = {
        'histogram': ('bin_low', 'bin_high', 'count', 'width', 'density'),
        'group': ('category', 'y', 'value', 'lower', 'upper', 'n', 'numerator', 'count', 'denominator'),
        'time': ('period_label', 'value', 'n', 'numerator', 'denominator'),
        'scatter': ('x', 'y', 'n', 'lower', 'upper'), 'hexbin': ('count',),
        'map': (block.get('boundary', {}).get('geographic_key'), 'value', 'numerator', 'denominator'),
        'coefficient': ('term', 'event_time', 'estimate', 'lower', 'upper', 'n'),
    }
    visible = [m for m in marks if not m.get('series') or m['series'] in display_groups]
    ordered_marks = sorted(visible, key=lambda m: (
        m['mark'] != 'reference', order.index(m['series']) if m.get('series') in order else -1))
    for mark in ordered_marks:
        role, rows = mark['mark'], mark['source_rows']
        refs = [row_ref(i, field) for i in rows for field in fields_by_kind[kind] if field in block['rows'][i]]
        color, shape, dash_pattern = style.get(mark.get('series'), ('#707070', 'o', '-'))
        if role == 'reference':
            position, axis = mark['value'], mark['axis']
            start, end = ((xy(position, ylo), xy(position, yhi)) if axis == 'x'
                          else (xy(xlo, position), xy(xhi, position)))
            if 'institution' in mark:
                path = ['metadata', 'institutions', mark['institution']]
                refs = [cell([*path, key]) for key in ('position', 'label', 'source')]
                marker = meta['institutions'][mark['institution']]
                pieces.append(label(start[0] + 3, top + size, marker['label']))
            elif display['plot_type'] == 'event_study' and axis == 'x':
                field = 'reference_event_time' if mark['linestyle'] == '--' else 'treatment_event_time'
                refs = [cell(['metadata', field])]
            attrs = f'stroke="{color}" stroke-dasharray="{dash_patterns[mark["linestyle"]]}"'
            if refs:
                attrs += f' tabindex="0" data-target="{target(rows, refs)}"'
            pieces.append(line(start, end, attrs))
            continue
        if role == 'polygon':
            value = mark['value']
            color = '#D0D0D0' if value is None else palette[max(0, min(len(palette) - 1, bisect_right(bounds, value) - 1))]
            if not rows:
                boundary = block['boundary']
                field = boundary['geographic_key']
                offset = next(i for i, r in enumerate(boundary['rows']) if r[field] == mark['region'])
                refs = [cell(['boundary', 'rows', offset, field])]
            path = ' '.join('M' + pairs(ring) + 'Z' for ring in mark['geometry'])
            pieces.append(f'<path d="{path}" fill-rule="evenodd" fill="{color}" stroke="white"'
                          f' tabindex="0" data-target="{target(rows, refs)}"/>')
            continue
        if kind in ('group', 'coefficient') and role in ('point', 'interval', 'rectangle'):
            refs += [cell(['metadata', field]) for field in ('confidence_level', 'interval_type')]
        attrs = f'tabindex="0" data-target="{target(rows, refs)}" stroke="{color}"'
        if role == 'segment':
            pieces.append(line(xy(mark['x'], mark['y']), xy(mark['x_end'], mark['y_end']),
                               attrs + f' stroke-width="2" stroke-dasharray="{dash_patterns[dash_pattern]}"'))
        elif role == 'interval':
            pieces.append(line(xy(mark['x'], mark['lower']), xy(mark['x'], mark['upper']), attrs + ' stroke-width="2"'))
        elif role == 'rectangle':
            x1, y1 = xy(mark['x_left'], mark['y_base'])
            x2, y2 = xy(mark['x_right'], mark['y_end'])
            pieces.append(f'<rect {attrs} x="{fmt(min(x1, x2))}" y="{fmt(min(y1, y2))}"'
                          f' width="{fmt(abs(x2-x1))}" height="{fmt(abs(y2-y1))}" fill="{color}"/>')
        else:
            x, y = xy(mark['x'], mark['y'])
            pieces.append(point_shape(x, y, size * .28, shape, color, attrs, opacity=.34 if kind == 'scatter' else 1))
    if not map_plot:
        pieces += [line((left, top), (left, bottom), 'stroke="#303030"'),
                   line((left, bottom), (right, bottom), 'stroke="#303030"')]
        for axis in ('x', 'y'):
            visual_x = (axis == 'x') != horizontal
            for index, tick in enumerate(axes[axis]['ticks']):
                t = tick['position']
                x, y = xy(t, ylo) if axis == 'x' else xy(xlo, t)
                ref = cell(['metadata', 'dashboard', 'axes', axis, 'ticks', index, 'position'], unit=axes[axis]['unit'])
                attrs = f'tabindex="0" data-target="{target([], [ref])}"'
                pieces.append(label(x if visual_x else left - 5, bottom + size if visual_x else y + size * .25,
                                    tick['label'], attrs + f' text-anchor="{"middle" if visual_x else "end"}"'))
            title = axes[axis]['label']
            if title:
                prose.append(axes[axis]['unit'])
                title += ' (' + axes[axis]['unit'] + ')'
                pieces.append(label((left + right) / 2 if visual_x else size, height - size if visual_x else top - 4, title,
                                    'text-anchor="middle"' if visual_x else ''))
    legend = []
    if display.get('legend', True):
        for group in order:
            if group and group in display_groups:
                caption = display.get('series_labels', {}).get(group, group)
                prose.append(caption)
                color, shape, pattern = style[group]
                symbol = point_shape(8, 8, 4, shape, color, f'stroke="{color}"')
                segment = line((1, 8), (15, 8), f'stroke="{color}" stroke-dasharray="{dash_patterns[pattern]}"')
                legend.append(f'<li><svg viewBox="0 0 16 16" aria-hidden="true">{segment}{symbol}</svg>{escape(caption)}</li>')
    if 'color' in axes:
        prose.extend([axes['color']['label'], axes['color']['unit']])
        if axes['color']['label']:
            legend.append(f'<li>{escape(axes["color"]["label"])} ({escape(axes["color"]["unit"])})</li>')
        for index, (low, high) in enumerate(zip(axes['color']['ticks'], axes['color']['ticks'][1:])):
            refs = [cell(['metadata', 'dashboard', 'axes', 'color', 'ticks', j, 'position'],
                         unit=axes['color']['unit']) for j in (index, index + 1)]
            legend.append(f'<li tabindex="0" data-target="{target([], refs)}"><svg viewBox="0 0 16 16" aria-hidden="true">'
                          f'<rect width="16" height="16" fill="{palette[index]}"/></svg>{escape(low["label"])}–{escape(high["label"])}</li>')
        if map_plot:
            words = WORDS[spec['language']]
            legend.append('<li><svg viewBox="0 0 16 16" aria-hidden="true">'
                          f'<rect width="16" height="16" fill="#D0D0D0"/></svg>{escape(words["missing"])}</li>')
            if coords['audit']['unmatched_regions']:
                unmatched = ', '.join(coords['audit']['unmatched_regions'])
                legend.append(f'<li>{escape(words["unmatched"])}: {escape(unmatched)}</li>')
    return (f'<svg class="plot" role="group" viewBox="0 0 {fmt(width)} {fmt(height)}"'
            f' font-size="{fmt(size)}">{"".join(pieces)}</svg>' +
            (f'<ul class="legend">{"".join(legend)}</ul>' if legend else ''))


def point_shape(x, y, r, shape, color, attrs, *, opacity=1):
    attrs += f' fill="{color}" opacity="{opacity}"'
    if shape == 'o':
        return f'<circle {attrs} cx="{fmt(x)}" cy="{fmt(y)}" r="{fmt(r)}"/>'
    points = {
        '^': [(0, -1), (1, 1), (-1, 1)], 'v': [(-1, -1), (1, -1), (0, 1)],
        's': [(-1, -1), (1, -1), (1, 1), (-1, 1)], 'D': [(0, -1), (1, 0), (0, 1), (-1, 0)],
        'P': [(-.4, -1), (.4, -1), (.4, -.4), (1, -.4), (1, .4), (.4, .4),
              (.4, 1), (-.4, 1), (-.4, .4), (-1, .4), (-1, -.4), (-.4, -.4)],
    }[shape]
    coordinates = ' '.join(f'{fmt(x + r * dx)},{fmt(y + r * dy)}' for dx, dy in points)
    return f'<polygon {attrs} points="{coordinates}"/>'


def project_package(root, spec, gallery, record, manifest):
    with rule('R5'):
        gallery_path, registry = p6.gallery_registry(root, gallery)
        record_body = record.read_bytes()
        require(isinstance(read_json(record_body), dict) and sha(record_body) == spec['data']['version'],
                'data record SHA-256 differs from spec')
        require(local_path(manifest.relative_to(root).as_posix()) and manifest.is_file(), 'project manifest')
    records, items = {}, {}
    for panel in spec['panels']:
        for selected in panel['slices']:
            saved, item, block = source_item(registry, selected)
            rid, iid = selected['result_id'], selected['item_id']
            with rule('R5'):
                require(item['rows'] == p6.gallery_source_rows(registry, item['metadata']['display_source']),
                        f'{iid} Gallery rows differ from saved block')
            if item['display']['plot_type'] != 'table':
                with rule('R1'):
                    coords = p6.figure_coordinate_table({**item, 'rows': block['rows']}, block)
                    require(item['coordinate_table'] == {**coords, 'result_fingerprint': selected['result_version']},
                            f'{iid} Gallery coordinates or result fingerprint differ from saved P6 marks')
            records[rid] = {'source_result': saved}
            items[iid] = {key: item[key] for key in ('id', 'columns', 'display', 'result_ids')}
            items[iid]['metadata'] = {k: item['metadata'][k] for k in ('display_source', 'coordinate_type')
                                      if k in item['metadata']}
    lock = root / 'pixi.lock'
    manifest_name = manifest.relative_to(root).as_posix()
    package = {
        'spec': spec, 'records': records, 'items': items, 'data_record': base64.b64encode(record_body).decode('ascii'),
        'inputs': {'gallery': state.digest(gallery_path), 'lock': state.digest(lock), 'manifest': state.digest(manifest),
                   'manifest_path': manifest_name, 'spec': state.content_hash(spec), 'template': state.digest(TEMPLATE),
                   'generator': state.digest(Path(__file__)), 'font': spec['theme']['sha256']},
    }
    return package



def validate_finding(root, stub, gallery, *, spec=None, finding_id=None):
    """Verify the downloaded evidence against the adopted Gallery and saved scope."""
    with rule('R4'):
        fields(stub, 'schema project_id finding_id panel_id slice_id slice_values data_version result_version scope_id evidence finding')
        require(stub['schema'] == 'ers-dashboard-finding-v1' and stub['finding_id'] == finding_id, 'finding schema or ID')
        require(all(ID.fullmatch(stub[key]) for key in ('project_id', 'panel_id', 'slice_id', 'scope_id'))
                and all(HASH.fullmatch(stub[key]) for key in ('data_version', 'result_version')), 'finding identity')
        finding = stub['finding']
        fields(finding, 'observation population period denominator unit n_observations n_entities result_id artifact_id source_rows')
        if spec is not None:
            validate_spec(spec)
            require(spec['project_id'] == stub['project_id'] and spec['data']['version'] == stub['data_version'],
                    'project ID or data version differs from adopted spec')
            panel = next((p for p in spec['panels'] if p['id'] == stub['panel_id']), None)
            require(panel is not None, 'finding panel outside spec')
            slice_ = next((s for s in panel['slices'] if s['id'] == stub['slice_id']), None)
            require(slice_ is not None and (slice_['values'], slice_['result_id'], slice_['result_version'], slice_['item_id'])
                    == (stub['slice_values'], finding['result_id'], stub['result_version'], finding['artifact_id']),
                    'finding slice, artifact or result version differs from adopted spec')
        _, registry = p6.gallery_registry(root, gallery)
        selected = {'result_id': finding['result_id'], 'item_id': finding['artifact_id'],
                    'result_version': stub['result_version'], 'values': stub['slice_values']}
        try:
            result, item, block = source_item(registry, selected)
        except ValueError as error:
            raise ValueError('R4 ' + str(error)) from error
        require(result['provenance']['data_record']['sha256'] == stub['data_version'], 'finding data version')
        require(item['rows'] == p6.gallery_source_rows(registry, item['metadata']['display_source']), 'Gallery evidence rows')
        scopes = context_values(block)['evidence_scopes']
        scope = next((row for row in scopes if row['id'] == stub['scope_id']), None)
        require(scope is not None and all(finding[key] == scope[key] for key in (
            'population', 'period', 'denominator', 'unit', 'n_observations', 'n_entities', 'source_rows')),
            'finding scope and saved row set')
        require(isinstance(stub['evidence'], list) and stub['evidence'], 'finding evidence cells')
        cells = []
        for entry in stub['evidence']:
            fields(entry, 'row field')
            row, field = entry['row'], entry['field']
            require(integer(row) and row in scope['source_rows'] and text(field)
                    and field in block['rows'][row] and field != 'group_keys', 'finding evidence row and field')
            cells.append((row, field))
        unique(cells, 'evidence cell')
        require(sorted({row for row, _ in cells}) == scope['source_rows'], 'finding evidence does not cover the scope')
        identity = finding_id or 'F-000'
        p6.exploration_findings({'result_id': finding['result_id'], 'exploration': {'findings': {identity: finding}}}, [item])
        prose_gate([finding['observation']])
        return finding


def command_for(package):
    command = ['pixi', 'run', '--locked', 'python', 'harness/research.py', '--root', '.', '--profile',
               'dashboard', package['inputs']['manifest_path']]
    return shlex.join(command)


def prepare(package):
    with rule('R6'):
        fields(package, 'spec records items data_record inputs', 'embedded_resources')
    spec = validate_spec(package['spec'])
    with rule('R5'):
        data_version = spec['data']['version']
        data_record = base64.b64decode(package['data_record'], validate=True)
        require(sha(data_record) == data_version and isinstance(read_json(data_record), dict), 'embedded data record SHA-256')
    with rule('R6'):
        inputs = package['inputs']
        fields(inputs, 'gallery lock manifest manifest_path spec template generator font')
        require(all(HASH.fullmatch(value) for key, value in inputs.items() if key != 'manifest_path'),
                'input fingerprints')
        require(local_path(inputs['manifest_path']), 'rebuild manifest requires a project-relative path')
        require(inputs['template'] == state.digest(TEMPLATE) and inputs['generator'] == state.digest(Path(__file__)),
                'template or generator version differs')
        require(inputs['spec'] == state.content_hash(spec), 'saved spec SHA-256 differs')
        require(inputs['font'] == spec['theme']['sha256'], 'saved font SHA-256 differs')
    payload = {'schema': 'ers-dashboard-payload-v1', 'project_id': spec['project_id'], 'title': spec['title'],
               'language': spec['language'], 'generated_at': spec['generated_at'], 'data': spec['data'],
               'command': command_for(package), 'dimensions': spec['dimensions'], 'panels': [],
               'results': {}, 'displays': {}, 'words': WORDS[spec['language']]}
    templates, memo, prose, glyphs = {}, {}, [spec['title'], spec['data']['label'], *payload['words'].values()], []
    total_targets = vertices = 0
    for dimension in spec['dimensions'].values():
        prose.extend([dimension['label'], *(option['label'] for option in dimension['options'])])
    for panel in spec['panels']:
        panel_body = {**panel, 'slices': []}
        prose.append(panel['question'])
        common = None
        for selected in panel['slices']:
            saved, item, block = source_item(package, selected)
            rid, rv = selected['result_id'], selected['result_version']
            with rule('R5'):
                require(saved['provenance']['data_record']['sha256'] == data_version, f'{rid} data record SHA-256 differs')
            payload['results'][rid] = {'id': rid, 'version': rv}
            with rule('R5'):
                entry, body, public_text, characters, count = prepare_slice(spec, panel, selected, item, block, memo)
            scale = (entry['plot_type'], entry['axes'], entry['coordinate_axes'].get('horizontal'),
                     item['display'].get('orientation'))
            require(common is None or common == scale, f'R1 {panel["id"]} slices must share saved geometry and scales')
            common = scale
            key = selected['item_id']
            payload['displays'][key] = entry
            dom_id = 'slice-' + '-'.join(sha(part.encode())[:16] for part in
                                          (spec['project_id'], panel['id'], selected['id']))
            panel_body['slices'].append({**selected, 'template': dom_id})
            body = re.sub(r'data-target="(\d+)"', lambda match: f'id="{dom_id}-{match[1]}" {match[0]}', body)
            templates[dom_id] = f'<template id="{dom_id}">{body}</template>'
            prose.extend(public_text)
            glyphs.extend(characters)
            total_targets += len(entry['targets'])
            vertices += count
        payload['panels'].append(panel_body)
    cap(total_targets, 30000, 'total targets')
    cap(vertices, 100000, 'polygon vertices')
    return payload, templates, prose, glyphs


def codepoints(strings):
    return sorted({ord(c) for value in strings for c in value if c not in '\r\n\t'})


def font_subset(path, index, characters):
    from fontTools import subset
    from fontTools.ttLib import TTFont

    with rule('R9'):
        with path.open('rb') as stream:
            collection = stream.read(4) == b'ttcf'
        require(collection or index == 0, 'standalone font requires face_index 0')
        with TTFont(path, fontNumber=index, recalcTimestamp=False) as face:
            missing = set(characters) - face.getBestCmap().keys()
            require(not missing, 'font lacks glyphs ' + ''.join(map(chr, sorted(missing))))
            options = subset.Options()
            options.recalc_timestamp = False
            operation = subset.Subsetter(options)
            operation.populate(unicodes=characters)
            operation.subset(face)
            face.flavor = 'woff'
            out = io.BytesIO()
            face.save(out, reorderTables=True)
            return base64.b64encode(out.getvalue()).decode('ascii')


class Page(HTMLParser):
    """Collect text and active resource references from the delivered file."""
    def __init__(self, body):
        super().__init__()
        self.paragraphs = []
        self.resources = []
        self._skip = None
        self._text = []
        self.feed(body)
        self.flush()

    def flush(self):
        self.paragraphs.append(''.join(self._text).strip())
        self._text.clear()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag in ('script', 'style', 'code', 'pre'):
            self._skip = tag
        if tag in ('h1', 'h2', 'h3', 'p', 'li', 'dt', 'dd', 'td', 'th', 'text', 'title', 'button', 'summary'):
            self.flush()
        for name, value in attributes:
            if value and name in ('aria-label', 'placeholder', 'title', 'alt'):
                self.paragraphs.append(value)
            if (name in ('src', 'srcset', 'poster', 'action', 'formaction', 'data', 'background', 'ping', 'xlink:href')
                    or name == 'href' and not (value or '').startswith('#')
                    or name.startswith('on')):
                self.resources.append((tag, name))
        if tag in ('link', 'base', 'iframe', 'object', 'embed', 'image', 'use', 'video', 'audio', 'img'):
            self.resources.append((tag, 'resource'))
        if tag == 'meta' and (attrs.get('http-equiv') or '').lower() == 'refresh':
            self.resources.append((tag, 'refresh'))

    def handle_endtag(self, tag):
        if self._skip == tag:
            self._skip = None
        if tag in ('h1', 'h2', 'h3', 'p', 'li', 'dt', 'dd', 'td', 'th', 'text', 'title', 'button', 'summary'):
            self.flush()

    def handle_data(self, value):
        if not self._skip:
            self._text.append(value)


def section(tag, identity, body):
    match = re.search(rf'<{tag} id="{identity}"[^>]*>(.*?)</{tag}>', body, re.S)
    require(match is not None, f'R6 missing {identity}')
    return match[1]


def stylesheet_font(body):
    match = re.search(r'data:font/woff;base64,([A-Za-z0-9+/=]+)', body)
    require(match is not None, 'R7 embedded WOFF')
    return match[1]


def frame(package, payload, templates, font, license_text):
    spec, words = package['spec'], payload['words']
    section_links, panels = [], []
    for panel in payload['panels']:
        pid, question = panel['id'], escape(panel['question'])
        section_links.append(f'<li><a href="#panel-{pid}">{question}</a></li>')
        dims = ', '.join(spec['dimensions'][axis]['label'] for axis in panel['dimensions'])
        default = next(row for row in panel['slices'] if row['id'] == panel['default_slice'])
        title = payload['displays'][default['item_id']]['title']
        panels.append(
            f'<section class="panel" id="panel-{pid}" data-panel="{pid}"><p class="question">{question}</p>'
            f'<h2>{escape(title)}</h2><div class="chart"></div><p class="context"></p><p class="result"></p>'
            f'<p class="dimensions">{escape(words["dimensions"])}: {escape(dims or words["fixed"])}</p>'
            '<p class="changed" aria-live="polite" hidden></p>'
            '<div class="details"><p class="inspect" aria-live="polite"></p>'
            f'<label>{escape(words["observation"])}<textarea rows="2"></textarea></label>'
            f'<button class="save" type="button">{escape(words["save"])}</button>'
            '<p class="feedback" aria-live="polite"></p></div></section>')
    template = string.Template(TEMPLATE.read_text(encoding='utf-8'))
    width, height, size = p6.PUBLICATION_PRESETS[spec['theme'].get('preset', 'paper')]
    return template.substitute(
        lang=spec['language'], title=escape(spec['title']), font=font, font_size=size,
        ratio=f'{width} / {height}', data_label=escape(words['data']), data=escape(spec['data']['label']),
        data_version=spec['data']['version'], command_label=escape(words['command']), command=escape(payload['command']),
        toc_label=escape(words['contents']), filter_label=escape(words['filters']),
        license_label=escape(words['license']), license=escape(license_text), toc=''.join(section_links),
        panels='\n'.join(panels), templates='\n'.join(templates.values()),
        source=embedded(package), payload=embedded(payload))


def verify(body, *, expected_record=None, prepared=None):
    with rule('R8'):
        cap(len(body), 8 * MIB, 'HTML bytes')
    with rule('R6'):
        html = body.decode('utf-8')
        require('\r' not in html, 'HTML requires UTF-8 and LF')
    page = Page(html)
    with rule('R7'):
        require(not page.resources, f'active external resource or event attribute {page.resources[:1]}')
        font = stylesheet_font(html)
        require(not re.search(r'@import\b|\blocal\s*\(|\burl\s*\((?!["\']?data:font/woff;base64,)', section('style', 'theme', html), re.I),
                'stylesheet resource or system font')
        require('connect-src &#39;none&#39;' in html or "connect-src 'none'" in html, 'offline CSP')
    cap(len(font), int(1.5 * MIB), 'base64 font bytes')
    with rule('R6'):
        raw_source = section('script', 'dashboard-source', html)
        raw_payload = section('script', 'dashboard-payload', html)
        package = read_json(raw_source)
        submitted = read_json(raw_payload)
        require(raw_source == embedded(package) and raw_payload == embedded(submitted), 'canonical embedded JSON')
    payload, templates, prose, glyphs = prepared if prepared is not None else prepare(package)
    markup_bytes = len('\n'.join(templates.values()).encode())
    data_bytes = len(raw_source.encode()) + len(raw_payload.encode()) + markup_bytes
    cap(data_bytes, 6 * MIB, 'SVG, tables and embedded data bytes')
    cap(len(body) - data_bytes - len(font), MIB // 2, 'frame, CSS, JavaScript and license bytes')
    with rule('R10'):
        dynamic = []
        for display in submitted.get('displays', {}).values():
            dynamic.extend([display['title'], *display['notes']])
            for item in display['cells']:
                dynamic.extend([item['label'], item['unit'], item['display']])
        prose_gate([*prose, *page.paragraphs, *dynamic])
    license_text = section('pre', 'font-license', html)
    from html import unescape
    license_text = unescape(license_text)
    require(text(license_text), 'R9 font license')
    canonical = frame(package, payload, templates, font, license_text)
    characters = codepoints([*prose, *glyphs, *Page(canonical).paragraphs, '0123456789: /,·–—−+%().→=_'])
    from fontTools.ttLib import TTFont, TTLibError
    with rule('R9'):
        try:
            with TTFont(io.BytesIO(base64.b64decode(font, validate=True))) as face:
                require(face.flavor == 'woff' and set(characters) <= face.getBestCmap().keys(),
                        'embedded WOFF is missing dashboard glyphs')
        except TTLibError as exc:
            raise ValueError('invalid WOFF font') from exc
        resource_hashes = package.get('embedded_resources')
    require(resource_hashes == {'woff': sha(base64.b64decode(font)), 'license': sha(license_text.encode())},
            'R9 embedded font or license SHA-256 differs')
    for key in ('generated_at', 'command'):
        require(submitted.get(key) == payload[key], f'R6 {key} differs from fixed input')
    for key in ('data', 'displays', 'results'):
        require(submitted.get(key) == payload[key], f'R5 {key} differs from embedded saved result')
    require(submitted == payload, 'R6 embedded dashboard representation differs')
    for identity, expected in templates.items():
        actual = '<template id="' + identity + '">' + section('template', identity, html) + '</template>'
        if actual == expected:
            continue
        styling = r' (?:stroke|fill|stroke-dasharray|font-size|viewBox|opacity)="[^"]*"'
        if re.sub(styling, '', actual) == re.sub(styling, '', expected):
            raise ValueError(f'R9 {identity} P6 styling differs')
        if '<table>' in expected or re.sub(r'>[^<]+<', '><', actual) == re.sub(r'>[^<]+<', '><', expected):
            raise ValueError(f'R5 {identity} display cells differ')
        raise ValueError(f'R1 {identity} P6 geometry or target differs')
    if html != canonical:
        if (section('style', 'theme', html) != section('style', 'theme', canonical)
                or re.findall(r'<(?:h2|p class="context")[^>]*>.*?</(?:h2|p)>', html)
                != re.findall(r'<(?:h2|p class="context")[^>]*>.*?</(?:h2|p)>', canonical)):
            raise ValueError('R9 theme or panel context differs')
        if any(section('script', identity, html) != section('script', identity, canonical)
               for identity in ('dashboard-interaction', 'dashboard-ui')):
            raise ValueError('R7 approved offline scripts differ')
        raise ValueError('R6 HTML frame differs')
    record = {
        'schema': 'ers-dashboard-version-v1', 'project_id': payload['project_id'],
        'generated_at': payload['generated_at'], 'data_version': payload['data']['version'],
        'command': payload['command'], 'results': payload['results'], 'inputs': package['inputs'],
        'panels': len(payload['panels']), 'slices': len(templates), 'html_sha256': sha(body),
        'woff_sha256': sha(base64.b64decode(font)),
    }
    require(expected_record is None or expected_record == record, 'R6 version record or HTML SHA-256 differs')
    return record


def build(root, spec, gallery, data_record, manifest, output, record):
    with rule('spec'):
        spec = validate_spec(read_json(spec.read_bytes()))
    package = project_package(root, spec, gallery, data_record, manifest)
    prepared = prepare(package)
    payload, templates, prose, glyphs = prepared
    with rule('R9'):
        theme = spec['theme']
        font_path = root / state.relative(root, theme['font'])
        require(state.digest(font_path) == theme['sha256'], 'adopted font SHA-256 differs')
        license_text = (root / state.relative(root, theme['license'])).read_text(encoding='utf-8')
        placeholder = frame(package, payload, templates, '', license_text)
        characters = codepoints([*prose, *glyphs, *Page(placeholder).paragraphs, '0123456789: /,·–—−+%().→=_'])
        font = font_subset(font_path, theme['face_index'], characters)
    package['embedded_resources'] = {'woff': sha(base64.b64decode(font)), 'license': sha(license_text.encode())}
    body = frame(package, payload, templates, font, license_text).encode('utf-8')
    version = verify(body, prepared=prepared)
    require(output.resolve() != record.resolve(), 'spec HTML and version require different outputs')
    output.parent.mkdir(parents=True, exist_ok=True)
    record.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as stream:
        staged = Path(stream.name)
        stream.write(body)
    try:
        state.save(record, version)
        os.replace(staged, output)
    finally:
        staged.unlink(missing_ok=True)
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest='operation', required=True)
    generator = subcommands.add_parser('build')
    generator.add_argument('--root', type=Path, default=Path.cwd())
    for key in ('spec', 'gallery', 'data-record', 'manifest', 'output', 'record'):
        generator.add_argument('--' + key, type=Path, required=True)
    successor = subcommands.add_parser('supersede')
    successor.add_argument('--root', type=Path, default=Path.cwd())
    successor.add_argument('--gallery', type=Path, required=True)
    successor.add_argument('old')
    successor.add_argument('new')
    checker = subcommands.add_parser('check')
    checker.add_argument('html', type=Path)
    checker.add_argument('--record', type=Path)
    args = parser.parse_args()
    try:
        if args.operation == 'build':
            root = args.root.resolve()
            paths = [(root / getattr(args, key)).resolve() for key in
                     ('spec', 'gallery', 'data_record', 'manifest', 'output', 'record')]
            result = build(root, *paths)
        elif args.operation == 'supersede':
            result = supersede(args.root.resolve(), args.gallery, args.old, args.new)
        else:
            record = args.record or args.html.with_name('version.json')
            expected = read_json(record.read_bytes()) if args.record or record.exists() else None
            result = verify(args.html.read_bytes(), expected_record=expected)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(dumps(result))


if __name__ == '__main__':
    main()
