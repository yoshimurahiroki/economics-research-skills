"""Build the observed store panel, then summarize and pool its conversion rates."""

import argparse
import json
import sys
from pathlib import Path

scripts_dir = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(scripts_dir))
from research_data import digest, main as research_data, write_json


SAMPLE = 'observed-store-months-v1'
POPULATION = 'Observed store-months for stores A and B from January through April 2020'
UNIT = 'store-month'


def reference(root, path):
    return {'path': path.relative_to(root).as_posix(), 'sha256': digest(path.read_bytes())}


def definition(unit, meaning, **details):
    return {'unit': unit, 'definition': meaning, 'version': '1', **details}


def assembly_spec(root, store, prices):
    timing = {'measurement_window': 'calendar month', 'available_at': 'monthly close'}
    price_join = dict(
        table=reference(root, prices),
        left=['month'],
        right=['month'],
        columns=['cpi'],
        cardinality='many_to_one',
        unmatched='error',
    )
    transformations = [
        dict(op='real', input='revenue_yen', deflator='cpi', base=100, output='revenue_real'),
        dict(op='ratio', numerator='orders', denominator='visits', scale=100,
             output='conversion_pct'),
        dict(op='lag', input='revenue_real', output='revenue_lag1', by=['store_id'],
             time='month', frequency='M', periods=1),
        dict(op='row_id', columns=['store_id', 'month'], output='row_id'),
    ]
    grain = ['store_id', 'month']
    return {
        'base': reference(root, store),
        'numeric': ['orders', 'visits', 'revenue_yen', 'cpi'],
        'joins': [price_join],
        'question': 'What were real sales and conversion per visit in the observed store-months?',
        'population': POPULATION, 'observation_unit': UNIT,
        'economic_model': 'Store orders arise from visits in the same calendar month',
        'mechanism': 'Orders divided by visits measure conversion',
        'estimand': 'Orders per 100 observed visits and revenue at January 2020 prices',
        'identification': 'Accounting identities on the received records',
        'definitions': {
            'store_id': definition('identifier', 'Persistent store ID', role='id', source_fields=['store_id']),
            'month': definition('calendar_month', 'Calendar month of transactions', role='time', source_fields=['month']),
            'orders': definition('orders', 'Orders in the observed store-month', timing=timing, source_fields=['orders']),
            'visits': definition('visits', 'Visits in the observed store-month', timing=timing, source_fields=['visits']),
            'revenue_yen': definition('JPY_current', 'Nominal monthly revenue', source_fields=['revenue_yen']),
            'cpi': definition('index_2020_01_100', 'Price index with January 2020 equal to 100', source_fields=['cpi']),
            'revenue_real': definition('JPY_2020_01', 'Nominal revenue times 100 divided by CPI',
                inputs=['revenue_yen', 'cpi'], role='outcome', timing=timing,
                rationale='A common price base measures sales across months',
                measurement={'price_base': '2020-01', 'scale': 'level',
                             'source_locator': 'store-month.csv and store-prices.csv'}),
            'conversion_pct': definition('percent', 'Orders per 100 visits in the same store-month',
                inputs=['orders', 'visits'], role='outcome', timing=timing,
                rationale='Observed visits define the denominator of conversion'),
            'revenue_lag1': definition('JPY_2020_01', 'Real sales in the preceding calendar month',
                inputs=['store_id', 'month', 'revenue_real'], role='auxiliary',
                timing={'measurement_window': 'preceding calendar month', 'available_at': 'preceding monthly close'}),
            'row_id': definition('identifier', 'Unique store and month pair', role='id', inputs=['store_id', 'month']),
        },
        'transformations': transformations,
        'grain': grain,
        'panel': dict(entity='store_id', time='month', balanced=False),
        'sample': dict(id=SAMPLE, row_id='row_id', filters=[], complete_cases=[],
                       require_common=False),
    }


def monthly_spec(root, record_path):
    record = json.loads(record_path.read_bytes())
    table = record['table']
    path = record_path.parent / table['path']
    return {
        'base': {'path': path.relative_to(root).as_posix(), 'sha256': table['sha256']},
        'numeric': ['orders', 'visits', 'conversion_pct'],
        'definitions': {**record['definitions'],
            'pooled_pct': definition('percent', 'Total orders per 100 visits', inputs=['orders', 'visits']),
            'total_orders': definition('orders', 'Total orders on matched support', inputs=['orders', 'visits']),
            'total_visits': definition('visits', 'Total visits on matched support', inputs=['orders', 'visits']),
            'mean_store_pct': definition('percent', 'Arithmetic mean of store conversion rates', inputs=['conversion_pct']),
            'n_stores': definition('stores', 'Number of observed stores in the month', inputs=['store_id']),
        },
        'grain': ['month'],
        'transformations': [{'op': 'aggregate', 'by': ['month'], 'metrics': {
            'pooled_pct': {'stat': 'rate', 'numerator': 'orders', 'denominator': 'visits',
                           'numerator_output': 'total_orders', 'denominator_output': 'total_visits', 'scale': 100},
            'mean_store_pct': {'stat': 'mean', 'input': 'conversion_pct'},
            'n_stores': {'stat': 'count', 'input': 'store_id'},
        }}],
    }


def descriptive_spec(root, record):
    return dict(
        result_id='store-month-description-v1',
        data_record=reference(root, record),
        observation_unit=UNIT,
        entity='store_id',
        population=POPULATION,
        period='January through April 2020',
        specification='Summaries of sales and orders per visit for observed store-months',
        denominator='Store-months with a recorded value for the variable being summarized',
        variables=['revenue_real', 'conversion_pct'],
        sample=dict(id=SAMPLE, policy='available-case'),
        weights={'kind': 'none'},
        distributions={'conversion_pct': {'ecdf': {}}},
        quantiles=dict(probabilities=[0.25, 0.5, 0.75], type=7),
        engine='numeric',
    )


def run_command(command, spec, path, root, output):
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, spec)
    research_data([command, str(path), '--root', str(root), '--output', str(output)])


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='stage', required=True)
    for stage, names in (
        ('assemble', ('root', 'store', 'prices', 'spec', 'analysis')),
        ('describe', ('root', 'record', 'describe_spec', 'aggregate_spec', 'result', 'monthly')),
    ):
        sub = commands.add_parser(stage)
        for name in names:
            sub.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.stage == 'assemble':
        run_command('assemble', assembly_spec(args.root, args.store, args.prices),
                    args.spec, args.root, args.analysis.parent)
    else:
        run_command('describe', descriptive_spec(args.root, args.record), args.describe_spec, args.root, args.result.parent)
        run_command('assemble', monthly_spec(args.root, args.record), args.aggregate_spec, args.root, args.monthly.parent)


if __name__ == '__main__':
    main()
