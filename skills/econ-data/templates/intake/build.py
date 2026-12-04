"""Prepare and document the synthetic regional sales study."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pandas as pd

templates = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(templates), str(templates.parent / 'scripts')]
from data_audit import audit, check_wide_long_roundtrip, key_issues, sha256, strict_numeric
from research_data import assemble, csv_header, require, transform_table, write_frame, write_json


def read_json(path):
    return json.loads(path.read_bytes())


def read_csv(path, **options):
    csv_header(path)
    return pd.read_csv(path, **({'dtype': 'string', 'keep_default_na': False} | options))


def reference(root, path):
    return {'path': path.relative_to(root).as_posix(), 'sha256': sha256(path)}


def definitions(config, fields):
    return {name: {key: value for key, value in config['definitions'][name].items() if key != 'dtype'}
            for name in fields}


def save_table(directory, name, frame):
    return write_frame(directory / (name + '.csv'), list(frame), frame)


def saved_table(record_path):
    record = read_json(record_path)
    path = record_path.parent / record['table']['path']
    require(sha256(path) == record['table']['sha256'], f'Table hash differs: {path}')
    return record, read_csv(path)


def measure_map(panel):
    return {month: {field: f'{prefix}_{month}' for field, prefix in panel['measures'].items()}
            for month in panel['months']}


def snapshot(root, config, output):
    raw, municipal = config['raw'], config.get('municipal_sources', {})
    require(not set(raw) & set(municipal), 'Input source names collide')
    sources = list((raw | municipal).values())
    names = [Path(source['path']).name for source in sources]
    require(len(set(names)) == len(names), f'Input file names collide: {sorted(names)}')
    for source in sources:
        path = root / source['path']
        content = path.read_bytes()
        require(hashlib.sha256(content).hexdigest() == source['sha256'], f'Input hash differs: {path}')
        target = output / path.name
        if target.exists():
            require(sha256(target) == source['sha256'], f'Existing snapshot differs from the input: {target}')
            continue
        target.write_bytes(content)
        target.chmod(0o444)
        require(sha256(target) == source['sha256'], f'Saved snapshot hash differs: {target}')


def receive(root, config, output, raw_path):
    frames, inventory = {}, {}
    for name, source in config['raw'].items():
        path = raw_path.parent / Path(source['path']).name
        actual = reference(root, path)
        require(actual['sha256'] == source['sha256'], f'Input hash differs: {path}')
        frame = read_csv(path, **source['read'])
        numeric = config['transaction_analysis']['numeric'] if name == 'transactions' else []
        diagnostic = audit(frame.replace('', pd.NA), source['key'], {}, numeric)
        issues = key_issues(frame, source['key'])
        diagnostic['source_records'] = {
            reason: [{'record': i + 1, **frame.iloc[i].to_dict()} for i in positions]
            for reason, positions in issues.items()
        }
        inventory[name] = {**source, **actual, 'bytes': path.stat().st_size, 'audit': diagnostic}
        frames[name] = frame
    write_json(output / 'receipt.json', inventory)
    for name, source in inventory.items():
        require(source['audit']['status'] != 'BLOCK', f'{name}: {source["audit"]}')

    raw = frames['transactions']
    require(list(raw) == config['adopted']['transactions']['columns'], 'Transaction input columns differ')
    pd.to_datetime(raw['order_date'], format='%Y-%m-%d', errors='raise')
    for name, layout in config['tables'].items():
        frame = raw[layout['columns']].drop_duplicates()
        key = layout['primary_key']
        issues = key_issues(frame, key)
        if any(issues.values()):
            positions = sorted(set(issues['missing_positions'] + issues['repeated_positions']))
            conflict_keys = pd.MultiIndex.from_frame(frame.iloc[positions][key])
            source_rows = raw.loc[pd.MultiIndex.from_frame(raw[key]).isin(conflict_keys)]
            raise ValueError(f'{name} key conflicts: {source_rows.to_dict("index")}')
        save_table(output, name, frame)

    panel = config['panel']
    wide = pd.DataFrame({'region_id': frames['panel']['region_id']})
    for month, fields in measure_map(panel).items():
        token = frames['panel'][f'events_{month}']
        state = token.map(panel['status_codes']).fillna('observed')
        events = strict_numeric(token, [key for key in panel['status_codes'] if key != '0'])[0]
        require(events.dropna().ge(0).all(), f'Event counts must be nonnegative: {month}')
        wide[fields['source_token']] = token
        wide[fields['status']] = state
        wide[fields['events']] = events.astype(float)
        for field in ('exposure', 'stock'):
            values = strict_numeric(frames['panel'][f'{field}_{month}'].replace('', pd.NA))[0]
            require(values.dropna().ge(0).all(), f'{field} must be nonnegative: {month}')
            wide[fields[field]] = values.astype(float)
    save_table(output, 'panel-wide', wide)


def reconstruct(root, config, output, receipt_path):
    tables = config['tables']
    joins = [
        {'table': reference(root, receipt_path.parent / (fk['table'] + '.csv')), 'left': [fk['column']],
         'right': [fk['key']], 'columns': [name for name in tables[fk['table']]['columns'] if name != fk['key']],
         'cardinality': fk['cardinality'], 'unmatched': 'error'}
        for fk in tables['transactions']['foreign_keys']
    ]
    adopted = config['adopted']['transactions']
    assemble_table(root, output, receipt_path.parent / 'transactions.csv',
                   config, adopted['columns'], adopted['key'], joins=joins,
                   observation_unit=adopted['observation_unit'])


def assemble_table(root, directory, path, config, fields, grain, **spec):
    options = {'base': reference(root, path), 'grain': grain,
               'definitions': definitions(config, fields), **spec}
    return assemble(options, root, directory)


def construct(root, config, output, reconstructed, receipt_path, received_path):
    _, joined = saved_table(reconstructed)
    source = read_json(receipt_path)['transactions']
    raw = read_csv(root / source['path'], **source['read'])
    key = config['tables']['transactions']['primary_key']
    columns = config['adopted']['transactions']['columns']
    pd.testing.assert_frame_equal(raw[columns], joined[columns])
    transaction = config['transaction_analysis']
    outputs = [step['output'] for step in transaction['transformations']]
    assemble_table(root, output / 'transactions', reconstructed.parent / 'analysis.csv',
                   config, [*columns, *outputs], key, **transaction, weights={'kind': 'none'},
                   observation_unit=config['adopted']['transactions']['observation_unit'])

    construct_panel(root, config, output / 'panel', received_path)


def reshape(root, config, output, wide_path):
    panel = config['panel']
    mapping = measure_map(panel)
    wide = read_csv(wide_path)
    wide_fields = {name: field for pairs in mapping.values() for field, name in pairs.items()}
    panel_config = {**config, 'definitions': config['definitions'] | {
        name: {**config['definitions'][field], 'source_fields': [name]}
        for name, field in wide_fields.items()
    }}
    panel_key = config['adopted']['panel']['key']
    long_fields = [*panel_key, *panel['measures']]
    long_dir = output / 'long'
    assemble_table(root, long_dir, wide_path, panel_config,
                   [*wide_fields, *long_fields], panel_key, transformations=[
                       {'op': 'wide_to_long', 'id': ['region_id'], 'columns': mapping, 'names_to': 'month'},
                   ])
    long_path = long_dir / 'analysis.csv'
    long = read_csv(long_path)
    _, restored, _, _ = transform_table(list(long), long, [
        {'op': 'long_to_wide', 'id': ['region_id'], 'columns': mapping,
         'names_from': 'month', 'values_from': list(panel['measures'])},
    ], definitions(panel_config, [*wide_fields, *long_fields]), {})
    restored_path = output / 'adapted-wide.csv'
    save_table(output, restored_path.stem, restored)
    counts = check_wide_long_roundtrip(wide, long, read_csv(restored_path),
                                       key=['region_id'], period='month', mapping=mapping)
    write_json(output / 'roundtrip.json', {'keys': panel_key, 'calendar_cells': len(long),
                                           'observed_cells': counts})

    received = long.loc[long['status'].ne('absent_period')]
    save_table(output, 'received', received)


def construct_panel(root, config, output, received_path):
    panel = config['panel']
    panel_key = config['adopted']['panel']['key']
    calendar = {'by': ['region_id'], 'time': 'month', 'frequency': panel['frequency']}
    operations = [
        {'op': 'row_id', 'columns': panel_key, 'output': 'cell_id'},
        {'op': 'lag', 'input': 'events', 'output': 'events_lag', **calendar},
        {'op': 'diff', 'input': 'events', 'output': 'events_change', **calendar},
        {'op': 'growth', 'input': 'events', 'output': 'events_growth',
         'scale': 100, 'on_invalid': 'missing', **calendar},
    ]
    panel_fields = [*panel_key, *panel['measures'], *(step['output'] for step in operations)]
    assemble_table(root, output, received_path, config, panel_fields, panel_key,
                   numeric=['events', 'exposure', 'stock'], transformations=operations,
                   panel={'entity': 'region_id', 'time': 'month', 'balanced': False},
                   sample={'id': 'received-region-months', 'row_id': 'cell_id'},
                   observation_unit=config['adopted']['panel']['observation_unit'])


def aggregate_regions(root, config, output, panel_record):
    panel = config['panel']
    calendar = {'by': ['region_id'], 'time': 'month', 'frequency': panel['frequency']}
    numeric = ['events', 'exposure', 'stock']
    stock = {'op': 'baseline', 'input': 'stock', 'output': 'stock_final', 'mode': 'value',
             'period': panel['stock_period'], **calendar}
    stock_metric = {'stock_final': {'stat': 'max', 'input': 'stock_final', 'missing': 'complete'}}
    metrics = panel['metrics'] | stock_metric
    record, _ = saved_table(panel_record)
    fields = [*record['definitions'], 'stock_final', *panel['metrics']]
    fields += [metric[part] for metric in metrics.values()
               for part in ('numerator_output', 'denominator_output') if part in metric]
    assemble_table(root, output, panel_record.parent / record['table']['path'],
                   config, fields, ['region_id'], numeric=numeric, transformations=[
                       stock, {'op': 'aggregate', 'by': ['region_id'], 'metrics': metrics},
                   ], observation_unit='region')


def quantity(value, n, numerator, denominator, unit):
    return {'value': value, 'n': n, 'numerator': numerator, 'denominator': denominator, 'unit': unit}


def saved_quantities(transactions, regions, region_record):
    def numeric(name):
        return pd.to_numeric(transactions[name].replace('', pd.NA))

    sales, items = numeric('real_sales'), numeric('quantity')
    priced = sales.dropna()
    both = sales.notna() & items.notna()
    n, total = len(priced), float(priced.sum())
    n_items, item_total, sold = int(both.sum()), float(sales[both].sum()), float(items[both].sum())
    region_metrics = ('event_rate', 'weighted_events')
    support = {(entry['group'][0], entry['output']): entry['usable_rows']
               for entry in region_record['transformations'][-1]['support']}

    def number(row, name):
        return float(row[name]) if row[name] else None

    by_region = {}
    for row in regions.to_dict('records'):
        region = row['region_id']
        metrics = {}
        for name, numerator, denominator in zip(region_metrics, ('rate_events', 'weighted_event_sum'),
                                                 ('rate_exposure', 'weight_sum')):
            metrics[name] = quantity(number(row, name), support[region, name],
                                     number(row, numerator), number(row, denominator),
                                     region_record['definitions'][name]['unit'])
        by_region[region] = {
            'n': int(row['n_cells']), 'n_events': int(row['n_events']), **metrics,
            'events_total': quantity(number(row, 'events_total'), int(row['n_events']), None, None, 'events'),
            'stock_final': quantity(number(row, 'stock_final'), int(bool(row['stock_final'])), None, None, 'items'),
        }
    return {'transactions': {
        'mean_real_sales': quantity(total / n if n else None, n, total, n, 'JPY at 2020 prices per transaction'),
        'real_sales_per_item': quantity(item_total / sold if n_items and sold else None, n_items, item_total, sold,
                                        'JPY at 2020 prices per item'),
    }, 'regions': by_region}


def describe_table(name, frame, config, layout, schema=None):
    fields = config['definitions']
    types = {field['name']: field['pandas_dtype'] for field in schema or []}
    return {'name': name, 'observation_unit': layout['grain'], 'rows': len(frame),
            'primary_key': layout['primary_key'], 'foreign_keys': layout.get('foreign_keys', []),
            'columns': [{'name': field, **fields[field], 'stored_type': types.get(field, 'CSV text'),
                         'observed': int(frame[field].ne('').sum()), 'missing': int(frame[field].eq('').sum())}
                        for field in frame]}


def pipe_table(headings, rows):
    lines = ['| ' + ' | '.join(headings) + ' |', '| ' + ' | '.join(['---'] * len(headings)) + ' |']
    lines += ['| ' + ' | '.join(('' if value is None else str(value)).replace('|', r'\|') for value in row) + ' |'
              for row in rows]
    return '\n'.join(lines)


def codebook_tables(book):
    blocks = []
    for table in book['tables']:
        key = ', '.join(table['primary_key'])
        foreign = ', '.join(f"{item['column']} → {item['table']}.{item['key']}" for item in table['foreign_keys'])
        blocks.append(f"## {table['name']}\n\n"
                      f"Observation unit **{table['observation_unit']}** · N = {table['rows']} · PK `{key}`"
                      + (f" · FK {foreign}" if foreign else ''))
        blocks.append(pipe_table(['Variable', 'Type', 'Unit', 'Definition', 'Observed', 'Missing', 'Timing', 'Source fields', 'Version'],
                                 ([row['name'], row['stored_type'], row['unit'], row['definition'],
                                   row['observed'], row['missing'], row.get('timing'), ', '.join(row['source_fields']),
                                   row['version']] for row in table['columns'])))
    flow = book['sample_flow']
    blocks.append('## Transaction sample flow')
    blocks.append(pipe_table(['Step', 'Before', 'Sequential exclusions', 'After', 'Customers', 'Initial share', 'Overlapping reasons'],
                             ([step['step'], step['rows_before'], step['newly_excluded_rows'],
                               step['rows_after'], step.get('retained_entity_count'), step.get('share_of_initial'),
                               book['exclusion_counts'].get(step['step'])] for step in flow)))
    blocks.append('## Counts and denominators')
    summary = book['quantities']
    metrics = [(name, item) for name, item in summary['transactions'].items()]
    metrics += [(region + ' ' + name, row[name]) for region, row in summary['regions'].items()
                for name in ('event_rate', 'weighted_events', 'events_total', 'stock_final')]
    blocks.append(pipe_table(['Quantity', 'N', 'Numerator', 'Denominator', 'Value', 'Unit'],
                             ([name, row['n'], row['numerator'], row['denominator'], row['value'], row['unit']]
                              for name, row in metrics)))
    blocks.append('## Panel observation codes')
    blocks.append(pipe_table(['Source marker', 'Observation state'], book['status_codes'].items()))
    return '\n\n'.join(blocks) + '\n'


def publish(root, config, output, receipt_path, records, template):
    receipt = read_json(receipt_path)
    for source in receipt.values():
        require(sha256(root / source['path']) == source['sha256'], f'Input changed: {source["path"]}')
    tables = [describe_table(name, read_csv(receipt_path.parent / (name + '.csv')),
                             config, config['tables'][name]) for name in config['tables']]
    recon, analyses = {}, {}
    for name, path in zip(('analysis_transactions', 'analysis_panel', 'analysis_regions'), records):
        record, frame = saved_table(path)
        recon[name] = record
        analyses[name] = frame
        tables.append(describe_table(name, frame, config,
                                     {'grain': record['observation_unit'], 'primary_key': record['grain']},
                                     record['table']['schema']))
    txn, panel, regions = analyses.values()
    sample = recon['analysis_transactions']['sample']
    quantities = saved_quantities(txn, regions, recon['analysis_regions'])
    result = {'result_id': 'regional-sales-summary', 'specification': config['specification_id'],
              'status': 'completed', 'adopted': config['adopted'],
              'sample': {'n_observations': len(txn), 'row_ids': txn['transaction_id'].tolist(),
                         'id': sample['id']},
              'panel_sample': {'n_observations': len(panel), 'row_ids': panel['cell_id'].tolist()},
              'quantities': quantities,
              'provenance': {'data_records': [reference(root, path) for path in records]}}
    result_path = output / 'analysis' / 'result.json'
    write_json(result_path, result)
    book = {'result_id': result['result_id'], 'result_sha256': sha256(result_path),
            'specification': config['specification_id'], 'tables': tables,
            'sample': result['sample'], 'panel_sample': result['panel_sample'],
            'sample_flow': sample['flow'],
            'exclusion_counts': {entry['reason']: len(entry['excluded_ids']) for entry in sample['exclusions']},
            'quantities': quantities, 'status_codes': config['panel']['status_codes'] | {'positive': 'observed'}}
    manuscript = output / 'manuscript'
    write_json(manuscript / 'codebook.json', book)
    (manuscript / 'codebook.qmd').write_text(
        template.read_text(encoding='utf-8').replace('<!-- codebook-tables -->', codebook_tables(book)),
        encoding='utf-8',
    )
    environment = {**os.environ, 'QUARTO_DENO_DOM': os.environ['DENO_DOM_PLUGIN']}
    subprocess.run(['quarto', 'render', 'codebook.qmd', '--to', 'html'],
                   cwd=manuscript, env=environment, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = {'snapshot': snapshot, 'receive': receive, 'reconstruct': reconstruct, 'reshape': reshape,
                  'construct': construct, 'aggregate': aggregate_regions}
    parser.add_argument('stage', choices=[*operations, 'prepare', 'publish'])
    parser.add_argument('root', type=Path)
    parser.add_argument('spec', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('inputs', nargs='*', type=Path)
    args = parser.parse_args()
    config = read_json(args.spec)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if args.stage == 'publish':
        receipt, *records, template = args.inputs
        publish(args.root, config, output, receipt, records, template)
    elif args.stage == 'prepare':
        from prepare import prepare_example
        prepare_example(args.root, config, output, *args.inputs)
    else:
        operations[args.stage](args.root, config, output, *args.inputs)


if __name__ == '__main__':
    main()
