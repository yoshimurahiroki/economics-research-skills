#!/usr/bin/env python3
"""Normalize saved scientific results and generate existing research DAG stages."""
from __future__ import annotations
import argparse
import ast
from decimal import Decimal, InvalidOperation, localcontext, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_DOWN
import copy
import gzip
import hashlib
import html
import io
import json
import math
import os
import re
import sys
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

import state
import research_evidence as evidence

NAME=re.compile(r'^[A-Za-z][A-Za-z0-9_-]*$')
FMT=re.compile(r'^(?:\.[0-9]{1,2})?[fge]$')
TOKEN=re.compile(r'\{\{stat:([A-Za-z][A-Za-z0-9_-]*)\}\}|\{\{(table|figure)\}\}|\{\{definition:([A-Za-z][A-Za-z0-9_-]*)\}\}')
GALLERY_KINDS = ('descriptive', 'sample_composition', 'distribution', 'time_series',
                 'group_comparison', 'coefficient', 'event_study', 'robustness',
                 'alternative_specification', 'table', 'figure', 'att_gt', 'cohort_event',
                 'parallel_trends', 'rdd', 'iv_first_stage', 'iv_reduced_form', 'iv_confidence_set',
                 'scm', 'scm_gap', 'scm_placebo', 'binned_scatter', 'smd', 'structural', 'geo')
PLOT_TYPES = ('table', 'bar', 'histogram', 'line', 'scatter', 'hexbin', 'curve', 'step', 'area', 'coefficient', 'event_study', 'density', 'ecdf', 'box',
              'att_gt', 'cohort_event', 'parallel_trends', 'rdd', 'iv_first_stage', 'iv_reduced_form',
              'iv_confidence_set', 'scm', 'scm_gap', 'scm_placebo', 'binned_scatter', 'smd', 'structural', 'geo')
GALLERY_RENDER_VERSION = 23
PUBLICATION_PRESETS = {'paper': (6.3, 3.9, 11), 'projection': (12.8, 7.2, 28)}
FIGURE_DPI = 300
FIGURE_PALETTE = ('#0072B2', '#D55E00', '#009E73', '#CC79A7', '#E69F00', '#332288')
FIGURE_STYLES = (('o', '--'), ('^', '-'), ('s', '-.'), ('D', ':'), ('v', '--'), ('P', '-'))
FIGURE_ROLES = {'control': 0, 'treated': 1, 'pre': 0, 'post': 1}
COORDINATE_PLOTS = {'line', 'bar', 'histogram', 'scatter', 'hexbin', 'curve', 'step', 'coefficient', 'event_study', 'geo'}
JAPANESE_FONT_FAMILIES = ('Noto Sans CJK JP', 'Noto Sans JP', 'Source Han Sans JP', 'IPAexGothic', 'IPAGothic', 'IPAPGothic',
                         'TakaoPGothic', 'TakaoGothic', 'BIZ UDPGothic', 'Yu Gothic', 'Meiryo', 'Hiragino Sans', 'MS Gothic')
DISPLAY_FIELDS = {'title', 'column_order', 'column_labels', 'formats', 'row_order',
                  'sort_by', 'ascending', 'notes', 'plot_type', 'x', 'y', 'lower', 'upper',
                  'series', 'visible_series', 'selected_result_ids', 'x_label', 'y_label',
                  'x_limits', 'y_limits', 'x_scale', 'y_scale', 'colors', 'legend',
                  'legend_location', 'width', 'height', 'orientation', 'style', 'font_size',
                  'series_order', 'series_labels', 'preset', 'table_number', 'latex_label',
                  'model_column', 'model_labels', 'model_order', 'outcome_column', 'column_groups',
                  'term_labels', 'term_order', 'term_column', 'panels', 'statistic_rows', 'show_se', 'show_ci',
                  'show_p', 'show_stars', 'digits', 'component', 'cohort', 'time', 'value',
                  'geometry', 'x_lower', 'x_upper', 'color_label', 'facet', 'note_fields',
                  'path_order', 'point_label'}
GALLERY_FILTERS = ('result_id', 'sample', 'comparison', 'outcome', 'specification', 'period', 'adoption')
EXECUTED_DEFINITION_FIELDS = ('computation', 'variables', 'data_construction',
    'orthogonal_score', 'heterogeneity', 'policy', 'experimental_design')
RESULT_DEFINITION_FIELDS = (
    'run_id', 'specification_id', 'sample', 'population', 'observation_unit',
    'analysis_unit', 'treatment_recipient', 'delivery_actor',
    'comparison', 'period', 'variables', 'measurement_units', 'estimand',
    'inference', 'weights', 'denominator', 'bin_edges', 'interval_closure',
    'quantile_convention', 'observations', 'outcome', 'specification', 'estimator',
    'n', 'n_clusters', 'fixed_effects', 'controls', 'sample_policy', 'unit',
    'ci_kind', 'interval_type', 'confidence_level', 'reference_time', 'reference_event_time',
    'reference_distribution', 'degrees_of_freedom', 'cluster', 'clustering',
    'treatment_group', 'control_group', 'comparison_group', 'assignment_unit',
    'inference_unit', 'treatment_history', 'time_structure', 'cohort',
    'aggregation', 'aggregation_weights', 'cohort_contributions', 'base_period',
    'anticipation', 'treatment_time', 'treatment_event_time', 'cutoff', 'bandwidth', 'weight_type',
    'weight_normalization', 'covariance_kind', 'covariance_type', 'instruments', 'official_function', 'effective_options',
    'result_format_version', 'scenario', 'parameter_definition', 'identification', 'reference_lines',
    'report_role', 'selection_status', 'method_selection',
    'model_contract', 'model_mappings', 'knowledge_ids', 'equations', 'notation', 'parameter_roles',
    'assumptions', 'normalization', 'equilibrium_selection', 'welfare_definition', 'horizon',
    'computation', 'data_construction', 'outcome_unit', 'threshold', 'threshold_unit',
    'effect_scale', 'scale_factor', 'target_parameter', 'dose_unit', 'dose_support',
    'dose_est_method', 'parallel_trends_type', 'dose_time_invariant', 'dose_aggregation',
    'dose_cohort_independence', 'identified_set', 'confidence_region', 'confidence_target',
    'outcome_support', 'monotonicity', 'mapping', 'p_treat', 'min_prob',
    'eligible_population', 'trimming', 'official_plot', 'policy', 'experimental_design',
    'orthogonal_score', 'heterogeneity')
COMPARISON_FIELDS = (
    'estimand', 'population', 'sample', 'observation_unit', 'assignment_unit',
    'analysis_unit', 'treatment_recipient', 'delivery_actor',
    'comparison', 'comparison_group', 'treatment_group', 'control_group', 'period',
    'outcome', 'variables', 'unit', 'measurement_units', 'treatment_history', 'time_structure',
    'weights', 'weight_type', 'weight_normalization', 'aggregation',
    'aggregation_weights', 'cohort', 'cohort_contributions', 'base_period',
    'reference_time', 'reference_event_time', 'anticipation', 'inference_unit',
    'cluster', 'clustering', 'inference', 'interval_type', 'confidence_level',
    'model_contract', 'parameter_definition', 'parameter_roles', 'normalization',
    'equilibrium_selection', 'welfare_definition', 'horizon', 'computation',
    'outcome_unit', 'threshold', 'threshold_unit', 'effect_scale', 'scale_factor',
    'target_parameter', 'dose_unit', 'dose_support', 'dose_est_method',
    'parallel_trends_type', 'dose_time_invariant', 'dose_aggregation', 'dose_cohort_independence',
    'identified_set', 'confidence_region', 'confidence_target',
    'outcome_support', 'monotonicity', 'mapping', 'p_treat', 'min_prob',
    'eligible_population', 'trimming', 'policy', 'experimental_design',
    'orthogonal_score', 'heterogeneity')
GALLERY_LABELS = {'variable': '変数', 'term': '項目', 'group': '群', 'period': '期間', 'quantile': '分位点',
                  'event_time': '導入からの期数', 'mean': '平均', 'sd': '標準偏差', 'median': '中央値',
                  'q25': '25%点', 'q50': '50%点', 'q75': '75%点', 'estimate': '推定値',
                  'se': '標準誤差', 'ci_low': '区間下端', 'ci_high': '区間上端', 'p_value': 'p 値',
                  'n': '観測数', 'unit': '単位', 'stage': '段階', 'dose': '処置強度', 'n_missing': '欠損数', 'n_zero': 'ゼロの件数',
                  'value': '値', 'middle': '中央値', 'count': '件数', 'density': '密度', 'bin_mid': '階級の中央',
                  'min': '最小値', 'max': '最大値', 'difference': '平均差', 'standard_error': '標準誤差',
                  'conf_low': '区間下端', 'conf_high': '区間上端', 'smd': '標準化平均差', 'n_entities': '対象数'}


def gallery_registry(root, path):
    """Load the saved catalogue; producer paths are provenance, not parsed inputs."""
    root = Path(root).resolve(strict=True)
    path = Path(path)
    if path.is_absolute():
        path = path.relative_to(root)
    path = root / state.relative(root, path.as_posix())
    registry = load(path)
    if not isinstance(registry, dict) or registry.get('schema') != 'research-artifact-registry-v1':
        raise ValueError('gallery requires a saved research-artifact-registry-v1 registry')
    if not isinstance(registry.get('records'), dict) or not isinstance(registry.get('items', {}), dict):
        raise ValueError('registry records and items must be objects')
    validate_superseded(registry)
    return path, registry


def validate_superseded(registry):
    """The superseded map sends a saved result to the saved result that replaces it, without cycles."""
    superseded = registry.get('superseded', {})
    if not isinstance(superseded, dict):
        raise ValueError('registry superseded must be an object')
    for old, new in superseded.items():
        if not (isinstance(new, str) and old in registry['records'] and new in registry['records'] and old != new):
            raise ValueError('registry superseded maps a saved result to a different saved result: ' + str(old))
    for old in superseded:
        seen = {old}
        while superseded.get(old) is not None:
            old = superseded[old]
            if old in seen:
                raise ValueError('registry superseded results form a cycle')
            seen.add(old)


def supersede_replaced_results(registry, prepared):
    """Mark the old result superseded when an item moves from one saved result to another."""
    superseded = registry.setdefault('superseded', {})
    for item_id, item in prepared.items():
        old_ids = registry.get('items', {}).get(item_id, {}).get('result_ids', [])
        new_ids = item.get('result_ids', [])
        if len(old_ids) == 1 and len(new_ids) == 1 and old_ids != new_ids and new_ids[0] in registry['records']:
            old, new = old_ids[0], new_ids[0]
            if old in registry['records'] and old not in superseded and new not in superseded:
                chain = new
                while chain in superseded:
                    chain = superseded[chain]
                if chain != old:
                    superseded[old] = new
    if not superseded:
        del registry['superseded']


def adopted_statistics(root, manifest):
    """Resolve material IDs against the adopted Gallery statistics and producer versions."""
    adoption = load(root / state.relative(root, manifest))
    if adoption['decision'] != 'adopted':
        raise ValueError('Curation requires an adopted result manifest')
    path, registry = gallery_registry(root, adoption['gallery_registry'])
    results = {}
    generation = state.file_identity(path)[3]
    for ident, key in adoption['curation_results'].items():
        if not re.fullmatch(r'R-[0-9]+', ident):
            raise ValueError('Invalid adopted result ID: ' + ident)
        result_id = key.split('.', 1)[0]
        if result_id in registry.get('superseded', {}):
            raise ValueError('Adoption references a superseded result: ' + result_id)
        statistic = registry['statistics'][key]
        record = registry['records'][result_id]
        results[ident] = {**statistic, 'version': state.content_hash([statistic, record]),
                          'path': path.relative_to(root).as_posix(), 'generation': generation}
    return results


def gallery_source_block(registry, reference):
    """Find a display block retained inside the producing saved result."""
    if not isinstance(reference, dict) or set(reference) != {'result_id', 'key'}:
        raise ValueError('display row reference requires result_id and key')
    result_id, keys = reference['result_id'], reference['key']
    if not isinstance(result_id, str) or not isinstance(keys, list):
        raise ValueError('display row reference requires a result ID and JSON key path')
    return evidence.lookup(registry, ['records', result_id, 'source_result', *keys], 'display row reference')


def gallery_source_rows(registry, reference):
    block = gallery_source_block(registry, reference)
    result_id = reference['result_id']
    if not isinstance(block, dict) or 'rows' not in block:
        return None
    rows = block['rows']
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError('saved display rows must be an array of objects')
    return [{'result_id': result_id, **copy.deepcopy(row)} for row in rows]


def expand_registry(registry):
    """Restore public display metadata and rows from this registry's saved values."""
    shared = registry.pop('shared_metadata', {})
    for record in registry.get('records', {}).values():
        expand_source_fields(record, record.get('source_result', {}))
    metadata = [*shared.values(), *[item.get('metadata', {}) for item in registry.get('items', {}).values()]]
    for fields in metadata:
        for result_id, producer in fields.get('producers', {}).items():
            expand_source_fields(producer, registry['records'][result_id].get('source_result', {}))
    for item in registry.get('items', {}).values():
        reference = item.pop('metadata_ref', None)
        if reference is not None:
            if reference not in shared:
                raise ValueError('unknown shared display metadata: ' + str(reference))
            item['metadata'] = {**copy.deepcopy(shared[reference]), **item.get('metadata', {})}
        reference = item.pop('rows_ref', None)
        if reference is not None:
            rows = gallery_source_rows(registry, reference)
            if rows is None or 'rows' in item or item['result_ids'] != [reference['result_id']]:
                raise ValueError('display row reference must identify its saved result rows')
            item['rows'] = rows
    return registry


def expand_source_fields(fields, source):
    """Restore repeated producer fields from the retained scientific result."""
    references = fields.pop('source_fields', {})
    if not isinstance(references, dict):
        raise ValueError('source_fields must map producer fields to saved result keys')
    for field, keys in references.items():
        if field in fields or field in ('source_result', 'source_fields'):
            raise ValueError('source field reference conflicts with a saved field: ' + field)
        fields[field] = copy.deepcopy(evidence.lookup(source, keys, 'source field reference'))


def compact_source_fields(fields, source, aliases):
    """Reference identical saved containers only when the reference saves space."""
    references = {}
    for field, value in list(fields.items()):
        if field == 'source_result' or not isinstance(value, (dict, list)) or not value:
            continue
        for keys in [(field,), *aliases.get(field, ())]:
            candidate = source
            for key in keys:
                candidate = candidate.get(key) if isinstance(candidate, dict) else None
            if candidate != value:
                continue
            encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
            if encoded != json.dumps(candidate, sort_keys=True, ensure_ascii=False, allow_nan=False):
                continue
            if len(encoded) > len(json.dumps(keys)) + len('"source_fields":{},'):
                references[field] = list(keys)
                del fields[field]
            break
    if references:
        fields['source_fields'] = references


def save_registry(path, registry):
    """Store shared definitions and identical source rows once, preserving overrides."""
    saved = expand_registry(copy.deepcopy(registry))
    groups = {}
    for item in saved.get('items', {}).values():
        reference = item.get('metadata', {}).get('display_source')
        if (reference and item['result_ids'] == [reference.get('result_id')]
                and gallery_source_rows(saved, reference) == item.get('rows')):
            item['rows_ref'] = copy.deepcopy(reference)
            del item['rows']
        groups.setdefault(tuple(sorted(item['result_ids'])), []).append(item)
    shared = {}
    for items in groups.values():
        if len(items) < 2:
            continue
        common = {key: value for key, value in items[0]['metadata'].items()
                  if all(key in item['metadata'] and item['metadata'][key] == value for item in items[1:])}
        if common:
            reference = state.content_hash(common)
            shared[reference] = common
            for item in items:
                item['metadata'] = {key: value for key, value in item['metadata'].items() if key not in common}
                item['metadata_ref'] = reference
    if shared:
        saved['shared_metadata'] = shared
    for record in saved.get('records', {}).values():
        compact_source_fields(record, record.get('source_result', {}),
                              {'adopted': [('definition',)], 'options': [('design',)]})
    metadata = [*shared.values(), *[item.get('metadata', {}) for item in saved.get('items', {}).values()]]
    for fields in metadata:
        for result_id, producer in fields.get('producers', {}).items():
            compact_source_fields(producer, saved['records'][result_id].get('source_result', {}),
                                  {'effective_options': [('diagnostics', 'effective_options'), ('options',), ('design',)]})
    state.save(path, saved, indent=None)


def gallery_display_metadata(value):
    """Keep sample membership in the scientific record, outside display metadata."""
    if isinstance(value, dict):
        metadata = {key: gallery_display_metadata(item) for key, item in value.items()
                    if not (key.endswith('_ids') and key not in ('result_ids', 'specification_ids', 'cohort_ids', 'knowledge_ids'))}
        # Official calls retain resolved column vectors in the source result.
        # Exhibits retain their column bindings and scalar options.
        if isinstance(value.get('columns'), dict):
            for field in ('args', 'inherited_args'):
                if isinstance(metadata.get(field), dict):
                    metadata[field] = {key: item for key, item in metadata[field].items()
                                       if key not in value['columns']}
        return metadata
    if isinstance(value, list):
        return [gallery_display_metadata(item) for item in value]
    return copy.deepcopy(value)


def gallery_inference(inference, metadata):
    """Carry executed inference into a display of the same saved interval family."""
    declared = metadata.get('inference', {})
    if not isinstance(inference, dict) or not isinstance(declared, dict):
        return copy.deepcopy(declared or inference)
    for field in ('confidence_level', 'interval_type', 'unit'):
        selected = metadata.get(field, declared.get(field))
        if field == 'interval_type':
            selected = metadata.get('ci_kind', declared.get('ci_kind', selected))
        if selected is not None and field in inference and selected != inference[field]:
            # A separately saved display owns its own interval definition and rows.
            return copy.deepcopy(declared)
    return {**copy.deepcopy(declared), **copy.deepcopy(inference)}


def gallery_metadata(registry, result_ids):
    """Capture economic definitions and producer identities from saved results once."""
    producers = {}
    definitions = []
    fields = RESULT_DEFINITION_FIELDS
    for result_id in result_ids:
        if result_id not in registry['records']:
            raise ValueError('unknown saved result: ' + result_id)
        record = registry['records'][result_id]
        saved = record.get('source_result') or {}
        adopted = record.get('adopted') or saved.get('adopted') or saved.get('definition') or {}
        if not isinstance(adopted, dict):
            adopted = {}
        metadata = {key: copy.deepcopy(saved.get(key, adopted.get(key))) for key in fields
                    if key in saved or key in adopted}
        if isinstance(saved.get('inference'), dict):
            metadata['inference'] = copy.deepcopy(adopted.get('inference', {}))
        # A structural result's scenario can contain the complete solved paths.
        # Display its adopted definition; keep calculated arrays in source_result.
        if isinstance(metadata.get('scenario'), dict):
            scenario = adopted.get('scenario') or {key: metadata['scenario'][key]
                for key in ('id', 'name', 'description') if key in metadata['scenario']}
            if scenario:
                metadata['scenario'] = copy.deepcopy(scenario)
            else:
                metadata.pop('scenario')
        metadata.update({key: copy.deepcopy(value) for key, value in record.get('metadata', {}).items()
                         if key in fields})
        if isinstance(saved.get('display'), dict):
            metadata.update(copy.deepcopy(saved['display'].get('metadata', {})))
        for key in EXECUTED_DEFINITION_FIELDS:
            if key in saved:
                metadata[key] = copy.deepcopy(saved[key])
        if 'inference' in saved:
            metadata['inference'] = gallery_inference(saved['inference'], metadata)
        for key in ('interval_type', 'confidence_level', 'reference_distribution',
                    'degrees_of_freedom', 'inference_unit', 'cluster', 'n_clusters'):
            inference = saved.get('inference') or {}
            if key not in metadata and isinstance(inference, dict) and key in inference:
                metadata[key] = copy.deepcopy(inference[key])
        metadata.setdefault('specification', metadata.get('specification_id', record.get('identity', {}).get('specification', saved.get('specification'))))
        if 'outcome' not in metadata and 'variables' in metadata:
            metadata['outcome'] = copy.deepcopy(metadata['variables'])
        for old, new in (('observations', 'n'), ('method', 'estimator')):
            if new not in metadata and old in saved:
                metadata[new] = copy.deepcopy(saved[old])
        metadata = gallery_display_metadata(metadata)
        definitions.append(metadata)
        producers[result_id] = {
            'identity': copy.deepcopy(record.get('identity', {})),
            'run_id': metadata.get('run_id', saved.get('run_id', (record.get('provenance') or {}).get('run_id'))),
            'references': copy.deepcopy(record.get('references', {})),
            'provenance': copy.deepcopy(record.get('provenance', {})),
            'environment': copy.deepcopy(record.get('metadata', {}).get('environment',
                                          record.get('environment', record.get('versions', saved.get('environment', {}))))),
            'engine': copy.deepcopy(record.get('engine')),
            'method': record.get('method'),
            'official_function': copy.deepcopy(saved.get('official_function', saved.get('engine', record.get('engine')))),
            'effective_options': copy.deepcopy(saved.get('effective_options',
                (saved.get('diagnostics') or {}).get('effective_options', saved.get('options', record.get('options', {}))))),
            'versions': copy.deepcopy(saved.get('versions', record.get('versions', {}))),
            'result_format_version': saved.get('result_format_version', saved.get('schema_version', saved.get('schema'))),
        }
    common = {key: value for key, value in definitions[0].items()
              if all(other.get(key) == value for other in definitions[1:])} if definitions else {}
    return {**common, 'producers': producers,
            'result_definitions': dict(zip(result_ids, definitions))}


def validate_gallery_item(item):
    """Validate one display-ready record without opening any producing input."""
    if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not NAME.fullmatch(item['id']):
        raise ValueError('gallery item needs a simple stable id')
    if item.get('kind') not in GALLERY_KINDS or not isinstance(item.get('title'), str) or not item['title'].strip():
        raise ValueError('gallery item requires a title and supported kind')
    result_ids = item.get('result_ids')
    if not isinstance(result_ids, list) or not result_ids or any(not isinstance(x, str) or not x for x in result_ids) or len(set(result_ids)) != len(result_ids):
        raise ValueError('gallery item requires distinct saved result_ids')
    columns = item.get('columns')
    if not isinstance(columns, list) or not columns:
        raise ValueError('gallery columns must contain key, label and unit')
    keys = []
    for column in columns:
        if not isinstance(column, dict) or set(column) != {'key', 'label', 'unit'} or any(not isinstance(v, str) for v in column.values()) or not column['key'] or not column['label']:
            raise ValueError('gallery columns require string key, label and unit')
        keys.append(column['key'])
    if len(set(keys)) != len(keys):
        raise ValueError('gallery column keys must be distinct')
    if not isinstance(item.get('rows'), list):
        raise ValueError('gallery rows must be a saved list')
    for row in item['rows']:
        if not isinstance(row, dict) or set(row) - set(keys) - {'result_id'}:
            raise ValueError('saved display rows must use declared columns')
        if row.get('result_id') not in result_ids:
            raise ValueError('each display row must name its saved result_id')
        dashboard_fields = ('group_keys', 'quantiles') if 'dashboard' in item.get('metadata', {}) else ()
        if any(value is not None and type(value) not in (str, int, float, bool)
               for key, value in row.items() if key not in dashboard_fields):
            raise ValueError('saved display cells must be scalar values or null')
        if any(type(value) is float and not math.isfinite(value) for value in row.values()):
            raise ValueError('saved display cells must be finite or null')
    display = item.get('display', {})
    if not isinstance(display, dict) or set(display) - DISPLAY_FIELDS:
        raise ValueError('unsupported display setting; scientific definitions belong to a new registered result')
    if display.get('plot_type', 'table') not in PLOT_TYPES:
        raise ValueError('unsupported saved-data plot type')
    for field in ('x', 'y', 'lower', 'upper', 'series', 'sort_by', 'model_column', 'outcome_column', 'term_column',
                  'component', 'cohort', 'time', 'value', 'geometry', 'x_lower', 'x_upper', 'facet',
                  'path_order', 'point_label'):
        if display.get(field) is not None and display[field] not in keys:
            raise ValueError(field + ' must name a saved column')
    for field in ('column_order', 'selected_result_ids', 'visible_series'):
        values = display.get(field)
        if values is not None and (not isinstance(values, list) or any(not isinstance(v, str) for v in values) or len(set(values)) != len(values)):
            raise ValueError(field + ' must contain distinct strings')
    if set(display.get('column_order', keys)) - set(keys) or not display.get('column_order', keys):
        raise ValueError('column_order must select saved columns')
    if set(display.get('selected_result_ids', result_ids)) - set(result_ids):
        raise ValueError('display specification selection must use saved result_ids')
    if 'visible_series' in display and display.get('series'):
        series = {str(row.get(display['series'])) for row in item['rows']}
        if set(display['visible_series']) - series:
            raise ValueError('visible_series must select saved series')
    order = display.get('row_order')
    if order is not None and (not isinstance(order, list) or any(type(i) is not int for i in order) or sorted(order) != list(range(len(item['rows'])))):
        raise ValueError('row_order must order every saved row index once')
    for field in ('column_labels', 'formats', 'colors'):
        if not isinstance(display.get(field, {}), dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in display.get(field, {}).items()):
            raise ValueError(field + ' must map strings to strings')
    if display.get('style', 'paper') not in ('paper', 'presentation'):
        raise ValueError('style must be paper or presentation')
    if display.get('preset', 'paper') not in ('paper', 'meeting', 'projection'):
        raise ValueError('preset must be paper, meeting or projection')
    coordinate_type = item.get('metadata', {}).get('coordinate_type')
    if coordinate_type and (coordinate_type not in COORDINATE_PLOTS or display.get('plot_type') != coordinate_type):
        raise ValueError('this exhibit uses the geometry declared by its saved result')
    if display.get('plot_type') in ('histogram', 'hexbin') and not coordinate_type:
        raise ValueError('histogram and hexbin require saved coordinate definitions')
    if type(display.get('digits', 3)) is not int or not 0 <= display.get('digits', 3) <= 10:
        raise ValueError('digits must be an integer from 0 to 10')
    for field in ('show_se', 'show_ci', 'show_p', 'show_stars'):
        if field in display and type(display[field]) is not bool:
            raise ValueError(field + ' must be boolean')
    for field in ('model_labels', 'term_labels'):
        if not isinstance(display.get(field, {}), dict) or any(not isinstance(k, str) or not isinstance(v, str)
                                                              for k, v in display.get(field, {}).items()):
            raise ValueError(field + ' must map strings to labels')
    for field in ('model_order', 'term_order', 'note_fields'):
        values = display.get(field, [])
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values) or len(set(values)) != len(values):
            raise ValueError(field + ' must contain distinct strings')
    for field, member in (('column_groups', 'models'), ('panels', 'terms')):
        groups = display.get(field, [])
        if not isinstance(groups, list):
            raise ValueError(field + ' must be a list')
        members = []
        for group in groups:
            if not isinstance(group, dict) or set(group) != {'label', member} or not isinstance(group['label'], str):
                raise ValueError(field + ' requires a label and ' + member)
            values = group[member]
            if not isinstance(values, list) or not values or any(not isinstance(value, str) for value in values):
                raise ValueError(member + ' must contain saved names')
            members.extend(values)
        if len(set(members)) != len(members):
            raise ValueError(field + ' cannot repeat a saved member')
    statistics = display.get('statistic_rows', [])
    if not isinstance(statistics, list) or any(not isinstance(row, dict) or set(row) != {'field', 'label'} or
                                              any(not isinstance(value, str) for value in row.values()) for row in statistics):
        raise ValueError('statistic_rows requires saved field and label pairs')
    if type(display.get('font_size', 10)) not in (int, float) or not 6 <= display.get('font_size', 10) <= 40:
        raise ValueError('font_size must be 6–40')
    if not isinstance(display.get('series_order', []), list) or any(not isinstance(value, str) for value in display.get('series_order', [])):
        raise ValueError('series_order must contain saved series names')
    if display.get('series'):
        series = {str(row.get(display['series'])) for row in item['rows']}
        order = display.get('series_order', [])
        if set(order) - series or len(set(order)) != len(order):
            raise ValueError('series_order must select distinct saved series')
    if not isinstance(display.get('series_labels', {}), dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in display.get('series_labels', {}).items()):
        raise ValueError('series_labels must map saved names to labels')
    if set(display.get('column_labels', {})) - set(keys) or set(display.get('formats', {})) - set(keys):
        raise ValueError('column labels and formats must use saved column keys')
    if any(not FMT.fullmatch(fmt) for fmt in display.get('formats', {}).values()):
        raise ValueError('numeric formats must use f, g or e precision')
    for field in ('title', 'x_label', 'y_label', 'legend_location', 'table_number', 'latex_label', 'color_label'):
        if field in display and not isinstance(display[field], str):
            raise ValueError(field + ' must be text')
    for field in ('ascending', 'legend'):
        if field in display and type(display[field]) is not bool:
            raise ValueError(field + ' must be boolean')
    for field in ('width', 'height'):
        if type(display.get(field, 720)) is not int or not 240 <= display.get(field, 720) <= 4000:
            raise ValueError(field + ' must be 240–4000 pixels')
    for axis in ('x', 'y'):
        limits = display.get(axis + '_limits')
        if limits is not None and (not isinstance(limits, list) or len(limits) != 2 or any(type(v) not in (int, float) or not math.isfinite(v) for v in limits) or limits[0] >= limits[1]):
            raise ValueError(axis + '_limits requires increasing finite endpoints')
        if display.get(axis + '_scale', 'linear') not in ('linear', 'log', 'symlog'):
            raise ValueError(axis + '_scale must be linear, log or symlog')
    if display.get('orientation', 'vertical') not in ('vertical', 'horizontal'):
        raise ValueError('orientation must be vertical or horizontal')
    if not isinstance(display.get('notes', []), list) or any(not isinstance(v, str) for v in display.get('notes', [])):
        raise ValueError('notes must be a list of text')
    if not isinstance(item.get('metadata'), dict) or not isinstance(item.get('links'), dict):
        raise ValueError('metadata and links must be objects')
    gallery_public_text(item)
    if not isinstance(item.get('interpretation'), str) or not isinstance(item.get('status'), str) or not item['status']:
        raise ValueError('interpretation and status must be text')
    for field in ('findings', 'issues', 'adoption_decision'):
        if not isinstance(item.get(field, ''), str):
            raise ValueError(field + ' must be text')
    if any(not isinstance(v, list) or any(not isinstance(link, str) for link in v) for v in item['links'].values()):
        raise ValueError('links must map names to lists of references')
    if not isinstance(item.get('files'), list) or any(not isinstance(v, str) for v in item['files']):
        raise ValueError('files must be project-relative display paths')
    json.dumps(item, allow_nan=False)
    return item


