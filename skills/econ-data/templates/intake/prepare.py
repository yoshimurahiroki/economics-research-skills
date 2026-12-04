"""Prepare provider tables and record the analysis quantities they support."""

from collections import Counter
from decimal import Decimal
from difflib import SequenceMatcher
import json
import math
from pathlib import Path
import re
import unicodedata

import numpy as np
import pandas as pd

from data_audit import checked_merge, key_issues, sha256
from research_data import construction_sample, extract_table, require, transform_table, write_frame, write_json


def contract_columns(frame, expected):
    require(list(frame) == list(expected), 'Source columns differ from the adopted schema')
    return frame


def read_text_csv(path, options, expected):
    parsed = pd.read_csv(path, dtype='string', keep_default_na=False, **dict(options))
    require(isinstance(parsed.index, pd.RangeIndex), 'CSV row width differs from its header')
    return contract_columns(parsed, expected)


def read_workbook(path, *, sheet, bounds, expected, skip_rows=(), formula='cached'):
    from openpyxl import load_workbook
    from openpyxl.utils.cell import range_boundaries

    require(formula in ('cached', 'expression'), 'Select cached or expression cells')
    min_col, first, max_col, last = range_boundaries(bounds)
    require(all((min_col, first, max_col, last)), 'Workbook range requires fixed row and column bounds')
    require(set(skip_rows) <= set(range(first + 1, last + 1)), 'Excluded workbook rows must follow its header')
    workbook = load_workbook(path, read_only=True, data_only=formula == 'cached')
    try:
        cells = workbook[sheet].iter_rows(min_row=first, max_row=last, min_col=min_col, max_col=max_col, values_only=True)
        header = list(next(cells))
        rows = [values for row, values in enumerate(cells, first + 1) if row not in skip_rows]
    finally:
        workbook.close()
    return contract_columns(pd.DataFrame(rows, columns=header), expected)


def parse_number(token, *, decimal='.', thousands=None, suffix='', factor='1', integer=False,
                 lower=None, upper=None):
    require(decimal in ('.', ',') and (thousands is None or thousands != decimal),
            'Choose distinct decimal and grouping marks')
    text = str(token).strip()
    negative = text.startswith('(') and text.endswith(')')
    body = text[1:-1].strip() if negative else text
    require(body.endswith(suffix), 'Quantity suffix differs from its definition')
    body = body.removesuffix(suffix).strip()
    digits = r'[0-9]+'
    if thousands:
        digits = r'(?:[0-9]+|[0-9]{1,3}(?:' + re.escape(thousands) + r'[0-9]{3})+)'
    sign = '' if negative else '[+-]?'
    require(bool(re.fullmatch(sign + digits + '(?:' + re.escape(decimal) + r'[0-9]+)?', body)),
            'Quantity token does not match its number format')
    if thousands:
        body = body.replace(thousands, '')
    value = Decimal(body.replace(decimal, '.')) * Decimal(factor) * (-1 if negative else 1)
    require(value.is_finite() and (lower is None or value >= Decimal(str(lower)))
            and (upper is None or value <= Decimal(str(upper))), 'Quantity is outside its declared range')
    if integer:
        require(value == value.to_integral_value(), 'Integer columns require whole numbers')
        return int(value)
    result = float(value)
    require(math.isfinite(result), 'Quantity exceeds float range')
    return result


def numeric_tokens(tokens, missing, **formatting):
    """Keep the original tokens and record the outcome of each parse."""
    rows = []
    for raw in tokens:
        token = '' if pd.isna(raw) else str(raw).strip()
        value, status = None, missing.get(token)
        if status is None:
            try:
                value, status = parse_number(token, **formatting), 'observed'
            except ValueError:
                status = 'parse_failure'
        rows.append({'raw': None if pd.isna(raw) else str(raw), 'value': value, 'status': status})
    return rows


