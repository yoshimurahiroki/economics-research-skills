#!/usr/bin/env python3
"""Discount a monetary incidence ledger and compare policy alternatives."""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from decimal import Decimal, DecimalException, localcontext
import json
import math
from pathlib import Path
import sys

from research_common import atomic_write, script_sha256

CATEGORIES = ('benefit', 'resource_cost', 'transfer', 'externality', 'fiscal')
ROLES = ('alternative', 'actor', 'period', 'category', 'value', 'unit')


def require(condition, field, form):
    if not condition:
        raise ValueError(f'{field}: enter {form}')


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def citation(record, field):
    require(isinstance(record, dict), field, 'an object with source and page')
    require(nonblank(record.get('source')), field + '.source', 'a source title or URL')
    page = record.get('page')
    require(nonblank(page) or type(page) is int and page > 0, field + '.page',
            'a positive page number or a page range')


def number(value, field, *, csv_value=False):
    require((csv_value or type(value) in (int, float)) and not isinstance(value, bool),
            field, 'a finite number')
    try:
        result = Decimal(str(value))
    except DecimalException:
        raise ValueError(f'{field}: enter a finite number') from None
    require(result.is_finite(), field, 'a finite number')
    return result


def year(value, field):
    require(type(value) is int, field, 'an integer calendar year')
    return value


def path_field(spec, field, spec_path):
    require(nonblank(spec.get(field)), field, 'a file path relative to the spec or an absolute path')
    return (spec_path.parent / spec[field]).resolve()


def read_ledger(path, columns, fiscal_actors):
    required = set(ROLES)
    allowed = required | {'source', 'result_id'}
    require(isinstance(columns, dict) and required <= columns.keys() <= allowed
            and bool({'source', 'result_id'} & columns.keys())
            and all(nonblank(v) for v in columns.values())
            and len(set(columns.values())) == len(columns),
            'columns', 'distinct CSV headers for ' + ', '.join(ROLES) + ', and source or result_id')
    rows = []
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames or []
        require(len(headers) == len(set(headers)), 'data CSV header', 'unique column names')
        for role, header in columns.items():
            require(header in headers, f'columns.{role}', 'a CSV header: ' + ', '.join(headers))
        for entry in reader:
            label = f'data CSV row {reader.line_num}'
            require(None not in entry and all(v is not None for v in entry.values()),
                    label, 'one field per CSV header')
            row = {role: entry[header].strip() for role, header in columns.items()}
            for role in ('alternative', 'actor', 'unit'):
                require(nonblank(row[role]), f'{label} {role}', 'a nonempty name')
            require(any(row.get(role) for role in ('source', 'result_id')),
                    label + ' source/result_id', 'a source citation or a saved result ID')
            try:
                row['period'] = int(row['period'])
            except ValueError:
                raise ValueError(f'{label} period: enter an integer calendar year') from None
            cat = row['category']
            require(cat in CATEGORIES, label + ' category', ', '.join(CATEGORIES))
            if cat == 'fiscal':
                require(row['actor'] in fiscal_actors, label + ' actor',
                        'a name in options.fiscal_actors for fiscal entries')
            row['value'] = number(row['value'], label + ' value', csv_value=True)
            rows.append({'row': reader.line_num, **row})
    require(bool(rows), 'data CSV', 'at least one ledger row')
    unit = rows[0]['unit']
    for row in rows:
        require(row['unit'] == unit, f"data CSV row {row['row']} unit",
                f'{unit!r} (convert values to the common currency and price year)')
    actors = {row['actor'] for row in rows}
    require(set(fiscal_actors) <= actors, 'options.fiscal_actors',
            'actor names present in the ledger: ' + ', '.join(sorted(actors)))
    return rows