def gallery_public_text(item, *, row_indices=None):
    """Render adopted claims and numerical uncertainty from saved display cells."""
    # Selected views carry the producer's resolved text; their rows can hide
    # uncertainty columns. Edits and registration operate on the original item.
    if 'row_indices' in item and 'public_text' in item:
        return copy.deepcopy(item['public_text'])
    metadata = item.get('metadata', {})
    claims = metadata.get('public_claims', [])
    uncertainty = metadata.get('uncertainty', [])
    if not isinstance(claims, list) or any(not isinstance(text, str) or not text.strip() for text in claims):
        raise ValueError('public_claims must contain nonempty adopted propositions')
    if not isinstance(metadata.get('internal', {}), dict):
        raise ValueError('internal must retain a scientific record object')
    if not isinstance(uncertainty, list):
        raise ValueError('uncertainty must contain saved-row references')
    kinds = {'se': ('SE', 1), 'p_value': ('p', 1),
             'confidence_interval': ('CI', 2), 'credible_interval': ('CrI', 2)}
    keys = {column['key'] for column in item.get('columns', [])}
    rows = item.get('rows', [])
    # A free-text claim binds the complete saved display. A row-filtered view
    # exposes its selected numerical evidence until its own claim is adopted.
    parts = list(claims) if row_indices is None or set(row_indices) == set(range(len(rows))) else []
    for entry in uncertainty:
        if (not isinstance(entry, dict) or set(entry) - {'kind', 'row', 'columns', 'label', 'unit', 'level'}
                or entry.get('kind') not in kinds):
            raise ValueError('uncertainty requires a supported numerical kind and saved cells')
        label, count = kinds[entry['kind']]
        index, columns = entry.get('row'), entry.get('columns')
        if (type(index) is not int or not 0 <= index < len(rows) or not isinstance(columns, list)
                or len(columns) != count or any(not isinstance(key, str) or key not in keys for key in columns)):
            raise ValueError('uncertainty must select an existing row and its saved columns')
        if any(not isinstance(entry.get(field), str) or not entry[field].strip() for field in ('label', 'unit')):
            raise ValueError('uncertainty requires its quantity label and unit')
        definition = {**metadata, **metadata.get('result_definitions', {}).get(rows[index].get('result_id'), {})}
        column_units = [column['unit'] for column in item['columns'] if column['key'] in columns and column['unit']]
        saved_units = [rows[index].get('unit'), definition.get('unit'), *column_units]
        if entry['kind'] == 'p_value':
            saved_units = ['1', *column_units]
        if any(unit and entry['unit'] != unit for unit in saved_units):
            raise ValueError('uncertainty unit must match the saved quantity')
        values = [rows[index].get(key) for key in columns]
        if any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
            raise ValueError('uncertainty cells must be saved finite numbers')
        if count == 2:
            level = entry.get('level')
            if type(level) not in (int, float) or not 0 < level < 1 or values[0] > values[1]:
                raise ValueError('intervals require their saved level and ordered endpoints')
            inference = definition.get('inference') or {}
            saved_level = definition.get('confidence_level', inference.get('confidence_level'))
            if saved_level is not None and level != saved_level:
                raise ValueError('uncertainty level must match the saved interval')
            for saved_kind in (definition.get('interval_type'), definition.get('ci_kind'),
                               inference.get('interval_type'), inference.get('ci_kind')):
                family = str(saved_kind).lower().replace('-', '_').replace(' ', '_')
                if family in ('confidence_interval', 'credible_interval') and family != entry['kind']:
                    raise ValueError('uncertainty kind must match the saved interval family')
            label = format(level * 100, '.12g') + '% ' + label
        elif 'level' in entry or values[0] < 0 or (entry['kind'] == 'p_value' and values[0] > 1):
            raise ValueError('SE and p values require their numerical domain')
        if row_indices is not None and index not in row_indices:
            continue
        numbers = [gallery_cell(value, key, item.get('display', {})) for key, value in zip(columns, values)]
        value = '[' + ', '.join(numbers) + ']' if count == 2 else numbers[0]
        parts.append(entry['label'] + ': ' + label + ' ' + value + (' ' + entry['unit'] if entry['unit'] != '1' else ''))
    return parts


def gallery_projection(item):
    """Apply display selection while retaining unrounded saved cells and units."""
    view = copy.deepcopy(item)
    display = item.get('display', {})
    rows = [(i, item['rows'][i]) for i in (display.get('row_order') or range(len(item['rows'])))]
    chosen = display.get('selected_result_ids', item['result_ids'])
    rows = [(i, row) for i, row in rows if row['result_id'] in chosen]
    series = display.get('series')
    if series and 'visible_series' in display:
        rows = [(i, row) for i, row in rows if str(row.get(series)) in display['visible_series']]
    if display.get('sort_by'):
        def sort_key(indexed_row):
            _, row = indexed_row
            value = row.get(display['sort_by'])
            return (value is None, type(value).__name__, value if value is not None else '')
        rows = sorted(rows, key=sort_key, reverse=not display.get('ascending', True))
    by_key = {col['key']: col for col in item['columns']}
    view['columns'] = [copy.deepcopy(by_key[key]) for key in display.get('column_order', by_key)]
    for column in view['columns']:
        column['label'] = display.get('column_labels', {}).get(column['key'], column['label'])
    view['rows'] = []
    for _, row in rows:
        selected = {key: row.get(key) for key in [*(col['key'] for col in view['columns']), 'result_id']}
        if 'unit' in row:
            selected['unit'] = row['unit']
        view['rows'].append(selected)
    view['row_indices'] = [i for i, _ in rows]
    view['public_text'] = gallery_public_text(item, row_indices=view['row_indices'])
    view['title'] = display.get('title', item['title'])
    used = {row['result_id'] for _, row in rows}
    view['result_ids'] = [result_id for result_id in chosen if result_id in used]
    for field in ('producers', 'result_definitions'):
        if field in view['metadata']:
            view['metadata'][field] = {result_id: value for result_id, value in view['metadata'][field].items()
                                        if result_id in view['result_ids']}
    return view


def gallery_items(root, gallery_spec_path, query='', filters=None, *, item_ids=None):
    """List/search saved displays; without loading producer inputs, running checks or repeating calculations."""
    path, registry = gallery_registry(root, gallery_spec_path)
    return _gallery_items(root, path, registry, query, filters, item_ids=item_ids)


def artifact_kind(path, role=''):
    """Classify recorded files by their producer role and format."""
    suffix = Path(path).suffix.casefold()
    if suffix in {'.py', '.r', '.jl', '.sql', '.sh', '.ipynb'}:
        return 'code'
    if any(word in role.casefold() for word in ('result', 'estimate', 'statistic', 'coefficient')):
        return 'result'
    if suffix in {'.csv', '.tsv', '.parquet', '.arrow', '.feather', '.dta', '.sas7bdat', '.sqlite', '.db'}:
        return 'data'
    if suffix in {'.svg', '.png', '.jpg', '.jpeg', '.webp'}:
        return 'figure'
    if suffix in {'.md', '.qmd', '.tex', '.html', '.pdf', '.docx', '.pptx'}:
        return 'document'
    if suffix in {'.pkl', '.pickle', '.rds', '.rda', '.jld2'}:
        return 'model'
    if 'spec' in role.casefold() or Path(path).name == 'data-record.json':
        return 'specification'
    return 'file'


def artifact_catalog(root, registry_paths=(), *, store='.agents/state/team.json', query='',
                     filters=None, task_ids=(), include_history=False, meeting_paths=()):
    """Project existing state, DAG, Gallery and meeting records without a new index.

    Versions are the producer's recorded identities. Discovery never loads raw
    data, probes an environment or recomputes a numerical result. The selected
    owner's normal show/resume operation establishes current reuse eligibility.
    """
    root = Path(root).resolve(strict=True)
    catalog = {}
    def local(value):
        path = Path(value)
        return state.relative(root, (path.relative_to(root) if path.is_absolute() else path).as_posix(), exists=False)
    def add(identity, *, path=None, version=None, title=None, kind=None, role=None,
            reference=None, producer=None, definitions=None, links=None,
            result_ids=(), task_id=None, question=None, version_role='recorded', status=None):
        if path is not None:
            path = local(path)
            identity = 'file:' + path
        key = (identity, version)
        selected_kind = kind or artifact_kind(path or '', role or '')
        row = catalog.setdefault(key, {'id': identity, 'title': title or Path(path or identity).name,
            'kind': selected_kind, 'path': path,
            'format': Path(path).suffix.lstrip('.') if path else 'object',
            'content_version': version, 'roles': [], 'source_references': [], 'producers': [],
            'definitions': {}, 'links': {}, 'result_ids': [], 'task_ids': [],
            'questions': [], 'version_roles': [], 'statuses': []})
        if row['kind'] == 'file':
            row['kind'] = selected_kind
        if title:
            row['title'] = title
        for field, values in {'roles': [role] if role else [],
                'source_references': [reference] if reference else [],
                'producers': [producer] if producer else [], 'result_ids': result_ids,
                'task_ids': [task_id] if task_id else [], 'questions': [question] if question else [],
                'version_roles': [version_role], 'statuses': [status] if status else []}.items():
            for value in values:
                if value not in row[field]:
                    row[field].append(copy.deepcopy(value))
        if definitions:
            row['definitions'].update(copy.deepcopy(definitions))
        for field, values in (links or {}).items():
            target = row['links'].setdefault(field, [])
            for value in values if isinstance(values, list) else [values]:
                if value not in target:
                    target.append(copy.deepcopy(value))
        return row

    store_path = local(store) if store else None
    tasks = {}
    if store_path and (root / store_path).is_file():
        saved = json.loads((root / store_path).read_text(encoding='utf-8'))
        state.migrate(saved)
        tasks = saved['tasks']
    if set(task_ids) - set(tasks):
        raise ValueError('unknown artifact task: ' + ', '.join(sorted(set(task_ids) - set(tasks))))
    latest = {}
    def stage_key(task):
        signature = task.get('outputs', {}).get('research:signature', {}).get('value', {})
        stage = signature.get('stage', {})
        mapping = task.get('outputs', {}).get('research:outputs', {}).get('value', {})
        pipelines = {Path(path).parts[2] for path in mapping.values()
                     if len(Path(path).parts) > 2 and Path(path).parts[:2] == ('.agents', 'research')}
        return (task.get('parent'), next(iter(pipelines)), signature.get('profile'), stage.get('id')) if len(pipelines) == 1 else None
    for task_id, task in tasks.items():
        key = stage_key(task)
        if key and task.get('status') == 'completed':
            if key not in latest or (task.get('updated', ''), task_id) > latest[key]:
                latest[key] = (task.get('updated', ''), task_id)
    for task_id, task in tasks.items():
        if task_ids and task_id not in task_ids:
            continue
        key = stage_key(task)
        retained = key in latest and latest[key][1] != task_id
        if retained and not include_history:
            continue
        versions = [(task, ['tasks', task_id], 'retained' if retained else 'latest_recorded')]
        if include_history:
            versions += [(record, ['tasks', task_id, 'history', index], 'retained')
                         for index, record in enumerate(task.get('history', [])) if isinstance(record.get('outputs'), dict)]
        for record, keys, version_role in versions:
            outputs = record.get('outputs', {})
            signature = outputs.get('research:signature', {}).get('value', {})
            stage = signature.get('stage', {})
            context = record.get('task_context') or task.get('task_context') or {}
            question = context.get('goal_and_constraints')
            links = {'dependencies': record.get('consumes', []),
                     'decisions': context.get('adopted_decisions', [])}
            producer = {'task_id': task_id, 'owner': record.get('owner', task.get('owner')),
                        'stage_id': stage.get('id'), 'run_id': task_id,
                        'signature_reference': {'kind': 'json', 'path': store_path,
                            'keys': [*keys, 'outputs', 'research:signature', 'value']}} if signature else {'task_id': task_id, 'owner': record.get('owner', task.get('owner'))}
            for output_id, output in outputs.items():
                if output_id in {'research:signature', 'research:execution', 'research:prepared', 'research:outputs'}:
                    continue
                output_kind = output.get('kind')
                role = output.get('role') or ''
                value = output.get('value')
                definitions = {'versions': output.get('definition_versions', {})}
                if isinstance(value, dict):
                    definitions.update({field: value[field] for field in RESULT_DEFINITION_FIELDS if field in value})
                row = add('output:' + task_id + ':' + output_id,
                    path=output_id if output_kind == 'file' else None,
                    version=output.get('version'), role=role,
                    kind=artifact_kind(output_id, role) if output_kind == 'file' else output_kind,
                    reference={'kind': 'json', 'path': store_path,
                        'keys': [*keys, 'outputs', output_id, *(['value'] if output_kind != 'file' else [])]},
                    producer=producer, definitions={'/'.join(map(str, keys)): definitions}, links=links,
                    task_id=task_id, question=question, version_role=version_role, status=record.get('status'))
                row['output_kind'] = output_kind
            for field in ('consumed_inputs', 'read_dependencies'):
                for path, version in record.get(field, {}).items():
                    add('', path=path, version=version, role='input',
                        reference={'kind': 'json', 'path': store_path, 'keys': [*keys, field, path]},
                        links={'consumers': [task_id]}, task_id=task_id, question=question,
                        version_role=version_role, status=record.get('status'))

    for registry_path in dict.fromkeys(map(str, registry_paths)):
        path, registry = gallery_registry(root, registry_path)
        relative = path.relative_to(root).as_posix()
        metadata = gallery_metadata(registry, list(registry['records']))
        for result_id, record in registry['records'].items():
            definitions = {relative + '#records/' + result_id: metadata['result_definitions'][result_id]}
            producer = metadata['producers'][result_id]
            references = record.get('references', {})
            result_ref = {'kind': 'json', 'path': relative, 'keys': ['records', result_id]}
            add('result:' + relative + ':' + result_id, title=result_id, kind='result',
                reference=result_ref, producer=producer, definitions=definitions, result_ids=[result_id])
            for role, reference in references.items():
                if isinstance(reference, dict) and reference.get('path'):
                    add('', path=reference['path'], version=reference.get('sha256'), role=role,
                        kind='result' if role == 'result' else None,
                        reference={'kind': 'json', 'path': relative, 'keys': ['records', result_id, 'references', role]},
                        producer=producer if role == 'result' else None, definitions=definitions,
                        links={'results': [result_ref]}, result_ids=[result_id])
        for item_id, item in registry.get('items', {}).items():
            reference = {'kind': 'json', 'path': relative, 'keys': ['items', item_id]}
            display_kind = 'table' if item.get('display', {}).get('plot_type', 'table') == 'table' else 'figure'
            row = add('gallery:' + relative + ':' + item_id, title=item['title'], kind=display_kind,
                reference=reference, definitions={relative + '#records/' + result_id: definition
                    for result_id, definition in item['metadata'].get('result_definitions', {}).items()},
                links=item.get('links'), result_ids=item['result_ids'], status=item['status'])
            row.update(gallery_kind=item['kind'], display=copy.deepcopy(item.get('display', {})), interpretation=item.get('interpretation', ''),
                       files=list(item.get('files', [])))
            row['producers'] = [copy.deepcopy(metadata['producers'][result_id]) for result_id in item['result_ids']]
            for asset in item.get('files', []):
                asset_row = add('', path=asset, title=item['title'], role='display', reference=reference,
                    definitions=row['definitions'], links={'gallery': [reference]}, result_ids=item['result_ids'], status=item['status'])
                for producer in row['producers']:
                    if producer not in asset_row['producers']:
                        asset_row['producers'].append(copy.deepcopy(producer))

    for meeting_path in dict.fromkeys(map(str, meeting_paths)):
        bundle = local(meeting_path)
        path = bundle + '/meeting.json'
        meeting = load(root / state.relative(root, path))
        if meeting.get('schema') != 'ers-meeting-v1':
            raise ValueError('artifact search requires an ers-meeting-v1 bundle: ' + bundle)
        reference = {'kind': 'json', 'path': path, 'keys': []}
        common = {'title': meeting['title'], 'kind': 'document', 'role': 'meeting', 'reference': reference,
                  'links': {'decisions': meeting.get('decisions', []), 'editions': meeting.get('editions', [])}}
        add('', path=path, **common)
        add('', path=bundle + '/content.md', **common)
        for item_id, item in meeting.get('artifacts', {}).items():
            for role, asset in item.get('files', {}).items():
                add('', path=bundle + '/' + asset, version=item.get('content_versions', {}).get(role),
                    title=item['title'], role='meeting-display',
                    reference={'kind': 'json', 'path': path, 'keys': ['artifacts', item_id]},
                    definitions=item.get('metadata', {}).get('result_definitions', {}),
                    links={'gallery': [item['source_reference']]} if item.get('source_reference') else {},
                    result_ids=item.get('result_ids', []))

    terms = query.casefold().split()
    filters = {key: value for key, value in (filters or {}).items() if value}
    unknown = set(filters) - {*GALLERY_FILTERS, 'id', 'kind', 'task', 'question', 'status'}
    if unknown:
        raise ValueError('unknown artifact filter: ' + ', '.join(sorted(unknown)))
    result = []
    for row in catalog.values():
        text = json.dumps(row, ensure_ascii=False).casefold()
        if not all(term in text for term in terms):
            continue
        values = {'id': row['id'], 'kind': [row['kind'], row.get('gallery_kind')], 'task': row['task_ids'],
                  'question': row['questions'], 'status': row['statuses'], 'adoption': row['statuses'],
                  'result_id': row['result_ids']}
        for key in GALLERY_FILTERS:
            if key not in values:
                values[key] = [definition.get(key) for definition in row['definitions'].values()]
        if all(str(value).casefold() in json.dumps(values[key], ensure_ascii=False).casefold()
               for key, value in filters.items()):
            if row['path']:
                row['file_present'] = (root / row['path']).is_file()
            result.append(row)
    return sorted(result, key=lambda row: (row['id'], row['content_version'] or ''))


def _gallery_items(root, path, registry, query='', filters=None, *, item_ids=None):
    """Project selected displays from one already loaded result snapshot."""
    terms = query.casefold().split()
    if item_ids is not None:
        if not item_ids or len(set(item_ids)) != len(item_ids) or set(item_ids) - set(registry.get('items', {})):
            raise ValueError('selection requires distinct existing gallery item IDs')
        candidates = [registry['items'][item_id] for item_id in item_ids]
    else:
        candidates = registry.get('items', {}).values()
    items = []
    for item in candidates:
        searchable = json.dumps({key: item.get(key) for key in
                                ('id', 'title', 'kind', 'result_ids', 'metadata', 'interpretation', 'findings', 'issues', 'adoption_decision', 'status', 'links', 'display')},
                               ensure_ascii=False).casefold() if terms else ''
        matched = True
        for key, value in (filters or {}).items():
            if not value:
                continue
            if key not in GALLERY_FILTERS:
                raise ValueError('Unknown gallery filter: ' + key)
            candidates = (item['result_ids'] if key == 'result_id' else [item['status']] if key == 'adoption'
                          else [item['metadata'].get(key), *[meta.get(key) for meta in item['metadata'].get('result_definitions', {}).values()]])
            if not any(str(value).casefold() in json.dumps(candidate, ensure_ascii=False).casefold() for candidate in candidates if candidate is not None):
                matched = False
                break
        if matched and all(term in searchable for term in terms):
            view = gallery_projection(item)
            for result_id, producer in view['metadata'].get('producers', {}).items():
                record = registry['records'].get(result_id, {})
                producer.setdefault('provenance', record.get('provenance', {}))
                producer['quantity_origins'] = record.get('quantity_origins', {})
            if view['metadata'].get('table_type') == 'regression':
                regression = gallery_projection({**item, 'display': {**item.get('display', {}),
                    'column_order': [column['key'] for column in item['columns']]}})
                view['regression_rows'] = regression['rows']
                presentation = gallery_regression_comparison([regression]).get('presentation')
                if presentation is not None:
                    view['presentation'] = presentation
            view['source_reference'] = {
                'kind': 'json', 'path': path.relative_to(Path(root).resolve()).as_posix(),
                'keys': ['items', item['id']], 'content_version': state.content_hash(item),
                'fields': ['rows', 'columns', 'metadata', 'display', 'interpretation', 'files']}
            items.append(view)
    return items


def composition_context(root, registry_path, *, result_ids, item_ids=(), gallery_path=None,
                        evidence_paths=None):
    """Select saved quantities and displays as sources for the existing writing host."""
    import argument

    root = Path(root).resolve(strict=True)
    path, registry = gallery_registry(root, registry_path)
    if (not isinstance(result_ids, (list, tuple)) or not result_ids
            or any(not isinstance(rid, str) or rid not in registry['records'] for rid in result_ids)
            or len(set(result_ids)) != len(result_ids)):
        raise ValueError('composition requires distinct existing result IDs')
    if (not isinstance(item_ids, (list, tuple)) or any(not isinstance(iid, str) or not iid for iid in item_ids)
            or len(set(item_ids)) != len(item_ids)):
        raise ValueError('composition requires distinct gallery item IDs')
    evidence_paths = {} if evidence_paths is None else evidence_paths
    if not isinstance(evidence_paths, dict) or set(evidence_paths) - set(result_ids):
        raise ValueError('evidence_paths must map selected result IDs to source-result key paths')
    metadata = gallery_metadata(registry, result_ids)
    statistics_by_result = {rid: {} for rid in result_ids}
    for key, value in registry['statistics'].items():
        rid = key.split('.', 1)[0]
        if rid in statistics_by_result:
            statistics_by_result[rid][key] = copy.deepcopy(value)
    sources = {}
    for rid in result_ids:
        record = registry['records'][rid]
        definitions = gallery_display_metadata(record.get('adopted') or {})
        definitions.update(metadata['result_definitions'][rid])
        definitions.pop('effective_options', None)
        definitions.pop('options', None)
        statistics = statistics_by_result[rid]
        quantities = {key: {'source_key': copy.deepcopy(record.get('quantity_origins', {}).get(key[len(rid) + 1:])),
                            'registry_key': ['statistics', key],
                            'source_reference': {'path': path.relative_to(root).as_posix(),
                                'sha256': state.digest(path), 'keys': ['statistics', key, 'value']},
                            'unit': statistics[key].get('unit')}
                      for key in statistics}
        producer = {key: copy.deepcopy(value) for key, value in metadata['producers'][rid].items()
                    if key != 'effective_options'}
        reference = {'kind': 'json', 'path': path.relative_to(root).as_posix(),
                     'keys': ['records', rid], 'content_version': state.content_hash(record)}
        result = {'result_id': rid, 'statistics': statistics, 'quantity_origins': quantities,
                  'definitions': definitions, 'producer': producer, 'source_reference': reference}
        if rid in evidence_paths:
            paths = evidence_paths[rid]
            if not isinstance(paths, list) or not paths:
                raise ValueError('evidence_paths requires a nonempty list for ' + rid)
            selected_evidence = []
            seen = set()
            for keys in paths:
                value = evidence.lookup(record.get('source_result'), keys, 'composition evidence ' + rid)
                if tuple(keys) in seen:
                    raise ValueError('duplicate composition evidence path for ' + rid)
                seen.add(tuple(keys))
                selected_evidence.append({'keys': list(keys), 'value': copy.deepcopy(value),
                    'source_reference': {'kind': 'json', 'path': reference['path'],
                        'keys': ['records', rid, 'source_result', *keys],
                        'content_version': state.content_hash(value)}})
            result['evidence'] = selected_evidence
        sources['result:' + rid] = {'text': json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False),
                                   'origin_id': rid, 'location': reference['path'], 'research_result': result}
    if item_ids:
        display_path, display_registry = (gallery_registry(root, gallery_path)
            if gallery_path and (root / gallery_path).resolve() != path
            else (path, registry))
        selected = _gallery_items(root, display_path, display_registry, item_ids=list(item_ids))
    else:
        selected = []
    for item in selected:
        admitted = [rid for rid in result_ids if rid in item['result_ids']]
        if not admitted:
            raise ValueError('selected display has no selected result: ' + item['id'])
        for rid in admitted:
            producer = item['metadata'].get('producers', {}).get(rid, {})
            expected = sources['result:' + rid]['research_result']['producer']
            if any(producer.get(key) != expected.get(key) for key in ('identity', 'references', 'run_id')):
                raise ValueError('display and result producer differ: ' + item['id'] + '/' + rid)
        metadata = {key: copy.deepcopy(value) for key, value in item['metadata'].items()
                    if key not in ('producers', 'result_definitions', 'effective_options', 'options')}
        metadata['result_definitions'] = {
            rid: {key: copy.deepcopy(value) for key, value in item['metadata'].get('result_definitions', {}).get(rid, {}).items()
                  if key not in ('effective_options', 'options')}
            for rid in admitted}
        display = {key: copy.deepcopy(item[key]) for key in
                   ('id', 'title', 'kind', 'columns', 'display', 'interpretation', 'status', 'links', 'files', 'source_reference', 'public_text')}
        display['result_ids'] = admitted
        display['display']['selected_result_ids'] = admitted
        if 'model_labels' in display['display']:
            display['display']['model_labels'] = {rid: label for rid, label in display['display']['model_labels'].items()
                                                 if rid in admitted}
        display['metadata'] = metadata
        display['rows'] = []
        display['row_indices'] = []
        for index, row in zip(item['row_indices'], item['rows']):
            if row['result_id'] in admitted:
                display['rows'].append(copy.deepcopy(row))
                display['row_indices'].append(index)
        display['public_text'] = gallery_public_text(display_registry['items'][item['id']],
                                                   row_indices=display['row_indices'])
        for key in ('findings', 'issues', 'adoption_decision'):
            if key in item:
                display[key] = copy.deepcopy(item[key])
        sources['display:' + item['id']] = {
            'text': json.dumps(display, ensure_ascii=False, indent=2, allow_nan=False),
            'origin_id': admitted[0] if len(admitted) == 1 else item['id'],
            'location': item['source_reference']['path'], 'display_item': display}
    return {'result_ids': list(result_ids), 'item_ids': list(item_ids),
            'sources': argument.source_catalog(sources)}


def _compare_gallery_items(selected):
    fields = (*COMPARISON_FIELDS, 'specification', 'sample_policy', 'estimator', 'ci_kind')
    differences = {key: {item['id']: item['metadata'].get(key) for item in selected}
                   for key in fields if any(item['metadata'].get(key) != selected[0]['metadata'].get(key)
                                             for item in selected[1:])}
    definitions = {}
    for item in selected:
        for result_id in item['result_ids']:
            definition = item['metadata'].get('result_definitions', {}).get(result_id, item['metadata'])
            definitions[item['id'] + '/' + result_id] = definition
    names = list(definitions)
    result_differences = {field: {key: definition.get(field) for key, definition in definitions.items()}
                          for field in fields if names and any(definitions[key].get(field) != definitions[names[0]].get(field)
                                                                for key in names[1:])}
    required = ('estimand', 'population', 'sample', 'period', 'weights')
    unrecorded = {key: [field for field in required if field not in definition or
                       (definition[field] is None and field != 'weights')]
                  for key, definition in definitions.items()}
    unrecorded = {key: value for key, value in unrecorded.items() if value}
    return {'items': selected, 'definition_differences': differences,
            'result_definition_differences': result_differences,
            'comparison_contract': {
                'status': 'different_definitions' if any(key in result_differences for key in COMPARISON_FIELDS)
                          else 'definition_fields_required' if unrecorded else 'aligned_saved_definitions',
                'fields': list(COMPARISON_FIELDS), 'unrecorded_fields': unrecorded,
                'automatic_reweighting': False, 'analysis_executed': False},
            'regression_table': gallery_regression_comparison(selected)}


def saved_display_definitions(result_id, saved):
    """Map a producer's display blocks into the existing registry.items contract."""
    definitions = []
    kinds = {'table1': 'descriptive', 'table': 'table', 'regression': 'table', 'identified_set': 'table', 'balance': 'group_comparison',
             'sample-flow': 'sample_composition', 'trend': 'time_series', 'event-study': 'event_study',
             'iv': 'coefficient', 'heterogeneity': 'coefficient', 'qte': 'figure', 'dose-response': 'figure', 'power': 'figure',
             'sensitivity': 'robustness', 'counterfactual': 'structural',
             'att-gt': 'att_gt', 'cohort-event': 'cohort_event', 'parallel-trends': 'parallel_trends',
             'iv-first-stage': 'iv_first_stage', 'iv-reduced-form': 'iv_reduced_form',
             'iv-confidence-set': 'iv_confidence_set', 'synthetic-control': 'scm',
             'scm-gap': 'scm_gap', 'scm-placebo': 'scm_placebo', 'binscatter': 'binned_scatter',
             'equilibrium': 'structural', 'geography': 'geo'}
    def visit(block, path):
        if not isinstance(block, dict):
            return
        if isinstance(block.get('rows'), list) and block['rows']:
            rows = copy.deepcopy(block['rows'])
            source_kind = block.get('kind', 'table')
            kind = kinds.get(source_kind, source_kind)
            keys = list(dict.fromkeys(key for row in rows for key in row if key != 'result_id'))
            metadata = gallery_display_metadata(block.get('metadata', {}))
            metadata['display_source'] = {'result_id': result_id, 'key': path}
            if source_kind == 'regression':
                metadata['table_type'] = 'regression'
            columns = [{'key': key, 'label': GALLERY_LABELS.get(key, key), 'unit': ''} for key in keys]
            distribution_type = metadata.get('distribution_type', 'histogram')
            x = next((key for key in ('event_time', 'dose', 'time', 'period', 'running', 'bin_mid', 'x', 'term', 'variable', 'scenario', 'group') if key in keys), None)
            if source_kind == 'qte' and 'quantile' in keys:
                x = 'quantile'
            y = next((key for key in ('estimate', 'value', 'mean', 'count', 'density', 'middle', 'n') if key in keys), None)
            if source_kind == 'power':
                x, y = 'effect', 'power'
            if kind in ('descriptive', 'sample_composition', 'group_comparison', 'table'):
                plot_type = 'table'
            elif kind == 'distribution':
                plot_type = {'histogram': 'bar', 'density': 'density', 'ecdf': 'ecdf', 'box': 'box'}[distribution_type]
            else:
                plot_type = kind if kind in PLOT_TYPES else 'line'
            if kind == 'att_gt' and 'cohort' in keys:
                x = 'time' if 'time' in keys else x
                y = 'cohort'
            elif kind == 'smd' and 'smd' in keys:
                y = 'smd'
            elif kind == 'rdd':
                x = next((key for key in ('running', 'x', 'bin_mid', 'mean_x') if key in keys), None)
            if (x is None or y is None) and not (kind == 'geo' and 'geometry' in keys) and kind != 'iv_confidence_set':
                plot_type = 'table'
            display = {'plot_type': plot_type, 'style': 'paper',
                       'formats': {key: '.3g' for key in keys if any(type(row.get(key)) in (int, float) for row in rows)}}
            if kind == 'rdd' and plot_type == 'table':
                order = ('term', 'estimate', 'se', 'ci_low', 'ci_high', 'p_value')
                display['column_order'] = [key for key in order if key in keys] + [key for key in keys if key not in order]
                display['height'] = max(300, min(1600, 160 + len(rows) * 34))
            if source_kind == 'table1':
                display['column_order'] = [key for key in keys if key in ('variable', 'group', 'period', 'mean', 'sd', 'median', 'min', 'max', 'n', 'unit') or key.startswith('q')]
                display['height'] = max(300, min(1600, 160 + len(rows) * 34))
            if plot_type != 'table':
                value_key = next((key for key in ('estimate', 'value') if key in keys), None) if kind in ('att_gt', 'geo') else y
                for column in columns:
                    if column['key'] == value_key:
                        column['unit'] = 'probability' if source_kind == 'power' else metadata.get('unit', '')
                    if column['key'] == x and source_kind == 'power':
                        column['unit'] = metadata.get('unit', '')
                    if column['key'] == x and kind == 'distribution' and plot_type != 'box':
                        column['unit'] = metadata.get('outcome_unit', '')
                    if column['key'] == x and source_kind == 'dose-response':
                        column['unit'] = metadata.get('dose_unit', '')
                display.update(x=x, y=y, series='group' if 'group' in keys else 'series' if 'series' in keys else None,
                               lower=next((key for key in ('ci_low', 'conf_low', 'lower') if key in keys), None),
                               upper=next((key for key in ('ci_high', 'conf_high', 'upper') if key in keys), None))
                for field in ('component', 'cohort', 'time', 'geometry'):
                    if field in keys:
                        display[field] = field
                if kind in ('att_gt', 'geo'):
                    display['value'] = value_key
                if plot_type in ('coefficient', 'smd'):
                    display['orientation'] = 'horizontal'
            if 'columns' in block:
                columns = copy.deepcopy(block['columns'])
            if metadata.get('coordinate_type') in COORDINATE_PLOTS:
                display['plot_type'] = metadata['coordinate_type']
            if 'display' in block:
                if not isinstance(block['display'], dict):
                    raise ValueError('saved display settings must be an object')
                display.update(copy.deepcopy(block['display']))
            suffix = '-'.join(path[1:]) or source_kind
            identity_suffix = '-'.join(path) if path[0] == 'displays' else suffix
            identity = result_id + '-' + re.sub(r'[^A-Za-z0-9_-]', '_', identity_suffix)
            definitions.append({'id': block.get('figure_id', identity), 'title': block.get('title', result_id + ' / ' + suffix),
                                'kind': kind, 'result_ids': [result_id], 'columns': columns,
                                'rows': rows, 'metadata': metadata, 'display': display})
        for key, value in block.items():
            if key not in ('rows', 'columns', 'metadata', 'kind', 'display', 'boundary') and isinstance(value, dict):
                visit(value, path + [key])
    visit(saved.get('display'), ['display'])
    visit(saved.get('displays'), ['displays'])
    group_time = saved.get('diagnostics', {}).get('group_time', {})
    if group_time.get('cells') and not any(item['kind'] == 'att_gt' for item in definitions):
        # These cells already contain official estimates and interval endpoints.
        # Retain row-level sample IDs and weights in the source result only.
        rows = [{key: cell[key] for key in ('time', 'event_time', 'base_period', 'role', 'estimate', 'se', 'ci_low', 'ci_high')
                 if key in cell} | {'cohort': cell['group']} for cell in group_time['cells']]
        options = saved.get('diagnostics', {}).get('effective_options', {}).get('att_gt', {})
        metadata = {**saved.get('display', {}).get('metadata', {}), 'estimand': 'ATT(g,t)',
                    'aggregation': 'unaggregated group-time cells', 'base_period': options.get('base_period'),
                    'control_group': options.get('control_group'), 'anticipation': options.get('anticipation'),
                    'interval_type': None, 'confidence_level': None}
        if 'cband' in options:
            metadata['interval_type'] = 'simultaneous' if options['cband'] else 'pointwise'
        if options.get('alp') is not None:
            metadata['confidence_level'] = 1 - options['alp']
        for key in ('cohort_contributions', 'aggregation_weights'):
            metadata[key] = None
        visit({'kind': 'att_gt', 'rows': rows, 'metadata': metadata}, ['diagnostics', 'group_time'])
        visit({'kind': 'cohort_event', 'rows': rows, 'metadata': metadata}, ['diagnostics', 'group_time'])
        definitions[-1]['id'] += '-cohort-event'
    gaps = saved.get('diagnostics', {}).get('period_gap')
    if gaps and not any(item['kind'] == 'scm_gap' for item in definitions):
        visit({'kind': 'scm_gap', 'rows': [{'time': row['time'], 'estimate': row['gap']} for row in gaps],
               'metadata': {**saved.get('adopted', {}),
                            'estimand': 'treated-minus-synthetic outcome gap'}}, ['diagnostics', 'period_gap'])
    return definitions