def append_sources(releases, *, key, group, value):
    """Append harmonized releases and retain the most recent declared revision."""
    provenance = {'source_file', 'source_year', 'source_version', 'revision'}
    frames = []
    for frame, release in releases:
        columns = release['columns']
        contract_columns(frame, columns)
        require(len(set(columns.values())) == len(columns) and not set(columns.values()) & provenance,
                'Source columns must map to distinct analysis fields')
        prepared = frame.rename(columns=columns).copy()
        fields = list(prepared)
        for name, codes in release.get('codes', {}).items():
            observed = prepared[name].dropna()
            require(observed.isin(codes).all(), 'Code outside the adopted crosswalk: ' + name)
            prepared[name] = prepared[name].map(codes)
        for name, options in release.get('numbers', {}).items():
            values = numeric_tokens(prepared[name], **options)
            failed = [position for position, row in enumerate(values, 1) if row['status'] == 'parse_failure']
            require(not failed, f'Parse failure in {name}, source records {failed[:10]}')
            prepared[name + '_raw'] = [row['raw'] for row in values]
            prepared[name + '_status'] = [row['status'] for row in values]
            dtype = 'Int64' if options.get('integer') else 'Float64'
            prepared[name] = pd.array([row['value'] for row in values], dtype=dtype)
        for name in release.get('dates', []):
            prepared[name + '_raw'] = prepared[name].astype('string')
            prepared[name] = pd.to_datetime(prepared[name], format=release['date_format'], errors='raise')
            if release.get('timezone'):
                clock = prepared[name].dt
                prepared[name] = (clock.tz_localize(release['timezone'], ambiguous='raise', nonexistent='raise')
                                  if clock.tz is None else clock.tz_convert(release['timezone']))
        for name, pattern in release.get('id_patterns', {}).items():
            prepared[name] = prepared[name].astype('string')
            require(prepared[name].str.fullmatch(pattern).fillna(False).all(),
                    'Identifier violates the provider format: ' + name)
        for name in sorted(provenance):
            prepared[name] = release[name]
        require(set(fields) == set(release['units']), 'Define every canonical column unit')
        frames.append((prepared, release['units']))
    require(bool(frames), 'Declare at least one release')
    template, units = frames[0]
    for frame, other_units in frames:
        require(set(frame) == set(template) and other_units == units, 'Align release columns and units before appending')
        require(all(frame[name].dtype == template[name].dtype for name in units)
                and all(frame[name].astype('string').str.len().fillna(0).gt(0).all() for name in key),
                'Align source types and retain complete keys')
    combined = pd.concat([frame[list(template)] for frame, _ in frames], ignore_index=True)
    require(not combined.duplicated(key + ['revision']).any(), 'Source revisions have tied keys')
    ordered = combined.sort_values('revision', kind='stable')
    superseded = ordered.loc[ordered.duplicated(key, keep='last')]
    selected = ordered.drop_duplicates(key, keep='last').sort_values(key).reset_index(drop=True)
    coverage = (selected.groupby(group, dropna=False, sort=True)
                .agg(rows=(value, 'size'), entities=(key[0], 'nunique'),
                     minimum=(value, 'min'), median=(value, 'median'), maximum=(value, 'max'))
                .reset_index())
    return selected, {'units': units, 'superseded': records(superseded[key + sorted(provenance)]),
                      'coverage': records(coverage)}


def records(frame):
    return json.loads(frame.to_json(orient='records', date_format='iso', double_precision=15))


def clocked_features(frame, features, clock, definitions):
    eligible = {'covariate', 'control', 'treatment', 'assignment', 'receipt', 'time', 'time_effect',
                'trend', 'effect_modifier', 'fixed_effect', 'exposure', 'running'}
    require(len(set(features)) == len(features), 'Select distinct feature columns')
    origin = pd.to_datetime(frame[clock], errors='raise', utc=True)
    require(origin.notna().all(), 'Prediction origins must be complete')
    for feature in features:
        definition = definitions[feature]
        roles = definition['role'] if isinstance(definition['role'], list) else [definition['role']]
        require(feature in frame and roles and set(roles) <= eligible, 'Feature has an incompatible role: ' + feature)
        available = pd.to_datetime(frame[definition['timing']['available_as_of']], errors='raise', utc=True)
        used = frame[feature].notna() & frame[feature].ne('')
        require((~used | (available.notna() & available.le(origin))).all(), 'Feature was unavailable at the prediction origin: ' + feature)
    return frame[features]