def check_transfers(rows):
    groups = defaultdict(list)
    for row in rows:
        if row['category'] == 'transfer':
            groups[row['alternative'], row['period']].append(row)
    for (alternative, period), entries in groups.items():
        total = sum(row['value'] for row in entries)
        if total:
            names = ', '.join(f"row {r['row']} ({r['actor']}: {r['value']})" for r in entries)
            raise ValueError(f'data CSV transfer value for alternative {alternative!r}, period {period}: '
                             f'{names}; balance {total}. Enter signed receipts and payments summing to zero.')


def weights_from(options, actors):
    if 'distribution_weights' not in options:
        return None
    weights = options['distribution_weights']
    require(isinstance(weights, dict) and set(weights) == actors, 'options.distribution_weights',
            'one weight, source and page for each actor: ' + ', '.join(sorted(actors)))
    result = {}
    for actor, record in weights.items():
        field = f'options.distribution_weights.{actor}'
        citation(record, field)
        weight = number(record.get('weight'), field + '.weight')
        require(weight >= 0, field + '.weight', 'a nonnegative number')
        result[actor] = weight
    require(any(result.values()), 'options.distribution_weights', 'at least one positive weight')
    return result


def incidence(entries):
    category_pv = {key: sum((r['present_value'] for r in entries if r['category'] == key), Decimal(0))
                   for key in CATEGORIES}
    net = category_pv['benefit'] - category_pv['resource_cost'] + category_pv['externality'] + category_pv['transfer']
    return {'category_pv': category_pv, 'net_benefit': net}


def mvpf(wtp, cost, has_fiscal):
    if not has_fiscal:
        return None, 'not_applicable'
    if cost > 0:
        return wtp / cost, 'finite'
    if wtp > 0:
        return 'infinity', 'self_financing'
    return None, 'undefined'


def ranks(alternatives, key, field):
    values = [row[key] for row in alternatives]
    for row in alternatives:
        row[field] = 1 + sum(value > row[key] for value in values)


def evaluate(rows, rate, base_year, fiscal_actors, weights):
    discounted = []
    grouped = defaultdict(list)
    for row in rows:
        factor = (1 + rate) ** (base_year - row['period'])
        pv = row['value'] * factor
        category = row['category']
        contribution = -pv if category == 'resource_cost' else Decimal(0) if category == 'fiscal' else pv
        saved = {**row, 'discount_factor': factor, 'present_value': pv,
                 'net_benefit_contribution': contribution}
        if weights is not None:
            saved['weighted_net_benefit_contribution'] = weights[row['actor']] * contribution
        discounted.append(saved)
        grouped[row['alternative']].append(saved)
    alternatives = []
    for alternative, entries in sorted(grouped.items()):
        actors = []
        for actor in sorted({r['actor'] for r in entries}):
            result = {'actor': actor, **incidence([r for r in entries if r['actor'] == actor])}
            if weights is not None:
                result['weighted_net_benefit'] = weights[actor] * result['net_benefit']
            actors.append(result)
        total = {'alternative': alternative, **incidence(entries), 'actors': actors}
        wtp = sum((a['net_benefit'] for a in actors if a['actor'] not in fiscal_actors), Decimal(0))
        cost = total['category_pv']['fiscal']
        ratio, status = mvpf(wtp, cost, bool(fiscal_actors))
        total.update(wtp=wtp, fiscal_net_cost=cost, mvpf=ratio, mvpf_status=status)
        if weights is not None:
            total['weighted_net_benefit'] = sum(a['weighted_net_benefit'] for a in actors)
        alternatives.append(total)
    ranks(alternatives, 'net_benefit', 'unweighted_rank')
    ranks(alternatives, 'weighted_net_benefit' if weights is not None else 'net_benefit', 'rank')
    return {'rate': rate, 'alternatives': alternatives, 'ledger_rows': discounted}