def exploration_findings(saved, definitions=None):
    """Find the Gallery item and row offset that produced each finding ID."""
    exploration = saved.get('exploration', {})
    if not isinstance(exploration, dict):
        raise ValueError('Exploration requires an object')
    findings = exploration.get('findings', {})
    if not isinstance(findings, dict) or ('exploration' in saved and not findings):
        raise ValueError('Exploration requires findings keyed by F-ID')
    if not findings:
        return {}
    result_id = saved.get('result_id')
    if definitions is None:
        definitions = saved.get('display_items') or saved_display_definitions(result_id, saved)
    items = {}
    for item in definitions:
        if item['id'] in items:
            raise ValueError('Duplicate saved display ID: ' + item['id'])
        items[item['id']] = item
    for identity, finding in findings.items():
        required = ('observation', 'population', 'denominator', 'unit', 'period')
        if (not re.fullmatch(r'F-[0-9]{3,}', identity) or not isinstance(finding, dict)
                or any(not isinstance(finding.get(key), str) or not finding[key].strip() for key in required)):
            raise ValueError(f'Finding {identity} requires an observation and its population, denominator, unit and period')
        if (any(type(finding.get(key)) is not int or finding[key] <= 0 for key in ('n_observations', 'n_entities'))
                or finding['n_entities'] > finding['n_observations']):
            raise ValueError(f'Finding {identity} requires positive record and entity counts')
        artifact_id = finding.get('artifact_id')
        item = items.get(artifact_id) if isinstance(artifact_id, str) else None
        offsets = finding.get('source_rows')
        if (not result_id or finding.get('result_id') != result_id
                or item is None or result_id not in item['result_ids']
                or not isinstance(offsets, list) or not offsets
                or any(type(i) is not int or not 0 <= i < len(item['rows']) for i in offsets)
                or len(set(offsets)) != len(offsets)):
            raise ValueError(f'Finding {identity} requires a saved table or figure and valid source rows')
    return findings


def figure_coordinate_table(item, block):
    """Project one saved block to marks with source-row offsets and unrounded coordinates."""
    kind = item['metadata']['coordinate_type']
    definition = block.get('metadata', {})
    indexed = list(enumerate(item['rows']))
    marks, axes, audit = [], {}, {}

    def add(mark, source, **coordinates):
        marks.append({'element_id': len(marks) + 1, 'mark': mark, 'source_rows': list(source), **coordinates})

    def num(row, key):
        value = row[key]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(key + ' requires a finite saved number')
        return value

    def distinct(values, label):
        values = list(values)
        if len(set(values)) != len(values):
            raise ValueError('duplicate ' + label)
        return values

    def order(key, found):
        values = distinct(definition[key], key)
        if not values or set(values) != set(found):
            raise ValueError(key + ' must order the saved categories')
        return values

    def interval(i, row, x, group):
        low, high = num(row, 'lower'), num(row, 'upper')
        if low > high:
            raise ValueError('saved interval bounds must be ordered')
        add('interval', [i], x=x, lower=low, upper=high, series=group)

    if kind == 'line':
        step = num(definition, 'period_step')
        if step <= 0 or type(step) is not int:
            raise ValueError('period_step must be a positive integer on the saved period index')
        distinct(((row['series'], row['period']) for _, row in indexed), 'series and period')
        for _, row in indexed:
            if type(row['period']) is not int:
                raise ValueError('line periods require integer calendar indices')
        for group in dict.fromkeys(row['series'] for _, row in indexed):
            previous = None
            for i, row in sorted((pair for pair in indexed if pair[1]['series'] == group), key=lambda pair: pair[1]['period']):
                x = row['period']
                if row['value'] is None:
                    previous = None
                    continue
                y = num(row, 'value')
                if previous and x - previous[1] == step:
                    j, prior_x, prior_y = previous
                    add('segment', [j, i], x=prior_x, y=prior_y, x_end=x, y_end=y, series=group)
                quantities = {key: row[key] for key in ('numerator', 'denominator') if key in row}
                add('point', [i], x=x, y=y, series=group, **quantities)
                previous = i, x, y
        axes['integer_x'] = True
        for i, institution in enumerate(definition.get('institutions', [])):
            position = institution['position']
            if type(position) is not int or not all(
                    isinstance(institution[key], str) and institution[key].strip() for key in ('label', 'source')):
                raise ValueError('institution markers require a saved calendar position, label and source')
            add('reference', [], axis='x', value=position, linestyle='--', institution=i)
        if 'institutions' in definition:
            audit['institutions'] = definition['institutions']
        audit.update({key: definition[key] for key in ('population', 'unit', 'denominator_unit') if key in definition})
    elif kind == 'bar':
        categories = order('category_order', [row['category'] for _, row in indexed])
        stacked = definition.get('stacked', False)
        components = order('component_order', [row['component'] for _, row in indexed]) if stacked else ['']
        keyed = {(row['category'], row['component'] if stacked else ''): (i, row) for i, row in indexed}
        if len(keyed) != len(indexed) or len(keyed) != len(categories) * len(components):
            raise ValueError('bar requires one row per category and component')
        for position, category in enumerate(categories):
            base, denominators = 0, set()
            for group in components:
                i, row = keyed[category, group]
                value = num(row, 'value')
                details = {}
                share = ('denominator' in row if 'dashboard' not in definition
                         else definition.get('measure') == 'rate' and 'count' in row)
                if stacked or share:
                    count, denominator = num(row, 'count'), num(row, 'denominator')
                    if denominator <= 0 or count < 0 or count > denominator or not math.isclose(value, count / denominator, rel_tol=1e-12):
                        raise ValueError('saved share must equal count divided by its stored denominator')
                    denominators.add(denominator)
                    details = {'count': count, 'denominator': denominator}
                add('rectangle', [i], x_left=position - .35, x_right=position + .35,
                    y_base=base, y_end=base + value, series=group, **details)
                if row.get('lower') is not None or row.get('upper') is not None:
                    if stacked:
                        raise ValueError('intervals require unstacked bars')
                    interval(i, row, position, group)
                if stacked:
                    base += value
            if stacked and (len(denominators) != 1 or not math.isclose(base, 1, abs_tol=1e-12)):
                raise ValueError('100% bars require a common saved denominator and shares summing to one')
        axes.update(ticks=categories, zero_baseline=True)
        if stacked:
            axes['percent'] = True
    elif kind == 'histogram':
        left = 'bin_low'
        definition_fields = ('closure', 'weight', 'n')
        audit = {key: definition[key] for key in definition_fields}
        if 'n_missing' in definition:
            audit['n_missing'] = num(definition, 'n_missing')
        if audit['closure'] not in ('left', 'right', 'left-last-closed', 'right-first-closed') or not audit['weight']:
            raise ValueError('histogram requires a saved closure rule and weight definition')
        right = None
        for i, row in sorted(indexed, key=lambda pair: num(pair[1], left)):
            lo, hi, count = num(row, left), num(row, 'bin_high'), num(row, 'count')
            if lo >= hi or count < 0 or (right is not None and lo != right):
                raise ValueError('histogram requires adjacent increasing saved bin edges and nonnegative counts')
            density = count / (hi - lo)
            for field, expected in (('width', hi - lo), ('density', density)):
                if field in row and not math.isclose(num(row, field), expected, rel_tol=1e-12):
                    raise ValueError(f'histogram saved {field} must agree with bin edges and counts')
            add('rectangle', [i], x_left=lo, x_right=hi, y_base=0,
                y_end=row.get('density', density), count=count, series='')
            right = hi
        axes['zero_baseline'] = True
    elif kind == 'scatter':
        distinct((row['pair_id'] for _, row in indexed), 'scatter pair id')
        categories = (order('category_order', [row['category'] for _, row in indexed])
                      if 'category_order' in definition else None)
        if categories:
            axes.update(ticks=categories, horizontal=definition.get('horizontal', False))
        for i, row in indexed:
            if row.get('x') is not None and row.get('y') is not None:
                x, y, group = num(row, 'x'), num(row, 'y'), str(row.get('series', ''))
                if categories and x != categories.index(row['category']):
                    raise ValueError('scatter category position differs from saved order')
                counts = {key: row[key] for key in ('n', 'n_clusters', 'weight_sum') if key in row}
                add('point', [i], x=x, y=y, series=group, **counts)
                if row.get('lower') is not None or row.get('upper') is not None:
                    interval(i, row, x, group)
        audit['n'] = sum(mark['mark'] == 'point' for mark in marks)
        if audit['n'] != definition['n']:
            raise ValueError('scatter finite-pair count differs from its saved N')
        audit.update({key: definition[key] for key in ('bin_definition', 'projection', 'confidence_level', 'interval_type')
                      if key in definition})
    elif kind in ('curve', 'step'):
        distinct(((str(row.get('series', '')), num(row, 'x')) for _, row in indexed), 'series and x')
        groups = {}
        for i, row in indexed:
            groups.setdefault(str(row.get('series', '')), []).append((i, row))
        for group, points in groups.items():
            previous = None
            for i, row in sorted(points, key=lambda pair: pair[1]['x']):
                if row['value'] is None:
                    previous = None
                    continue
                x, y = num(row, 'x'), num(row, 'value')
                if previous:
                    j, left, prior_value = previous
                    if kind == 'step':
                        add('segment', [j, i], x=left, y=prior_value, x_end=x, y_end=prior_value, series=group)
                        add('segment', [j, i], x=x, y=prior_value, x_end=x, y_end=y, series=group)
                    else:
                        add('segment', [j, i], x=left, y=prior_value, x_end=x, y_end=y, series=group)
                add('point', [i], x=x, y=y, series=group)
                if row.get('lower') is not None or row.get('upper') is not None:
                    interval(i, row, x, group)
                previous = i, x, y
        audit = {key: definition[key] for key in ('confidence_level', 'interval_type', 'basis', 'support',
                                                 'calibration_bins') if key in definition}
    elif kind == 'hexbin':
        audit = {key: definition[key] for key in ('n', 'grid', 'extent', 'weight')}
        distinct(((num(row, 'x'), num(row, 'y')) for _, row in indexed), 'hexagon centre')
        for i, row in indexed:
            ring = json.loads(row['geometry'])
            count = num(row, 'count')
            if len(ring) != 7 or ring[0] != ring[-1] or count <= 0 or type(count) is not int:
                raise ValueError('hexbin requires closed hexagons and positive pair counts')
            add('polygon', [i], geometry=[ring], value=count)
        if sum(mark['value'] for mark in marks) != audit['n']:
            raise ValueError('hexagon counts must sum to saved pair N')
    elif kind in ('coefficient', 'event_study'):
        event = kind == 'event_study'
        key = 'event_time' if event else 'term'
        distinct((row[key] for _, row in indexed), key)
        names = [row[key] for _, row in indexed]
        if event:
            reference = definition['reference_event_time']
            start = definition['treatment_event_time']
            if any(type(value) is not int for value in [*names, reference, start]):
                raise ValueError('event time uses integer periods')
            axes['integer_x'] = True
            axes['event_ticks'] = sorted(set([*names, reference, start]))
            add('reference', [], axis='x', value=reference, linestyle='--')
            add('reference', [], axis='x', value=start, linestyle=':')
        else:
            axes.update(ticks=names, horizontal=True)
        add('reference', [], axis='y', value=0, linestyle=':')
        for position, (i, row) in enumerate(indexed):
            if row.get('role') in ('reference', 'unestimated'):
                if any(row.get(field) is not None for field in ('estimate', 'lower', 'upper')):
                    raise ValueError('reference and unestimated rows require empty estimates and bounds')
                if event and row['role'] == 'reference' and row[key] != reference:
                    raise ValueError('reference row must use saved reference event time')
                continue
            x = row[key] if event else position
            group = ('pre' if x < start else 'post') if event else ''
            add('point', [i], x=x, y=num(row, 'estimate'), series=group)
            interval(i, row, x, group)
        level, interval_type = num(definition, 'confidence_level'), definition['interval_type']
        if not 0 < level < 1 or not isinstance(interval_type, str) or not interval_type.strip():
            raise ValueError('intervals require their saved confidence level and type')
        audit.update(confidence_level=level, interval_type=interval_type)
        if event:
            audit.update({key: definition[key] for key in ('control_group', 'aggregation_weights', 'cohort_contributions')
                          if key in definition})
    elif kind == 'geo':
        boundary = block['boundary']
        key = boundary['geographic_key']
        if not all(isinstance(boundary[name], str) and boundary[name].strip()
                   for name in ('geographic_key', 'boundary_version', 'crs')):
            raise ValueError('map requires a named geographic key, boundary version and CRS')
        distinct((row[key] for _, row in indexed), 'result geographic key')
        boundary_keys = set(distinct((row[key] for row in boundary['rows']), 'boundary geographic key'))
        lookup = {row[key]: (i, row) for i, row in indexed}
        if any(not isinstance(value, str) or not value for value in boundary_keys | lookup.keys()):
            raise ValueError('map geographic keys require nonempty strings')
        unmatched = sorted(lookup.keys() - boundary_keys)
        unavailable = sorted(region for region in boundary_keys if region not in lookup or lookup[region][1].get('value') is None)
        audit = {name: boundary[name] for name in ('geographic_key', 'boundary_version', 'crs')}
        audit.update(unmatched_region_count=len(unmatched), unmatched_regions=unmatched,
                     missing_value_region_count=len(unavailable), missing_value_regions=unavailable)
        audit.update({name: definition[name] for name in ('period', 'unit', 'denominator_unit') if name in definition})
        if 'breaks' in definition:
            breaks = definition['breaks']
            if (not isinstance(breaks, list) or len(breaks) < 2
                    or any(type(edge) not in (int, float) or not math.isfinite(edge) for edge in breaks)
                    or any(a >= b for a, b in zip(breaks, breaks[1:]))):
                raise ValueError('Map breaks require finite, strictly increasing endpoints')
            audit.update(breaks=breaks, closure='left-last-closed')
        for polygon in boundary['rows']:
            region = polygon[key]
            saved = lookup.get(region)
            source = [saved[0]] if saved else []
            value = num(saved[1], 'value') if saved and saved[1].get('value') is not None else None
            if value is not None and 'breaks' in audit and not audit['breaks'][0] <= value <= audit['breaks'][-1]:
                raise ValueError('Map breaks must span the saved values')
            details = {name: saved[1][name] for name in ('numerator', 'denominator') if saved and name in saved[1]}
            geometry = polygon['geometry']
            polygons = {'Polygon': [geometry['coordinates']], 'MultiPolygon': geometry['coordinates']}.get(geometry['type'])
            if not polygons:
                raise ValueError('choropleth requires Polygon or MultiPolygon boundaries')
            for rings in polygons:
                add('polygon', source, geometry=rings, value=value, region=region, **details)
    return {'schema': 'ers-figure-coordinates-v1', 'figure_id': item['id'], 'result_id': item['result_ids'][0],
            'axes': axes, 'audit': audit, 'rows': marks}


def prepare_gallery_items(registry, definitions=None):
    """Register authored display rows, or project named quantities from saved results."""
    supplied_definitions = definitions is not None
    if definitions is None:
        definitions = list(registry.get('items', {}).values())
        if not definitions:
            for result_id, record in registry['records'].items():
                saved = record.get('source_result') or {}
                saved_items = copy.deepcopy(saved.get('display_items', [])) or saved_display_definitions(result_id, saved)
                findings = exploration_findings(saved, saved_items)
                for item in saved_items:
                    linked = [f"{identity} {finding['observation']}" for identity, finding in findings.items()
                              if finding['artifact_id'] == item['id']]
                    if linked:
                        item['findings'] = '\n'.join(filter(None, [item.get('findings'), *linked]))
                if saved_items:
                    definitions.extend(saved_items)
                else:
                    prefix = result_id + '.'
                    quantities = {key[len(prefix):]: value for key, value in registry.get('statistics', {}).items()
                                  if key.startswith(prefix)}
                    coefficients = [key.removeprefix('coefficient.') for key in quantities if key.startswith('coefficient.')]
                    if coefficients:
                        rows = []
                        for term in coefficients:
                            estimate = quantities['coefficient.' + term]
                            rows.append({'term': term, 'estimate': estimate['value'], 'unit': estimate['unit'],
                                         'standard_error': quantities.get('standard_error.' + term, {}).get('value'),
                                         'lower': quantities.get('confidence_lower.' + term, quantities.get('confidence_95_lower.' + term, {})).get('value'),
                                         'upper': quantities.get('confidence_upper.' + term, quantities.get('confidence_95_upper.' + term, {})).get('value'),
                                         'p_value': quantities.get('p_value.' + term, {}).get('value')})
                        definitions.append({'id': result_id + '-coefficients', 'title': result_id + ' coefficients',
                                            'kind': 'coefficient', 'result_ids': [result_id], 'rows': rows,
                                            'columns': [{'key': key, 'label': key.replace('_', ' '), 'unit': ''}
                                                        for key in ('term', 'estimate', 'standard_error', 'lower', 'upper', 'p_value', 'unit')],
                                            'metadata': {'table_type': 'regression'},
                                            'display': {'plot_type': 'table', 'x': 'term', 'y': 'estimate',
                                                        'lower': 'lower', 'upper': 'upper', 'series': 'term'}})
                    elif quantities:
                        definitions.append({'id': result_id + '-statistics', 'title': result_id + ' saved statistics',
                                            'kind': 'descriptive', 'result_ids': [result_id],
                                            'rows': [{'statistic': key, 'value': value['value'], 'unit': value['unit']}
                                                     for key, value in quantities.items()],
                                            'columns': [{'key': key, 'label': key.title(), 'unit': ''}
                                                        for key in ('statistic', 'value', 'unit')]})
    if not isinstance(definitions, list):
        raise ValueError('gallery registration requires a list of display items')
    items = {}
    for definition in definitions:
        item = copy.deepcopy(registry.get('items', {}).get(definition.get('id'), {}))
        for key, value in definition.items():
            if key in ('display', 'metadata'):
                item.setdefault(key, {}).update(copy.deepcopy(value))
            else:
                item[key] = copy.deepcopy(value)
        ids = item.get('result_ids', [])
        if not isinstance(ids, list) or not ids:
            raise ValueError('each display must identify its producing saved results')
        metadata = gallery_metadata(registry, ids)
        supplied = gallery_display_metadata(item.get('metadata', {}))
        if not isinstance(supplied, dict):
            raise ValueError('display metadata must be an object')
        if supplied_definitions:
            previous = registry.get('items', {}).get(item['id'], {}).get('metadata', metadata)
            for field in ('confidence_level', 'interval_type'):
                previous_inference = previous.get('inference') or {}
                selected_inference = supplied.get('inference') or {}
                original = previous.get(field, previous_inference.get(field) if isinstance(previous_inference, dict) else None)
                selected = [supplied.get(field)]
                if isinstance(selected_inference, dict):
                    selected.append(selected_inference.get(field))
                if field == 'interval_type':
                    original = previous.get('ci_kind', original)
                    selected.append(supplied.get('ci_kind'))
                    if isinstance(selected_inference, dict):
                        selected.append(selected_inference.get('ci_kind'))
                if original is not None and any(value is not None and value != original for value in selected):
                    raise ValueError('changed interval definition requires its separately saved display: ' + item['id'])
        if 'inference' in metadata:
            supplied['inference'] = gallery_inference(metadata['inference'], supplied)
        # Presentation overrides retain the executed scientific definitions.
        for field in EXECUTED_DEFINITION_FIELDS:
            if field in metadata:
                supplied[field] = copy.deepcopy(metadata[field])
        item['metadata'] = {**metadata, **supplied, 'producers': metadata['producers'],
                            'result_definitions': metadata['result_definitions']}
        if len(ids) == 1:
            item['metadata']['result_definitions'][ids[0]].update({key: copy.deepcopy(value) for key, value in supplied.items() if key not in ('producers', 'result_definitions')})
        item.setdefault('files', [])
        item.setdefault('interpretation', '')
        item.setdefault('status', 'candidate')
        item.setdefault('links', {'tasks': [], 'documents': []})
        interpretations = {result_id: copy.deepcopy(registry['records'][result_id]['metadata']['result_interpretation']['reference'])
                           for result_id in ids
                           if isinstance(registry['records'][result_id].get('metadata', {}).get('result_interpretation'), dict)
                           and isinstance(registry['records'][result_id]['metadata']['result_interpretation'].get('reference'), dict)}
        if interpretations:
            item['metadata']['result_interpretations'] = interpretations
            links = item['links'].setdefault('result_interpretations', [])
            for reference in interpretations.values():
                if reference['path'] not in links:
                    links.append(reference['path'])
        display = item.setdefault('display', {})
        defaults = {'coefficient': 'coefficient', 'event_study': 'event_study',
                    'distribution': 'bar', 'time_series': 'line', 'group_comparison': 'bar'}
        display.setdefault('plot_type', defaults.get(item.get('kind'), 'table'))
        display.setdefault('width', 960)
        display.setdefault('height', 540)
        for row in item.get('rows', []):
            if isinstance(row, dict) and len(ids) == 1:
                row.setdefault('result_id', ids[0])
        validate_gallery_item(item)
        if item['metadata'].get('coordinate_type'):
            reference = item['metadata'].get('display_source')
            if not reference or gallery_source_rows(registry, reference) != item['rows'] or ids != [reference['result_id']]:
                raise ValueError('coordinate figure requires a single saved-result block with matching rows')
            saved = registry['records'][ids[0]]['source_result']
            fingerprint = state.content_hash(saved)
            if item.get('coordinate_table', {}).get('result_fingerprint') != fingerprint:
                block = evidence.lookup(saved, reference['key'], 'coordinate source')
                item['coordinate_table'] = {**figure_coordinate_table(item, block), 'result_fingerprint': fingerprint}
        if item['id'] in items:
            raise ValueError('duplicate gallery item: ' + item['id'])
        items[item['id']] = item
    return items


def gallery_cell(value, key, display):
    if value is None:
        return '—'
    if isinstance(value, list):
        return ', '.join(gallery_cell(part, key, display) for part in value)
    if isinstance(value, dict):
        return ', '.join(str(name) + ': ' + gallery_cell(part, key, display) for name, part in value.items())
    if type(value) in (int, float) and key in display.get('formats', {}):
        return format(value, display['formats'][key])
    return str(value)


def gallery_regression_comparison(items, *, labels=None):
    """Present saved tidy/glance quantities; estimation and inference stay upstream.

    The numeric rows remain available to existing consumers. ``presentation`` is
    the shared, formatted table consumed by HTML, LaTeX, figures and meetings.
    """
    labels = labels or {}
    display = items[0].get('display', {}) if items else {}
    models, definitions, model_info, formats, indices = {}, {}, {}, {}, {}
    for item in items:
        item_display = item.get('display', {})
        for index, row in zip(item.get('row_indices', range(len(item['rows']))), item['rows']):
            if 'term' in row and 'estimate' in row:
                definition = {**item.get('metadata', {}), **item.get('metadata', {}).get('result_definitions', {}).get(row['result_id'], {})}
                model = str(row.get(item_display.get('model_column'), row['result_id']))
                outcome = row.get(item_display.get('outcome_column') or 'outcome', definition.get('outcome'))
                stage = row.get('stage', definition.get('stage'))
                identity = (row['result_id'], model, gallery_cell(outcome, '', {}), gallery_cell(stage, '', {}))
                panel_keys = dict.fromkeys(('subgroup', 'group', 'period', item_display.get('facet')))
                panel = row.get('panel', ' / '.join(str(row[key]) for key in panel_keys
                                                   if key and row.get(key) is not None))
                term_key = item_display.get('term_column', 'term')
                term = (str(panel or ''), str(row.get(term_key, row['term'])))
                previous = models.setdefault(identity, {}).get(term)
                if previous is not None and previous != row:
                    raise ValueError('saved regression rows repeat a model/term; select model_column or save distinct panel terms')
                models[identity][term] = row
                indices[identity, term] = index
                definitions[identity] = definition
                model_info[identity] = {'result_id': row['result_id'], 'model': model,
                                        'outcome': outcome, 'stage': stage}
                formats[identity] = item_display
    identities = list(models)
    def matches(identity, name):
        info = model_info[identity]
        return name in (info['model'], info['result_id'], info.get('key'))
    for identity in identities:
        info = model_info[identity]
        siblings = [key for key in identities if model_info[key]['model'] == info['model']]
        suffix = [str(info[field]) for field in ('outcome', 'stage') if info[field] is not None]
        info['key'] = info['model'] if len(siblings) == 1 else info['result_id'] + ' / ' + ' / '.join(suffix or [info['model']])
    ordered = [identity for name in display.get('model_order', []) for identity in identities if matches(identity, name)]
    identities = list(dict.fromkeys(ordered + identities))
    grouped = [identity for group in display.get('column_groups', []) for identity in identities
               if any(matches(identity, name) for name in group['models'])]
    identities = list(dict.fromkeys(grouped + identities))
    keys = [model_info[identity]['key'] for identity in identities]
    if len(set(keys)) != len(keys):
        raise ValueError('saved model columns require distinct identities')
    rows = []
    terms = list(dict.fromkeys(term for model in models.values() for term in model))
    terms = list(dict.fromkeys([term for name in display.get('term_order', []) for term in terms if term[1] == name] + terms))
    panels = display.get('panels', [])
    if panels:
        terms = list(dict.fromkeys([term for panel in panels for name in panel['terms'] for term in terms if term[1] == name] + terms))
    body, source_cells = [], []
    current_panel = None
    def saved(row, names):
        return next((row[key] for key in names if key in row), None)
    def number(row, names, identity):
        key = next((key for key in names if key in row), names[0])
        value = row.get(key)
        settings = formats[identity]
        if value is None:
            return ''
        if type(value) in (int, float):
            return format(value, settings.get('formats', {}).get(key, '.' + str(settings.get('digits', 3)) + 'f'))
        return gallery_cell(value, key, settings)
    for term in terms:
        panel_label = next((panel['label'] for panel in panels if term[1] in panel['terms']), term[0])
        if panel_label and panel_label != current_panel:
            body.append({'kind': 'panel', 'label': panel_label, 'cells': [''] * len(identities)})
        current_panel = panel_label
        identity = next(identity for identity in identities if term in models[identity])
        settings = formats[identity]
        label_key = term[1] if settings.get('term_column') else str(models[identity][term]['term'])
        term_label = settings.get('term_labels', {}).get(label_key, term[1])
        if term[0] and panel_label != term[0]:
            term_label += ' (' + term[0] + ')'
        estimates, errors, intervals, probabilities = [], [], [], []
        for identity in identities:
            row = models[identity].get(term, {})
            estimate = number(row, ('estimate',), identity)
            estimates.append(estimate)
            se = number(row, ('se', 'standard_error', 'std.error'), identity)
            errors.append(se)
            low, high = saved(row, ('ci_low', 'lower', 'conf.low')), saved(row, ('ci_high', 'upper', 'conf.high'))
            intervals.append('[' + number(row, ('ci_low', 'lower', 'conf.low'), identity) + ', ' +
                             number(row, ('ci_high', 'upper', 'conf.high'), identity) + ']'
                             if low is not None and high is not None else '')
            p = number(row, ('p_value', 'pvalue', 'p.value'), identity)
            probabilities.append(p)
        def add_display(kind, label, values, fields):
            body.append({'kind': kind, 'label': label, 'cells': values})
            for column, (model, shown) in enumerate(zip(identities, values), 2):
                if not shown:
                    continue
                row = models[model][term]
                for aliases in fields:
                    field = next(key for key in aliases if row.get(key) is not None)
                    source_cells.append({'result_id': row['result_id'], 'source_row': indices[model, term],
                                         'field': field, 'row': len(body), 'column': column,
                                         'base_value': row[field], 'displayed_value': shown})
        add_display('coefficient', term_label, estimates, [('estimate',)])
        if display.get('show_se', True) and any(errors):
            add_display('se', labels.get('se', '標準誤差'), errors, [('se', 'standard_error', 'std.error')])
        if display.get('show_ci', False) and any(intervals):
            add_display('ci', labels.get('ci', '区間'), intervals,
                        [('ci_low', 'lower', 'conf.low'), ('ci_high', 'upper', 'conf.high')])
        if display.get('show_p', False) and any(probabilities):
            add_display('p', labels.get('p', 'p 値'), probabilities, [('p_value', 'pvalue', 'p.value')])
        for names, label in [(('estimate',), '推定値'), (('se', 'standard_error', 'std.error'), '標準誤差'),
                             (('ci_low', 'lower', 'conf.low'), '区間下端'), (('ci_high', 'upper', 'conf.high'), '区間上端'),
                             (('p_value', 'pvalue', 'p.value'), 'p 値'), (('unit',), '単位')]:
            if any(any(key in model.get(term, {}) for key in names) for model in models.values()):
                label = ' / '.join(value for value in (*term, label) if value)
                rows.append({'quantity': label, **{model_info[identity]['key']: saved(models[identity].get(term, {}), names) for identity in identities}})
    fields = [('n', '観測数'), ('n_clusters', 'クラスタ数'), ('fixed_effects', '固定効果'),
              ('controls', '統制変数'), ('period', '期間'), ('sample', 'サンプル'),
              ('sample_policy', 'サンプル方式'), ('weights', '重み'), ('estimator', '推定法'),
              ('specification', '仕様'), ('stage', '推定段階'), ('first_stage_result_id', '第一段階の結果'),
              ('second_stage_result_id', '第二段階の結果'), ('instruments', '操作変数'),
              ('treatment_group', '処置群'), ('control_group', '対照群'), ('cohort', '導入群'),
              ('aggregation', '集計法'), ('ci_kind', '区間の種類'), ('interval_type', '保存区間'),
              ('confidence_level', '区間水準'), ('reference_distribution', '参照分布'),
              ('degrees_of_freedom', '自由度'), ('cluster', 'クラスタ単位'), ('unit', '単位')]
    if 'statistic_rows' in display:
        fields = [(entry['field'], entry['label']) for entry in display['statistic_rows']]
    footer = []
    for key, label in fields:
        values = {}
        for identity in identities:
            value = model_info[identity].get(key) if key == 'stage' else definitions[identity].get(key)
            if value is None:
                saved_values = [row[key] for row in models[identity].values() if key in row]
                if saved_values and all(value == saved_values[0] for value in saved_values):
                    value = saved_values[0]
            values[model_info[identity]['key']] = value
        saved_weight = key == 'weights' and any('weights' in definitions[identity] for identity in identities)
        if any(value is not None for value in values.values()) or saved_weight or 'statistic_rows' in display:
            rows.append({'quantity': label, **{key: gallery_cell(value, '', {}) if isinstance(value, (dict, list)) else value for key, value in values.items()}})
            footer.append({'label': label, 'cells': [gallery_cell(values[name], key, formats[identity]) if values[name] is not None else
                                                    ''
                                                    for name, identity in zip(keys, identities)]})
            for column, (name, identity, shown) in enumerate(zip(keys, identities, footer[-1]['cells']), 2):
                if values[name] is not None:
                    source_cells.append({'result_id': model_info[identity]['result_id'], 'model': name,
                                         'field': key, 'row': len(body) + len(footer), 'column': column,
                                         'base_value': values[name], 'displayed_value': shown})
    headers = []
    if display.get('column_groups'):
        groups = [{'text': '', 'colspan': 1}]
        for identity in identities:
            label = next((group['label'] for group in display['column_groups'] if any(matches(identity, name) for name in group['models'])), '')
            if len(groups) > 1 and groups[-1]['text'] == label:
                groups[-1]['colspan'] += 1
            else:
                groups.append({'text': label, 'colspan': 1})
        headers.append(groups)
    if any(model_info[identity]['outcome'] is not None for identity in identities):
        outcomes = [{'text': labels.get('outcome', 'アウトカム'), 'colspan': 1}]
        for identity in identities:
            label = gallery_cell(model_info[identity]['outcome'], '', {})
            if len(outcomes) > 1 and outcomes[-1]['text'] == label:
                outcomes[-1]['colspan'] += 1
            else:
                outcomes.append({'text': label, 'colspan': 1})
        headers.append(outcomes)
    model_labels = [display.get('model_labels', {}).get(key, display.get('model_labels', {}).get(model_info[identity]['model'], key)) for key, identity in zip(keys, identities)]
    term_label = labels.get('term', '項目')
    headers.append([{'text': term_label, 'colspan': 1}, *[{'text': label, 'colspan': 1} for label in model_labels]])
    headers.append([{'text': '', 'colspan': 1}, *[{'text': '(' + str(index + 1) + ')', 'colspan': 1} for index in range(len(keys))]])
    public_text = list(dict.fromkeys(text for item in items for text in
                                    (item['public_text'] if 'public_text' in item else gallery_public_text(item))))
    presentation = {'headers': headers, 'body': body, 'footer': footer, 'source_cells': source_cells,
                    'notes': [], 'public_text': public_text,
                    'caption': display.get('title', items[0].get('title', '') if items else ''),
                    'label': display.get('latex_label', ''), 'number': str(display.get('table_number', '')),
                    'preset': display.get('preset', 'meeting' if display.get('style') == 'presentation' else 'paper'),
                    **({'font_size': display['font_size']} if 'font_size' in display else {})}
    return {'rows': rows, 'columns': [{'key': 'quantity', 'label': term_label, 'unit': ''},
                                     *[{'key': key, 'label': label, 'unit': ''} for key, label in zip(keys, model_labels)]],
            'presentation': presentation}