def dated_lookup(left, right, *, entity, day, start, end, available, columns, origin=None):
    require(not set(columns) & set(left), 'Lookup payload requires distinct output columns')
    effective = right[[entity, start, end, available, *columns]].copy()
    for field in (start, end, available):
        effective[field] = pd.to_datetime(effective[field], errors='raise', utc=True)
    require(not effective[[entity, start, end, available]].isna().any().any()
            and not effective[entity].eq('').any() and effective[start].lt(effective[end]).all(),
            'Lookup requires complete keys and valid effective intervals')
    effective = effective.sort_values([entity, start])
    previous = effective.groupby(entity)[end].shift()
    require((previous.isna() | previous.le(effective[start])).all(), 'Effective intervals overlap for the same ID')
    observed = pd.to_datetime(left[day], errors='raise', utc=True)
    known = observed if origin is None else pd.to_datetime(left[origin], errors='raise', utc=True)
    require(observed.notna().all() and known.notna().all(), 'Lookup row clocks must be complete')
    history = dict(tuple(effective.groupby(entity, sort=False)))
    links, payloads = [], []
    for key, current, cutoff in zip(left[entity], observed, known):
        candidates = history.get(key)
        if candidates is not None:
            candidates = candidates.loc[candidates[start].le(current) & candidates[end].gt(current)
                                        & candidates[available].le(cutoff), columns]
        matched = candidates is not None and len(candidates) == 1
        links.append('matched' if matched else 'unmatched')
        payloads.append(candidates.iloc[0].to_dict() if matched else {})
    return left.assign(link_status=links).join(pd.DataFrame(payloads, columns=columns, index=left.index))


def resolve_source_records(frame, *, key, source_id, order=(), sum_fields=()):
    require(not any(key_issues(frame, [source_id]).values()), 'Source record IDs must be complete and unique')
    require(not key_issues(frame, list(key))['missing_positions'], 'Source keys must be complete')
    require(not (order and sum_fields), 'Choose one conflict resolution rule')
    retained, ledger = [], []
    for _, group in frame.groupby(list(key), sort=False):
        ordered = group.sort_values(source_id)
        content = [name for name in frame if name != source_id]
        if len(ordered) == 1 or len(ordered[content].drop_duplicates()) == 1:
            winner = ordered.iloc[0].copy()
            action = 'retain' if len(ordered) == 1 else 'exact_copy'
        elif order:
            require(not ordered[list(order)].isna().any().any() and not ordered[list(order)].eq('').any().any()
                    and not ordered.duplicated(list(order)).any(), 'Revision order must be complete and untied')
            winner, action = ordered.sort_values(list(order)).iloc[-1].copy(), 'revision'
        elif sum_fields:
            stable = [name for name in content if name not in sum_fields]
            require(len(ordered[stable].drop_duplicates()) == 1, 'Line items disagree on nonadditive fields')
            winner, action = ordered.iloc[0].copy(), 'sum_detail'
            winner[list(sum_fields)] = ordered[list(sum_fields)].sum(min_count=len(ordered))
        else:
            raise ValueError('Source key conflicts need a revision rule, an additive quantity or an event key')
        retained.append(winner)
        ledger.extend({source_id: identifier, 'output_id': winner[source_id],
                       'action': 'retain' if action == 'revision' and identifier == winner[source_id] else action}
                      for identifier in ordered[source_id])
    return pd.DataFrame(retained, columns=frame.columns).reset_index(drop=True), ledger


def parse_measurements(tokens, rules):
    parsed = []
    for raw in tokens:
        text = unicodedata.normalize('NFKC', raw)
        text = ' '.join(text.casefold().split())
        row = {'raw': raw, 'normalized': text, 'value': None, 'components': {}, 'rule': 'unresolved'}
        for rule, pattern, factors in rules:
            match = re.fullmatch(pattern, text)
            if match:
                parts = {name: float(match[name]) for name in factors}
                row.update(value=sum(parts[name] * factors[name] for name in parts), components=parts, rule=rule)
                break
        parsed.append(row)
    remaining = Counter(row['raw'] for row in parsed if row['rule'] == 'unresolved')
    return parsed, sorted(remaining.items(), key=lambda item: (-item[1], item[0]))


