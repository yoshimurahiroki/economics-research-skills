"""Audit a received table and check joins before any cleaning (data preparation steps P1-P2, P4a, P5).

Copy to work/<topic>_audit.py, set READ, KEY and CODEBOOK for the table, and run:

    python3 work/<topic>_audit.py data/raw/<file> outputs/qa/<name>_audit.json

The report records the input hash, shape, column types, missing and zero counts, ranges and
quantiles, codes outside the codebook, failed numeric conversions and key problems, and
assigns a status: PASS, FLAG (values to review; continue with non-destructive steps) or
BLOCK (stop the dependent steps). The default input is a small built-in table
with deliberate problems, so the checks can be seen working.

The helpers `strict_numeric`, `checked_merge` and `adjacent_lag` replace the unchecked
pandas calls that cause most silent data errors.

Before estimation, use `missingness_table` on the documented population and call
`detect_outcome_selection` and `detect_reference_period_use` on the declared
sample, weight and type definitions (P4a).
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# 1. READ: read all columns as text. Empty cells mark missing values. This stage counts parsing failures
#    and missing codes, preserving their original values through input. Set encoding and separator.
READ = {'dtype': 'string', 'keep_default_na': False, 'na_values': [''], 'encoding': 'utf-8', 'sep': ','}
# 2. KEY: the columns that identify one row (the observation unit).
KEY = ['firm_id', 'year']
# 3. CODEBOOK: per column, allowed categories and the codes that mean missing (as defined by the source documentation).
CODEBOOK = {
    'industry': {'allowed': ['01', '02', '03']},
    'sales': {'missing_codes': [-99]},
}
NUMERIC = ['sales', 'employees']          # columns that must parse as numbers
QUANTILES = [0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99]
OBSERVATION_STATES = ('observed', 'suppressed', 'zero', 'not_listed', 'not_reported', 'unknown')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def strict_numeric(series, missing_codes=()):
    """Parse numbers; documented missing codes become NA, any other failure stops the run."""
    raw = series.astype('string').str.strip()
    coded = raw.isin([str(c) for c in missing_codes])
    parsed = pd.to_numeric(raw.where(~coded), errors='coerce')
    failed = raw.notna() & ~coded & parsed.isna()
    if failed.any():
        raise ValueError(f'{series.name}: {int(failed.sum())} values fail numeric parsing, '
                         f'e.g. {raw[failed].unique()[:5].tolist()}')
    infinite = parsed.notna() & ~np.isfinite(parsed.astype('float64').fillna(0))
    if infinite.any():
        raise ValueError(f'{series.name}: {int(infinite.sum())} values are not finite, '
                         f'e.g. {raw[infinite].unique()[:5].tolist()}')
    return parsed, coded


def checked_merge(left, right, keys, validate, how='left', *, keep_missing=False, groups=(), bridge=False):
    """Return joined rows and count source records by match status."""
    if how not in ('left', 'inner', 'outer'):
        raise ValueError('Use left, inner or outer to select the population')
    if validate in ('many_to_many', 'm:m') and not bridge:
        raise ValueError('A many-to-many join requires an adopted combination grain')
    if any(left[key].dtype != right[key].dtype for key in keys):
        raise ValueError('Align key types before joining')
    left_missing = (left[keys].isna() | left[keys].eq('')).any(axis=1)
    right_missing = (right[keys].isna() | right[keys].eq('')).any(axis=1)
    if not keep_missing and (left_missing.any() or right_missing.any()):
        raise ValueError(f'Missing keys {keys}: left {left_missing.sum()}, right {right_missing.sum()}')
    valid_left, valid_right = left.loc[~left_missing], right.loc[~right_missing]
    left_keys, right_keys = (pd.MultiIndex.from_frame(frame[keys]) for frame in (valid_left, valid_right))
    options = dict(on=keys, indicator=True, suffixes=('_left', '_right'))
    merged = valid_left.merge(valid_right, how=how, validate=validate, **options)
    if how in ('left', 'outer') and left_missing.any():
        merged = pd.concat([merged, left.loc[left_missing].merge(valid_right.iloc[:0], how='left', **options)])
    if how == 'outer' and right_missing.any():
        merged = pd.concat([merged, valid_left.iloc[:0].merge(right.loc[right_missing], how='right', **options)])
    merged = merged.reset_index(drop=True)
    if how == 'left' and validate in ('one_to_one', '1:1', 'many_to_one', 'm:1') and len(merged) != len(left):
        raise ValueError(f'left merge changed the row count: {len(left)} -> {len(merged)}')
    counts = merged['_merge'].value_counts().to_dict()
    clashes = [c for c in merged.columns if c.endswith(('_left', '_right'))]
    left_status = pd.Series('key_missing', index=range(len(left)))
    left_status.loc[~left_missing.to_numpy()] = np.where(left_keys.isin(right_keys), 'matched', 'left_only')
    right_status = pd.Series('key_missing', index=range(len(right)))
    right_status.loc[~right_missing.to_numpy()] = np.where(right_keys.isin(left_keys), 'matched', 'right_only')
    grouped = []
    if groups:
        group_columns = list(groups)
        grouped_source = left[group_columns].reset_index(drop=True).assign(link_status=left_status)
        for key, rows in grouped_source.groupby(group_columns, sort=True, dropna=False):
            matched = int(rows['link_status'].eq('matched').sum())
            grouped.append(dict(zip(group_columns, key)) | {
                'source_rows': len(rows), 'matched': matched, 'match_rate': matched / len(rows),
                'left_only': int(rows['link_status'].eq('left_only').sum()),
                'key_missing': int(rows['link_status'].eq('key_missing').sum())})
    return merged, {
        'rows_before': len(left), 'right_rows': len(right), 'rows_after': len(merged),
        'matches': {str(k): int(v) for k, v in counts.items()}, 'suffixed_columns': clashes,
        'left_source': left_status.value_counts().to_dict(), 'right_source': right_status.value_counts().to_dict(),
        'left_unmatched_keys': left.iloc[np.flatnonzero(left_status.ne('matched'))][keys].to_dict('records'),
        'right_unmatched_keys': right.iloc[np.flatnonzero(right_status.ne('matched'))][keys].to_dict('records'),
        'groups': grouped,
    }


def adjacent_lag(frame, unit, period, column):
    """Lag of `column` within `unit` for contiguous periods. Gaps produce NA.

    `period` must be an integer index of consecutive periods (for months: year * 12 + month)."""
    ordered = frame.sort_values([unit, period])
    previous = ordered.groupby(unit)[period].shift(1)
    lag = ordered.groupby(unit)[column].shift(1).where(ordered[period].sub(previous).eq(1))
    return lag.reindex(frame.index)


def key_issues(frame, key):
    """Return zero-based input row positions for empty keys and repeated groups."""
    missing = (frame[key].isna() | frame[key].eq('')).any(axis=1)
    repeated = frame.duplicated(key, keep=False)
    return {
        'missing_positions': np.flatnonzero(missing).tolist(),
        'repeated_positions': np.flatnonzero(repeated).tolist(),
    }


def check_wide_long_roundtrip(wide, long, restored, *, key, period, mapping):
    """Check calendar keys, usable cells and restored values against the wide frame."""
    long_key = [*key, period]
    for frame, columns in ((wide, key), (long, long_key), (restored, key)):
        issues = key_issues(frame, columns)
        if any(issues.values()):
            raise ValueError(f'Reshape keys {columns}: {issues}')
    expected_keys = {(*row, label) for row in wide[key].itertuples(index=False, name=None)
                     for label in mapping}
    if set(long[long_key].itertuples(index=False, name=None)) != expected_keys:
        raise ValueError('Long reshape changed the declared calendar support')

    def observed(frame, columns):
        cells = frame[columns]
        return int((cells.notna() & cells.ne('')).sum().sum())

    counts = {}
    for field in next(iter(mapping.values())):
        columns = [value[field] for value in mapping.values()]
        count = observed(wide, columns)
        if count != observed(long, [field]) or count != observed(restored, columns):
            raise ValueError(f'Reshape changed the observed cell count for {field}')
        counts[field] = count
    canonical = lambda frame: (frame[wide.columns].astype('string').fillna('')
                               .sort_values(key).reset_index(drop=True))
    pd.testing.assert_frame_equal(canonical(wide), canonical(restored))
    return counts


def missingness_table(frame, group, period, status):
    """Count each observation state by group and period, with zero counts.

    Supply the full eligible population with absent unit-period rows made explicit.
    Classify one outcome's states from the provider's documentation before calling:
    observed (published nonzero), suppressed, zero (observed zero), not_listed,
    not_reported, or `unknown` (the source records one value for several states).
    The denominator is every row in each group-period, with all missing states.
    """
    fields = [group, period, status]
    if len(set(fields)) != 3 or {group, period} & {'status', 'count', 'total', 'share'}:
        raise ValueError('Use distinct group, period and status columns and unique output names')
    if not frame.columns.is_unique or not set(fields) <= set(frame.columns):
        raise ValueError('The population table needs unique group, period and status columns')
    if (frame[fields].isna() | frame[fields].eq('')).any().any():
        raise ValueError('Classify every row and supply its group and period')
    if not frame[status].isin(OBSERVATION_STATES).all():
        raise ValueError(f'Use the documented observation states: {OBSERVATION_STATES}')
    records = []
    for (group_value, period_value), rows in frame.groupby([group, period], sort=False, observed=True):
        total = len(rows)
        counts = rows[status].value_counts()
        for state in OBSERVATION_STATES:
            count = int(counts.get(state, 0))
            records.append({group: group_value, period: period_value, 'status': state,
                            'count': count, 'total': total, 'share': count / total})
    return pd.DataFrame.from_records(records, columns=[group, period, 'status', 'count', 'total', 'share'])


def _definition_rules(rules):
    """Read declared dependencies, with source columns of derived variables."""
    for rule in rules:
        for field in ('name', 'role'):
            if not isinstance(rule.get(field), str) or not rule[field]:
                raise ValueError(f'Each definition needs a {field}')
        columns, periods = rule.get('columns'), rule.get('periods')
        if not isinstance(columns, (list, tuple)) or any(
                not isinstance(column, str) or not column for column in columns):
            raise ValueError(f'{rule["name"]}: declare the input columns')
        if not isinstance(periods, (list, tuple)) or any(pd.isna(p) for p in periods):
            raise ValueError(f'{rule["name"]}: declare the measurement periods')
        yield rule


def detect_outcome_selection(rules, outcomes):
    """Return FLAG records for sample conditions that depend on declared outcomes.

    Put the source columns of derived outcome measures and observation-status
    indicators in the declarations. This checks dependencies, among them
    eligibility thresholds and complete-case conditions, and leaves code unparsed.
    """
    if isinstance(outcomes, str):
        raise ValueError('Supply outcome column names as a collection')
    outcomes = set(outcomes)
    flags = []
    for rule in _definition_rules(rules):
        columns = sorted(outcomes.intersection(rule['columns']))
        if rule['role'] == 'sample' and columns:
            flags.append({'code': 'OUTCOME_SELECTED_SAMPLE', 'level': 'FLAG',
                          'rule': rule['name'], 'role': rule['role'], 'columns': columns,
                          'message': 'Sample selection uses the outcome; review the target population and selection.'})
    return flags


def detect_reference_period_use(rules, reference_period):
    """Return FLAG records for sample, weight or type definitions using the event-study reference period.

    Specify periods on the same calendar or event-time scale as reference_period.
    A rule for normalization of the regression has a distinct role.
    """
    if pd.isna(reference_period):
        raise ValueError('Declare the event-study reference period')
    flags = []
    for rule in _definition_rules(rules):
        if rule['role'] in ('sample', 'weight', 'type') and reference_period in rule['periods']:
            flags.append({'code': 'REFERENCE_PERIOD_USE', 'level': 'FLAG',
                          'rule': rule['name'], 'role': rule['role'], 'reference_period': reference_period,
                          'message': 'Definition uses the event-study reference period; review selection or weighting around the reference.'})
    return flags


def audit(frame, key, codebook, numeric):
    report = {'rows': len(frame), 'columns': len(frame.columns), 'blocks': [], 'flags': [], 'variables': {}}
    declared = list(dict.fromkeys([*key, *numeric, *codebook]))
    missing_columns = [column for column in declared if column not in set(frame.columns)]
    duplicated = [str(column) for column in frame.columns[frame.columns.duplicated()].unique()]
    if duplicated:
        report['blocks'].append(f'duplicate column names {duplicated}')
    if missing_columns:
        report['blocks'].append(f'declared columns missing from the table {missing_columns}')
    if duplicated or missing_columns:
        report['key'] = {'columns': key}
        report['status'] = 'BLOCK'
        return report
    if frame.empty:
        report['blocks'].append('empty table')
    issues = key_issues(frame, key)
    key_missing = len(issues['missing_positions'])
    key_duplicates = len(issues['repeated_positions'])
    report['key'] = {'columns': key, 'rows_with_missing_key': key_missing,
                     'rows_in_duplicate_keys': key_duplicates, **issues}
    if key_missing:
        report['blocks'].append(f'{key_missing} rows with a missing key')
    if key_duplicates:
        report['blocks'].append(f'{key_duplicates} rows share a key: resolve the observation unit before any join')
    for column in frame.columns:
        series = frame[column]
        entry = {'dtype': str(series.dtype), 'non_missing': int(series.notna().sum()), 'missing': int(series.isna().sum())}
        rules = codebook.get(column, {})
        if column in numeric:
            try:
                values, coded = strict_numeric(series, rules.get('missing_codes', ()))
            except ValueError as error:
                report['blocks'].append(str(error))
                report['variables'][column] = entry
                continue
            entry.update(missing_code_rows=int(coded.sum()), zero=int(values.eq(0).sum()),
                         negative=int(values.lt(0).sum()))
            if values.notna().any():
                entry.update(min=float(values.min()), max=float(values.max()),
                             quantiles={str(q): float(values.quantile(q)) for q in QUANTILES})
            if 'valid_min' in rules and values.lt(rules['valid_min']).any():
                report['flags'].append(f'{column}: {int(values.lt(rules["valid_min"]).sum())} values below {rules["valid_min"]}')
            if 'valid_max' in rules and values.gt(rules['valid_max']).any():
                report['flags'].append(f'{column}: {int(values.gt(rules["valid_max"]).sum())} values above {rules["valid_max"]}')
        elif 'allowed' in rules:
            observed = series.dropna().astype('string')
            unknown = sorted(set(observed) - set(map(str, rules['allowed'])))
            entry.update(levels=observed.value_counts().to_dict())
            if unknown:
                report['blocks'].append(f'{column}: codes outside the codebook {unknown[:10]}')
        report['variables'][column] = entry
    report['status'] = 'BLOCK' if report['blocks'] else 'FLAG' if report['flags'] else 'PASS'
    return report


def builtin_table():
    """A small firm-year table with a duplicate key, a missing key, an out-of-codebook code, a missing code and a text value."""
    return pd.DataFrame({
        'firm_id': pd.array(['001', '001', '002', '003', None], dtype='string'),
        'year': [2020, 2020, 2020, 2021, 2021],
        'industry': pd.array(['01', '01', '09', '02', '03'], dtype='string'),
        'sales': ['10', '12', '-99', 'n/a', '0'],
        'employees': ['5', '6', '3', '4', '2'],
    })


def main(path=None, out=None):
    if path:
        frame = pd.read_csv(path, **READ)
        source = {'path': str(path), 'sha256': sha256(path)}
    else:
        frame, source = builtin_table(), {'path': 'builtin', 'sha256': None}
    report = {'source': source, **audit(frame, KEY, CODEBOOK, NUMERIC)}
    text = json.dumps(report, indent=2, ensure_ascii=False, default=lambda v: v.item() if isinstance(v, np.generic) else str(v))
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text + '\n', encoding='utf-8')
    print(text)
    return report


if __name__ == '__main__':
    main(*sys.argv[1:3])