def gallery_table_presentation(item):
    if item['metadata'].get('table_type') == 'regression':
        view = gallery_projection({**item, 'display': {**item.get('display', {}), 'column_order': [col['key'] for col in item['columns']]}})
        return gallery_regression_comparison([view])['presentation']
    view = gallery_projection(item)
    display = item.get('display', {})
    headings = [col['label'] + (' (' + col['unit'] + ')' if col['unit'] else '') for col in view['columns']]
    cells = [[gallery_cell(row.get(col['key']), col['key'], display) for col in view['columns']] for row in view['rows']]
    return {'headers': [[{'text': heading, 'colspan': 1} for heading in headings]],
            'body': [{'kind': 'row', 'label': row[0], 'cells': row[1:]} for row in cells],
            'footer': [], 'notes': [], 'public_text': view['public_text'], 'caption': view['title'],
            'label': display.get('latex_label', ''), 'number': str(display.get('table_number', '')),
            'preset': display.get('preset', 'meeting' if display.get('style') == 'presentation' else 'paper'),
            **({'font_size': display['font_size']} if 'font_size' in display else {})}


def gallery_presentation(presentation, markdown=False):
    """Render the same header/body/footer contract used by meeting consumers."""
    count = sum(cell['colspan'] for cell in presentation['headers'][-1])
    if markdown:
        def line(values):
            return '| ' + ' | '.join(str(value).replace('|', '\\|').replace('\n', '<br>') for value in values) + ' |'
        headers = []
        for header in presentation['headers']:
            expanded = [cell['text'] for cell in header for _ in range(cell['colspan'])]
            headers.append(expanded)
        combined = ['<br>'.join(dict.fromkeys(row[index] for row in headers if row[index])) for index in range(count)]
        rows = [[row['label'], *row['cells']] for row in presentation['body'] + presentation['footer']]
        table = '\n'.join([line(combined), line(['---'] * count), *(line(row) for row in rows)]) + '\n'
        return '\n\n'.join([*presentation.get('public_text', []), table])
    headers = ''.join('<tr>' + ''.join('<th colspan="' + str(cell['colspan']) + '">' + html.escape(cell['text']) + '</th>' for cell in header) + '</tr>' for header in presentation['headers'])
    rows = []
    for row in presentation['body']:
        if row.get('kind') == 'panel':
            rows.append('<tr class="panel"><th colspan="' + str(count) + '">' + html.escape(row['label']) + '</th></tr>')
        else:
            rows.append('<tr class="' + row.get('kind', 'row') + '"><th scope="row">' + html.escape(row['label']) + '</th>'
                        + ''.join('<td>' + html.escape(str(value)) + '</td>' for value in row['cells']) + '</tr>')
    footer = ''.join('<tr><th scope="row">' + html.escape(row['label']) + '</th>' + ''.join('<td>' + html.escape(str(value)) + '</td>' for value in row['cells']) + '</tr>' for row in presentation['footer'])
    style = ('<style>.econ-table{border-collapse:collapse;width:100%;font-size:14px;color:#213547;'
             'border-top:2px solid #28323c;border-bottom:2px solid #28323c;font-family:system-ui,sans-serif;}'
             '.econ-table th,.econ-table td{padding:7px 12px;text-align:center;white-space:pre-line;}'
             '.econ-table th:first-child{text-align:left;}.econ-table tbody th,.econ-table tfoot th{font-weight:normal;}'
             '.econ-table thead{border-bottom:1px solid #65717e;}.econ-table tfoot{border-top:1px solid #65717e;}'
             '.econ-table .panel th{font-weight:600;padding-top:14px;border-top:1px solid #aab2ba;}'
             '.econ-table .se td,.econ-table .ci td,.econ-table .p td{padding-top:0;color:#46505c;}'
             '.econ-table .coefficient td{padding-bottom:2px;}.econ-table.meeting,.econ-prose.meeting{font-size:28pt;}</style>')
    font = presentation.get('font_size')
    font_style = ' style="font-size:' + str(font) + 'pt"' if type(font) in (int, float) else ''
    prose_class = ' class="econ-prose ' + presentation.get('preset', 'paper') + '"'
    prose = ''.join('<p' + prose_class + font_style + '>' + html.escape(text) + '</p>' for text in presentation.get('public_text', []))
    return style + prose + '<table class="econ-table ' + presentation.get('preset', 'paper') + '"' + font_style + '><thead>' + headers + '</thead><tbody>' + ''.join(rows) + '</tbody><tfoot>' + footer + '</tfoot></table>'


def gallery_plot_table(axis, presentation, family, font_size, width):
    """Draw booktabs-style horizontal rules and genuine spanning headers."""
    import textwrap
    count = sum(cell['colspan'] for cell in presentation['headers'][-1])
    label_width = .32 if count > 1 else 1
    widths = [label_width] + [(1 - label_width) / (count - 1)] * (count - 1)
    boundaries = [0]
    for value in widths:
        boundaries.append(boundaries[-1] + value)
    records = []
    for header in presentation['headers']:
        records.append(('header', header))
    records += [(row.get('kind', 'row'), [{'text': row['label'], 'colspan': count}] if row.get('kind') == 'panel'
                 else [{'text': row['label'], 'colspan': 1}, *[{'text': str(value), 'colspan': 1} for value in row['cells']]])
                for row in presentation['body']]
    footer_start = len(records)
    records += [('footer', [{'text': row['label'], 'colspan': 1}, *[{'text': str(value), 'colspan': 1} for value in row['cells']]]) for row in presentation['footer']]
    prepared = []
    for kind, cells in records:
        column, wrapped = 0, []
        for cell in cells:
            span = cell['colspan']
            usable = sum(widths[column:column + span]) * width
            text = '\n'.join(textwrap.fill(part, max(5, int(usable / (font_size * .85)))) for part in cell['text'].splitlines())
            wrapped.append((column, span, text))
            column += span
        height = max((text.count('\n') + 1 for _, _, text in wrapped), default=1)
        prepared.append((kind, wrapped, height + (.35 if kind == 'se' else .7)))
    total = sum(height for _, _, height in prepared) or 1
    y = 1
    axis.set_axis_off()
    axis.plot([0, 1], [y, y], transform=axis.transAxes, color='#20252b', linewidth=1.2)
    for index, (kind, cells, height) in enumerate(prepared):
        if index == len(presentation['headers']) or index == footer_start or kind == 'panel':
            axis.plot([0, 1], [y, y], transform=axis.transAxes, color='#6b7280', linewidth=.65)
        for column, span, text in cells:
            left = boundaries[column]
            right = boundaries[column + span]
            centered = column > 0 or (kind == 'header' and span > 1)
            axis.text((left + right) / 2 if centered else left + .006, y - height / total / 2,
                      text, transform=axis.transAxes, ha='center' if centered else 'left', va='center',
                      fontsize=font_size, fontfamily=family,
                      fontweight='bold' if kind in ('header', 'panel') else 'normal',
                      color='#46505c' if kind in ('se', 'ci', 'p') else '#17212b')
        y -= height / total
    axis.plot([0, 1], [y, y], transform=axis.transAxes, color='#20252b', linewidth=1.2)
    return total


def gallery_plot_panel(axis, rows, display, metadata, columns, family, font_size):
    """Draw one panel from saved points, endpoints, curves or polygon geometry."""
    import numpy as np
    from matplotlib import colors as mpl_colors
    plot_type = display.get('plot_type', 'line')
    xkey, ykey = display.get('x'), display.get('y')
    if plot_type == 'att_gt':
        xkey = display.get('time', xkey or 'time')
        cohort_key = display.get('cohort', 'cohort')
        ykey = display.get('value', ykey or 'estimate')
        times = list(dict.fromkeys(row[xkey] for row in rows if row.get(xkey) is not None))
        cohorts = list(dict.fromkeys(row[cohort_key] for row in rows if row.get(cohort_key) is not None))
        if not times or not cohorts:
            raise ValueError('ATT(g,t) requires saved time and cohort columns')
        matrix = np.full((len(cohorts), len(times)), np.nan)
        occupied = set()
        for row in rows:
            if row.get(xkey) is None or row.get(cohort_key) is None:
                continue
            cell = (cohorts.index(row[cohort_key]), times.index(row[xkey]))
            if cell in occupied:
                raise ValueError('ATT(g,t) repeats cohort/time; select a result or facet by saved model')
            occupied.add(cell)
            if row.get(ykey) is not None:
                matrix[cell] = row[ykey]
        finite = matrix[np.isfinite(matrix)]
        norm = mpl_colors.TwoSlopeNorm(vcenter=0) if len(finite) and finite.min() < 0 < finite.max() else None
        artist = axis.imshow(np.ma.masked_invalid(matrix), aspect='auto', origin='lower', cmap='RdBu_r' if norm else 'viridis', norm=norm)
        axis.set_xticks(range(len(times)), [str(value) for value in times])
        axis.set_yticks(range(len(cohorts)), [str(value) for value in cohorts])
        axis.set_xlabel(display.get('x_label') or columns.get(xkey, xkey))
        axis.set_ylabel(display.get('y_label') or columns.get(cohort_key, cohort_key))
        axis.figure.colorbar(artist, ax=axis, label=display.get('color_label') or columns.get(ykey, ykey))
        return
    if plot_type == 'geo':
        from matplotlib.path import Path as PlotPath
        from matplotlib.patches import PathPatch
        from matplotlib.collections import PatchCollection
        geometry_key = display.get('geometry', 'geometry')
        value_key = display.get('value', ykey or 'value')
        patches, values, points, point_values = [], [], [], []
        for row in rows:
            geometry = json.loads(row[geometry_key])
            if geometry.get('type') == 'Feature':
                geometry = geometry['geometry']
            kind, coordinates = geometry.get('type'), geometry.get('coordinates')
            if kind in ('Point', 'MultiPoint'):
                saved_points = [coordinates] if kind == 'Point' else coordinates
                points.extend([point[:2] for point in saved_points])
                point_values.extend([row.get(value_key)] * len(saved_points))
                continue
            polygons = [coordinates] if kind == 'Polygon' else coordinates if kind == 'MultiPolygon' else None
            if polygons is None:
                raise ValueError('geo requires saved Point, MultiPoint, Polygon or MultiPolygon GeoJSON geometry')
            for polygon in polygons:
                vertices, codes = [], []
                for ring in polygon:
                    if len(ring) < 4:
                        raise ValueError('saved polygon rings require at least four coordinates')
                    vertices.extend([point[:2] for point in ring])
                    codes.extend([PlotPath.MOVETO, *([PlotPath.LINETO] * (len(ring) - 2)), PlotPath.CLOSEPOLY])
                patches.append(PathPatch(PlotPath(vertices, codes)))
                values.append(row.get(value_key))
        finite = [value for value in values + point_values if value is not None]
        norm = mpl_colors.Normalize(min(finite), max(finite)) if finite else None
        artist = None
        if patches:
            artist = PatchCollection(patches, cmap='viridis', norm=norm, edgecolor='white', linewidth=.6, facecolor='#d7dce2')
            if finite:
                artist.set_array(np.ma.masked_invalid(np.array([float(value) if value is not None else np.nan for value in values])))
            axis.add_collection(artist)
        if points:
            x, y = zip(*points)
            artist = axis.scatter(x, y, c=[value if value is not None else np.nan for value in point_values] if finite else '#d7dce2',
                                  cmap='viridis' if finite else None, norm=norm, s=42, edgecolors='white', linewidths=.6, plotnonfinite=True)
        axis.autoscale_view()
        axis.set_aspect('equal')
        if finite and artist is not None:
            colorbar = axis.figure.colorbar(artist, ax=axis, label=display.get('color_label') or columns.get(value_key, value_key))
            if metadata.get('unit') in ('year', 'years') and len(set(finite)) <= 12:
                colorbar.set_ticks(sorted(set(finite)))
        axis.set_xlabel(display.get('x_label') or metadata.get('x_label', ''))
        axis.set_ylabel(display.get('y_label') or metadata.get('y_label', ''))
        return
    if plot_type == 'iv_confidence_set':
        low_key, high_key = display.get('lower') or 'lower', display.get('upper') or 'upper'
        series_key = display.get('series') or 'term'
        names = list(dict.fromkeys((row['result_id'], str(row.get(series_key, ''))) for row in rows))
        finite = [row[key] for row in rows for key in (low_key, high_key) if type(row.get(key)) in (int, float)]
        limits = display.get('x_limits') or ([min(finite) - max(1, max(finite) - min(finite)) * .1,
                                            max(finite) + max(1, max(finite) - min(finite)) * .1] if finite else None)
        for row in rows:
            name = (row['result_id'], str(row.get(series_key, '')))
            index = names.index(name)
            low, high = row.get(low_key), row.get(high_key)
            if row.get('set_type', metadata.get('set_type')) == 'empty':
                axis.text(.5, index, '空集合', transform=axis.get_yaxis_transform(), ha='center')
                continue
            left_open, right_open = row.get('lower_unbounded', False), row.get('upper_unbounded', False)
            if left_open and right_open and limits is None:
                axis.annotate('', xy=(.97, index), xytext=(.03, index), xycoords=axis.get_yaxis_transform(),
                              arrowprops={'arrowstyle': '<->', 'color': '#245b8a', 'linewidth': 2})
                axis.text(.5, index + .12, r'$\mathbb{R}$', transform=axis.get_yaxis_transform(), ha='center')
                continue
            if (left_open or right_open) and limits is None:
                raise ValueError('unbounded confidence sets require display x_limits or saved finite endpoints')
            left, right = limits[0] if left_open else low, limits[1] if right_open else high
            if left is None or right is None:
                continue
            if left > right:
                raise ValueError('saved confidence-set endpoints must be ordered')
            axis.hlines(index, left, right, color='#245b8a', linewidth=3)
            axis.scatter([left, right], [index, index], color='#245b8a', marker='|', s=90)
            for endpoint, unbounded, marker in ((left, left_open, '<'), (right, right_open, '>')):
                if unbounded:
                    axis.scatter([endpoint], [index], marker=marker, color='#245b8a', s=55)
        multiple_results = len({name[0] for name in names}) > 1
        labels = [display.get('series_labels', {}).get(series, series) or result_id for result_id, series in names]
        if multiple_results and series_key != 'result_id':
            labels = [result_id + (' / ' + label if series else '') for (result_id, series), label in zip(names, labels)]
        axis.set_yticks(range(len(names)), labels)
        axis.set_xlabel(display.get('x_label') or metadata.get('parameter_definition', '係数'))
        if limits:
            axis.set_xlim(*limits)
        else:
            axis.set_xticks([])
        axis.set_ylim(-.6, max(.6, len(names) - .4))
        return
    if not xkey or not ykey:
        raise ValueError('plot display requires x and y saved column keys')
    for name in ('x', 'y'):
        getattr(axis, 'set_' + name + 'scale')(display.get(name + '_scale', 'linear'))
    units = {row.get('unit') for row in rows if row.get(ykey) is not None and row.get('unit')}
    if len(units) > 1:
        raise ValueError('One plot axis requires one saved unit; select matching saved series or a facet')
    if any(row.get(ykey) is not None and type(row[ykey]) not in (int, float) for row in rows):
        raise ValueError('plot y column must contain numeric saved values or null')
    labels = list(dict.fromkeys(row[xkey] for row in rows if row.get(xkey) is not None))
    categorical = any(type(value) not in (int, float) for value in labels)
    if plot_type == 'rdd' and categorical:
        raise ValueError('RDD plots require numeric saved running-variable coordinates')
    horizontal = display.get('orientation') == 'horizontal'
    component_key = display.get('component', 'component')
    series_key = display.get('series')
    if not series_key:
        series_key = 'result_id' if len({row['result_id'] for row in rows}) > 1 else component_key
    multiple_results = len({row['result_id'] for row in rows}) > 1 and series_key != 'result_id'
    if plot_type == 'cohort_event' and not display.get('series'):
        series_key = display.get('cohort') or 'cohort'
        multiple_results = len({row['result_id'] for row in rows}) > 1
    def group_key(row):
        return (row['result_id'] if multiple_results else '', str(row.get(series_key, '')))
    groups = list(dict.fromkeys(group_key(row) for row in rows))
    order = display.get('series_order', [])
    groups = [group for name in order for group in groups if group[1] == name] + [group for group in groups if group[1] not in order]
    palette = ['#245b8a', '#b4513b', '#31836b', '#8a5b9e', '#b18324', '#427f8f']
    cutoff = metadata.get('cutoff')
    for index, group in enumerate(groups):
        selected = [row for row in rows if row.get(xkey) is not None and group_key(row) == group]
        components = list(dict.fromkeys((str(row.get(component_key, '')), str(row.get('role', ''))) for row in selected))
        for component, role in components:
            component_rows = [row for row in selected if (str(row.get(component_key, '')), str(row.get('role', ''))) == (component, role)]
            role = {'pretreatment_diagnostic': 'pre_diagnostic', 'post_treatment_att': 'att'}.get(role, role)
            if plot_type == 'rdd':
                sides = list(dict.fromkeys(row.get('side', row.get('group')) for row in component_rows))
                if sides != [None]:
                    if None in sides:
                        raise ValueError('saved RDD side/group must identify every row in a curve')
                    segments = [[row for row in component_rows if row.get('side', row.get('group')) == side] for side in sides]
                elif component in ('fit', 'fitted', 'line', 'curve', 'local_fit', 'band'):
                    raise ValueError('saved RDD curves require side/group to preserve both cutoff endpoints')
                elif type(cutoff) in (int, float):
                    segments = [[row for row in component_rows if row[xkey] < cutoff], [row for row in component_rows if row[xkey] >= cutoff]]
                else:
                    segments = [component_rows]
            else:
                segments = [component_rows]
            for segment_number, segment in enumerate(segments):
                if not segment:
                    continue
                path_order = display.get('path_order') if component == 'path' else None
                if path_order:
                    if any(type(row.get(path_order)) not in (int, float) for row in segment):
                        raise ValueError('a saved path requires numeric ordering coordinates')
                    segment = sorted(segment, key=lambda row: row[path_order])
                elif not categorical:
                    segment = sorted(segment, key=lambda row: row[xkey])
                xs = [labels.index(row[xkey]) if categorical else row[xkey] for row in segment]
                if plot_type in ('coefficient', 'smd') and len(groups) > 1:
                    xs = [value + (index - (len(groups) - 1) / 2) * .14 for value in xs]
                ys = [row[ykey] if row.get(ykey) is not None else float('nan') for row in segment]
                color = display.get('colors', {}).get(group[0] or group[1], display.get('colors', {}).get(group[1], palette[index % len(palette)]))
                label = display.get('series_labels', {}).get(group[1], group[1])
                if group[0]:
                    label = group[0] + (' / ' + label if label else '')
                if len({value[0] for value in components}) > 1 and component:
                    label += ' / ' + component
                if role:
                    role_label = {'pre_diagnostic': '処置前診断', 'reference': '基準期', 'att': 'ATT'}.get(role, role)
                    if series_key in ('term', 'role') and role in ('pre_diagnostic', 'reference', 'att'):
                        label = group[0] or segment[0]['result_id']
                    label += (' / ' if label else '') + role_label
                kwargs = {'label': label if segment_number == 0 else None, 'color': color}
                point = plot_type in ('scatter', 'coefficient', 'smd', 'binned_scatter') or component in ('points', 'bins', 'bin', 'binned_mean', 'observed', 'equilibrium')
                if plot_type in ('iv_first_stage', 'iv_reduced_form'):
                    point = component not in ('fit', 'fitted', 'line', 'curve', 'band')
                if plot_type == 'rdd' and component not in ('fit', 'fitted', 'line', 'curve', 'local_fit', 'band'):
                    point = True
                if component == 'region':
                    low_key, high_key = display.get('lower'), display.get('upper')
                    if not low_key or not high_key:
                        raise ValueError('a saved economic region requires lower and upper boundary columns')
                    bounds = [(row.get(low_key), row.get(high_key)) for row in segment]
                    if any(type(low) not in (int, float) or type(high) not in (int, float) or low > high
                           for low, high in bounds):
                        raise ValueError('saved economic region boundaries must be ordered numeric values')
                    low, high = zip(*bounds)
                    (axis.fill_betweenx if horizontal else axis.fill_between)(xs, low, high, alpha=.25, **kwargs)
                elif plot_type == 'box':
                    aliases = [('whislo', 'ymin'), ('q1', 'lower'), ('median', 'middle'), ('q3', 'upper'), ('whishi', 'ymax')]
                    for x, row in zip(xs, segment):
                        stats = [row.get(first, row.get(second)) for first, second in aliases]
                        if any(type(value) not in (int, float) for value in stats):
                            raise ValueError('Box plots require saved whiskers and quartiles')
                        axis.bxp([dict(zip(('whislo', 'q1', 'med', 'q3', 'whishi'), stats))], positions=[x + (index - (len(groups) - 1) / 2) * .2],
                                 widths=.5 / max(1, len(groups)), showfliers=False, vert=not horizontal, patch_artist=True,
                                 boxprops={'facecolor': color, 'alpha': .55}, medianprops={'color': '#172938'}, manage_ticks=False)
                elif plot_type == 'bar':
                    histogram = metadata.get('distribution_type') == 'histogram'
                    width = [row['bin_high'] - row['bin_low'] for row in segment] if histogram else .8 / max(1, len(groups))
                    positions = xs if histogram else [x + (index - (len(groups) - 1) / 2) * width for x in xs]
                    (axis.barh if horizontal else axis.bar)(positions, ys, **({'height': width} if horizontal else {'width': width}), alpha=.65 if histogram else 1, **kwargs)
                elif point:
                    axis.scatter(ys if horizontal else xs, xs if horizontal else ys, s=max(32, 2.5 * font_size), **kwargs)
                    label_key = display.get('point_label')
                    if label_key:
                        for x, y, row in zip(xs, ys, segment):
                            if row.get(label_key) and math.isfinite(y):
                                axis.annotate(str(row[label_key]), (y, x) if horizontal else (x, y),
                                              xytext=(5, 5), textcoords='offset points',
                                              fontfamily=family, fontsize=font_size)
                elif plot_type == 'area':
                    (axis.fill_betweenx if horizontal else axis.fill_between)(xs, ys, alpha=.3, **kwargs)
                else:
                    marker = 'o' if plot_type in ('event_study', 'cohort_event', 'parallel_trends') else None
                    if role == 'reference':
                        marker = '|'
                    linestyle = '--' if component == 'synthetic' or role == 'pre_diagnostic' else '-'
                    if role == 'reference':
                        linestyle = 'None'
                    axis.plot(ys if horizontal else xs, xs if horizontal else ys,
                              marker=marker, markerfacecolor='none' if role == 'pre_diagnostic' else color,
                              linestyle=linestyle,
                              alpha=.35 if component == 'placebo' else 1,
                              drawstyle='steps-post' if plot_type in ('step', 'ecdf') else 'default', **kwargs)
                lower_key, upper_key = display.get('lower'), display.get('upper')
                intervals = []
                if lower_key and upper_key and component != 'region':
                    for x, row in zip(xs, segment):
                        low, high = row.get(lower_key), row.get(upper_key)
                        if low is None or high is None:
                            continue
                        if type(low) not in (int, float) or type(high) not in (int, float) or low > high:
                            raise ValueError('saved interval endpoints must be ordered numeric values or null')
                        intervals.append((x, low, high))
                if intervals:
                    ix, low, high = zip(*intervals)
                    if component == 'band':
                        (axis.fill_betweenx if horizontal else axis.fill_between)(ix, low, high, color=color, alpha=.18)
                    else:
                        (axis.hlines if horizontal else axis.vlines)(ix, low, high, color=color, linewidth=1.3)
                if display.get('x_lower') and display.get('x_upper'):
                    for y, row in zip(ys, segment):
                        low, high = row.get(display['x_lower']), row.get(display['x_upper'])
                        if low is not None and high is not None:
                            if low > high:
                                raise ValueError('saved x interval endpoints must be ordered')
                            (axis.vlines if horizontal else axis.hlines)(y, low, high, color=color, linewidth=1)
    if categorical:
        term_labels = display.get('term_labels', {}) if xkey == 'term' else {}
        tick_labels = [term_labels.get(str(value), str(value)) for value in labels]
        (axis.set_yticks if horizontal else axis.set_xticks)(range(len(labels)), tick_labels)
    axis.set_xlabel(display.get('x_label') or columns.get(ykey if horizontal else xkey, ykey if horizontal else xkey), fontfamily=family)
    axis.set_ylabel(display.get('y_label') or columns.get(xkey if horizontal else ykey, xkey if horizontal else ykey), fontfamily=family)
    if plot_type in ('coefficient', 'event_study', 'cohort_event', 'smd', 'scm_gap', 'scm_placebo'):
        (axis.axvline if horizontal else axis.axhline)(0, color='#73808c', linewidth=.8)
    definitions = [metadata, *metadata.get('result_definitions', {}).values()]
    markers = []
    if plot_type in ('event_study', 'cohort_event'):
        markers += [(definition.get('reference_event_time', definition.get('reference_time')), '--') for definition in definitions]
        markers += [(definition.get('treatment_event_time'), ':') for definition in definitions]
    if plot_type in ('parallel_trends', 'scm', 'scm_gap', 'scm_placebo'):
        markers += [(definition.get('treatment_time'), ':') for definition in definitions]
    if plot_type == 'rdd':
        markers.append((cutoff, '--'))
        bandwidth = metadata.get('bandwidth')
        if type(cutoff) in (int, float) and isinstance(bandwidth, (list, tuple)) and len(bandwidth) == 2:
            (axis.axhspan if horizontal else axis.axvspan)(cutoff - bandwidth[0], cutoff + bandwidth[1], color='#245b8a', alpha=.05)
    for value, style in dict.fromkeys((value, style) for value, style in markers if type(value) in (int, float)):
        (axis.axhline if horizontal else axis.axvline)(value, color='#73808c', linewidth=.8, linestyle=style)
    for reference in metadata.get('reference_lines', []):
        if reference.get('axis') in ('x', 'y') and type(reference.get('value')) in (int, float):
            (axis.axvline if reference['axis'] == 'x' else axis.axhline)(reference['value'], color='#73808c', linestyle=':', linewidth=.8, label=reference.get('label'))
        elif reference.get('axis') == 'identity':
            # The 45-degree line of calibration and fit plots: predicted equals observed.
            axis.axline((0, 0), slope=1, color='#73808c', linestyle='--', linewidth=.8, label=reference.get('label'))
    for name in ('x', 'y'):
        if display.get(name + '_limits') is not None:
            getattr(axis, 'set_' + name + 'lim')(*display[name + '_limits'])
    axis.spines[['top', 'right']].set_visible(False)
    axis.grid(axis='x' if horizontal else 'y', alpha=.18)
    handles, labels = axis.get_legend_handles_labels()
    if display.get('legend', True) and handles:
        unique = dict(zip(labels, handles))
        location = display.get('legend_location', 'best')
        placement = {'loc': 'lower center', 'bbox_to_anchor': (.5, 1.02), 'ncol': min(3, len(unique)),
                     'handlelength': 1, 'handletextpad': .4, 'columnspacing': .5} if location == 'above' else {'loc': location}
        axis.legend(unique.values(), unique.keys(), **placement, frameon=False,
                    prop={'family': family, 'size': font_size})


def gallery_font_size(display, *, paper_default=10):
    """Keep explicit sizes and use the slide baseline for presentation displays."""
    meeting = display.get('preset') in ('meeting', 'projection') or display.get('style') == 'presentation'
    return display.get('font_size', 28 if meeting else paper_default)


def publication_preset(display):
    if display.get('preset') in ('meeting', 'projection') or display.get('style') == 'presentation':
        return PUBLICATION_PRESETS['projection']
    return PUBLICATION_PRESETS['paper']


def figure_style(series, index=0):
    index = FIGURE_ROLES.get(series, index) % len(FIGURE_PALETTE)
    return FIGURE_PALETTE[index], *FIGURE_STYLES[index]