def candidates_and_crosswalk(left, right, *, block, threshold, margin, reviewed, version):
    def normalize(value):
        return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())

    for frame in (left, right):
        require(not any(key_issues(frame, ['id']).values()) and frame[block].notna().all()
                and frame['name'].map(lambda value: isinstance(value, str) and bool(normalize(value))).all(),
                'Linkage requires stable IDs, blocking values and names')
    candidates, crosswalk = [], []
    for source in left.sort_values('id').to_dict('records'):
        normalized = normalize(source['name'])
        pool = right.loc[right[block].eq(source[block])]
        ranked = sorted(((SequenceMatcher(None, normalized, normalize(ref.name), autojunk=False).ratio(), ref.id)
                         for ref in pool.itertuples()), key=lambda pair: (-pair[0], pair[1]))
        candidates.extend({'left_id': source['id'], 'right_id': target, 'score': score, 'rank': i,
                           'source_version': version}
                          for i, (score, target) in enumerate(ranked, 1))
        lead, best = ranked[0] if ranked else (None, None)
        gap = lead - ranked[1][0] if len(ranked) > 1 else lead
        decisive = lead is not None and lead >= threshold and gap > 0 and gap >= margin
        checked = source['id'] in reviewed
        winner = reviewed[source['id']] if checked else best if decisive else None
        scores = {target: score for score, target in ranked}
        require(winner is None or winner in scores, 'Reviewed ID must belong to the recorded candidate set')
        rule = 'review' if checked else 'exact' if decisive and lead == 1 else 'score' if decisive else 'hold'
        crosswalk.append({'left_id': source['id'], 'right_id': winner, 'score': scores.get(winner),
                          'runner_up_gap': gap, 'candidate_count': len(ranked), 'rule': rule, 'reviewed': checked,
                          'decision': 'link' if winner is not None else 'hold', 'source_version': version})
    counts = Counter(row['right_id'] for row in crosswalk if row['right_id'] is not None)
    for row in crosswalk:
        if counts[row['right_id']] > 1:
            row.update(decision='review_collision', right_id=None)
    return candidates, crosswalk


def evaluate_crosswalk(crosswalk, truth, groups):
    resolved = pd.DataFrame(crosswalk)[['left_id', 'right_id']]
    matches = truth.merge(resolved, on='left_id', how='left', validate='one_to_one')
    accepted = matches['right_id'].notna()
    actual = matches['true_id'].notna()
    matches['incorrect_link'] = accepted & (~actual | matches['right_id'].ne(matches['true_id']))
    matches['missed_link'] = actual & (~accepted | matches['right_id'].ne(matches['true_id']))
    return (matches.groupby(list(groups), sort=True, dropna=False)
            .agg(reference_rows=('left_id', 'size'), incorrect_links=('incorrect_link', 'sum'),
                 missed_links=('missed_link', 'sum')).reset_index())


def parse_period_columns(columns, pattern):
    mapping = {}
    for column in columns:
        match = re.fullmatch(pattern, column)
        require(match is not None, 'Column does not encode a measure and period: ' + column)
        concept, year = match.group('measure', 'year')
        period = mapping.setdefault(year, {})
        require(concept not in period, 'Two source columns select the same measure and period')
        period[concept] = column
    return mapping


def expand_cells(frame, key, column, delimiter):
    require(delimiter and not any(key_issues(frame, key).values()), 'Child expansion requires distinct parent keys')
    child = frame[[*key, column]].copy()
    child[column] = child[column].astype('string').str.split(delimiter, regex=False)
    child = child.explode(column).dropna(subset=[column])
    child[column] = child[column].str.strip()
    child = child.loc[child[column].ne('')].copy()
    child['position'] = child.groupby(key, sort=False).cumcount() + 1
    return child.reset_index(drop=True)


def panel_skeleton(roster, observations, *, frequency, value):
    require(not any(key_issues(roster, ['entity']).values())
            and not any(key_issues(observations, ['entity', 'period']).values()), 'Panel keys must be complete and unique')
    require(roster['exposure'].notna().all() and roster['exposure'].ge(0).all()
            and np.isfinite(roster['exposure']).all(), 'Panel exposure must be complete and nonnegative')
    rows = []
    for row in roster.itertuples():
        start, end = (pd.Period(getattr(row, field), freq=frequency) for field in ('first', 'last'))
        require(start <= end, 'Eligibility start must precede its end')
        rows.extend({'entity': row.entity, 'period': str(period), 'exposure': row.exposure, 'eligible': True}
                    for period in pd.period_range(start, end, freq=frequency))
    skeleton = pd.DataFrame(rows, columns=['entity', 'period', 'exposure', 'eligible'])
    skeleton[['entity', 'period']] = skeleton[['entity', 'period']].astype(observations[['entity', 'period']].dtypes)
    require(observations.loc[observations['structural_zero'], value].fillna(0).eq(0).all(),
            'A structural zero requires an empty or zero measure')
    output, audit = checked_merge(skeleton, observations, ['entity', 'period'], 'one_to_one')
    require(not audit['right_source'].get('right_only'), 'Observed periods fall outside the eligibility frame')
    output['observed'] = output['_merge'].eq('both')
    output['structural_zero'] = output['structural_zero'].eq(True)
    output['value_missing'] = output['observed'] & output[value].isna() & ~output['structural_zero']
    output.loc[output['structural_zero'], value] = 0
    return output.drop(columns='_merge')