def ranges(results, weighted):
    grouped = defaultdict(list)
    for result in results:
        for row in result['alternatives']:
            grouped[row['alternative']].append(row)
    output = []
    for alternative, rows in sorted(grouped.items()):
        record = {'alternative': alternative}
        keys = ['rank', 'unweighted_rank', 'net_benefit', 'wtp', 'fiscal_net_cost']
        if weighted:
            keys.append('weighted_net_benefit')
        for key in keys:
            record['min_' + key] = min(row[key] for row in rows)
            record['max_' + key] = max(row[key] for row in rows)
        output.append(record)
    return output


def json_number(value):
    if isinstance(value, Decimal):
        converted = float(value)
        require(math.isfinite(converted), 'data value/options.discount_rates', 'values producing finite present values')
        return converted
    raise TypeError(type(value).__name__)


def run(spec_path):
    spec_path = Path(spec_path).resolve()
    spec_hash = script_sha256(spec_path)
    spec = json.loads(spec_path.read_text(encoding='utf-8'))
    require(isinstance(spec, dict) and spec.get('method') == 'cost_benefit',
            'method', '"cost_benefit" in a JSON object')
    data = path_field(spec, 'data', spec_path)
    output = path_field(spec, 'output', spec_path)
    require(output not in (data, spec_path, Path(__file__).resolve()), 'output', 'a separate result JSON path')
    options = spec.get('options')
    require(isinstance(options, dict), 'options', 'an object with base_year, price_base_year, discount_rates and fiscal_actors')
    base_year = year(options.get('base_year'), 'options.base_year')
    year(options.get('price_base_year'), 'options.price_base_year')
    fiscal_actors = options.get('fiscal_actors')
    require(isinstance(fiscal_actors, list) and all(nonblank(a) for a in fiscal_actors)
            and len(set(fiscal_actors)) == len(fiscal_actors), 'options.fiscal_actors',
            'a list of distinct government budget actor names (an empty list for a nonfiscal decision)')
    rates = options.get('discount_rates')
    require(isinstance(rates, list) and bool(rates), 'options.discount_rates',
            'a nonempty list of {rate, source, page} objects')
    parsed_rates = []
    for i, record in enumerate(rates):
        field = f'options.discount_rates[{i}]'
        citation(record, field)
        rate = number(record.get('rate'), field + '.rate')
        require(rate > -1 and rate not in parsed_rates, field + '.rate',
                'a distinct annual real rate greater than -1, expressed as a decimal fraction')
        parsed_rates.append(rate)
    data_hash = script_sha256(data)
    with localcontext() as context:
        context.prec = 50
        rows = read_ledger(data, spec.get('columns'), fiscal_actors)
        check_transfers(rows)
        weights = weights_from(options, {row['actor'] for row in rows})
        results = [evaluate(rows, rate, base_year, fiscal_actors, weights) for rate in parsed_rates]
        producer = Path(__file__).resolve()
        result = {
            'result_format_version': 1, 'method': 'cost_benefit', 'options': options,
            'columns': spec['columns'], 'unit': rows[0]['unit'],
            'ranking_criterion': 'weighted_net_benefit' if weights is not None else 'net_benefit',
            'provenance': {'data_path': str(data), 'data_sha256': data_hash,
                           'spec_path': str(spec_path), 'spec_sha256': spec_hash,
                           'producer_path': str(producer), 'producer_sha256': script_sha256(producer)},
            'results': results, 'rank_ranges': ranges(results, weights is not None),
        }
        require(script_sha256(data) == data_hash, 'data', 'an unchanged ledger during execution')
        require(script_sha256(spec_path) == spec_hash, 'spec', 'an unchanged specification during execution')
        output.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(output, result, default=json_number)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    command = commands.add_parser('run', help='Calculate present values, MVPF and alternative ranks')
    command.add_argument('spec', type=Path, help='Cost-benefit specification JSON')
    args = parser.parse_args()
    try:
        run(args.spec)
    except (ValueError, OSError, DecimalException, OverflowError, csv.Error) as exc:
        print(f'cost_benefit: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