def gallery_coordinate_panel(axis, table, row_indices, display, family, font_size):
    """Draw the retained marks with their saved endpoints and display styling."""
    import numpy as np
    from matplotlib import colormaps
    from matplotlib.collections import LineCollection, PatchCollection
    from matplotlib.colors import BoundaryNorm, Normalize
    from matplotlib.lines import Line2D
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as PlotPath
    from matplotlib.ticker import MaxNLocator, PercentFormatter
    axes, audit = table['axes'], table['audit']
    kind = display['plot_type']
    horizontal = axes.get('horizontal', False) or display.get('orientation') == 'horizontal'
    selected = set(row_indices)
    marks = [row for row in table['rows'] if selected.issuperset(row['source_rows'])]
    categorical_axis, value_axis = (axis.yaxis, axis.xaxis) if horizontal else (axis.xaxis, axis.yaxis)
    for name in ('x', 'y'):
        scale = display.get(name + '_scale', 'linear')
        limits = display.get(name + '_limits')
        if axes.get('zero_baseline') and getattr(axis, name + 'axis') == value_axis:
            if scale != 'linear' or limits and not limits[0] <= 0 <= limits[1]:
                raise ValueError('bars and histograms require a linear value axis containing zero')
        getattr(axis, 'set_' + name + 'scale')(scale)

    def xy(x, y):
        return (y, x) if horizontal else (x, y)

    series = list(dict.fromkeys(row['series'] for row in table['rows'] if 'series' in row))
    drawing_order = list(dict.fromkeys([*display.get('series_order', []), *series]))
    handles = []
    for group in drawing_order:
        group_rows = [row for row in marks if row.get('series') == group]
        if not group_rows:
            continue
        color, marker, linestyle = figure_style(group, series.index(group) if group in series else 0)
        color = display.get('colors', {}).get(group, color)
        segments = [(xy(row['x'], row['y']), xy(row['x_end'], row['y_end'])) for row in group_rows if row['mark'] == 'segment']
        bounds = [(xy(row['x'], row['lower']), xy(row['x'], row['upper'])) for row in group_rows if row['mark'] == 'interval']
        if segments:
            axis.add_collection(LineCollection(segments, colors=[color], linestyles=linestyle, linewidths=1.4))
        if bounds:
            axis.add_collection(LineCollection(bounds, colors=[color], linewidths=1.2))
        points = [xy(row['x'], row['y']) for row in group_rows if row['mark'] == 'point']
        if points:
            axis.scatter(*zip(*points), color=color, marker=marker, s=font_size * 2,
                         alpha=.34 if kind == 'scatter' else 1, zorder=3)
        rectangles = [row for row in group_rows if row['mark'] == 'rectangle']
        if rectangles:
            edges = [row['x_left'] for row in rectangles]
            widths = [row['x_right'] - row['x_left'] for row in rectangles]
            bases = [row['y_base'] for row in rectangles]
            values = [row['y_end'] - row['y_base'] for row in rectangles]
            if horizontal:
                axis.barh(edges, values, height=widths, left=bases, align='edge', color=color, edgecolor='white')
            else:
                axis.bar(edges, values, width=widths, bottom=bases, align='edge', color=color, edgecolor='white')
        if group:
            label = display.get('series_labels', {}).get(group, {'pre': '処置前', 'post': '処置後'}.get(group, group))
            handles.append(Line2D([], [], color=color, marker='s' if rectangles else marker,
                                  linestyle=linestyle if segments else 'None', label=label))
    for row in marks:
        if row['mark'] == 'reference':
            if 'institution' in row:
                marker = audit['institutions'][row['institution']]
                axis.annotate(marker['label'], xy=(row['value'], 1), xycoords=('data', 'axes fraction'),
                              va='top', ha='left', fontfamily=family, fontsize=font_size)
            draw = axis.axvline if (row['axis'] == 'x') != horizontal else axis.axhline
            draw(row['value'], color='#707070', linestyle=row['linestyle'], linewidth=.8, zorder=1)
    polygons = [row for row in marks if row['mark'] == 'polygon']
    if polygons:
        patches, values = [], []
        for row in polygons:
            vertices, codes = [], []
            for ring in row['geometry']:
                if len(ring) < 4 or ring[0] != ring[-1]:
                    raise ValueError('polygon rings require closed saved coordinates')
                vertices.extend(point[:2] for point in ring)
                codes.extend([PlotPath.MOVETO, *([PlotPath.LINETO] * (len(ring) - 2)), PlotPath.CLOSEPOLY])
            patches.append(PathPatch(PlotPath(vertices, codes)))
            values.append(row['value'] if row['value'] is not None else np.nan)
        finite = [value for value in values if math.isfinite(value)]
        cmap = colormaps['viridis'].with_extremes(bad='#D0D0D0')
        breaks = audit.get('breaks')
        if breaks:
            cmap = cmap.resampled(len(breaks) - 1)
        collection = PatchCollection(patches, cmap=cmap, edgecolor='white', linewidth=.35)
        if finite:
            norm = (BoundaryNorm(breaks, cmap.N, clip=True) if breaks
                    else Normalize(0 if kind == 'hexbin' else min(finite), max(finite)))
            collection.set_norm(norm)
            collection.set_array(np.ma.masked_invalid(values))
        else:
            collection.set_facecolor('#D0D0D0')
        axis.add_collection(collection)
        if finite:
            axis.figure.colorbar(collection, ax=axis, label=display.get('color_label') or '', ticks=breaks)
        if kind == 'geo':
            axis.set_aspect('equal')
            axis.set_axis_off()
    axis.autoscale_view()
    if 'ticks' in axes:
        names = axes['ticks']
        labels = display.get('term_labels', {}) if kind == 'coefficient' else {}
        categorical_axis.set_ticks(range(len(names)), [labels.get(str(value), str(value)) for value in names])
        if horizontal:
            axis.invert_yaxis()
    if 'event_ticks' in axes:
        categorical_axis.set_ticks(axes['event_ticks'])
    elif axes.get('integer_x'):
        categorical_axis.set_major_locator(MaxNLocator(integer=True))
    if axes.get('percent'):
        value_axis.set_major_formatter(PercentFormatter(xmax=1))
    for name in ('x', 'y'):
        limits = display.get(name + '_limits')
        if limits is not None:
            getattr(axis, 'set_' + name + 'lim')(*limits)
    axis.set_xlabel(display.get('x_label') or '')
    axis.set_ylabel(display.get('y_label') or '')
    axis.spines[['top', 'right']].set_visible(False)
    if kind in ('scatter', 'hexbin'):
        n = sum(row['mark'] == 'point' for row in marks) if kind == 'scatter' else sum(row['value'] for row in polygons)
        axis.text(.98, .98, f'N = {n:,}', transform=axis.transAxes, ha='right', va='top')
    if display.get('legend', True) and handles:
        location = display.get('legend_location', 'best')
        placement = {'loc': 'lower center', 'bbox_to_anchor': (.5, 1.02), 'ncol': len(handles)} if location == 'above' else {'loc': location}
        axis.legend(handles=handles, frameon=False, prop={'family': family, 'size': font_size}, **placement)


def gallery_plot(item):
    """Render saved aggregates or estimates; no statistic is computed here."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib import font_manager
    import textwrap
    display = item.get('display', {})
    view = gallery_projection({**item, 'display': {**display, 'column_order': [col['key'] for col in item['columns']]}})
    font_names = {font.name for font in font_manager.fontManager.ttflist}
    if 'Noto Sans CJK JP' not in font_names:
        for path in font_manager.findSystemFonts():
            if Path(path).name == 'NotoSansCJK-Regular.ttc':
                font_manager.fontManager.addfont(path)
        font_names = {font.name for font in font_manager.fontManager.ttflist}
    family = next((name for name in JAPANESE_FONT_FAMILIES if name in font_names), 'DejaVu Sans')
    if family == 'DejaVu Sans' and re.search(r'[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]', json.dumps({key: item.get(key) for key in ('title', 'columns', 'rows', 'display')}, ensure_ascii=False)):
        raise ValueError('Japanese exhibit text needs an installed Japanese font such as Noto Sans CJK JP or IPAexGothic')
    meeting = display.get('preset') in ('meeting', 'projection') or display.get('style') == 'presentation'
    coordinates = item.get('coordinate_table')
    width = display.get('width', 960)
    height = display.get('height', 540)
    font_size = gallery_font_size(display)
    if coordinates:
        inches_w, inches_h, font_size = publication_preset(display)
        width, height = inches_w * 100, inches_h * 100
    plot_type = display.get('plot_type', 'table')
    presentation = gallery_table_presentation(item) if plot_type == 'table' else None
    public_text = presentation['public_text'] if presentation else view['public_text']
    if coordinates:
        audit = coordinates['audit']
        public_text = [*public_text, *display.get('notes', [])]
        if 'confidence_level' in audit:
            public_text.append(f"{100 * audit['confidence_level']:.12g}% CI · {audit['interval_type']}")
        if 'unmatched_region_count' in audit:
            public_text.append(f"境界未照合 {audit['unmatched_region_count']} 地域 · 灰色は観測値の欠損")
    note_line_height = font_size * 100 / 72 * 1.2 if meeting else 15
    note_width = max(12, int(width / (font_size * 100 / 72 * .55))) if meeting else max(35, width // 9)
    notes = '\n'.join(textwrap.fill(text, note_width) for text in public_text)
    note_lines = len(notes.splitlines())
    figure = Figure(figsize=(width / 100, height / 100), dpi=100)
    FigureCanvasAgg(figure)
    title = display.get('title', item['title'])
    if presentation and presentation['number']:
        title = 'Table ' + presentation['number'] + '. ' + title
    figure.suptitle(title, fontsize=font_size + 4, fontfamily=family, x=.06, ha='left')
    if presentation:
        axis = figure.subplots()
        line_height = gallery_plot_table(axis, presentation, family, font_size, width)
        height = max(height, int(line_height * font_size * 100 / 72 * 1.25 + note_lines * note_line_height + 90))
        figure.set_size_inches(width / 100, height / 100)
    elif coordinates:
        gallery_coordinate_panel(figure.subplots(), coordinates, view['row_indices'], display, family, font_size)
    else:
        facet = display.get('facet')
        facets = list(dict.fromkeys(row.get(facet) for row in view['rows'])) if facet else [None]
        facets = facets or [None]
        ncols = min(2, len(facets))
        axes = figure.subplots(math.ceil(len(facets) / ncols), ncols, squeeze=False).flat
        columns = {col['key']: col['label'] + (' (' + col['unit'] + ')' if col['unit'] else '') for col in view['columns']}
        for index, axis in enumerate(axes):
            if index >= len(facets):
                axis.set_visible(False)
                continue
            selected = [row for row in view['rows'] if not facet or row.get(facet) == facets[index]]
            metadata = view['metadata']
            result_ids = {row['result_id'] for row in selected}
            if len(result_ids) == 1:
                metadata = {**metadata, **metadata.get('result_definitions', {}).get(next(iter(result_ids)), {})}
            panel_columns = dict(columns)
            ykey = display.get('y')
            units = {row['unit'] for row in selected if row.get('unit') and row.get(ykey) is not None}
            if len(units) == 1 and not next((column['unit'] for column in view['columns'] if column['key'] == ykey), ''):
                panel_columns[ykey] = panel_columns.get(ykey, ykey) + ' (' + str(next(iter(units))) + ')'
            gallery_plot_panel(axis, selected, display, metadata, panel_columns, family, font_size)
            if not display.get('y_label'):
                axis.set_ylabel(textwrap.fill(axis.get_ylabel(), 24, break_long_words=False, break_on_hyphens=False))
            if facet:
                axis.set_title(str(facets[index]), fontfamily=family, fontsize=font_size + 1)
    # Color bars create additional axes; apply the same scientific-label font.
    for axis in figure.axes:
        axis.tick_params(labelsize=font_size)
        for label in [*axis.texts, *axis.get_xticklabels(), *axis.get_yticklabels(), axis.xaxis.label, axis.yaxis.label]:
            label.set_fontfamily(family)
            label.set_fontsize(font_size)
    bottom = min(.5, .02 + (note_lines * note_line_height + 20) / height) if notes else .03
    if notes:
        figure.text(.06, .02, notes, fontsize=font_size, color='#213547', va='bottom', fontfamily=family)
    figure.tight_layout(rect=(.02, bottom, .99, .94))
    return figure


def gallery_preview(item, svg=None):
    """Build an in-memory preview from saved rows and a candidate display config."""
    validate_gallery_item(item)
    if item.get('display', {}).get('plot_type', 'table') == 'table':
        presentation = gallery_table_presentation(item)
        title = ('Table ' + presentation['number'] + '. ' if presentation['number'] else '') + presentation['caption']
        body = '<h3>' + html.escape(title) + '</h3>' + gallery_presentation(presentation)
    elif svg is not None:
        body = svg
    else:
        stream = io.StringIO()
        gallery_plot(item).savefig(stream, format='svg')
        body = stream.getvalue()
    return ('<section class="research-display"><style>.research-display{font-family:system-ui,sans-serif;color:#213547;overflow-x:auto;}'
            '.research-display svg{max-width:100%;height:auto;}'
            '.research-display p{font-size:13px;color:#425466;}</style>'
            + body + '</section>')


def gallery_latex(item, figure_filename='display.pdf'):
    escapes = {'\\': r'\textbackslash{}', '&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#', '_': r'\_', '{': r'\{', '}': r'\}', '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'}
    def escape(value):
        return ''.join(escapes.get(char, char) for char in str(value)).replace('\n', ' ')
    is_table = item.get('display', {}).get('plot_type', 'table') == 'table'
    display = item.get('display', {})
    presentation = gallery_table_presentation(item) if is_table else None
    lines = [r'\begingroup', r'\begin{table}[htbp]' if is_table else r'\begin{figure}[htbp]', r'\centering']
    if presentation and presentation['number']:
        lines.append(r'\renewcommand{\thetable}{' + escape(presentation['number']) + '}')
    caption = presentation['caption'] if presentation else display.get('title', item['title'])
    public_text = presentation['public_text'] if presentation else gallery_projection(item)['public_text']
    lines.append(r'\caption{' + escape(' '.join([caption, *public_text])) + '}')
    label = display.get('latex_label') or ('tab:' if is_table else 'fig:') + item['id']
    if not re.fullmatch(r'[A-Za-z0-9:_.-]+', label):
        raise ValueError('latex_label must contain letters, digits, colon, underscore, dot or hyphen')
    lines.append(r'\label{' + label + '}')
    if is_table:
        count = sum(cell['colspan'] for cell in presentation['headers'][-1])
        lines += [r'\begin{tabular}{l' + 'c' * (count - 1) + '}', r'\toprule']
        for header in presentation['headers']:
            lines.append(' & '.join(r'\multicolumn{' + str(cell['colspan']) + '}{c}{' + escape(cell['text']) + '}'
                                    if cell['colspan'] > 1 else escape(cell['text']) for cell in header) + r' \\')
        lines.append(r'\midrule')
        for row in presentation['body']:
            if row.get('kind') == 'panel':
                lines += [r'\addlinespace', r'\multicolumn{' + str(count) + r'}{l}{\textit{' + escape(row['label']) + r'}} \\']
            else:
                lines.append(' & '.join(escape(value) for value in [row['label'], *row['cells']]) + r' \\')
        if presentation['footer']:
            lines.append(r'\midrule')
            lines += [' & '.join(escape(value) for value in [row['label'], *row['cells']]) + r' \\' for row in presentation['footer']]
        lines += [r'\bottomrule', r'\end{tabular}']
    else:
        lines.append(r'\includegraphics[width=\linewidth]{' + figure_filename + '}')
    lines += [r'\end{table}' if is_table else r'\end{figure}', r'\endgroup']
    return '\n'.join(lines) + '\n'


def gallery_formats(item):
    return ('pdf', 'svg', 'png') if item.get('coordinate_table') else ('png',)


def write_gallery_exports(item, directory, stem, formats):
    import matplotlib
    chart = item['display'].get('plot_type') != 'table'
    needs_figure = set(formats) & {'svg', 'png', 'pdf'} or chart and 'html' in formats
    figure = gallery_plot(item) if needs_figure else None
    with matplotlib.rc_context({'svg.fonttype': 'path', 'svg.hashsalt': stem, 'pdf.fonttype': 3, 'savefig.bbox': None}):
        for extension in formats:
            path = directory / (stem + '.' + extension)
            if extension in ('svg', 'png', 'pdf'):
                metadata = {'Date': None} if extension == 'svg' else {'CreationDate': None, 'ModDate': None} if extension == 'pdf' else {}
                figure.savefig(path, format=extension, dpi=FIGURE_DPI if item.get('coordinate_table') else figure.dpi,
                               metadata=metadata, bbox_inches=None)
            elif extension == 'html':
                svg = io.StringIO()
                if chart:
                    figure.savefig(svg, format='svg', metadata={'Date': None})
                path.write_text(gallery_preview(item, svg.getvalue()), encoding='utf8')
            else:
                path.write_text(gallery_latex(item, stem + '.pdf'), encoding='utf8')


def export_gallery_exhibit(item, destination, display=None):
    """Write figure_id outputs to a declared research stage directory."""
    if display is not None and not isinstance(display, dict):
        raise ValueError('display specification must be an object')
    item = {**item, 'display': {**item['display'], **(display or {})}}
    validate_gallery_item(item)
    if not item.get('coordinate_table') and item['display'].get('plot_type') != 'table':
        raise ValueError('export requires a coordinate figure or saved table')
    formats = gallery_formats(item) if item.get('coordinate_table') else ('html', 'tex')
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.exhibit-', dir=destination) as temporary:
        temporary = Path(temporary)
        write_gallery_exports(item, temporary, item['id'], formats)
        if item.get('coordinate_table'):
            state.save(temporary / (item['id'] + '.coordinates.json'), item['coordinate_table'])
        for path in sorted(temporary.iterdir()):
            os.replace(path, destination / path.name)


def render_gallery_item(root, item, assets, formats=None):
    """Publish one complete display generation and return its relative paths."""
    root = Path(root).resolve(strict=True)
    validate_gallery_item(item)
    assets = Path(assets)
    if assets.is_absolute():
        assets = assets.relative_to(root)
    assets = root / state.relative(root, assets.as_posix(), exists=False)
    formats = tuple(dict.fromkeys(gallery_formats(item) if formats is None else formats))
    if not formats or set(formats) - {'svg', 'png', 'html', 'pdf', 'tex'}:
        raise ValueError('select display formats from svg, png, html, pdf and tex')
    import matplotlib
    version = state.content_hash({'renderer': GALLERY_RENDER_VERSION, 'matplotlib': matplotlib.__version__,
                                  'formats': formats,
                                  'item': {key: item.get(key) for key in ('id', 'title', 'rows', 'columns', 'display', 'metadata', 'coordinate_table')}})[:20]
    destination = assets / (item['id'] + '-' + version)
    stem = item['id'] if item.get('coordinate_table') else 'display'
    filenames = [stem + '.' + extension for extension in formats]
    if not destination.exists():
        assets.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.display-', dir=assets) as temporary:
            temporary = Path(temporary)
            write_gallery_exports(item, temporary, stem, formats)
            try:
                os.replace(temporary, destination)
            except OSError:
                if not all((destination / filename).is_file() for filename in filenames):
                    raise
    elif not all((destination / filename).is_file() for filename in filenames):
        raise ValueError('Incomplete display generation: ' + destination.relative_to(root).as_posix())
    return [(destination / filename).relative_to(root).as_posix() for filename in filenames]


def check_output_destination(root, path):
    """Keep published runner generations immutable; pending attempts may write."""
    path = Path(path).resolve()
    if path.is_relative_to(root):
        parts = path.relative_to(root).parts
        if len(parts) >= 4 and parts[:2] == ('.agents', 'research') and not parts[3].startswith('.pending-'):
            raise ValueError('Published research generations are immutable; register a mutable copy with --output')


def register_gallery(root, gallery_spec_path, definitions=None, output=None, assets=None, *, formats=None):
    """Add saved display rows/provenance to the existing registry and render them."""
    root = Path(root).resolve(strict=True)
    source, registry = gallery_registry(root, gallery_spec_path)
    target = Path(output) if output is not None else source
    if target.is_absolute():
        target = target.relative_to(root)
    target = root / state.relative(root, target.as_posix(), exists=False)
    check_output_destination(root, target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with state.locked(target):
        if target == source:
            _, registry = gallery_registry(root, source)
        prepared = prepare_gallery_items(registry, definitions)
        for item in prepared.values():
            if formats is None or formats:
                item['files'] = render_gallery_item(root, item, assets or target.parent / 'gallery-assets', formats)
            else:
                item['files'] = []
        supersede_replaced_results(registry, prepared)
        registry.setdefault('items', {}).update(prepared)
        save_registry(target, registry)
    return {'registry': target.relative_to(root).as_posix(), 'item_ids': list(prepared)}


def gallery_edit_kind(changes):
    if not isinstance(changes, dict) or not changes:
        raise ValueError('provide the selected item fields to change')
    if set(changes) <= {'title', 'display'}:
        return 'display'
    if set(changes) <= {'interpretation', 'status', 'links', 'findings', 'issues', 'adoption_decision'}:
        return 'interpretation'
    if set(changes) <= {'title', 'display', 'interpretation', 'status', 'links', 'findings', 'issues', 'adoption_decision'}:
        raise ValueError('save display and interpretation edits separately')
    return 'scientific'


def edit_gallery_item(root, gallery_spec_path, item_id, changes, expected_revision=None):
    """Save an explicit display or interpretation edit; preserve scientific rows."""
    root = Path(root).resolve(strict=True)
    path, _ = gallery_registry(root, gallery_spec_path)
    check_output_destination(root, path)
    kind = gallery_edit_kind(changes)
    if kind == 'scientific':
        raise ValueError('scientific edits require an adopted specification and separately registered result')
    with state.locked(path):
        _, registry = gallery_registry(root, path)
        if item_id not in registry.get('items', {}):
            raise ValueError('unknown gallery item: ' + item_id)
        previous = registry['items'][item_id]
        if expected_revision is not None and state.content_hash(previous) != expected_revision:
            raise ValueError('gallery item changed; reload its saved version before editing')
        item = copy.deepcopy(previous)
        for key, value in changes.items():
            if key == 'display':
                if not isinstance(value, dict):
                    raise ValueError('display changes must be an object')
                item['display'].update(copy.deepcopy(value))
            else:
                item[key] = copy.deepcopy(value)
        validate_gallery_item(item)
        changed = [key for key in changes if item[key] != previous.get(key)]
        if kind == 'display' and changed:
            formats = tuple(dict.fromkeys(Path(name).suffix[1:] for name in item['files'])) or gallery_formats(item)
            item['files'] = render_gallery_item(root, item, path.parent / 'gallery-assets', formats)
            changed.append('files')
        if changed:
            registry['items'][item_id] = item
            save_registry(path, registry)
    return {'item': gallery_projection(item), 'edit_kind': kind,
            'changed_references': [{'kind': 'json', 'path': path.relative_to(root).as_posix(),
                                    'keys': ['items', item_id, key]} for key in changed]}


def latex_assets(root, require_adapters=True):
    """Locate canonical templates and generated adapters in each supported layout."""
    roots=[root/'tex',root/'.agents'/'tex']
    names={'paper_source':('paper','ecta_template.tex','ecta_template.tex'),
           'paper_class':('paper','econsocart.cls','econsocart.cls'),
           'paper_config':('paper','econsocart.cfg','econsocart.cfg'),
           'paper_style':('paper','ecta-fullname.bst','ecta-fullname.bst'),
           'slides_source':('slides','main.tex','main.tex'),
           'paper_adapter':('paper','pandoc_template.latex','paper_pandoc_template.latex'),
           'slides_adapter':('slides','pandoc_template.latex','slides_pandoc_template.latex')}
    assets={}
    for key,(folder,name,flat) in names.items():
        options=[p/folder/name for p in roots]+[root/flat,Path(__file__).resolve().parent.parent/'tex'/folder/name,Path(__file__).resolve().parent/flat]
        assets[key]=next((p.resolve() for p in options if p.is_file()),None)
        if assets[key] is None and (require_adapters or not key.endswith('_adapter')): raise ValueError('Missing LaTeX asset: '+key)
    builders=[root/'scripts/build_latex.py',root/'.agents'/'scripts/build_latex.py',root/'build_latex.py',Path(__file__).resolve().parent/'build_latex.py']
    assets['builder']=next((p.resolve() for p in builders if p.is_file()),None)
    if assets['builder'] is None: raise ValueError('Missing LaTeX build helper')
    return assets


def latex_adapter(source, kind):
    """Replace only content slots in the user-supplied template."""
    def replace_once(body, old, new):
        if body.count(old)!=1: raise ValueError('LaTeX template slot changed: '+kind)
        return body.replace(old,new,1)
    def replace_region(body, name, new):
        """Replace the lines between %% BEGIN NAME and %% END NAME, markers included."""
        start,end='%% BEGIN '+name+'\n','%% END '+name+'\n'
        if body.count(start)!=1 or body.count(end)!=1: raise ValueError('LaTeX template region changed: '+kind+' '+name)
        i=body.index(start); j=body.index(end,i)
        return body[:i]+new+'\n'+body[j+len(end):]
    common=('$if(bibliography)$$else$\\let\\econbibstyle\\bibliographystyle\n'
            '\\renewcommand{\\bibliographystyle}[1]{}\n$endif$'
            '$common.latex()$\n$if(bibliography)$$else$\\let\\bibliographystyle\\econbibstyle\n$endif$'
            # Quarto's common.latex already emits header-includes; Pandoc's partial leaves them to the template.
            '$if(standalone-renderer)$$for(header-includes)$\n$header-includes$\n$endfor$\n$endif$')
    if kind=='paper':
        common += '$if(japanese)$\n\\AtBeginDocument{\\renewcommand{\\tablename}{表}\\renewcommand{\\figurename}{図}\\renewcommand{\\thetable}{\\arabic{table}}\\renewcommand{\\thefigure}{\\arabic{figure}}}\n$endif$\n\\raggedbottom\n\\AtBeginEnvironment{longtable}{\\def\\_{\\textunderscore\\allowbreak}}\n'
        source=replace_once(source,'\\documentclass[ecta,nameyear,draft]{econsocart}', '\\RequirePackage{fontspec}\n\\def\\econselectedclass{$documentclass$}\n\\def\\econjournalclass{econsocart}\n\\ifx\\econselectedclass\\econjournalclass\n\\documentclass[ecta,nameyear,draft]{econsocart}\n\\else\n\\documentclass[$for(classoption)$$classoption$$sep$,$endfor$]{$documentclass$}\n\\fi')
        source=replace_once(source,'\\documentclass[ecta,nameyear,draft]{econsocart}', '\\documentclass[ecta,nameyear,$if(classoption)$$for(classoption)$$classoption$$sep$,$endfor$$else$final$endif$]{econsocart}')
        source=replace_once(source,'\\startlocaldefs',common+'\\newcounter{pandocauthor}\n\\newcommand{\\pandocauthor}[1]{\\stepcounter{pandocauthor}\\author[id=au\\arabic{pandocauthor},addressref={add1}]{\\fnms{}~\\snm{#1}\\ead[label=e\\arabic{pandocauthor}]{}}}\n\\ifx\\econselectedclass\\econjournalclass\n\\startlocaldefs')
        source=replace_once(source,'\\endlocaldefs','\\endlocaldefs\n\\fi')
        source=replace_once(source,'\\begin{frontmatter}','\\ifx\\econselectedclass\\econjournalclass\n\\begin{frontmatter}')
        source=replace_once(source,'\\end{frontmatter}', '\\end{frontmatter}\n\\else\n$if(title)$\\title{$title$}$endif$\n\\author{$for(author)$$author$$sep$ \\and $endfor$}\n$if(date)$\\date{$date$}$endif$\n$if(title)$\\maketitle$endif$\n$if(abstract)$\\begin{abstract}$abstract$\\end{abstract}$endif$\n$if(keywords)$\\noindent\\textbf{Keywords:} $for(keywords)$$keywords$$sep$, $endfor$$endif$\n\\fi')
        regions={'TITLE':'$if(title)$\\title{$title$}\n\\runtitle{$title$}$endif$',
                 'AUTHORS':'$for(author)$\\pandocauthor{$author$}\n$endfor$\\address[id=add1]{}',
                 'SUPPORT':'$if(support)$\\support{$support$}$endif$',
                 'ABSTRACT':'$if(abstract)$\\begin{abstract}\n$abstract$\n\\end{abstract}$endif$',
                 'KEYWORDS':'$if(keywords)$\\begin{keyword}\n$for(keywords)$\\kwd{$keywords$}\n$endfor$\\end{keyword}$endif$',
                 'BODY':'$body$',
                 'BIBLIOGRAPHY':'% Bibliography style is set to ecta-fullname by the renderer.\n$if(bibliography)$\\bibliography{$for(bibliography)$$bibliography$$sep$,$endfor$}$endif$'}
        for name,content in regions.items(): source=replace_region(source,name,content)
    elif kind=='slides':
        # Pandoc's common preamble selects Babel's locale through the class option.
        source=replace_once(source,'\\documentclass[unicode, t, 12pt, aspectratio=169, unknownkeysallowed]{beamer}', '\\documentclass[unicode, t, 12pt, unknownkeysallowed$if(babel-lang)$,$babel-lang$$endif$,aspectratio=$if(aspectratio)$$aspectratio$$else$169$endif$]{beamer}')
        source=replace_once(source,'\\usetheme[numbering=fraction]{metropolis}', '$if(theme)$\\usetheme{$theme$}$else$\\usetheme[numbering=fraction]{metropolis}$endif$')
        source=replace_once(source,'\\usepackage{amsmath}\n\\begin{document}', '\\usepackage{amsmath}\n'+common+'\\AtBeginEnvironment{longtable}{\\normalsize\\setlength{\\tabcolsep}{8pt}\\renewcommand{\\arraystretch}{1.25}}\n\\begin{document}')
        regions={'TITLE':'$if(title)$\\title{$title$}$endif$\n$if(subtitle)$\\subtitle{$subtitle$}$endif$\n\\author{$for(author)$$author$$sep$ \\and $endfor$}\n$if(institute)$\\institute{$institute$}$endif$\n\\date{$if(date)$$date$$else$\\today$endif$}',
                 'BODY':'$body$',
                 'BIBLIOGRAPHY':'$if(bibliography)$\\begin{frame}{References}\n    \\normalsize\n    \\bibliography{$for(bibliography)$$bibliography$$sep$,$endfor$}\n    % Bibliography style is set to ecta-fullname by the renderer.\n\\end{frame}$endif$'}
        for name,content in regions.items(): source=replace_region(source,name,content)
    else: raise ValueError('Unknown LaTeX template kind')
    return source


def explicit_latex_options(source,pandoc,target):
    """Load the document's own Pandoc/Quarto choices before selecting a default."""
    result=subprocess.run([pandoc,'-f','markdown','-t','json',str(source)],check=True,capture_output=True,text=True)
    meta=json.loads(result.stdout).get('meta',{})
    def unpack(value):
        if not isinstance(value,dict): return None
        kind,content=value.get('t'),value.get('c')
        if kind=='MetaString': return content
        if kind=='MetaBool': return content
        if kind=='MetaMap': return {k:unpack(v) for k,v in content.items()}
        if kind=='MetaList': return [unpack(v) for v in content]
        if kind=='MetaInlines':
            return ''.join(' ' if v.get('t') in ('Space','SoftBreak','LineBreak') else v.get('c','')
                           for v in content if isinstance(v,dict) and isinstance(v.get('c',''),str))
        return None
    values={k:unpack(v) for k,v in meta.items()}
    options={k:values[k] for k in ('documentclass','theme','template','classoption') if values.get(k)}
    if values.get('bibliography'): options['_bibliography']=values['bibliography']
    formats=values.get('format')
    if isinstance(formats,dict):
        selected=formats.get('beamer' if target=='slides' else 'pdf')
        if isinstance(selected,dict):
            options.update({k:selected[k] for k in ('documentclass','theme','template','classoption') if selected.get(k)})
    return options


def chosen_template(root, origin, value):
    candidate=Path(value)
    if candidate.is_absolute(): return candidate.resolve(strict=True)
    for base in (Path(origin).resolve().parent,root):
        found=base/candidate
        if found.is_file(): return found.resolve()
    raise ValueError('Missing document template: '+str(value))


def render_latex(root, source, figure_svg, figure_pdf, target, output, pandoc, python, pdf=False, origin=None):
    assets=latex_assets(root); adapter=assets[target+'_adapter']
    choices=explicit_latex_options(source,pandoc,target)
    choices.pop('_bibliography',None)
    if 'template' in choices:
        selected=chosen_template(root,origin or source,choices['template'])
        if selected==adapter: choices.pop('template')
        else: choices['template']=str(selected)
    if not choices and adapter.read_text(encoding='utf8')!=latex_adapter(assets[target+'_source'].read_text(encoding='utf8'),target):
        raise ValueError('Generated LaTeX adapter is stale')
    output=Path(output).resolve()
    with tempfile.TemporaryDirectory(prefix='research-latex-') as tmp:
        tmp=Path(tmp); manuscript=tmp/'input.qmd'; tex=tmp/'document.tex'
        manuscript.write_text(Path(source).read_text(encoding='utf8').replace(str(Path(figure_svg).resolve()),str(Path(figure_pdf).resolve())),encoding='utf8')
        env=os.environ.copy()
        directories=list(dict.fromkeys(str(assets[k].parent) for k in ('paper_class','paper_config','paper_style')))
        for key in ('TEXINPUTS','BSTINPUTS'):
            env[key]=os.pathsep.join(directories+[env.get(key,'')])
        env['BIBINPUTS']=os.pathsep.join([str(Path(origin or source).resolve().parent),str(root),env.get('BIBINPUTS','')])
        if choices:
            command=[pandoc,'-f','markdown',str(manuscript),'-s','-t','beamer' if target=='slides' else 'latex','-o',str(output if pdf else tex)]
            if pdf: command+=['--pdf-engine=lualatex']
            for key in ('documentclass','theme','classoption'):
                if key in choices:
                    values=choices[key] if isinstance(choices[key],list) else [choices[key]]
                    for value in values: command+=['-V',key+'='+str(value)]
            if 'template' in choices:
                command+=['--template',choices['template']]
            if target=='slides': command+=['--slide-level=1']
            subprocess.run(command,cwd=root,env=env,check=True)
            if not pdf: shutil.copyfile(tex,output)
            return
        command=[pandoc,'-f','markdown',str(manuscript),'-s','--natbib','-M','biblio-style=ecta-fullname','-V','standalone-renderer=true','--template',str(adapter),'-t','beamer' if target=='slides' else 'latex','-o',str(tex)]
        if target=='paper': command+=['-V','documentclass=econsocart']
        if target=='slides': command+=['--slide-level=1']
        subprocess.run(command,cwd=root,env=env,check=True)
        if pdf:
            subprocess.run([python,str(assets['builder']),str(tex)],cwd=root,env=env,check=True)
            shutil.copyfile(tex.with_suffix('.pdf'),output)
        else: shutil.copyfile(tex,output)