def scenario_rows(sample, entity, weight, scenarios):
    require(not any(key_issues(sample, [entity]).values()) and not any(key_issues(scenarios, ['scenario_id']).values())
            and weight in sample and not set(sample) & set(scenarios), 'Scenarios require distinct IDs and preserved sample weights')
    output = sample.merge(scenarios, how='cross')
    return output, {'independent_units': len(sample), 'scenario_rows': len(output),
                    'weight_sum_per_scenario': float(sample[weight].sum())}


def correct_values(frame, corrections, *, key):
    require(not any(key_issues(frame, [key]).values()), 'Correction keys must be complete and unique')
    result = frame.copy().set_index(key, drop=False)
    applied = set()
    log = []
    for change in corrections:
        row_id, column = change[key], change['variable']
        require(row_id in result.index and column in result and column != key and (row_id, column) not in applied,
                'Corrections must target distinct existing cells')
        require(bool(change['evidence'] and change['reason']) and result.at[row_id, column] == change['old_value'],
                'Correction evidence and original value must agree')
        result.at[row_id, column] = change['new_value']
        applied.add((row_id, column))
        log.append({**change, 'affected_rows': 1})
    return result.reset_index(drop=True), log


def observation_support(frame, *, groups, fields):
    output = []
    for group, view in frame.groupby(list(groups), sort=True, dropna=False):
        observed = view[fields].notna() & view[fields].ne('')
        counts = {field: int(observed[field].sum()) for field in fields}
        counts['joint'] = int(observed.all(axis=1).sum())
        output.append(dict(zip(groups, group)) | {
            'rows': len(view), 'observed': counts, 'shares': {name: n / len(view) for name, n in counts.items()}})
    return output


def fit_mean_imputer(frame, fields, *, train_ids, row_id):
    require(not any(key_issues(frame, [row_id]).values()) and len(set(train_ids)) == len(train_ids)
            and set(train_ids) <= set(frame[row_id]) and bool(train_ids), 'Imputation requires a fixed training sample')
    means = frame.loc[frame[row_id].isin(train_ids), fields].mean()
    require(means.map(math.isfinite).all(), 'Each imputation variable requires training support')
    return {'training_ids': sorted(train_ids), 'fill': means.to_dict()}


def apply_imputer(frame, fitted):
    output = frame.copy()
    for field, mean in fitted['fill'].items():
        output[field + '_missing'] = frame[field].isna()
        output[field + '_filled'] = frame[field].fillna(mean)
    return output


def weighted_totals(frame, quantity, weight):
    numeric_weight = frame[weight].dropna()
    require(numeric_weight.map(math.isfinite).all() and numeric_weight.ge(0).all(), 'Weights must be finite and nonnegative')
    usable = frame.loc[frame[quantity].notna() & frame[weight].notna(), [quantity, weight]]
    require(usable[quantity].map(math.isfinite).all(), 'Weighted quantities must be finite')
    if usable.empty:
        return {'rows': len(frame), 'usable': 0, 'numerator': None, 'weight_sum': None,
                'weight_range': None, 'maximum_weight_share': None, 'value': None}
    usable = usable.astype('float64')
    numerator = float((usable[quantity] * usable[weight]).sum())
    denominator = float(usable[weight].sum())
    require(math.isfinite(numerator) and math.isfinite(denominator), 'Weighted totals must be finite')
    return {'rows': len(frame), 'usable': len(usable), 'numerator': numerator,
            'weight_sum': denominator,
            'weight_range': [float(usable[weight].min()), float(usable[weight].max())],
            'maximum_weight_share': float(usable[weight].max() / denominator) if denominator > 0 else None,
            'value': float(numerator / denominator) if denominator > 0 else None}


def tail_summary(frame, *, key, field, weight, regressor, lower_q, upper_q, reference_ids, scope):
    require(not any(key_issues(frame, [key]).values()) and len(set(reference_ids)) == len(reference_ids)
            and set(reference_ids) <= set(frame[key]), 'Tail analysis requires identified observations and reference IDs')
    require(0 <= lower_q <= upper_q <= 1, 'Use ordered quantiles in [0, 1]')
    observed = frame[[key, field, weight, regressor]].dropna().sort_values([field, key])
    require(not observed.empty and np.isfinite(observed[[field, weight, regressor]]).all().all()
            and observed[weight].ge(0).all(), 'Tail analysis requires finite values and nonnegative weights')
    reference = observed.loc[observed[key].isin(reference_ids), field]
    require(not reference.empty, 'Tail thresholds require usable reference observations')
    bounds = reference.quantile([lower_q, upper_q]).tolist()
    contributions = observed[field] * observed[weight]
    x = np.column_stack([np.ones(len(observed)), observed[regressor]])
    u, singular, _ = np.linalg.svd(x, full_matrices=False)
    rank = int((singular > singular[0] * max(x.shape) * np.finfo(float).eps).sum())
    observed['leverage'] = (u[:, :rank] ** 2).sum(axis=1)
    observed['weighted_contribution'] = contributions
    base = observed[field]
    observed['positive_log'] = np.log(base.where(base.gt(0)))
    capped = base.clip(*bounds)
    trimmed = base[base.between(*bounds)]

    def slope(values):
        x = observed.loc[values.index, regressor]
        variance = ((x - x.mean()) ** 2).sum()
        return float(((x - x.mean()) * (values - values.mean())).sum() / variance) if variance > 0 else None

    return {'scope': scope, 'reference_ids': sorted(reference_ids), 'quantile_method': 'linear',
            'quantiles': [lower_q, upper_q], 'thresholds': bounds,
            'minimum_id': observed.iloc[0][key], 'maximum_id': observed.iloc[-1][key],
            'level_quantiles': base.quantile([0.05, 0.5, 0.95]).tolist(),
            'rows': records(observed), 'weight_total': float(observed[weight].sum()),
            'weighted_total': float(contributions.sum()),
            'slope': {'regressor': regressor, 'original': slope(base), 'winsorized': slope(capped),
                      'exclude_maximum_id': slope(base.iloc[:-1])},
            'original': {'n': len(base), 'mean': float(base.mean())},
            'winsorized': {'n': len(capped), 'mean': float(capped.mean()), 'changed': int(capped.ne(base).sum())},
            'trimmed': {'n': len(trimmed), 'mean': None if trimmed.empty else float(trimmed.mean())}}


def seeded_records(ids, stream_names, seed):
    require(len(ids) == len(set(ids)) and len(stream_names) == len(set(stream_names)),
            'Random draws require unique records and stream names')
    ordered = sorted(ids)
    streams = np.random.SeedSequence(seed).spawn(len(stream_names))
    return {name: {'spawn_key': list(stream.spawn_key),
                   'bootstrap_ids': np.random.default_rng(stream).choice(ordered, size=len(ordered)).tolist()}
            for name, stream in zip(sorted(stream_names), streams)}


def municipal_releases(root, output, sources, raw_directory):
    workbook, html = sources['workbook'], sources['html']

    def snapshot(source):
        path = raw_directory / Path(source['path']).name
        require(sha256(path) == source['sha256'], 'Municipal release bytes differ from the adopted input')
        return path

    excel_path, html_path = snapshot(workbook), snapshot(html)
    sheet = read_workbook(excel_path, **workbook['reader'])
    extraction = {'source': {'path': html_path.relative_to(root).as_posix(), 'sha256': html['sha256']},
                  'format': 'html', 'unit': 'published units',
                  'definition': 'Regional revenue and transaction counts', **html['reader']}
    layout = output / 'html-source'
    extract_table(extraction, root, layout)
    web = read_text_csv(layout / 'observations.csv', {}, html['reader']['expected_columns'])
    adopted_units = {'region_id': 'district code', 'date': 'period end', 'value': 'JPY', 'transactions': 'transactions'}
    releases = []
    for frame, source, number_format in (
        (sheet, workbook, {'factor': '0.01'}),
        (web, html, {'decimal': ',', 'thousands': '.'}),
    ):
        columns = dict(zip(frame.columns, adopted_units))
        release = {'source_file': Path(source['path']).name, 'source_year': 2024,
                   'source_version': source['version'], 'revision': source['revision'],
                   'columns': columns, 'units': adopted_units, 'dates': ['date'],
                   'date_format': '%d/%m/%Y', 'timezone': 'Asia/Tokyo',
                   'id_patterns': {'region_id': '[0-9]{2}'},
                   'numbers': {'value': {'missing': {'S': 'suppressed'}, **number_format},
                               'transactions': {'missing': {}, 'integer': True, 'lower': 0}}}
        releases.append((frame, release))
    table, audit = append_sources(releases, key=['region_id', 'date'], group=['source_year', 'region_id'], value='value')
    require(table['date'].dt.year.eq(table['source_year']).all(), 'Release year differs from the event calendar')
    table['series_id'] = 'sales_jpy'
    table['unit'] = adopted_units['value']
    asset = write_frame(output / 'municipal-sales.csv', list(table), table)
    audit.update({'table': asset, 'grain': ['series_id', 'region_id', 'date'],
                  'series': {'sales_jpy': {'label': 'Municipal net sales', 'unit': adopted_units['value']}},
                  'releases': [{**source, 'path': snapshot(source).relative_to(root).as_posix()}
                               for source in sources.values()],
                  'readers': [release for _, release in releases],
                  'schema': {column: str(dtype) for column, dtype in table.dtypes.items()}})
    return audit