def load(path):
    return evidence.read_json(Path(path).read_bytes(),str(path))


def checked(root, path):
    return root / state.relative(root,path)


def ref(root,path,raw=None):
    """Register saved result bytes or stream a producing input without another copy."""
    if raw is not None:
        reference={'path':path,'sha256':hashlib.sha256(raw).hexdigest()}
        if raw.startswith(b'\x1f\x8b'):
            reference['content_sha256']=hashlib.sha256(gzip.decompress(raw)).hexdigest()
        return reference
    with checked(root,path).open('rb') as stream:
        compressed=stream.read(2)==b'\x1f\x8b'
        stream.seek(0)
        reference={'path':path,'sha256':hashlib.file_digest(stream,'sha256').hexdigest()}
        if compressed:
            stream.seek(0)
            with gzip.GzipFile(fileobj=stream) as decoded:
                reference['content_sha256']=hashlib.file_digest(decoded,'sha256').hexdigest()
    return reference


def validate_spec(root, spec, *, templates=None):
    if not isinstance(spec,dict) or set(spec)-{'pipeline','sources','bindings','definitions','article_template','slides_template','figure','models'} or not {'pipeline','sources','bindings','article_template','slides_template','figure'}<=set(spec): raise ValueError('artifact specification has invalid fields')
    if not isinstance(spec['pipeline'],str) or not NAME.fullmatch(spec['pipeline']): raise ValueError('pipeline must be a simple name')
    if not isinstance(spec['sources'],list) or not spec['sources']: raise ValueError('at least one source is required')
    seen=set()
    for row in spec['sources']:
        if not isinstance(row,dict) or set(row)-{'id','result','specification','code','data','coefficient_units','expected_hashes','quantities','metadata'} or not {'id','result','code'}<=set(row): raise ValueError('source requires id, result and code; specification, data and coefficient_units are optional')
        name=row['id']
        if not isinstance(name,str) or not NAME.fullmatch(name) or name in seen: raise ValueError('source IDs must be distinct simple names')
        seen.add(name)
        for field in ('result','specification','code','data'):
            if field in row: checked(root,row[field])
        if any(not isinstance(row.get(key,{}),dict) for key in ('coefficient_units','expected_hashes','quantities','metadata')): raise ValueError('source units, hashes, quantities and metadata must be objects')
        if any(k not in ('code','data','specification') or k not in row or not isinstance(v,str) or not re.fullmatch(r'[0-9a-f]{64}',v) for k,v in row.get('expected_hashes',{}).items()): raise ValueError('expected hashes must identify selected input files')
    if not isinstance(spec['bindings'],dict) or not spec['bindings']: raise ValueError('bindings must be nonempty')
    for name,b in spec['bindings'].items():
        if not NAME.fullmatch(name) or not isinstance(b,dict) or set(b)!={'key','unit','format','display_unit','label'} or any(not isinstance(v,str) or not v for v in b.values()) or not FMT.fullmatch(b['format']): raise ValueError('binding requires key, unit, format, display_unit and label')
    definitions=spec.get('definitions',{})
    if not isinstance(definitions,dict): raise ValueError('definitions must be an object')
    for name,b in definitions.items():
        if (not isinstance(name,str) or not NAME.fullmatch(name) or not isinstance(b,dict)
                or set(b)!={'key'} or not isinstance(b['key'],list) or not b['key']
                or any(not isinstance(key,str) or not key for key in b['key'])):
            raise ValueError('definition requires a named nonempty JSON key path')
    for path in (spec['article_template'],spec['slides_template']):
        state.relative(root,path,exists=False)
    if any('.' not in b['key'] or b['key'].split('.',1)[0] not in seen for b in spec['bindings'].values()): raise ValueError('each binding must name a selected source and statistic')
    if not isinstance(spec['figure'],list) or not spec['figure'] or len(set(spec['figure']))!=len(spec['figure']) or set(spec['figure'])-set(spec['bindings']): raise ValueError('figure must select distinct binding names')
    if len({spec['bindings'][key]['unit'] for key in spec['figure']})!=1 or len({spec['bindings'][key]['display_unit'] for key in spec['figure']})!=1: raise ValueError('a figure must use a single common unit and display unit')
    models=spec.get('models',[])
    if not isinstance(models,list): raise ValueError('models must be a list')
    for model in models:
        if not isinstance(model,dict) or set(model)-{'id','source','equation','code_quote','residual_key','tolerance','judgment','parameters'} or not {'id','source','equation','code_quote','residual_key','tolerance'}<=set(model) or not NAME.fullmatch(model['id']) or model['source'] not in seen or not isinstance(model['equation'],str) or not model['equation'] or not isinstance(model['code_quote'],str) or not model['code_quote'] or not isinstance(model['residual_key'],list) or not model['residual_key'] or any(not isinstance(v,str) or not v for v in model['residual_key']) or type(model['tolerance']) not in (int,float) or not math.isfinite(model['tolerance']) or model['tolerance']<0: raise ValueError('invalid adopted model mapping')
        if 'judgment' in model:
            evidence.check_judgment(model['judgment'],'model judgment')
    if templates is None:
        templates=(spec['article_template'],spec['slides_template'])
    for path in templates:
        text=checked(root,path).read_text(encoding='utf-8')
        names={m.group(1) for m in TOKEN.finditer(text) if m.group(1)}
        if names-set(spec['bindings']): raise ValueError('template has an unknown statistic binding')
        names_definitions={m.group(3) for m in TOKEN.finditer(text) if m.group(3)}
        if names_definitions-set(definitions): raise ValueError('template has an unknown definition binding')
        rest=TOKEN.sub('',text)
        if any(token in rest for token in ('{{stat:', '{{definition:', '{{table', '{{figure')): raise ValueError('malformed artifact placeholder')
        if not names: raise ValueError('each template must use at least one statistic')
    return spec


def normalize(root,spec,selected=None):
    if selected is not None and not selected <= {source['id'] for source in spec['sources']}: raise ValueError('unknown selected source')
    stats={}; records={}; references={}; results={}
    for source in spec['sources']:
        name=source['id']
        if selected is not None and name not in selected: continue
        result_path=source['result']
        if result_path not in results:
            raw=checked(root,result_path).read_bytes()
            results[result_path]=evidence.read_json(raw,result_path)
            result_reference=ref(root,result_path,raw)
            if result_path in references and references[result_path]!=result_reference:
                raise ValueError('Selected source changed during registration: '+result_path)
            references[result_path]=result_reference
        result=results[result_path]
        if not isinstance(result,dict): raise ValueError('source result must be an object')
        refs={}
        for key in ('result','specification','code','data'):
            if key in source:
                path=source[key]
                if path not in references: references[path]=ref(root,path)
                refs[key]=references[path]
        interpretation = source.get('metadata', {}).get('result_interpretation')
        if interpretation is not None:
            if not isinstance(interpretation, dict) or set(interpretation) != {'path','sha256'}:
                raise ValueError('result_interpretation requires its saved path and hash')
            path = interpretation['path']
            raw_interpretation = checked(root, path).read_bytes()
            interpretation_reference = ref(root, path, raw_interpretation)
            if interpretation_reference['sha256'] != interpretation['sha256']:
                raise ValueError('saved interpretation changed: '+name)
            report = evidence.read_json(raw_interpretation, path)
            if not isinstance(report, dict):
                raise ValueError('saved interpretation must be an object: '+name)
            decision = report.get('result_interpretation')
            if not isinstance(decision, dict) or decision.get('result_sha256') != refs['result']['sha256']:
                raise ValueError('interpretation belongs to another result: '+name)
            if 'specification' in refs and decision.get('specification_sha256') != refs['specification']['sha256']:
                raise ValueError('interpretation belongs to another specification: '+name)
            adopted_reference = report.get('sources', {}).get('specification')
            if not isinstance(adopted_reference, dict) or adopted_reference.get('sha256') != decision.get('specification_sha256'):
                raise ValueError('interpretation has no bound adopted specification: '+name)
            evidence.file_bytes(root, adopted_reference, 'interpretation specification')
            references[path] = interpretation_reference
            refs['interpretation'] = interpretation_reference
            refs['interpretation_specification'] = copy.deepcopy(adopted_reference)
        provenance=result.get('provenance',result.get('inputs',{}))
        if not isinstance(provenance,dict): raise ValueError('result provenance must be an object')
        checks={}
        for ref_name, hash_names in {'specification':('spec_sha256','specification_sha256'),'data':('data_sha256',),'code':('script_sha256','code_sha256','producer_sha256')}.items():
            claimed=next((provenance[k] for k in hash_names if k in provenance),None)
            if claimed is not None:
                if ref_name not in refs or refs[ref_name]['sha256']!=claimed: raise ValueError(f'{name}: {ref_name} does not match declared producer hash')
                checks[ref_name]='verified'
            elif ref_name in refs:
                expected=source.get('expected_hashes',{}).get(ref_name)
                if expected is None or refs[ref_name]['sha256']!=expected: raise ValueError(f'{name}: {ref_name} needs a matching owner-adopted hash')
                checks[ref_name]='owner-adopted hash; producer did not record a hash'
        own=result.get('statistics',{})
        if not isinstance(own,dict): raise ValueError('statistics must be an object')
        quantities={}
        def add(key,value,unit,source_key):
            if not isinstance(key,str) or not key or not isinstance(unit,str) or not unit or type(value) not in (int,float) or not math.isfinite(value): raise ValueError(f'{name}: invalid statistic {key}')
            item={'value':value,'unit':unit}
            if key in quantities and quantities[key]['statistic']!=item: raise ValueError(f'{name}: inconsistent statistic {key}')
            quantities[key]={'statistic':item,'source_key':source_key}
        for key,value in own.items():
            if not isinstance(value,dict) or set(value)!={'value','unit'}: raise ValueError(f'{name}: statistics must contain value and unit')
            add(key,value['value'],value['unit'],['statistics',key])
        for key,requested in source.get('quantities',{}).items():
            if not isinstance(requested,dict) or set(requested)!={'key','unit'}: raise ValueError('selected quantity requires source key and unit')
            add(key,evidence.lookup(result,requested['key'],'selected quantity'),requested['unit'],requested['key'])
        coef=result.get('coefficients',{}); ses=result.get('standard_errors',{}); units=source.get('coefficient_units',{})
        if not isinstance(coef,dict) or not isinstance(ses,dict): raise ValueError('coefficients and standard_errors must be objects')
        for key,value in coef.items():
            if value is None: continue
            sname='coefficient.'+key
            unit=quantities.get(sname,{}).get('statistic',{}).get('unit',units.get(key))
            if unit is None: raise ValueError(f'{name}: coefficient unit required for {key}')
            add(sname,value,unit,['coefficients',key])
        for key,value in ses.items():
            if value is None: continue
            sname='standard_error.'+key
            unit=quantities.get(sname,{}).get('statistic',{}).get('unit',
                quantities.get('coefficient.'+key,{}).get('statistic',{}).get('unit',units.get(key)))
            if unit is None: raise ValueError(f'{name}: standard error unit required for {key}')
            add(sname,value,unit,['standard_errors',key])
        inference=result.get('inference',{}) or {}
        if isinstance(inference,dict):
            pvalues=inference.get('p_values',{})
            if not pvalues and 'pvalue' in inference and len(coef)==1: pvalues={next(iter(coef)):inference['pvalue']}
            if isinstance(pvalues,dict):
                for k,v in pvalues.items():
                    if v is not None: add('p_value.'+k,v,'probability',['inference','p_values',k] if 'p_values' in inference else ['inference','pvalue'])
            for field in ('confidence_intervals', 'confidence_interval', 'confidence_intervals_95', 'confidence_interval_95'):
                intervals=inference.get(field)
                if intervals is None: continue
                singular=field in ('confidence_interval', 'confidence_interval_95')
                if singular and len(coef)==1: intervals={next(iter(coef)):intervals}
                if not isinstance(intervals,dict): raise ValueError(field+' must map named terms to saved endpoints')
                prefix='confidence_95_' if field.endswith('_95') else 'confidence_'
                for k,ends in intervals.items():
                    if not isinstance(ends,list) or len(ends)!=2: raise ValueError('confidence interval must have two endpoints')
                    unit=quantities.get('coefficient.'+k,{}).get('statistic',{}).get('unit',units.get(k))
                    for index,(which,v) in enumerate(zip(('lower','upper'),ends)):
                        if v is None: continue
                        origin=['inference',field]+([] if singular else [k])+[index]
                        add(prefix+which+'.'+k,v,unit,origin)
        observations=result.get('observations')
        if observations is not None and 'observations' not in quantities: add('observations',observations,'observations',['observations'])
        for key,value in quantities.items(): stats[name+'.'+key]=value['statistic']
        records[name]={'identity':{'model':result.get('model',result.get('method')),'specification':refs.get('specification',{}).get('sha256')},'references':refs,'hash_checks':checks,'method':result.get('method'),'model':result.get('model'),'engine':result.get('engine'),'versions':result.get('versions'),'adopted':result.get('adopted',result.get('definition')),'options':result.get('options',result.get('design')),'provenance':provenance,'quantity_origins':{k:v['source_key'] for k,v in quantities.items()},'source_result':result,'metadata':copy.deepcopy(source.get('metadata',{}))}
        if interpretation is not None:
            records[name]['metadata']['result_interpretation'] = {
                'reference': interpretation_reference, 'decision': copy.deepcopy(decision)}
    for model in spec.get('models', []):
        if model['source'] in records:
            records[model['source']]['metadata'].setdefault('model_mappings', []).append(copy.deepcopy(model))
    for alias,b in spec['bindings'].items():
        if selected is not None and b['key'].split('.',1)[0] not in selected: continue
        if b['key'] not in stats or stats[b['key']]['unit']!=b['unit']: raise ValueError(f'binding {alias} does not match a registered statistic and unit')
    registry = {'schema':'research-artifact-registry-v1','statistics':stats,'records':records}
    registry['items'] = prepare_gallery_items(registry)
    return registry


def merge_registries(paths):
    combined={'schema':'research-artifact-registry-v1','statistics':{},'records':{},'items':{}}
    for path in paths:
        fragment=load(path)
        if fragment.get('schema')!='research-artifact-registry-v1': raise ValueError('invalid registry fragment')
        for key in ('statistics','records','items'):
            if set(combined[key]) & set(fragment.get(key,{})): raise ValueError('duplicate registry fragment identity')
            combined[key].update(fragment.get(key,{}))
    return combined


def table(spec, registry):
    rows=['| Quantity | Estimate | Unit |','|---|---:|---|']
    for b in spec['bindings'].values():
        value=registry['statistics'][b['key']]['value']
        rows.append('| '+b['label'].replace('|','\\|')+' | '+format(value,b['format'])+' | '+b['display_unit'].replace('|','\\|')+' |')
    return '\n'.join(rows)+'\n'


def figure(spec, registry):
    selected=[spec['bindings'][k] for k in spec['figure']]
    values=[registry['statistics'][b['key']]['value'] for b in selected]
    lo=min(0,*values); hi=max(0,*values)
    if hi==lo: hi=lo+1
    width=720; height=90+55*len(values); scale=460/(hi-lo); zero=200+(0-lo)*scale
    rows=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">', '<rect width="100%" height="100%" fill="white"/>',f'<text x="200" y="25" font-family="sans-serif" font-size="15">{html.escape(selected[0]["display_unit"])}</text>',f'<line x1="{zero:.2f}" y1="35" x2="{zero:.2f}" y2="{height-20}" stroke="#555"/>']
    for i,(b,value) in enumerate(zip(selected,values)):
        y=55+i*55; end=200+(value-lo)*scale; left=min(zero,end); bar=abs(end-zero)
        rows += [f'<text x="190" y="{y+5}" text-anchor="end" font-family="sans-serif" font-size="14">{html.escape(b["label"])}</text>',f'<rect x="{left:.2f}" y="{y-14}" width="{bar:.2f}" height="20" fill="#247887"/>',f'<text x="{end+5:.2f}" y="{y+2}" font-family="sans-serif" font-size="13">{format(value,b["format"])}</text>']
    rows.append('</svg>')
    return '\n'.join(rows)+'\n'


def render(root,spec,registry,template,table_path,figure_path):
    raw=checked(root,template).read_text(encoding='utf-8'); parts=[]; captures=[]; length=0; cursor=0
    def append(x):
        nonlocal length
        parts.append(x); length+=len(x)
    for m in TOKEN.finditer(raw):
        append(raw[cursor:m.start()]); alias=m.group(1); special=m.group(2); definition=m.group(3)
        if alias:
            b=spec['bindings'][alias]; item=registry['statistics'][b['key']]; value=format(item['value'],b['format']); start=length; append(value); stop=length; append(' '); ustart=length; append(b['display_unit']); uend=length
            captures.append({'id':alias+'-'+str(len(captures)+1),'alias':alias,'target':{'start':start,'end':stop,'quote':value},'unit_target':{'start':ustart,'end':uend,'quote':b['display_unit']}})
        elif definition:
            value=evidence.lookup(registry,spec['definitions'][definition]['key'],'definition '+definition)
            if not isinstance(value,str) or not value.strip(): raise ValueError('definition must select saved nonempty text: '+definition)
            append(value)
        elif special=='table': append(Path(table_path).read_text(encoding='utf-8'))
        else: append('![Selected quantities]('+str(Path(figure_path).resolve())+')')
        cursor=m.end()
    append(raw[cursor:]); return ''.join(parts),captures


def manifest(root,spec_path,spec,python,pandoc,quarto):
    helper=Path(__file__).resolve().relative_to(root).as_posix()
    core=list(dict.fromkeys(Path(p).resolve().relative_to(root).as_posix() for p in (__file__,evidence.__file__,state.__file__,evidence.paragraph.__file__,state.gate.__file__)))
    H='{root}/'+helper; S='{root}/'+spec_path
    stages=[]; source_dependencies={}
    for source in spec['sources']:
        sid='source-'+source['id']; source_dependencies[sid]=['registry']
        inputs=list(dict.fromkeys([spec_path,*core,*[source[k] for k in ('result','specification','code','data') if k in source]]))
        interpretation = source.get('metadata', {}).get('result_interpretation')
        if interpretation is not None:
            report_path = interpretation['path']
            report = load(checked(root, report_path))
            for path in (report_path, report['sources']['specification']['path']):
                if path not in inputs:
                    inputs.append(path)
        stages.append({'id':sid,'inputs':inputs,'depends':{},'outputs':{'registry':'registry.json'},'argv':[python,H,'normalize','--root','{root}','--spec',S,'--source',source['id'],'--output','{out:registry}']})
    merge_args=sum((['--registry','{dep:'+sid+':registry}'] for sid in source_dependencies),[])
    stages.append({'id':'registry','inputs':[spec_path,*core],'depends':source_dependencies,'outputs':{'registry':'registry.json'},'argv':[python,H,'merge','--root','{root}','--spec',S,*merge_args,'--output','{out:registry}']})
    stages.append({'id':'table','inputs':[spec_path,*core],'depends':{'registry':['registry']},'outputs':{'table':'table.md'},'argv':[python,H,'table','--root','{root}','--spec',S,'--registry','{dep:registry:registry}','--output','{out:table}']})
    figure_names={spec['bindings'][name]['key'].split('.',1)[0] for name in spec['figure']}
    figure_deps={'source-'+name:['registry'] for name in sorted(figure_names)}
    figure_args=sum((['--registry','{dep:'+sid+':registry}'] for sid in figure_deps),[])
    stages.append({'id':'figure','inputs':[spec_path,*core],'depends':figure_deps,'outputs':{'figure':'figure.svg'},'argv':[python,H,'figure','--root','{root}','--spec',S,*figure_args,'--output','{out:figure}']})
    stages.append({'id':'figure-pdf','inputs':[],'depends':{'figure':['figure']},'outputs':{'figure':'figure.pdf'},'argv':['rsvg-convert','-f','pdf','-o','{out:figure}','{dep:figure:figure}'],'inherit_env':['PATH']})
    for stage,key,extension in [('article','article_template','qmd'),('slides','slides_template','qmd')]:
        stages.append({'id':stage,'inputs':[spec_path,spec[key],*core],'depends':{'registry':['registry'],'table':['table'],'figure':['figure']},'outputs':{'text':stage+'.'+extension,'trace':'trace.json'},'argv':[python,H,'render','--root','{root}','--spec',S,'--registry','{dep:registry:registry}','--template','{root}/'+spec[key],'--table','{dep:table:table}','--figure','{dep:figure:figure}','--output','{out:text}','--trace','{out:trace}']})
    for sid,fmt,source in [('html','html','article'),('latex','latex','article'),('pdf','pdf','article'),('slides-pdf','pdf','slides')]:
        out={'html':'article.html','latex':'article.tex','pdf':'article.pdf','slides-pdf':'slides.pdf'}[sid]
        argv=[pandoc,'{dep:'+source+':text}','-s','-o','{out:artifact}']
        dependencies={source:['text'],'figure':['figure']}
        inputs=[]; executables=[]
        if fmt=='html': argv+=['--embed-resources']
        elif fmt in ('pdf','latex'):
            target='slides' if source=='slides' else 'paper'
            assets=latex_assets(root)
            inputs=[spec_path,spec[source+'_template'],*core,
                    *[assets[k].relative_to(root).as_posix() for k in (target+'_source',target+'_adapter','paper_class','paper_config','paper_style','builder')]]
            executables=[pandoc]
            content=checked(root,spec[source+'_template']).read_text(encoding='utf8')
            if content.startswith('---') and any(key in content.split('---',2)[1] for key in ('template','bibliography')):
                options=explicit_latex_options(checked(root,spec[source+'_template']),pandoc,target)
                custom=options.get('template')
                if custom:
                    chosen=chosen_template(root,checked(root,spec[source+'_template']),custom)
                    item=chosen.relative_to(root).as_posix()
                    if item not in inputs: inputs.append(item)
                refs=options.get('_bibliography',[])
                for bibliography in refs if isinstance(refs,list) else [refs]:
                    chosen=chosen_template(root,checked(root,spec[source+'_template']),bibliography)
                    item=chosen.relative_to(root).as_posix()
                    if item not in inputs: inputs.append(item)
            dependencies['figure-pdf']=['figure']
            argv=[python,H,'render-latex','--root','{root}','--spec',S,'--article','{dep:'+source+':text}','--template','{root}/'+spec[source+'_template'],'--figure','{dep:figure:figure}','--figure-pdf','{dep:figure-pdf:figure}','--target',target,'--pandoc',pandoc,'--python',python,'--output','{out:artifact}']
            if fmt=='pdf':
                argv+=['--pdf']
                executables+=['lualatex','pbibtex']
        tex_cache=root/'.agents'/'cache'/'research-artifacts-tex'
        env={'TEXMFCACHE':str(tex_cache),'TEXMFVAR':str(tex_cache)} if fmt=='pdf' else {}
        stage={'id':sid,'inputs':list(dict.fromkeys(inputs)),'depends':dependencies,'outputs':{'artifact':out},'argv':argv,'env':env,'inherit_env':[k for k in ('PATH','HOME','TEXMFHOME','TEXMFCONFIG','TEXMFOUTPUT') if k in os.environ]}
        if executables: stage['executables']=executables
        stages.append(stage)
    for sid,source,qformat in [('quarto','article','html')]:
        stages.append({'id':sid,'inputs':[spec_path,*core],'depends':{source:['text'],'figure':['figure']},'outputs':{'artifact':sid+'.html','runtime':'quarto-runtime.json'},'executables':[quarto],'argv':[python,H,'quarto-render','--root','{root}','--spec',S,'--article','{dep:'+source+':text}','--quarto',quarto,'--quarto-format',qformat,'--output','{out:artifact}','--engine','{out:runtime}'],'inherit_env':[k for k in ('PATH','HOME','XDG_CACHE_HOME','XDG_CONFIG_HOME','XDG_DATA_HOME','QUARTO_CONDA_PREFIX','QUARTO_SHARE_PATH','QUARTO_DENO','QUARTO_DART_SASS','QUARTO_PANDOC','QUARTO_TYPST','QUARTO_DENO_DOM','QUARTO_ESBUILD','QUARTO_PYTHON') if k in os.environ]})
    return {'pipeline':spec['pipeline'],'stages':stages}


def gallery_main(argv=None):
    parser = argparse.ArgumentParser(description='Find research artifacts and edit saved displays')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('search', 'register', 'list', 'show', 'compare', 'select', 'preview', 'render', 'edit', 'export', 'ui'):
        command = commands.add_parser(name)
        command.add_argument('--root', required=True, type=Path)
        command.add_argument('--registry', required=name != 'search', type=Path,
                             **({'action': 'append', 'default': []} if name == 'search' else {}))
        if name in ('search', 'register', 'list', 'show', 'compare', 'select', 'preview'):
            command.add_argument('--output', type=Path)
        if name == 'search':
            command.add_argument('--store', default='.agents/state/team.json')
            command.add_argument('--task', action='append', default=[])
            command.add_argument('--meeting', action='append', default=[])
            command.add_argument('--history', action='store_true', help='Include retained DAG generations and task output snapshots')
            command.add_argument('--id')
            command.add_argument('--question')
        if name == 'register':
            command.add_argument('--items', type=Path, help='JSON array of saved display-ready rows and definitions')
            command.add_argument('--assets', type=Path)
            command.add_argument('--no-render', action='store_true', help='Register saved rows and settings without rendering assets')
        if name in ('register', 'render'):
            command.add_argument('--format', action='append', choices=('svg', 'png', 'html', 'pdf', 'tex'),
                                 help='Render the selected format; repeat for multiple formats')
        if name in ('search', 'list'):
            command.add_argument('--query', default='')
            command.add_argument('--kind', **({'choices': GALLERY_KINDS} if name == 'list' else {}))
            command.add_argument('--status')
            for key in GALLERY_FILTERS:
                command.add_argument('--' + key.replace('_', '-'))
        if name == 'ui':
            command.add_argument('--port', type=int, default=2718)
            command.add_argument('--host', default='127.0.0.1')
            command.add_argument('--headless', action='store_true')
            command.add_argument('--project-summary')
            command.add_argument('--project')
            command.add_argument('--store')
            command.add_argument('--github', action='append', default=[])
            command.add_argument('--meeting')
            command.add_argument('--quarto')
        if name in ('show', 'preview', 'edit'):
            command.add_argument('item_id')
        if name in ('compare', 'select'):
            command.add_argument('item_ids', nargs='+')
        if name == 'render':
            command.add_argument('--item', action='append')
            command.add_argument('--assets', type=Path)
        if name == 'edit':
            command.add_argument('--changes', required=True, type=Path)
            command.add_argument('--expected-revision', required=True)
        if name == 'export':
            command.add_argument('item_id')
            command.add_argument('--directory', type=Path, required=True)
            command.add_argument('--display-spec', type=Path)
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        path, registry = gallery_registry(root, args.registry) if args.command != 'search' else (None, None)
        def local(value, exists=True):
            value = value.relative_to(root) if value.is_absolute() else value
            return root / state.relative(root, value.as_posix(), exists=exists)
        if args.command == 'ui':
            command = [sys.executable, '-m', 'marimo', 'run', str(Path(__file__).with_name('research_gallery.py')),
                       '--host', args.host, '--port', str(args.port)]
            if args.headless:
                command.append('--headless')
            command += ['--', '--root', str(root), '--registry', path.relative_to(root).as_posix()]
            for key in ('project_summary', 'project', 'store', 'meeting', 'quarto'):
                if getattr(args, key):
                    command += ['--' + key.replace('_', '-'), getattr(args, key)]
            for source in args.github:
                command += ['--github', source]
            return subprocess.run(command, check=False).returncode
        if args.command == 'search':
            filters = {key: getattr(args, key) for key in (*GALLERY_FILTERS, 'id', 'question', 'kind', 'status')}
            result = artifact_catalog(root, args.registry, store=args.store, query=args.query,
                filters=filters, task_ids=args.task, include_history=args.history, meeting_paths=args.meeting)
        elif args.command == 'register':
            definitions = load(local(args.items)) if args.items else None
            if args.no_render and args.format:
                raise ValueError('--no-render and --format cannot be combined')
            result = register_gallery(root, path, definitions, args.output, args.assets,
                                      formats=() if args.no_render else args.format)
        elif args.command == 'edit':
            result = edit_gallery_item(root, path, args.item_id, load(local(args.changes)), args.expected_revision)
        elif args.command == 'render':
            check_output_destination(root, path)
            selected = args.item if args.item is not None else list(registry.get('items', {}))
            if not selected or len(set(selected)) != len(selected) or set(selected) - set(registry.get('items', {})):
                raise ValueError('render requires distinct existing gallery item IDs')
            with state.locked(path):
                _, registry = gallery_registry(root, path)
                for item_id in selected:
                    item = registry['items'][item_id]
                    item['files'] = render_gallery_item(root, item, args.assets or path.parent / 'gallery-assets', args.format)
                save_registry(path, registry)
            result = {'registry': path.relative_to(root).as_posix(), 'item_ids': selected}
        elif args.command == 'export':
            directory = local(args.directory, exists=False)
            check_output_destination(root, directory)
            specs = load(local(args.display_spec)) if args.display_spec else None
            export_gallery_exhibit(registry['items'][args.item_id], directory, specs)
            result = {'figure_id': args.item_id, 'directory': directory.relative_to(root).as_posix()}
        elif args.command == 'list':
            filters = {key: getattr(args, key) for key in GALLERY_FILTERS}
            result = [item for item in _gallery_items(root, path, registry, args.query, filters)
                      if (not args.kind or item['kind'] == args.kind) and (not args.status or item['status'] == args.status)]
        elif args.command == 'compare':
            result = _compare_gallery_items(_gallery_items(root, path, registry, item_ids=args.item_ids))
        elif args.command == 'select':
            result = _gallery_items(root, path, registry, item_ids=args.item_ids)
        else:
            if args.item_id not in registry.get('items', {}):
                raise ValueError('unknown gallery item: ' + args.item_id)
            item = registry['items'][args.item_id]
            result = gallery_preview(item) if args.command == 'preview' else {'revision': state.content_hash(item), **gallery_projection(item)}
        output = getattr(args, 'output', None)
        if output is not None and args.command != 'register':
            target = local(output, exists=False)
            if target == path:
                raise ValueError('a selection or preview cannot replace its registry')
            if args.command == 'search':
                sources = [args.store, *args.registry, *[item['path'] for item in result if item['path']],
                           *[str(Path(bundle) / 'meeting.json') for bundle in args.meeting]]
                if any(target == local(Path(source), exists=False) for source in sources if source):
                    raise ValueError('a search selection cannot replace a source artifact or state record')
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(result, str):
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=target.parent, delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(result)
                try:
                    os.replace(temporary, target)
                finally:
                    temporary.unlink(missing_ok=True)
            else:
                state.save(target, result)
            print(json.dumps({'output': target.relative_to(root).as_posix()}, ensure_ascii=False))
        else:
            print(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, TypeError, KeyError, OSError, ImportError, evidence.EvidenceError) as exc:
        print('research gallery: ' + str(exc), file=sys.stderr)
        return 1