def measurement_example(frame, specification):
    def sample(name, fields):
        rules = {'id': name, 'row_id': 'transaction_id', 'complete_cases': fields,
                 'accounting': specification['transaction_analysis']['sample']['accounting'],
                 'filters': specification['transaction_analysis']['sample']['filters']}
        return construction_sample(list(frame), frame, rules, ['transaction_id'])[1]

    frame = frame.copy()
    frame['order_month'] = frame['order_date'].str[:7]
    frame['quantity'] = pd.to_numeric(frame['quantity'].replace('', pd.NA))
    frame['unit_price'] = pd.to_numeric(frame['unit_price'])
    frame['order_value'] = frame['quantity'] * frame['unit_price']
    frame['comparison_price'] = frame['unit_price'].where(frame['transaction_id'].ne('0002'))
    frame['source_version'] = 'synthetic-intake-1'
    frame['posted_at'] = frame['order_date']
    frame['prediction_origin'] = pd.to_datetime(frame['order_date']) + pd.Timedelta(days=1)
    definitions = {
        'transaction_id': specification['definitions']['transaction_id'],
        'unit_price': {**specification['definitions']['unit_price'], 'role': 'covariate',
                       'timing': {'available_as_of': 'posted_at', 'measurement_window': 'purchase date'}},
        'order_value': {'unit': 'JPY', 'definition': 'Nominal value at posted unit price', 'version': 'synthetic-intake-1',
                        'source_fields': ['quantity', 'unit_price'], 'inputs': ['quantity', 'unit_price'],
                        'role': 'outcome', 'timing': {'measurement_window': 'transaction', 'available_as_of': 'order_date'},
                        'rationale': 'Measure sales per settled transaction',
                        'measurement': {'label': 'Nominal sales', 'formula': 'quantity * unit_price',
                                        'currency': 'JPY', 'scale': 'level', 'support': [0, None],
                                        'missing_policy': 'Complete quantity and unit price',
                                        'source_locator': 'Synthetic transaction register',
                                        'code_location': 'skills/econ-data/templates/intake/prepare.py'}},
    }
    features = list(clocked_features(frame, ['unit_price'], 'prediction_origin', definitions))
    available = {'posted': sample('posted', ['order_value']), 'comparison': sample('comparison', ['comparison_price'])}
    common = sample('common', ['order_value', 'comparison_price'])
    fitted = fit_mean_imputer(frame, ['comparison_price'], train_ids=['0001', '0002', '0003'], row_id='transaction_id')
    imputed = apply_imputer(frame, fitted)
    chosen = frame.loc[frame['transaction_id'].isin(available['posted']['row_ids'])].copy()
    quantity_weight = weighted_totals(chosen, 'unit_price', 'quantity')
    thresholds = {'population': 'June settled transactions with measured quantities', 'year': 2024, 'group': 'settled'}
    influence = tail_summary(chosen, key='transaction_id', field='order_value', weight='quantity',
                             regressor='unit_price', lower_q=0.25, upper_q=0.75,
                             reference_ids=chosen['transaction_id'].tolist(), scope=thresholds)
    erroneous = frame.assign(unit_price=frame['unit_price'].mask(frame['transaction_id'].eq('0001'), 10000))
    corrected, correction_log = correct_values(erroneous, [{
        'transaction_id': '0001', 'variable': 'unit_price', 'old_value': 10000, 'new_value': 100,
        'evidence': 'Product 010 and transaction 0001 in the frozen register', 'reason': 'Decimal placement',
    }], key='transaction_id')
    require(corrected['unit_price'].equals(frame['unit_price']), 'Correction did not reproduce posted prices')
    support = observation_support(frame, groups=['region_id', 'order_month', 'order_status', 'source_version'],
                                  fields=['quantity', 'comparison_price'])
    return {
        'definitions': definitions, 'display': {field: definitions['order_value']['measurement'][field]
                                               for field in ('label', 'currency')},
        'feature_columns': features, 'available_samples': available, 'common_sample': common,
        'observation_support': support, 'imputer': fitted,
        'imputed': records(imputed[['transaction_id', 'comparison_price_filled', 'comparison_price_missing']]),
        'quantity_weights': quantity_weight, 'tail': influence, 'corrections': correction_log,
    }


def series_quantities(table):
    monthly = table.assign(month=table['date'].dt.strftime('%Y-%m'))
    periods = sorted(monthly['month'].unique())
    require(bool(periods) and not monthly.duplicated(['region_id', 'month']).any(),
            'Series aggregation requires one release cell per region and month')
    coverage = monthly.groupby('month', sort=True).agg(
        regions=('region_id', 'size'), reporting_regions=('value', 'count'),
        reported_total=('value', lambda values: values.sum(min_count=1))).reset_index()
    usable = monthly.loc[monthly['value'].notna()]
    represented = usable.groupby('region_id')['month'].nunique()
    common_regions = sorted(represented.loc[represented.eq(len(periods))].index)
    require(bool(common_regions), 'Growth and index require regions observed across the comparison window')
    common = usable.loc[usable['region_id'].isin(common_regions)]
    measures = {'value': {'unit': 'JPY'}, 'total': {'unit': 'JPY'}, 'month': {'unit': 'calendar month'},
                'prior_total': {'unit': 'JPY'}, 'growth_percent': {'unit': 'percent'}, 'base_100': {'unit': 'index'}}
    steps = [
        {'op': 'aggregate', 'by': ['month'], 'metrics': {'total': {'input': 'value', 'stat': 'sum'}}},
        {'op': 'lag', 'time': 'month', 'frequency': 'M', 'periods': 1, 'input': 'total', 'output': 'prior_total'},
        {'op': 'growth', 'time': 'month', 'frequency': 'M', 'periods': 1, 'input': 'total', 'scale': 100, 'on_invalid': 'missing',
         'output': 'growth_percent'},
        {'op': 'baseline', 'time': 'month', 'frequency': 'M', 'period': periods[0], 'input': 'total',
         'mode': 'index', 'scale': 100, 'on_invalid': 'missing', 'output': 'base_100'},
    ]
    fields, result, _, _ = transform_table(list(common), common, steps, measures, {column: [] for column in common})
    return {'monthly': records(result[fields]), 'coverage': records(coverage), 'common_region_ids': common_regions,
            'base_period': periods[0],
            'annualization': {'months_observed': len(periods), 'months_target': 12, 'factor': 12 / len(periods)}}


def prepare_example(root, config, output, raw_path, transaction_path):
    source_record = municipal_releases(root, output, config['municipal_sources'], raw_path.parent)
    transaction_header = config['adopted']['transactions']['columns']
    base = config['tables']['transactions']
    joined = [name for fk in base['foreign_keys'] for name in config['tables'][fk['table']]['columns']
              if name != fk['key']]
    transactions = read_text_csv(transaction_path, {}, base['columns'] + joined)[transaction_header]
    series = pd.read_csv(output / 'municipal-sales.csv', dtype={'region_id': 'string'})
    series['date'] = pd.to_datetime(series['date'])
    seed = config['preparation_seed']
    result = {'sources': source_record, 'measurement': measurement_example(transactions, config),
              'time_series': series_quantities(series),
              'random': {'seed': seed, 'streams': seeded_records(transactions['transaction_id'].tolist(),
                                                                ['draw-1', 'draw-2'], seed)}}
    write_json(output / 'preparation.json', result)