def scalar_projection(root, spec_path, template=None, *, template_path=None):
    """Project named saved scalars into one body and retain replayable bindings."""
    root = Path(root).resolve(strict=True)
    spec_path = Path(spec_path)
    spec_path = checked(root, spec_path.relative_to(root).as_posix() if spec_path.is_absolute() else str(spec_path))
    spec = load(spec_path)
    if spec.get('schema') != 'ers-scalar-projection-v1':
        raise ValueError('scalars requires ers-scalar-projection-v1')
    if template_path is not None:
        template_path = Path(template_path)
        template_path = checked(root, template_path.relative_to(root).as_posix() if template_path.is_absolute() else str(template_path))
        template = template_path.read_text(encoding='utf8')
    if not isinstance(template, str):
        raise ValueError('scalars requires a template')
    quantities, bindings = spec['quantities'], spec['bindings']
    resolved, visiting = {}, set()
    def expression(node, inputs):
        if isinstance(node, ast.Expression):
            return expression(node.body, inputs)
        if isinstance(node, ast.Name):
            inputs.append(node.id)
            return resolve(node.id)['decimal']
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Decimal(ast.get_source_segment(current_expression[0], node))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = expression(node.operand, inputs)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = expression(node.left, inputs), expression(node.right, inputs)
            if isinstance(node.op, ast.Add): return left + right
            if isinstance(node.op, ast.Sub): return left - right
            if isinstance(node.op, ast.Mult): return left * right
            return left / right
        raise ValueError('scalar expression permits named decimals and + - * / only')
    current_expression = ['']
    def resolve(qid):
        if qid in resolved: return resolved[qid]
        if qid in visiting: raise ValueError('cyclic scalar quantity: ' + qid)
        if qid not in quantities: raise ValueError('unresolved scalar quantity: ' + qid)
        visiting.add(qid)
        q = quantities[qid]
        if not q.get('label') or not isinstance(q.get('unit'), str):
            raise ValueError('scalar requires economic label and unit: ' + qid)
        definitions = [key for key in ('saved', 'value', 'expression') if key in q]
        if len(definitions) != 1: raise ValueError('scalar requires one producing definition: ' + qid)
        sources, inputs = [], []
        if 'saved' in q:
            source = copy.deepcopy(q['saved'])
            raw = evidence.file_bytes(root, source, 'scalar ' + qid)
            value = evidence.lookup(json.loads(raw, parse_float=Decimal), source['keys'], 'scalar ' + qid)
            if 'unit_keys' in source:
                unit = evidence.lookup(json.loads(raw), source['unit_keys'], 'scalar unit ' + qid)
                if unit != q['unit']: raise ValueError('scalar source unit differs: ' + qid)
            sources.append(source)
            value = Decimal(str(value))
        elif 'expression' in q:
            previous = current_expression[0]
            current_expression[0] = q['expression']
            # Resolve dependencies before evaluating, preserving each expression's literal spelling.
            tree = ast.parse(q['expression'], mode='eval')
            for node in ast.walk(tree):
                if isinstance(node, ast.Name): resolve(node.id)
            current_expression[0] = q['expression']
            value = expression(tree, inputs)
            current_expression[0] = previous
            inputs = list(dict.fromkeys(inputs))
            for name in inputs:
                for source in resolve(name)['sources']:
                    if source not in sources: sources.append(source)
        else:
            source = q.get('source')
            if not isinstance(source, dict) or not source.get('document_id') or not source.get('locator'):
                raise ValueError('primitive scalar requires document ID and passage locator: ' + qid)
            sources.append(copy.deepcopy(source))
            value = Decimal(str(q['value']))
        if not value.is_finite(): raise ValueError('nonfinite scalar: ' + qid)
        result = {'decimal': value, 'quantity_id': qid, 'label': q['label'], 'unit': q['unit'],
                  'value': str(value), 'sources': sources, 'formula': q.get('expression'), 'input_ids': inputs,
                  **{key: copy.deepcopy(q[key]) for key in ('population', 'period', 'outcome', 'estimand') if key in q}}
        resolved[qid] = result
        visiting.remove(qid)
        return result
    def display_scalar(alias, context):
        if alias not in bindings: raise ValueError('unresolved scalar binding: ' + alias)
        binding = bindings[alias]
        quantity = resolve(binding['quantity'])
        context.rounding = {'half_even': ROUND_HALF_EVEN, 'half_up': ROUND_HALF_UP,
                            'down': ROUND_DOWN}[binding.get('rounding', 'half_even')]
        scaled = quantity['decimal'] * Decimal(str(binding.get('scale', '1')))
        fmt = binding.get('format', 'f')
        if not re.fullmatch(r'[+,]?(?:,)?(?:\.\d+)?f', fmt):
            raise ValueError('invalid scalar numeric format: ' + alias)
        number = format(scaled, fmt)
        sign = binding.get('sign', 'ascii')
        if sign == 'unicode': number = number.replace('-', '−')
        elif sign != 'ascii': raise ValueError('invalid scalar sign: ' + alias)
        return binding, quantity, number

    parts, captures, length, cursor = [], [], 0, 0
    def append(value):
        nonlocal length
        parts.append(value); length += len(value)
    with localcontext() as context:
        context.prec = 50
        projected_template = template
        if '@frame-title@' in template and 'storylines' in spec:
            from genre_structures import model_deck_titles

            def measure_title(title):
                def substitute(match):
                    binding, _, number = display_scalar(match[1], context)
                    return (binding.get('prefix', '') + number + binding.get('suffix', '')).replace('\\', '')
                return TOKEN.sub(substitute, title)

            projected_template = model_deck_titles(template, spec['storylines'], measure_title)
        for match in TOKEN.finditer(projected_template):
            if not match.group(1): raise ValueError('scalar template requires statistic tokens')
            alias = match.group(1)
            b, q, number = display_scalar(alias, context)
            prefix, suffix = b.get('prefix', ''), b.get('suffix', '')
            rendered = prefix + number + suffix
            append(projected_template[cursor:match.start()])
            start = length
            append(rendered)
            target = {'start': start, 'end': length, 'quote': rendered}
            unit_start = length - len(suffix)
            captures.append({'id': alias + '-' + str(len(captures)+1), 'alias': alias,
                **{k: copy.deepcopy(v) for k,v in q.items() if k != 'decimal'},
                **({'claim_id': b['claim_id']} if b.get('claim_id') else {}),
                'display': copy.deepcopy(b), 'rendered_value': number, 'rendered_unit': suffix,
                'target': target, 'unit_target': {'start': unit_start, 'end': length, 'quote': suffix}})
            cursor = match.end()
    append(projected_template[cursor:])
    body = ''.join(parts)
    trace = {'schema': 'ers-scalar-trace-v1', 'specification': {'path': spec_path.relative_to(root).as_posix(),
             'sha256': state.digest(spec_path)}, 'template': {'text': template,
             'sha256': hashlib.sha256(template.encode()).hexdigest()},
             'body_sha256': hashlib.sha256(body.encode()).hexdigest(),
             'final_sha256': hashlib.sha256(body.rstrip('\r\n').encode()).hexdigest(), 'occurrences': captures,
             'quantities': {qid: {k: copy.deepcopy(v) for k,v in value.items() if k != 'decimal'}
                            for qid,value in resolved.items()}}
    if template_path is not None:
        trace['template']['path'] = template_path.relative_to(root).as_posix()
    return body, trace


# Count units may follow up to two modifiers ("1,300 priority households"); function words and other units end the run.
COUNT_MODIFIERS = (r"(?:(?!(?:for|of|to|in|on|at|per|and|or|from|than|by|with|the|a|an|kw|mw|kwh|yen|jpy|usd|percent)\b)"
                   r"[A-Za-z][A-Za-z-]*[ \t]+){0,2}")
UNITS = {
    "pp": r"percentage[ -]points?|p\.p\.|pp\b|%[ \t]*ポイント|パーセントポイント|ポイント",
    "%": r"%(?!\s*(?:points?\b|ポイント))|percent\b(?!\s+points?\b)|パーセント(?!ポイント)",
    "JPY/store-day": r"(?:JPY|yen|円)\s*(?:per\s+store[- ]day\b|/\s*(?:store[- ]day\b|店舗日))",
    "JPY/store": r"(?:JPY|yen|円)\s*(?:per\s+store\b(?![- ]day)|/\s*(?:store\b(?![- ]day)|店舗(?!日)))",
    "JPY/month": r"円[ \t]*/[ \t]*月",
    "億円": r"億円",
    "万円": r"万円",
    "JPY": r"(?:(?:billion|million|thousand)\s+)?(?:JPY\b|yen\b)|(?:兆|億|万|千)?円",
    "USD/person-year": r"(?:USD|dollars?)\s*(?:per\s+|/\s*)person[- ]year\b",
    "households": COUNT_MODIFIERS + r"households?\b|世帯",
    "persons": COUNT_MODIFIERS + r"(?:persons?\b|people\b|workers?\b)|人",
    "hours/week": r"(?:hours?|hrs?)\s*(?:per\s+|/\s*)week\b|時間\s*/\s*週",
    "trips": COUNT_MODIFIERS + r"trips?\b|件",
}
UNIT = "|".join(UNITS.values())
NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
VALUE = rf"(?:[+-][ \t]*)?{NUMBER}"
MONTHLY_JA = r"月(?:額|当たり|あたり)?"
WEEKLY_JA = r"週(?:当たり|あたり)?"
WEEK_DENOMINATOR_JA = r"週(?:間)?(?:当たり|あたり)"
# A denominator cell for a driver-week or a week makes the row's hour cells weekly.
WEEK_CELL_JA = r"(?:^|[・/])1?週(?:間)?(?:当たり|あたり)?$"
JAPANESE_QUANTITY_FORMS = (
    (re.compile(rf"(?<!\d)({MONTHLY_JA}[ \t]*{VALUE}[ \t]*円)(?![ \t]*/)"), r"\1/月"),
    (re.compile(rf"(?<!\d)({WEEKLY_JA}[ \t]*{VALUE}[ \t]*時間)(?![ \t]*/)"), r"\1/週"),
    (re.compile(rf"(?<=\d)([ \t]*時間)(?=[ \t]*\([^\n]*{WEEK_DENOMINATOR_JA})"), r"\1/週"),
    # Keep the outcome label attached to a stated change after the before and after counts.
    # This covers both the arrow phrasing and a verb stating the increase.
    (re.compile(rf"(?:[、,][ \t]*)?{NUMBER}[ \t]*人から[ \t]*{NUMBER}[ \t]*人(?:へ|に)"
                rf"(?:なり|なって|増え|増加し|減り|減少し)?[ \t]*[、,]?[ \t]*(?={VALUE}[ \t]*人)"), ""),
    # A sentence that goes from 142 to 180 and explicitly gives the change states +38 people.
    (re.compile(rf"({NUMBER})[ \t]*人から[ \t]*({NUMBER})[ \t]*人"), lambda m: (
        f"{float(m[2].replace(',', '')) - float(m[1].replace(',', '')):+g}人")),
)
QUANTITY = re.compile(
    rf"(?<![A-Za-z0-9_.+-])(?P<first>{VALUE})"
    rf"(?:[ \t]*(?P<first_unit>{UNIT}))?"
    rf"(?:[ \t]*(?:[–—~〜～-]|\bto\b)[ \t]*(?P<last>{VALUE})"
    rf"(?:[ \t]*(?P<last_unit>{UNIT}))?)?"
    rf"(?![A-Za-z\d.]|,\d)", re.I,
)
SENTENCE = re.compile(r"[。！？!?]|(?<!\d)\.(?=\s|$)|\.(?!\d)")
CLAUSE = re.compile(r"\n|[。！？!?;；、]|(?<!\d)\.(?=\s|$)|\.(?!\d)|,(?!\d)")
DIRECTIONS = (
    ("+", r"increas\w*|ris(?:e[sd]?|ing)|rose|gain\w*|higher|grew|grow\w*|up|増(?:加|え|大|える)?|上昇|上が\w*|高ま\w*"),
    ("-", r"decreas\w*|declin\w*|fell|fall\w*|reduc\w*|lower|drop\w*|down|減(?:少|る|り|った)?|低下|下落|下が\w*"),
)
BEFORE_DIRECTION = {
    sign: re.compile(rf"(?<![a-z])(?:{words})(?![a-z])(?:\s+(?:by|of|about|approximately|roughly))*\s*$", re.I)
    for sign, words in DIRECTIONS
}
AFTER_DIRECTION = {
    sign: re.compile(rf"^\s*(?:の|ほど|だけ|、)?\s*(?:{words})(?![a-z])", re.I)
    for sign, words in DIRECTIONS
}
NEGATED = "\x00negated"
REVERSE_LABEL = re.compile(r"^\s*(?:(?:in|for|to)\s+(?:the\s+)?|[がをの])", re.I)


def table_rows(text):
    """Turn each Markdown table row into one line per later cell, prefixed by the first cell without numbers."""
    lines = []
    for line in text.split("\n"):
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.lstrip().startswith("|") and len(cells) >= 2:
            if len(cells) >= 3 and re.fullmatch(r"\d+[.)]?", cells[0]):
                cells = cells[1:]
            if re.search(WEEK_DENOMINATOR_JA, line) or any(re.search(WEEK_CELL_JA, cell) for cell in cells[1:]):
                cells[1:] = [re.sub(rf"^({VALUE}[ \t]*時間)$", r"\1/週", cell) for cell in cells[1:]]
            label = re.sub(r"[,;、。]|\.(?!\d)", " ", QUANTITY.sub("", cells[0]))
            lines.extend(f"{label}: {cell}" for cell in cells[1:])
        else:
            lines.append(line)
    return "\n".join(lines)


def quantity_unit(text, units=UNITS):
    for unit, pattern in units.items():
        if text and re.fullmatch(pattern, text, re.I):
            return unit
    return "unitless"


def quantities(answer, outcomes, *, view=None):
    """Associate each signed quantity with the closest registered label in its clause.

    Quantity-free clauses earlier on the same line extend the label window of a clause that opens with its
    quantity ("Binding pair slope — A–B, +68 pp"). A Markdown table row's first cell, without its numbers, labels
    each later cell of the row.
    """
    if outcomes is None:
        return revision_quantities(answer, view=view)
    # A fall of JPY 2,000 in out-of-pocket costs gives JPY 2,000 in net relief.
    label_patterns = {key: re.compile(row["labels"], re.I) for key, row in outcomes.items()}
    owner = {key: key for key in outcomes}
    for key, row in outcomes.items():
        if row.get("negated_labels"):
            label_patterns[key + NEGATED] = re.compile(row["negated_labels"], re.I)
            owner[key + NEGATED] = key
    found = {key: [] for key in outcomes}
    text = unicodedata.normalize("NFKC", answer).translate(str.maketrans({"−": "-", "﹣": "-"}))
    text = re.sub(r"[*`$]", "", text)
    text = text.replace(r"\%", "%")
    for pattern, replacement in JAPANESE_QUANTITY_FORMS:
        text = pattern.sub(replacement, text)
    clauses = []
    for line in table_rows(text).split("\n"):
        carry = ""
        for sentence in SENTENCE.split(line):
            topic = ""  # earlier clauses in the same sentence that contain no quantity
            for clause in CLAUSE.split(sentence):
                if QUANTITY.search(clause):
                    clauses.append((carry, topic, clause))
                    carry = topic = ""
                else:
                    carry += clause + " "
                    topic += clause + " "
    for carry, topic, clause in clauses:
        values = list(QUANTITY.finditer(clause))
        for i, value in enumerate(values):
            # A number outside the monetary unit, such as an offset in days, keeps the previous label's window open.
            start = next((values[j].end() for j in range(i - 1, -1, -1)
                          if values[j]["first_unit"] or values[j]["last_unit"]), 0)
            stop = values[i + 1].start() if i + 1 < len(values) else len(clause)
            own, right = clause[start:value.start()], clause[value.end():stop]
            lead = own.strip(" \t:—–-")
            carried = not i and (not lead or re.fullmatch(rf"{MONTHLY_JA}|{WEEKLY_JA}", lead))
            left = (carry if carried else "") + own
            first, last = (re.sub(r"\s", "", value[key]) if value[key] else None
                           for key in ("first", "last"))
            first_unit = quantity_unit(value["first_unit"])
            unit = quantity_unit(value["last_unit"] or value["first_unit"])
            if value["first_unit"] and value["last_unit"] and first_unit != unit:
                continue
            direction = next((sign for sign, pattern in BEFORE_DIRECTION.items() if pattern.search(own)), None)
            direction = direction or next((sign for sign, pattern in AFTER_DIRECTION.items() if pattern.match(right)), None)
            if direction and first[0] in "+-" and first[0] != direction:
                continue
            sign = first[0] if first[0] in "+-" else direction
            labels = [(match.start(), match.end(), key, left[match.start():] + value[0])
                      for key, pattern in label_patterns.items() for match in pattern.finditer(left)]
            explicit_unit = value["last_unit"] or value["first_unit"] or ""
            labels.extend((len(left), len(left) + len(explicit_unit), key, value[0])
                          for key, pattern in label_patterns.items() if pattern.search(explicit_unit))
            reverse = REVERSE_LABEL.match(right)
            if reverse:
                labels.extend((len(left) + match.start(), len(left) + match.end(), key,
                               value[0] + right[:match.end()])
                              for key, pattern in label_patterns.items()
                              if not key.endswith(NEGATED) and (match := pattern.search(right, reverse.end()))
                              and (match.start() == reverse.end() or reverse[0].strip() in "がをの"
                                   and match.start() - reverse.end() <= 12))
            if any(key.endswith(NEGATED) for _, _, key, _ in labels):
                # For a monetary gain attributed to lower rent, use the outcome's own label.
                direct = {owner[key] for _, _, key, _ in labels if not key.endswith(NEGATED)}
                labels = [label for label in labels if owner[label[2]] not in direct or not label[2].endswith(NEGATED)]
            if not labels:
                continue
            nearest = max(labels, key=lambda label: (label[0], label[1]))
            compatible_units = (unit, "JPY") if unit in ("万円", "億円") else (unit,)
            keys = [key for a, b, key, _ in labels
                    if (a, b) == nearest[:2] and outcomes[owner[key]]["unit"] in compatible_units
                    and (sign is not None or not outcomes[owner[key]].get("signed", True))]
            if len(keys) != 1:
                continue
            prefix = sign or ""
            signed = [first if first[0] in "+-" else prefix + first]
            if last:
                signed.append(last if last[0] in "+-" else prefix + last)
            a, _, _, occurrence = nearest
            if direction and first[0] not in "+-":
                suffix = AFTER_DIRECTION[direction].match(right)
                if suffix and a < len(left):
                    occurrence += suffix[0]
                elif a >= len(left) and BEFORE_DIRECTION[direction].search(own):
                    occurrence = BEFORE_DIRECTION[direction].search(own)[0] + occurrence
            key = keys[0]
            if (key.endswith(NEGATED) and not carried and first[0] not in "+-" and direction
                    and not BEFORE_DIRECTION[direction].search(own) and label_patterns[owner[key]].search(topic)):
                # In the lower-rent example, the verb after the amount
                # belongs to the sentence's topic, the outcome's own label.
                key = owner[key]
            if key.endswith(NEGATED):
                if any(number[0] not in "+-" for number in signed):
                    continue  # an unsigned level under a negated label states no change
                signed = [{"+": "-", "-": "+"}[number[0]] + number[1:] for number in signed]
            key = owner[key]
            if outcomes[key]["unit"] == "JPY" and unit in ("万円", "億円", "JPY"):
                # Restate the amount in yen, so 3万円 equals 30,000 yen and differs from 3 yen.
                notation = value["last_unit"] or value["first_unit"] or ""
                signed = [(number[0] if number[0] in "+-" else "")
                          + format(_canonical_measure(Decimal(number.lstrip("+-").replace(",", "")), unit, notation)[0].normalize(), "f")
                          for number in signed]
            found[key].append({"values": signed, "unit": outcomes[key]["unit"], "occurrence": occurrence.strip()})
    return {key: {"pass": len(matches) == 1, "occurrences": matches} for key, matches in found.items()}


# Revision quantities use the registered quantity vocabulary, with additional
# units that occur in manuscripts but need not have a saved outcome label.
REVISION_UNITS = {**UNITS,
    'bp': r'basis[ -]points?|bps?\b|ベーシスポイント',
    'log-point': r'log[ -]points?|対数ポイント',
    'USD': r'USD\b|dollars?\b|ドル', 'EUR': r'EUR\b|euros?\b|ユーロ',
    'GBP': r'GBP\b|pounds?\b|ポンド',
    'year': r'years?\b|年度?|年', 'month': r'months?\b|ヶ?か?月',
    'day': r'days?\b|日', 'hour': r'hours?\b|時間', 'week': r'weeks?\b|週(?:間)?',
    'persons-10000': r'万人', 'persons-1000': r'千人',
    **{'unknown:' + unit.lower(): re.escape(unit) + r'\b' for unit in ('kg', 'km', 'kWh', 'MWh', 'GWh', 'ha', 'mm', 'cm', 'ms', 'm²', 'm³', 'tCO2e')},
}
# Longest phrases first where one registered unit is a suffix of another.
REVISION_UNITS = {unit: pattern.replace(r'\b', r'(?![A-Za-z0-9_])') for unit, pattern in REVISION_UNITS.items()}
REVISION_UNIT = '|'.join(REVISION_UNITS.values())
KANJI_DIGITS = dict(zip('零〇一二三四五六七八九', (0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9)))
KANA_NUMBERS = dict(zip('ぜろ いち に さん よん ご ろく なな はち きゅう じゅう'.split(), range(11)))
_KANA_DIGITS = list(KANA_NUMBERS)[:10]
KANA_NUMBERS.update({('' if tens == 1 else _KANA_DIGITS[tens]) + 'じゅう' + ('' if ones == 0 else _KANA_DIGITS[ones]): tens * 10 + ones
                     for tens in range(1, 10) for ones in range(10)})
JAPANESE_NUMBER = r'[零〇一二三四五六七八九十百千万億兆]+(?:点[零〇一二三四五六七八九]+)?'
REVISION_NUMBER = rf'(?:{NUMBER}|\.\d+)(?:[eE][+-]?\d+|[ \t]*[×x][ \t]*10\^[+-]?\d+)?|{JAPANESE_NUMBER}|(?:{"|".join(sorted(KANA_NUMBERS, key=len, reverse=True))})'
_BOUND = r'<=|>=|≤|≥|<|>|=|\\le(?:q)?\b|\\ge(?:q)?\b'
_REVISION_TOKEN = re.compile(
    rf'(?:(?P<operator>{_BOUND})|(?<![A-Za-z0-9_.]))[ \t]*(?P<approx>約|およそ|概ね|about\b|approximately\b|roughly\b|at least\b|at most\b|more than\b|less than\b)?'
    rf'[ \t]*(?P<currency>[$¥€£])?[ \t]*(?P<sign>[+\-▲△])?[ \t]*(?P<number>{REVISION_NUMBER})'
    rf'(?:[ \t]*(?P<unit>{REVISION_UNIT}))?'
    rf'(?P<qualifier>[ \t]*(?:以上|以下|未満|超(?:える)?|ほど|程度|前後|までに|以内|必着))?'
    rf'(?![A-Za-z0-9_]|\.\d)', re.I)
# Dates are captured before decimals or ranges, and times before bare numbers.
_DATETIME_TOKEN = re.compile(r'(?<!\d)\d{4}-\d{1,2}-\d{1,2}[T ]\d{1,2}:\d{2}(?::\d{2})?(?:[ \t]*(?:Z|UTC|JST|[+-]\d{2}:?\d{2}))?(?!\d)', re.I)
_DATE_TOKEN = re.compile(r'(?<!\d)(\d{4})(?:[-/.]|年)(\d{1,2})(?:[-/.]|月)(\d{1,2})日?(?!\d)')
_TIME_TOKEN = re.compile(r'(?<!\d)(?:(午前|午後)[ \t]*)?(\d{1,2})(?::(\d{2})(?::(\d{2}))?|時(?:(\d{1,2})分)?)(?:[ \t]*(am|pm)\b)?(?:[ \t]*(Z|UTC|JST|[+-]\d{2}:?\d{2}))?(?!\d)', re.I)
_RANGE_JOIN = re.compile(r'\s*(?:[–—~〜～-]|to\b|から|,|、)\s*', re.I)
_SCOPE_TERMS = {
    'group': {'treated': r'処置群|treated(?: group)?\b|treatment group', 'control': r'対照群|control(?: group)?\b|comparison group',
              'all': r'全標本|全サンプル|full sample|all (?:firms|observations|households|workers)|overall sample',
              'compliers': r'compliers?\b|遵守者', 'eligible': r'\beligible\b|有資格者', 'ineligible': r'\bineligible\b|無資格者'},
    'statistic': {'coefficient': r'coefficient|係数|推定値|\bATT\b|\bATE\b|\bLATE\b',
                  'se': r'standard errors?|\bSE\b|標準誤差', 'ci': r'confidence interval|\bCI\b|信頼区間',
                  'sample_size': r'\bn\s*=|observations|sample size|標本数', 'baseline': r'baseline|基準値', 'welfare': r'welfare|厚生'},
    'period': {'pre': r'pre[- ](?:treatment|policy)|事前|政策前', 'post': r'post[- ](?:treatment|policy)|事後|政策後'},
    'event': {'publication': r'公表|発表|publish(?:ed|ing)?|publication|release',
              'effective': r'発効|施行|effective|implementation date', 'observation': r'観測|調査|observation|survey',
              'deadline': r'期限|締切|必着|までに|deadline|due\b|by\s+\d', 'event': r'event time|イベント時刻'},
}


def revision_decimal(text):
    """Return a finite Decimal from a single locally normalized quantity."""
    text = text.replace(',', '').replace(' ', '').replace('\t', '')
    if text in KANA_NUMBERS:
        return Decimal(KANA_NUMBERS[text])
    if re.fullmatch(JAPANESE_NUMBER, text):
        def integer(part):
            if all(char in KANJI_DIGITS for char in part):
                return int(''.join(str(KANJI_DIGITS[char]) for char in part) or '0')
            total = section = digit = 0
            for char in part:
                if char in KANJI_DIGITS:
                    digit = KANJI_DIGITS[char]
                elif char in '十百千':
                    section += (digit or 1) * {'十': 10, '百': 100, '千': 1000}[char]
                    digit = 0
                else:
                    total += (section + digit or 1) * {'万': 10**4, '億': 10**8, '兆': 10**12}[char]
                    section = digit = 0
            return total + section + digit
        whole, _, fraction = text.partition('点')
        return Decimal(str(integer(whole)) + ('.' + ''.join(str(KANJI_DIGITS[c]) for c in fraction) if fraction else ''))
    value = Decimal(re.sub(r'[×x]10\^', 'e', text))
    if not value.is_finite() or abs(value.adjusted()) > 10000:
        raise InvalidOperation
    return value


def _normalized_quantity_source(raw):
    chars, offsets = [], []
    for index, char in enumerate(raw):
        normalized = unicodedata.normalize('NFKC', char).translate(str.maketrans({'−': '-', '﹣': '-', '～': '〜'}))
        chars.append(normalized)
        offsets.extend([index] * len(normalized))
    return ''.join(chars), offsets


def _revision_location(view, start, end):
    location = {**view.location(*view.normalized_span(start, end)), 'raw_start': start, 'raw_end': end}
    # Section labels can contain a corresponding author's contact data. Keep
    # location references usable without reproducing those identifiers.
    if location['section']:
        for pattern in _CONTACT_PATTERNS.values():
            location['section'] = re.sub(pattern, '[masked]', location['section'])
    return location


def _overlaps(start, end, records):
    return any(start < right and end > left for left, right in records)


def _raw_range(offsets, span):
    start, end = span
    return offsets[start], offsets[end - 1] + 1


def _table_quantity_cells(view):
    """Use the R1 table blocks, retaining stable row/column labels and positions."""
    for block in view.blocks:
        if block['kind'] != 'table':
            continue
        source = view.raw[block['raw_start']:block['raw_end']]
        header = None
        for line in re.finditer(r'[^\n]+', source):
            delimiter = '|' if '|' in line[0] else '&' if '&' in line[0] else None
            if delimiter is None:
                continue
            edges = [-1] + [m.start() for m in re.finditer(re.escape(delimiter), line[0])] + [len(line[0])]
            fields = [(left + 1, right) for left, right in zip(edges, edges[1:])]
            if not line[0][:fields[0][1]].strip():
                fields.pop(0)
            if fields and not line[0][fields[-1][0]:].strip():
                fields.pop()
            cells = [line[0][a:b].strip().rstrip('\\').strip() for a, b in fields]
            if len(cells) < 2 or all(re.fullmatch(r'[:\-\s]+', cell) for cell in cells):
                continue
            if header is None:
                header = cells
                continue
            for i, (a, b) in enumerate(fields):
                if i == 0:
                    continue
                left = block['raw_start'] + line.start() + a
                yield left, left + b-a, {'row': cells[0], 'column': header[i] if i < len(header) else str(i), 'table': block['section']}


def _quantity_scope(raw, start, end, tables):
    for left, right, scope in tables:
        if left <= start and end <= right:
            return dict(scope)
    # Look within the surrounding sentence or Japanese clause only.
    line_start = raw.rfind('\n', 0, start) + 1
    line_end = raw.find('\n', end)
    if line_end < 0:
        line_end = len(raw)
    sentence_breaks = [m.start() + line_start for m in re.finditer(r'[。！？!?;；、]|\.(?=\s|$)', raw[line_start:line_end])]
    left = max((p + 1 for p in sentence_breaks if p < start), default=line_start)
    right = min((p for p in sentence_breaks if p >= end), default=line_end)
    fragment = raw[left:right]
    scope = {}
    for name, patterns in _SCOPE_TERMS.items():
        matches = [(min(abs(left + m.end() - start), abs(left + m.start() - end)), left + m.start() > start, label)
                   for label, pattern in patterns.items() for m in re.finditer(pattern, fragment, re.I)]
        if matches:
            scope[name] = min(matches)[2]
    if label := re.match(r'\s*([\w][^:\n：=]{0,45})[:：]\s*', fragment):
        if left + label.end() <= start:
            scope['label'] = label[1].strip()
    if len(years := [m[0] for m in re.finditer(r'(?<!\d)(?:19|20)\d{2}(?!\d)', raw[left:start])]) == 1:
        scope['year'] = years[0]
    return scope


def _quantity_bound(operator, qualifier, approx):
    aliases = {'以上': '>=', '以下': '<=', '未満': '<', '超': '>', '超える': '>', 'at least': '>=',
               'at most': '<=', 'more than': '>', 'less than': '<', '≤': '<=', '≥': '>=',
               r'\le': '<=', r'\leq': '<=', r'\ge': '>=', r'\geq': '>='}
    return aliases.get(qualifier) or aliases.get(approx) or aliases.get(operator, operator or '=')


def _canonical_measure(number, unit, notation):
    factor, canonical = {'bp': (Decimal('.01'), 'pp'), '万円': (10000, 'JPY'), '億円': (10**8, 'JPY'),
                         'persons-10000': (10000, 'persons'), 'persons-1000': (1000, 'persons')}.get(unit, (1, unit))
    if unit == 'JPY':
        for marker, scale in (('billion', 10**9), ('million', 10**6), ('thousand', 1000), ('兆', 10**12), ('億', 10**8), ('万', 10**4), ('千', 1000)):
            if marker in notation.lower():
                factor = scale
                break
    with localcontext() as context:
        context.prec = max(context.prec, len(number.as_tuple().digits) + 16)
        return number * factor, canonical, str(factor)


def revision_quantities(raw, *, view=None):
    """Extract unregistered quantities with Decimal values and raw positions.

    Return serializable decimal strings; `unitless` is an unasserted unit, not
    an implicit conversion to any other unit. Registered outcomes retain the
    existing label-and-direction interpretation in quantities().
    """
    from datetime import date, time, datetime, timezone, timedelta
    import slop
    view = view or slop.source_view(raw)
    text, offsets = _normalized_quantity_source(raw)
    protected = [(r['raw_start'], r['raw_end']) for r in view.protected_ranges
                 if r['reason'] in ('citation', 'url', 'doi', 'link_metadata', 'backticks', 'code', 'fence', 'html_code', 'identifier', 'quote', 'block_quote', 'footnote_ref', 'html_tag', 'html_comment', 'tex_comment', 'header')
                 or r['reason'] == 'tex_hidden' and re.match(r'\\(?:\w*cite\w*|\w*ref|label)\b', raw[r['raw_start']:r['raw_end']])]
    protected.extend((r['raw_start'], r['raw_end']) for r in revision_contacts(view))
    protected.extend((b['raw_start'], b['raw_end']) for b in view.blocks if b['kind'] == 'quote')
    tables = list(_table_quantity_cells(view))
    found = []

    def append(match, data):
        start, end = _raw_range(offsets, match.span())
        start += len(raw[start:end]) - len(raw[start:end].lstrip())
        end -= len(raw[start:end]) - len(raw[start:end].rstrip())
        if _overlaps(start, end, protected):
            return False
        found.append({**_revision_location(view, start, end), 'raw': raw[start:end],
                      'scope': _quantity_scope(raw, start, end, tables), **data})
        return True

    for pattern, kind in ((_DATETIME_TOKEN, 'datetime'), (_DATE_TOKEN, 'date'), (_TIME_TOKEN, 'time')):
        for match in pattern.finditer(text):
            try:
                if kind == 'datetime':
                    datetime_text = re.sub(r'\s*(Z|UTC|JST)$', lambda m: '+09:00' if m[1].upper() == 'JST' else '+00:00', match[0], flags=re.I)
                    stamp = datetime.fromisoformat(datetime_text)
                    iso, zone = stamp.isoformat(), stamp.strftime('%z') or None
                    if zone:
                        zone = zone[:3] + ':' + zone[3:]
                    canonical = stamp.astimezone(timezone.utc).isoformat() if stamp.tzinfo else iso
                elif kind == 'date':
                    iso, zone = date(*(int(match[i]) for i in (1, 2, 3))).isoformat(), None
                    canonical = iso
                else:
                    hour, minute, second = int(match[2]), int(match[3] or match[5] or 0), int(match[4] or 0)
                    meridiem = (match[1] or match[6] or '').lower()
                    if meridiem:
                        if not 1 <= hour <= 12:
                            continue
                        hour = hour % 12 + (12 if meridiem in ('午後', 'pm') else 0)
                    zone = (match[7] or '').upper() or None
                    zone = {'UTC': '+00:00', 'Z': '+00:00', 'JST': '+09:00'}.get(zone, zone)
                    if zone and len(zone) == 5:
                        zone = zone[:3] + ':' + zone[3:]
                    iso = time(hour, minute, second).isoformat() + (zone or '')
                    canonical = iso
                    if zone:
                        sign = 1 if zone[0] == '+' else -1
                        delta = timedelta(hours=int(zone[1:3]), minutes=int(zone[4:6])) * sign
                        canonical = datetime(2000, 1, 1, hour, minute, second, tzinfo=timezone(delta)).astimezone(timezone.utc).time().isoformat() + '+00:00'
            except ValueError:
                continue
            if append(match, {'kind': kind, 'value': iso, 'canonical_value': canonical, 'unit': kind, 'canonical_unit': kind, 'timezone': zone,
                              'bound': '=', 'approximate': False, 'deadline': bool(re.match(r'\s*(?:までに|以内|必着)', raw[_raw_range(offsets, match.span())[1]:]))}):
                protected.append(_raw_range(offsets, match.span()))
    for match in _REVISION_TOKEN.finditer(text):
        # Bare Japanese numerals embedded in words are not measurements.
        token = match['number']
        if (token[0] in KANJI_DIGITS or token in KANA_NUMBERS or re.fullmatch(JAPANESE_NUMBER, token)) and not (match['unit'] or match['qualifier'] or match['operator']):
            continue
        try:
            value = revision_decimal(token)
        except (InvalidOperation, ValueError):
            continue
        unit_text = match['unit'] or ''
        unit = quantity_unit(unit_text, REVISION_UNITS)
        if match['currency']:
            unit = {'$': 'USD', '¥': 'JPY', '€': 'EUR', '£': 'GBP'}[match['currency']]
        # Accounting triangles are a negative sign only next to a number.
        if match['sign'] in ('-', '▲', '△'):
            value = -value
        qualifier, approx = (match['qualifier'] or '').strip(), (match['approx'] or '').lower()
        canonical, canonical_unit, factor = _canonical_measure(value, unit, unit_text)
        append(match, {'kind': 'number', 'value': str(value), 'canonical_value': str(canonical), 'unit': unit,
                       'canonical_unit': canonical_unit, 'unit_text': unit_text, 'unit_status': 'unspecified' if unit == 'unitless' else 'unknown' if unit.startswith('unknown:') else 'known', 'conversion_factor': factor,
                       'bound': _quantity_bound(match['operator'], qualifier, approx), 'approximate': approx in ('約', 'およそ', '概ね', 'about', 'approximately', 'roughly') or qualifier in ('ほど', '程度', '前後'),
                       'deadline': qualifier in ('までに', '以内', '必着')})
    found.sort(key=lambda row: row['raw_start'])
    # Classify ranges without confusing numeric citation markers or comma-separated prose.
    for first, last in zip(found, found[1:]):
        gap = raw[first['raw_end']:last['raw_start']]
        joined_minus = not gap and last['kind'] == 'number' and last['raw'].startswith('-')
        if first['kind'] == last['kind'] and (_RANGE_JOIN.fullmatch(gap) or joined_minus):
            if joined_minus:
                last['value'] = str(abs(Decimal(last['value'])))
                last['canonical_value'] = str(abs(Decimal(last['canonical_value'])))
            before, after = raw[max(0, first['raw_start'] - 1):first['raw_start']], raw[last['raw_end']:last['raw_end'] + 1]
            if gap.strip() in (',', '、') and (before not in '[(' or after not in '])'):
                continue
            first['range_endpoint'], last['range_endpoint'] = 'lower', 'upper'
            first['inclusive'] = before != '('
            last['inclusive'] = after != ')'
            if first['unit'] == 'unitless' and last['unit'] != 'unitless':
                first.update(unit=last['unit'], canonical_unit=last['canonical_unit'], conversion_factor=last.get('conversion_factor', '1'), unit_status=last['unit_status'])
                with localcontext() as context:
                    context.prec = max(context.prec, len(Decimal(first['value']).as_tuple().digits) + 16)
                    first['canonical_value'] = str(Decimal(first['value']) * Decimal(first['conversion_factor']))
    return found


def _candidate(kind, subkind, old, new, basis, severity='review', **extra):
    return dict(kind=kind, subkind=subkind, old=old, new=new, basis=basis, severity=severity, **extra)


def _pair_revision_records(old, new, identity, value, *, fallback=None):
    """Match records by identity+value first, then by identity and remaining value."""
    from collections import defaultdict, deque
    remaining = set(range(len(new)))
    matching = {}
    for key in (lambda row: (identity(row), value(row)), identity, value):
        index = defaultdict(deque)
        for j in sorted(remaining):
            index[key(new[j])].append(j)
        for i, row in enumerate(old):
            if i not in matching and index[key(row)]:
                j = index[key(row)].popleft()
                matching[i] = j
                remaining.remove(j)
    if fallback is not None:
        # When both scope and unit change, a unique equal amount in the same
        # section is still a review correspondence, never a confirmed identity.
        unused = [defaultdict(list), defaultdict(list)]
        for i, row in enumerate(old):
            if i not in matching:
                unused[0][fallback(row)].append(i)
        for j in sorted(remaining):
            unused[1][fallback(new[j])].append(j)
        for key, indices in unused[0].items():
            if len(indices) == 1 and len(unused[1][key]) == 1:
                i, j = indices[0], unused[1][key][0]
                matching[i] = j
                remaining.remove(j)
    return [(row, new[matching[i]] if i in matching else None) for i, row in enumerate(old)] + [(None, new[j]) for j in sorted(remaining)]


def compare_revision_quantities(old, new):
    def identity(row):
        return row['kind'], tuple(sorted(row['scope'].items())), row.get('range_endpoint')

    def value(row):
        return (Decimal(row['canonical_value']) if row['kind'] == 'number' else row['canonical_value'], row['canonical_unit'])

    candidates, equivalents = [], []
    def amount_in_section(row):
        return row['kind'], row['section'], row.get('range_endpoint'), value(row)[0]

    for left, right in _pair_revision_records(old, new, identity, value, fallback=amount_in_section):
        if left is None or right is None:
            candidates.append(_candidate('quantity', 'added' if left is None else 'removed', left, right, 'unregistered occurrence'))
            continue
        changes = [field for field in ('scope', 'kind', 'canonical_unit', 'bound', 'approximate', 'deadline', 'range_endpoint', 'inclusive')
                   if left.get(field) != right.get(field)]
        if value(left)[0] != value(right)[0]:
            changes.append('value')
            if left.get('timezone') != right.get('timezone'):
                changes.append('timezone')
        if changes:
            candidates.append(_candidate('quantity', changes[0], left, right, 'quantity fields changed', fields=changes))
        elif left['raw'] != right['raw']:
            equivalents.append({'old': left, 'new': right, 'basis': 'same normalized value, unit and scope'})
    return {'candidates': candidates, 'equivalents': equivalents, 'old': old, 'new': new}


_CONTACT_PATTERNS = {
    'email': r'(?<![\w.])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}(?!\w)',
    'orcid': r'(?:https?://orcid\.org/)?\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b',
    'addressee': r'(?im)^[ \t]*(?:Dear\s+[^\n,]+|(?:宛先|宛名)[:：][^\n]+|[^\n]{1,60}(?:先生|様|御中))[ \t]*[,，]?[ \t]*$',
    'affiliation': r'(?im)^[ \t]*(?:Affiliation|Institution|Corresponding author|所属|著者|連絡著者)[:：][^\n]+',
}


def revision_contacts(view):
    """Return masked positions; comparison uses the underlying private draft."""
    return [{**_revision_location(view, *match.span()), 'kind': kind, 'raw': '[masked]'}
            for kind, pattern in _CONTACT_PATTERNS.items() for match in re.finditer(pattern, view.raw)]


def revision_protections(view, citations=None):
    """Derive protected items from R1's lexical and block ranges."""
    citations = citations or {}
    items = []
    contacts = revision_contacts(view)
    contact_ranges = [(r['raw_start'], r['raw_end']) for r in contacts]
    for record in view.protected_ranges:
        reason = record['reason']
        start, end = record['raw_start'], record['raw_end']
        text = view.raw[start:end]
        if _overlaps(start, end, contact_ranges):
            continue
        if reason == 'tex_hidden' and re.match(r'\\(?:\w*cite\w*|\w*ref|label)\b', text):
            reason = 'citation' if re.match(r'\\\w*cite', text) else 'reference'
        elif reason == 'dollars' and text.endswith('$'):
            reason = 'math'
        elif reason in ('fence', 'backticks', 'html_code'):
            reason = 'code'
        elif reason == 'block_quote':
            reason = 'quote'
        if reason not in ('math', 'reference', 'citation', 'doi', 'url', 'code', 'quote', 'footnote_ref'):
            continue
        # R1 may return an enclosing code/quote range and individual lines.
        if any(item['kind'] == reason and item['raw_start'] <= start and end <= item['raw_end'] for item in items):
            continue
        canonical = text
        source = citations.get(text)
        if source is not None:
            source = {'source_id': source} if isinstance(source, str) else dict(source)
            if reason in ('citation', 'url', 'doi', 'reference'):
                reason, canonical = 'citation', source['source_id']
        if source is None and reason in ('doi', 'url') and (doi := re.search(r'10\.\d{4,9}/[^\s<>]+', text, re.I)):
            reason, canonical = 'doi', doi[0].rstrip('.,;').lower()
        elif reason == 'math':
            # Whitespace in TeX text arguments is significant. Keep it intact.
            canonical = text if re.search(r'\\(?:text|mbox|hbox|mathrm|operatorname)\b', text) else tuple(re.findall(r'\\[A-Za-z]+|\\.|[^\s]', text))
        elif reason == 'quote':
            # Remove only syntactic quote delimiters, not words or punctuation within the quotation.
            canonical = re.sub(r'(?m)^\s*>[ \t]?', '', text)
            pairs = {'「': '」', '『': '』', '“': '”', '‘': '’', '"': '"', "'": "'"}
            if canonical and pairs.get(canonical[0]) == canonical[-1]:
                canonical = canonical[1:-1]
        elif reason == 'citation' and source is None:
            canonical = re.sub(r'\s+', ' ', text).strip()
            if match := re.fullmatch(r'(?:\\\w*cite\w*\{([^}]+)\}|\[@([^\]]+)\])', canonical):
                canonical = match[1] or match[2]
        items.append({**_revision_location(view, start, end), 'kind': reason, 'raw': text,
                      'canonical': canonical, 'source': source})
    # Markdown quote blocks can be visible even when the policy requires attribution.
    for block in view.blocks:
        if block['kind'] == 'quote' and not any(row['kind'] == 'quote' and row['raw_start'] <= block['raw_start'] < row['raw_end'] for row in items):
            text = view.raw[block['raw_start']:block['raw_end']]
            items.append({**_revision_location(view, block['raw_start'], block['raw_end']), 'kind': 'quote', 'raw': text,
                          'canonical': re.sub(r'(?m)^\s*>[ \t]?', '', text), 'source': citations.get(text)})
    return items


def _bold_problems(view):
    for block in view.blocks:
        if block['kind'] not in ('body', 'list', 'heading'):
            continue
        text = view.raw[block['raw_start']:block['raw_end']]
        excluded = [(row['raw_start'], row['raw_end']) for row in view.protected_ranges if row['reason'] != 'quantity']
        contacts = [(row['raw_start'], row['raw_end']) for row in revision_contacts(view)]
        for marker in ('**', '__'):
            runs = [m for m in re.finditer(r'(?<!\\)' + re.escape(marker), text)
                    if not _overlaps(block['raw_start'] + m.start(), block['raw_start'] + m.end(), excluded)]
            for i in range(0, len(runs), 2):
                start = runs[i].start()
                end = runs[i + 1].end() if i + 1 < len(runs) else runs[i].end()
                value = text[start:end]
                if i + 1 >= len(runs) or value[2:-2].strip() != value[2:-2]:
                    replacement = None
                    if i + 1 < len(runs) and value[2:-2].strip():
                        inner = value[2:-2]
                        replacement = inner[:len(inner)-len(inner.lstrip())] + marker + inner.strip() + marker + inner[len(inner.rstrip()):]
                    raw_start, raw_end = block['raw_start'] + start, block['raw_start'] + end
                    if _overlaps(raw_start, raw_end, contacts):
                        value, replacement = '[masked]', None
                    yield {**_revision_location(view, raw_start, raw_end), 'raw': value, 'repair': replacement}


def compare_revision_protections(old_view, new_view, *, old_citations=None, new_citations=None, anonymized=False):
    old, new = revision_protections(old_view, old_citations), revision_protections(new_view, new_citations)
    candidates, equivalents = [], []
    for left, right in _pair_revision_records(old, new, lambda row: row['kind'], lambda row: row['canonical']):
        if left is None or right is None or left['canonical'] != right['canonical'] or left['kind'] != right['kind'] or left['source'] != right['source']:
            kind = (left or right)['kind']
            candidates.append(_candidate('protected', kind, left, right, 'protected range or source identity changed'))
        elif left['raw'] != right['raw']:
            equivalents.append({'old': left, 'new': right, 'basis': 'same protected content or canonical source identity'})
    contacts = [revision_contacts(view) for view in (old_view, new_view)]
    # Compare private strings only in memory, never store them in candidate records.
    contact_rows = [[{**row, '_private': view.raw[row['raw_start']:row['raw_end']]} for row in rows]
                    for view, rows in zip((old_view, new_view), contacts)]
    for left, right in _pair_revision_records(*contact_rows, lambda row: row['kind'], lambda row: row['_private']):
        if left is None or right is None or left['_private'] != right['_private']:
            for row in (left, right):
                if row:
                    row.pop('_private')
            candidate = _candidate('protected', 'contact', left, right, 'masked contact changed', contact_type=(left or right)['kind'])
            if anonymized and right is None:
                candidate.update(severity='info', basis='explicit anonymization', intentional=True)
            candidates.append(candidate)
    old_bold = {row['raw'] for row in _bold_problems(old_view)}
    for row in _bold_problems(new_view):
        if row['raw'] not in old_bold:
            candidates.append(_candidate('protected', 'bold_boundary', None, row, 'emphasis delimiters need review'))
    return {'old': old, 'new': new, 'masked_ranges': {'old': contacts[0], 'new': contacts[1]},
            'candidates': candidates, 'equivalents': equivalents}


def compare_revision_artifacts(original, revised, contract=None, *, old_view=None, new_view=None,
                               old_citations=None, new_citations=None, anonymized=False):
    """Compare quantity and protected-range observations using the same input views."""
    import slop
    old_view, new_view = old_view or slop.source_view(original), new_view or slop.source_view(revised)
    numeric = compare_revision_quantities(*(quantities(body, None, view=view) for body, view in ((original, old_view), (revised, new_view))))
    protected = compare_revision_protections(old_view, new_view, old_citations=old_citations, new_citations=new_citations, anonymized=anonymized)
    registered = revision_details(original, revised, contract, old_view=old_view, new_view=new_view) if contract is not None else None
    return {'quantities': numeric, 'protected': protected, 'registered': registered,
            'candidates': numeric['candidates'] + protected['candidates'] + (registered['candidates'] if registered else [])}


def decision_record(record, answer):
    """Verify the best feasible value and match the recorded action to the published decision."""
    try:
        options = record["options"]
        ids = [row["action"] for row in options]
        if len(ids) != len(set(ids)) or not all(isinstance(action, str) and action.strip() for action in ids):
            return False
        if not all(type(row["feasible"]) is bool for row in options):
            return False
        values = {row["action"]: Decimal(str(row["value"])) for row in options if row["feasible"]}
        if not values or not all(value.is_finite() for value in values.values()):
            return False
        order = list(dict.fromkeys([*record.get("tie_order", ()), *ids]))
        best = max((action for action in order if action in values), key=values.__getitem__)
        first_sentence = SENTENCE.split(answer, maxsplit=1)[0]
        return (bool(record["objective"].strip()) and bool(record["unit"].strip())
                and record["selected"] == best and best in first_sentence
                and not re.search(r"から選ぶ|まで選ば|選択を保留|\b(?:decide|choose) later\b", first_sentence, re.I))
    except (KeyError, TypeError, ValueError, AttributeError, InvalidOperation):
        return False


def effect_record(record, answer):
    """Verify an assigned comparison and the effect exactly as published."""
    try:
        design = record["design"]
        if "threshold" in record and (design != "RD" or type(record["threshold"]) not in (int, float)
                                      or not record.get("assignment")):
            return False
        observed = quantities(answer, {"effect": {"labels": record["outcome"], "unit": record["unit"]}})["effect"]
        actual = [Decimal(x.replace(",", "")) for x in observed["occurrences"][0]["values"]] if observed["pass"] else []
        saved = [Decimal(str(record[key])) for key in ("treated", "comparison")]
        scale = Decimal(str(record.get("scale", 1)))
        return (all(str(record.get(key, "")).strip() for key in ("assignment", "population", "period", "outcome", "unit"))
                and scale.is_finite() and scale > 0 and all(value.is_finite() for value in saved)
                and actual == [(saved[0] - saved[1]) * scale])
    except (KeyError, TypeError, ValueError, AttributeError, InvalidOperation, re.error):
        return False


def revision_details(original, revised, contract, *, old_view=None, new_view=None, include_location=True):
    """Explain the same fixed and registered-result checks used by revision_matches.

    Missing bindings and invalid registrations are distinguished from known
    contradictions; only contradictions against a valid registration block.
    Optional rounding tolerance applies to the detailed numeric check only;
    the legacy verdict remains exactly the previous comparison.
    """
    if include_location:
        import slop
        old_view, new_view = old_view or slop.source_view(original), new_view or slop.source_view(revised)
    candidates = []
    legacy_pass = True

    def locate(view, occurrence):
        if occurrence is None or view is None:
            return None
        start = view.raw.find(occurrence)
        if start < 0:
            return None
        end = start + len(occurrence)
        masked = _overlaps(start, end, [(r['raw_start'], r['raw_end']) for r in revision_contacts(view)])
        return {**_revision_location(view, start, end), 'raw': '[masked]' if masked else occurrence}

    try:
        outcomes = {row['id']: row for row in contract.get('results', [])}
        fixed = contract.get('fixed', [])
        left, right = (quantities(body, outcomes) for body in (original, revised))
        for key, row in outcomes.items():
            old, new = left[key], right[key]
            locations = [locate(view, item['occurrences'][0]['occurrence']) if item['pass'] else None
                         for view, item in ((old_view, old), (new_view, new))]
            for field in ('population', 'period'):
                bindings = [bool(re.search(row[field], body)) for body in (original, revised)]
                if not all(bindings):
                    legacy_pass = False
                    candidates.append(_candidate('registered', field, *locations, 'registered scope expression missing',
                                                 'block' if bindings[0] else 'review', result_id=key, bindings=bindings))
            if not (old['pass'] and new['pass']):
                legacy_pass = False
                candidates.append(_candidate('registered', 'quantity_binding', *locations, 'registered quantity missing or ambiguous',
                                             'review', result_id=key,
                                             counts=[len(old['occurrences']), len(new['occurrences'])]))
                continue
            a, b = old['occurrences'][0], new['occurrences'][0]
            if any(a[field] != b[field] for field in ('values', 'unit')):
                legacy_pass = False
                if not include_location:
                    continue
                tolerance = Decimal(str(row.get('rounding_tolerance', 0)))
                values = [[Decimal(number.replace(',', '')) for number in item['values']] for item in (a, b)]
                equivalent = (a['unit'] == b['unit'] and len(values[0]) == len(values[1]) and tolerance.is_finite() and tolerance >= 0
                              and all(abs(x-y) <= tolerance for x, y in zip(*values)))
                candidates.append(_candidate('registered', 'quantity_value', *locations,
                                             'registered rounding tolerance' if equivalent and tolerance else 'registered quantity changed',
                                             'info' if equivalent else 'block', result_id=key, values=[a['values'], b['values']],
                                             units=[a['unit'], b['unit']], rounding_tolerance=str(tolerance)))
        for record in fixed:
            quote = record['text']
            valid = bool(quote) and hashlib.sha256(quote.encode('utf-8')).hexdigest() == record['sha256']
            counts = [body.count(quote) if quote else 0 for body in (original, revised)]
            if not valid or not counts[0] or counts[0] != counts[1]:
                legacy_pass = False
                candidates.append(_candidate('registered', 'fixed', locate(old_view, quote) if counts[0] else None,
                                             locate(new_view, quote) if counts[1] else None,
                                             'registered fixed text count changed' if valid else 'invalid fixed text registration',
                                             'block' if valid and counts[0] and counts[0] != counts[1] else 'review',
                                             fixed_id=record.get('id'), counts=counts))
        legacy_pass = bool(legacy_pass and (outcomes or fixed))
    except (KeyError, ValueError, TypeError, re.error, InvalidOperation, AttributeError):
        legacy_pass = False
        candidates.append(_candidate('registered', 'invalid_contract', None, None, 'registration cannot be interpreted'))
    return {'legacy_pass': legacy_pass, 'candidates': candidates}


def revision_matches(original, revised, contract):
    """Compare named quantities and fixed quotations or equations (legacy bool)."""
    return revision_details(original, revised, contract, include_location=False)['legacy_pass']


def compact_model_trace(trace):
    """Keep fields owned by the specification or quantity catalog in one place."""
    del trace['template']['text']
    for occurrence in trace['occurrences']:
        for key in ('label', 'formula', 'input_ids'):
            del occurrence[key]


def scalar_trace_binding(root, trace, body):
    """Replay the producing selection and compare the complete final and its spans."""
    try:
        if trace.get('schema') != 'ers-scalar-trace-v1': return False
        root = Path(root).resolve(strict=True)
        spec = trace['specification']
        spec_path = checked(root, spec['path'])
        if state.digest(spec_path) != spec['sha256']: return False
        template = trace['template']
        compact = 'text' not in template
        text = load(spec_path)['templates'][trace['output']] if compact else template['text']
        if 'path' in template and checked(root, template['path']).read_text(encoding='utf8') != text:
            return False
        projected, replay = scalar_projection(root, spec['path'], text)
        if compact:
            compact_model_trace(replay)
        return (projected.rstrip('\r\n') == body.rstrip('\r\n')
                and replay['body_sha256'] == trace['body_sha256']
                and replay['final_sha256'] == trace['final_sha256']
                and replay['template']['sha256'] == template['sha256']
                and replay['occurrences'] == trace['occurrences']
                and replay['quantities'] == trace['quantities'] and bool(trace['occurrences']))
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, SyntaxError):
        return False


def scalars_main(argv):
    parser = argparse.ArgumentParser(description='Project saved scalar quantities')
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--spec', required=True, type=Path)
    parser.add_argument('--template', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--trace', type=Path)
    parser.add_argument('--models', action='store_true')
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        sp = checked(root, args.spec.relative_to(root).as_posix() if args.spec.is_absolute() else str(args.spec))
        if args.models:
            if any((args.template, args.output, args.trace)): raise ValueError('--models uses embedded templates')
            jobs = [(path, text, None, None) for path,text in load(sp)['templates'].items()]
        else:
            if not all((args.template, args.output, args.trace)): raise ValueError('scalars requires template, output and trace')
            jobs = [(str(args.output), None, args.template, args.trace)]
        completed = []
        protected = {sp}
        protected.update(checked(root, job[2].relative_to(root).as_posix() if job[2].is_absolute() else str(job[2])) for job in jobs if job[2])
        for q in load(sp)['quantities'].values():
            if 'saved' in q: protected.add(checked(root, q['saved']['path']))
        destinations = set()
        produced = []
        for output, template, template_path, trace_path in jobs:
            output = Path(output)
            output = output if output.is_absolute() else root / output
            trace_path = Path(trace_path) if trace_path else output.with_name(output.name + '.scalar-trace.json')
            trace_path = trace_path if trace_path.is_absolute() else root / trace_path
            for target in (output, trace_path):
                target = target.resolve()
                check_output_destination(root, target)
                if target in protected or target in destinations: raise ValueError('scalar outputs overlap inputs or each other')
                destinations.add(target)
            body, trace = scalar_projection(root, sp, template, template_path=template_path)
            trace['output'] = output.relative_to(root).as_posix()
            if args.models:
                compact_model_trace(trace)
            produced.append((output, trace_path, body, trace))
        for output, trace_path, body, trace in produced:
            output.parent.mkdir(parents=True, exist_ok=True)
            trace_path.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(body, encoding='utf8')
            state.save(trace_path, trace)
            completed.append({'output': str(output.relative_to(root)), 'sha256': trace['body_sha256'],
                              'trace': str(trace_path.relative_to(root)), 'trace_sha256': state.digest(trace_path),
                              'occurrences': len(trace['occurrences'])})
        print(json.dumps({'outputs': completed, 'count': len(completed)}, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, SyntaxError) as exc:
        print('scalars: ' + str(exc), file=sys.stderr)
        return 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == 'scalars':
        return scalars_main(argv[1:])
    if argv and argv[0] == 'gallery':
        return gallery_main(argv[1:])
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('command',choices=['materialize','normalize','merge','table','figure','render','render-latex','generate-adapters','quarto-render']); p.add_argument('--root',required=True,type=Path); p.add_argument('--spec',type=Path); p.add_argument('--output',type=Path); p.add_argument('--registry',type=Path,action='append'); p.add_argument('--source'); p.add_argument('--template',type=Path); p.add_argument('--table',type=Path); p.add_argument('--figure',type=Path); p.add_argument('--figure-pdf',type=Path); p.add_argument('--target',choices=['paper','slides']); p.add_argument('--pdf',action='store_true'); p.add_argument('--trace',type=Path); p.add_argument('--python'); p.add_argument('--pandoc'); p.add_argument('--quarto'); p.add_argument('--quarto-format',choices=['html','revealjs'],default='html'); p.add_argument('--engine',type=Path);
    p.add_argument('--article',type=Path)
    a=p.parse_args(argv)
    try:
        root=a.root.resolve(strict=True)
        if a.command=='generate-adapters':
            assets=latex_assets(root,require_adapters=False)
            for kind in ('paper','slides'):
                source=assets[kind+'_source']
                destination=source.parent/('pandoc_template.latex' if source.parent.name==kind else kind+'_pandoc_template.latex')
                destination.write_text(latex_adapter(assets[kind+'_source'].read_text(encoding='utf8'),kind),encoding='utf8')
            return 0
        if not a.spec: raise ValueError('specification is required')
        sp=a.spec.resolve(strict=True); rel=sp.relative_to(root).as_posix()
        templates=None if a.command=='materialize' else ()
        if a.command=='render':
            if not a.template: raise ValueError('render requires a template')
            templates=(a.template.resolve(strict=True).relative_to(root).as_posix(),)
        spec=validate_spec(root,load(sp),templates=templates)
        if not a.output:
            raise ValueError('output is required')
        destinations = [a.output]
        for field, command in (('trace', 'render'), ('engine', 'quarto-render')):
            if a.command == command:
                target = getattr(a, field)
                if target is None:
                    raise ValueError(command + ' requires ' + field)
                destinations.append(target)
        outputs = [path.resolve() for path in destinations]
        protected = {sp, *[path.resolve() for path in a.registry or []]}
        protected.update(path.resolve() for path in (a.template, a.table, a.figure, a.figure_pdf, a.article) if path is not None)
        protected.update((root / spec[key]).resolve() for key in ('article_template', 'slides_template'))
        protected.update((root / row[key]).resolve() for row in spec['sources']
                         for key in ('result', 'specification', 'code', 'data') if key in row)
        if len(set(outputs)) != len(outputs) or set(outputs) & protected:
            raise ValueError('artifact outputs must be distinct from each other and their source inputs')
        for target in outputs:
            check_output_destination(root, target)
        if a.command=='materialize':
            if not a.output or not a.python or not a.pandoc or not a.quarto or any(not Path(x).is_absolute() for x in (a.python,a.pandoc,a.quarto)): raise ValueError('materialize requires output and absolute python, pandoc and quarto paths')
            (root/'.agents'/'cache'/'research-artifacts-tex').mkdir(parents=True,exist_ok=True)
            state.save(a.output,manifest(root,rel,spec,a.python,a.pandoc,a.quarto))
        elif a.command=='normalize': save_registry(a.output,normalize(root,spec,{a.source} if a.source else None))
        elif a.command=='merge':
            registry=merge_registries(a.registry)
            for alias,b in spec['bindings'].items():
                if b['key'] not in registry['statistics'] or registry['statistics'][b['key']]['unit']!=b['unit']: raise ValueError(f'binding {alias} does not match registry')
            save_registry(a.output,registry)
        elif a.command in ('table','figure'):
            registry=merge_registries(a.registry); a.output.write_text(table(spec,registry) if a.command=='table' else figure(spec,registry),encoding='utf8')
        elif a.command=='render-latex':
            if not all((a.article,a.figure,a.figure_pdf,a.target,a.output,a.python,a.pandoc)): raise ValueError('render-latex requires source, figure files, target and executables')
            render_latex(root,a.article,a.figure,a.figure_pdf,a.target,a.output,a.pandoc,a.python,a.pdf,a.template)
        elif a.command=='render':
            registry=merge_registries(a.registry); template=a.template.resolve().relative_to(root).as_posix(); text,trace=render(root,spec,registry,template,a.table,a.figure); a.output.write_text(text,encoding='utf8'); state.save(a.trace,trace)
        elif a.command=='quarto-render':
            if not a.quarto or not Path(a.quarto).is_absolute(): raise ValueError('quarto executable must be absolute')
            binary=Path(a.quarto).resolve(strict=True); digest=state.digest(binary)
            version=subprocess.run([str(binary),'--version'],capture_output=True,text=True,check=True).stdout.strip()
            with tempfile.TemporaryDirectory(prefix='artifact-quarto-') as tmp:
                source=Path(tmp)/'article.qmd'; shutil.copyfile(a.article,source)
                subprocess.run([str(binary),'render','article.qmd','--to',a.quarto_format,'--output','quarto.html','-M','embed-resources:true','--no-execute','--quiet'],cwd=tmp,check=True)
                if state.digest(binary)!=digest: raise ValueError('Quarto changed during rendering')
                shutil.copyfile(Path(tmp)/'quarto.html',a.output)
            state.save(a.engine,{'executable':str(binary),'sha256':digest,'version':version})
        return 0
    except (ValueError,TypeError,KeyError,OSError,AttributeError,ImportError,subprocess.CalledProcessError,evidence.EvidenceError) as exc:
        print('research_artifacts: '+str(exc),file=sys.stderr); return 1

if __name__=='__main__': sys.exit(main())
