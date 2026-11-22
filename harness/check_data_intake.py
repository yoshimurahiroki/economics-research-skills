"""Verify the synthetic intake workflow through the research DAG."""
import hashlib
import importlib
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pandas as pd

import slop


ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = Path('skills/econ-data/templates')
PROJECT = TEMPLATES / 'research-project.json'
SPEC = TEMPLATES / 'normalized-data.json'
STORE = '.agents/state/intake-check.json'


def read_json(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv(path):
    return pd.read_csv(path, dtype='string', keep_default_na=False)


def check_project_layout_and_contract(project, spec):
    paths = spec['layout']
    assert paths == {'raw': 'data/raw', 'normalized': 'data/intermediate', 'analysis': 'data/analysis',
                     'result': 'analysis', 'figure': 'outputs/figures', 'document': 'manuscript',
                     'exploration': 'notes', 'frozen_slides': 'slides'}
    layers = {'snapshot': 'raw', 'receive': 'normalized', 'reconstruct': 'normalized',
              'reshape': 'normalized', 'prepare': 'analysis', 'construct': 'analysis', 'aggregate': 'analysis'}
    for stage in project['stages']:
        if stage['id'] in layers:
            assert all(Path(paths[layers[stage['id']]]) in Path(path).parents for path in stage['outputs'].values())
        else:
            assert Path(paths['result']) in Path(stage['outputs']['result']).parents
            assert all(Path(paths['document']) in Path(stage['outputs'][key]).parents
                       for key in ('codebook', 'source', 'html'))
    for contract in spec['adopted'].values():
        assert all(contract[field] for field in ('population', 'period', 'observation_unit', 'key',
                   'outcome', 'unit', 'numerator', 'denominator', 'weights', 'columns'))
        assert contract['outcome'] in spec['definitions']


def run_project(root, *, state='executed'):
    command = [sys.executable, str(ROOT / 'harness/research.py'), '--root', str(root), '--store', STORE,
               '--profile', 'intake', str(PROJECT)]
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode:
        store = root / STORE
        tasks = read_json(store).get('tasks', {}) if store.exists() else {}
        logs = [task.get('outputs', {}).get('research:execution', {}).get('value', {}).get('log', '')
                for task in tasks.values() if task['status'] == 'failed']
        raise AssertionError(completed.stdout + completed.stderr + '\n'.join(logs))
    return read_json_from_run(completed.stdout, state)


def read_json_from_run(stdout, state):
    stages = json.loads(stdout)
    assert all(stage['status'] == state for stage in stages.values()), stages
    return {stage: value['outputs'] for stage, value in stages.items()}


def check_primary_and_foreign_keys(tables, spec):
    for name, table in tables.items():
        contract = spec['tables'][name]
        key = contract['primary_key']
        assert list(table) == contract['columns']
        assert not table[key].eq('').any().any() and not table.duplicated(key).any()
        for fk in contract['foreign_keys']:
            assert table[fk['column']].ne('').all()
            assert set(table[fk['column']]) <= set(tables[fk['table']][fk['key']])


def check_key_diagnostics(audit):
    frame = pd.DataFrame({'order': ['0001', '', '0001', '0002'], 'line': ['1', '1', '2', '1']})
    record = audit.audit(frame, ['order'], {}, [])
    assert record['status'] == 'BLOCK'
    assert record['key']['missing_positions'] == [1]
    assert record['key']['repeated_positions'] == [0, 2]
    assert audit.key_issues(frame, ['order', 'line']) == {'missing_positions': [1], 'repeated_positions': []}


def check_raw_and_reconstruction(root, spec, stages, before):
    receipt = read_json(root / stages['receive']['receipt'])
    for name, source in spec['raw'].items():
        original, snapshot = root / source['path'], root / stages['snapshot'][name]
        assert receipt[name]['path'] == stages['snapshot'][name]
        assert receipt[name]['read'] == source['read'] and receipt[name]['version'] == source['version']
        for field in ('retrieved_at', 'license_or_access', 'dictionary'):
            assert receipt[name][field] == source[field]
        assert receipt[name]['bytes'] == snapshot.stat().st_size
        assert receipt[name]['sha256'] == digest(snapshot) == before[name] == digest(original)
        assert snapshot.stat().st_mode & 0o222 == 0
    raw = csv(root / stages['snapshot']['transactions'])
    return raw


def check_sample_and_derived_variables(raw, analysis, record, result, book):
    definitions = record['definitions']
    real = definitions['real_sales']
    assert (real['source_fields'], real['timing'], real['unit'], real['version']) == (
        ['nominal_sales', 'cpi'], 'transaction date', 'JPY at 2020 prices', 'synthetic-intake-1')
    assert real['measurement']['formula'] == 'nominal_sales * 100 / cpi'
    assert all(math.isclose(float(row.real_sales), float(row.unit_price) * float(row.quantity) * 100 / float(row.cpi))
               for row in analysis.itertuples())
    sample = record['sample']
    reasons = [raw['order_date'].str[:7].ne('2024-06'), raw['order_status'].ne('settled'), raw['quantity'].eq('')]
    assert len(sample['flow']) == len(reasons) + 1
    keep = pd.Series(True, index=raw.index)
    for mask, step, exclusion in zip(reasons, sample['flow'][1:], sample['exclusions']):
        before = int(keep.sum())
        keep &= ~mask
        assert step['rows_before'] == before
        assert step['rows_after'] == int(keep.sum())
        assert step['newly_excluded_rows'] == before - int(keep.sum())
        assert exclusion['excluded_ids'] == raw.loc[mask, 'transaction_id'].tolist()
        assert book['exclusion_counts'][step['step']] == int(mask.sum())
    assert [step['removed_ids'] for step in sample['flow'][1:]] == [['0008'], ['0004', '0005'], ['0006']]
    assert [step['retained_entity_count'] for step in sample['flow']] == [4, 4, 4, 3]
    assert [step['retained_region_count'] for step in sample['flow']] == [3, 3, 3, 2]
    assert sample['flow'][-1]['retained_cluster_count'] == 2
    assert sample['flow'][0]['retained_periods'] == ['2024-06', '2024-07']
    assert sample['flow'][-1]['retained_periods'] == ['2024-06']
    assert sample['flow'][-1]['retained_by_group'] == [{'group': 'settled', 'rows': 4, 'entities': 3}]
    assert sample['flow'][-1]['share_of_initial'] == 4 / 8
    assert sample['flow'][-1]['share_removed_of_entered'] == 1 / 5
    kept = raw.loc[keep, 'transaction_id'].tolist()
    assert len(raw) == sum(step['newly_excluded_rows'] for step in sample['flow']) + len(kept)
    assert sample['row_ids'] == result['sample']['row_ids'] == book['sample']['row_ids'] == analysis['transaction_id'].tolist() == kept
    assert sample['flow'] == book['sample_flow']


def check_panel_states_and_roundtrip(raw, panel, long, wide, roundtrip, spec):
    codes = {'0': 'zero', 'N': 'inapplicable', 'R': 'refused', 'S': 'suppressed',
             '': 'unreported', 'GAP': 'absent_period'}
    source = {(row['region_id'], month): row[f'events_{month}']
              for row in raw.to_dict('records') for month in spec['panel']['months']}
    assert set(long[['region_id', 'month']].itertuples(index=False, name=None)) == set(source)
    assert not long.duplicated(['region_id', 'month']).any()
    for row in long.itertuples():
        token = source[row.region_id, row.month]
        assert row.source_token == token
        assert row.status == codes.get(token, 'observed')
        if row.status in ('zero', 'observed'):
            assert float(row.events) == float(token)
        else:
            assert row.events == ''
    assert set(panel['status']) == set(codes.values()) - {'absent_period'} | {'observed'}
    fields = roundtrip['observed_cells']
    assert roundtrip['calendar_cells'] == len(source)
    for field, prefix in spec['panel']['measures'].items():
        columns = [f'{prefix}_{month}' for month in spec['panel']['months']]
        assert fields[field] == int(long[field].ne('').sum()) == int(wide[columns].ne('').sum().sum())


def number(value):
    return float(value) if value else None


def check_panel_calendar(panel):
    cells = {(row.region_id, pd.Period(row.month, freq='M')): number(row.events) for row in panel.itertuples()}
    assert ('01', pd.Period('2024-03', freq='M')) not in cells
    for row in panel.itertuples():
        current = pd.Period(row.month, freq='M')
        previous = cells.get((row.region_id, current - 1))
        events = number(row.events)
        assert number(row.events_lag) == previous
        assert number(row.events_change) == (events - previous if events is not None and previous is not None else None)
        actual = number(row.events_growth)
        if events is None or not previous:
            assert actual is None
        else:
            assert math.isclose(actual, 100 * (events / previous - 1))


def check_denominators_and_codebook(root, stages, transactions, panel, regions, book, result, tables):
    assert result['quantities'] == book['quantities']
    assert len(transactions) == result['sample']['n_observations'] == book['sample']['n_observations']
    assert len(panel) == result['panel_sample']['n_observations'] == book['panel_sample']['n_observations']
    assert panel['cell_id'].tolist() == result['panel_sample']['row_ids'] == book['panel_sample']['row_ids']
    totals = result['quantities']['transactions']
    sales = sum(map(float, transactions['real_sales']))
    for name, denominator in [('mean_real_sales', len(transactions)),
                              ('real_sales_per_item', sum(map(float, transactions['quantity'])))]:
        assert totals[name]['n'] == len(transactions)
        assert totals[name]['numerator'] == sales and totals[name]['denominator'] == denominator
        assert totals[name]['value'] == sales / denominator

    for row in regions.itertuples():
        summary = result['quantities']['regions'][row.region_id]
        cells = panel.loc[panel['region_id'].eq(row.region_id)]
        events = [float(value) for value in cells['events'] if value]
        pairs = [(float(x), float(w)) for x, w in zip(cells['events'], cells['exposure']) if x and w]
        assert len(cells) == summary['n'] == int(row.n_cells)
        assert len(events) == summary['n_events'] == int(row.n_events)
        total = sum(events) if events else None
        assert number(row.events_total) == summary['events_total']['value'] == total
        assert summary['events_total']['n'] == len(events)
        stock = number(cells.loc[cells['month'].eq('2024-05'), 'stock'].item())
        assert number(row.stock_final) == summary['stock_final']['value'] == stock
        assert summary['stock_final']['n'] == int(stock is not None)
        for name, numerator_field, denominator_field in [
            ('event_rate', 'rate_events', 'rate_exposure'),
            ('weighted_events', 'weighted_event_sum', 'weight_sum'),
        ]:
            numerator = sum(x if name == 'event_rate' else x * w for x, w in pairs) if pairs else None
            denominator = sum(w for x, w in pairs) if pairs else None
            item = summary[name]
            assert item['n'] == len(pairs)
            assert item['numerator'] == number(getattr(row, numerator_field)) == numerator
            assert item['denominator'] == number(getattr(row, denominator_field)) == denominator
            assert item['value'] == number(getattr(row, name)) == (numerator / denominator if denominator else None)

    assert book['result_sha256'] == digest(root / stages['publish']['result'])
    assert book['result_id'] == result['result_id']
    tables = tables | {'analysis_transactions': transactions, 'analysis_panel': panel, 'analysis_regions': regions}
    assert set(tables) == {table['name'] for table in book['tables']}
    for table in book['tables']:
        frame = tables[table['name']]
        assert table['rows'] == len(frame)
        assert [column['name'] for column in table['columns']] == list(frame)
        assert not frame.duplicated(table['primary_key']).any()
        for column in table['columns']:
            assert all(column[field] for field in ('dtype', 'stored_type', 'unit', 'definition', 'version'))
            assert column['observed'] == int(frame[column['name']].ne('').sum())
            assert column['missing'] + column['observed'] == len(frame)
    assert len(book['tables'][0]['foreign_keys']) == 2
    html = (root / stages['publish']['html']).read_text()
    assert all(text in html for text in ('Regional sales data codebook', 'mean_real_sales', 'rate_exposure',
                                        '1460.0', 'customer_id', 'suppressed', '365.0'))


def check_acquisition_pages(data, root):
    series = 'NY.GDP.PCAP.CD'
    counts = {'pages': 2, 'total': 2}
    spec = {'provider': 'worldbank', 'series': series, 'countries': ['JPN'], 'start': 2023, 'end': 2024,
            'unit': 'current USD per person', 'definition': 'Gross domestic product per person'}

    def response(request, timeout):
        query = parse_qs(urlsplit(request.full_url).query)
        page = int(query['page'][0])
        if '/country/' in request.full_url:
            header = {'page': page, **counts}
            rows = [] if page == 2 and counts['total'] == 3 else [
                {'country': {'id': 'JP', 'value': 'Japan'}, 'countryiso3code': 'JPN',
                 'indicator': {'id': series}, 'date': str(2025 - page), 'value': 1000 * page}]
        else:
            header = {'page': 1, 'pages': 1, 'total': 1}
            rows = [{'id': series, 'name': 'GDP per person'}]
        stream = io.BytesIO(json.dumps([header, rows]).encode())
        stream.status = 200
        stream.headers = {}
        stream.geturl = lambda: request.full_url
        return stream

    directory = root / 'wdi'
    with patch.object(data.sources, 'build_opener') as opener:
        opener.return_value.open.side_effect = response
        data.acquire(spec, directory)
        assert opener.return_value.open.call_count == 3
        record = read_json(directory / 'data-record.json')
        for kind, expected in [('observations', 2), ('definition', 1)]:
            assert record['pagination'][kind] == {
                'total': expected, 'pages': expected, 'pages_retrieved': expected, 'complete': True}
        assert record['table']['rows'] == 2
        for saved in record['responses']:
            path = directory / saved['raw_path']
            assert saved['http_status'] == 200 and 'page=' in saved['request_url']
            assert digest(path) == saved['raw_sha256'] and path.stat().st_size == saved['bytes']
        counts['total'] = 3
        try:
            data.acquire(spec, root / 'wdi-rejected')
        except ValueError as error:
            assert 'empty or unexpected page' in str(error)
        else:
            raise AssertionError('Incomplete API page set completed')
        assert not (root / 'wdi-rejected/data-record.json').exists()


    public_url = 'https://api.census.gov/data/2024/acs/acs5?get=NAME'
    token = 'mock-api-key'

    def census_response(request, timeout):
        assert parse_qs(urlsplit(request.full_url).query)['key'] == [token]
        raw = io.BytesIO(b'[["NAME"],["Synthetic region"]]')
        raw.status = 200
        raw.headers = {'ETag': token}
        raw.geturl = lambda: request.full_url
        return raw

    with patch.object(data.sources, 'build_opener') as opener:
        opener.return_value.open.side_effect = census_response
        _, metadata = data.sources.retrieve(public_url, root / 'census', 'observations.json', census_api_key=token)
        assert metadata['request_url'] == metadata['retrieval_url'] == public_url
        assert token not in json.dumps(metadata)


def rejected(operation, phrase):
    try:
        operation()
    except ValueError as error:
        assert phrase in str(error), str(error)
    else:
        raise AssertionError('Accepted a contract violation: ' + phrase)


def check_source_intake(prep, data, root, stages, spec, output):
    intake = output['sources']
    assert intake['grain'] == ['series_id', 'region_id', 'date']
    assert intake['series']['sales_jpy']['unit'] == 'JPY'
    raw_sources = spec['municipal_sources']
    for source in intake['releases']:
        original = next(item for item in raw_sources.values() if source['version'] == item['version'])
        assert digest(root / source['path']) == digest(root / original['path']) == original['sha256']
        assert (root / source['path']).stat().st_mode & 0o222 == 0
    releases = csv(root / stages['prepare']['municipal'])
    assert not releases.duplicated(intake['grain']).any()
    assert releases['region_id'].tolist() == ['01', '01', '02', '02']
    assert releases['value_raw'].tolist() == ['1.200,50', '(75,25)', '80000', 'S']
    assert [number(value) for value in releases['value']] == [1200.5, -75.25, 800.0, None]
    assert releases['value_status'].tolist() == ['observed', 'observed', 'observed', 'suppressed']
    assert releases['transactions'].tolist() == ['12', '3', '8', '7']
    assert all(releases['date'].str.endswith('+09:00'))
    assert len(intake['superseded']) == 1 and intake['superseded'][0]['source_version'] == 'municipal-1'
    assert sorted((row['region_id'], row['rows'], row['entities']) for row in intake['coverage']) == [
        ('01', 2, 1), ('02', 2, 1)]
    assert intake['coverage'][0]['median'] == (1200.5 - 75.25) / 2
    assert intake['schema']['transactions'] == 'Int64'
    workbook = root / stages['snapshot']['xlsx']
    opts = raw_sources['workbook']['reader']
    assert prep.read_workbook(workbook, **opts)['Revenue (sen)'].tolist() == [100000, 80000, 'S']
    assert prep.read_workbook(workbook, **(opts | {'formula': 'expression'}))['Revenue (sen)'].iloc[0] == '=1000*100'
    html_record = read_json(root / stages['prepare']['extraction'])
    assert html_record['location'] == {'table_index': 1, 'caption': 'Municipal sales, release 2'}
    spec_html = html_record['specification']
    by_index = {key: value for key, value in spec_html.items() if key != 'caption'} | {'table_index': 1}
    assert data.extract_table(by_index, root, root / 'by-index')['table']['rows'] == 2
    rejected(lambda: data.extract_table(spec_html | {'expected_columns': ['old']}, root, root / 'drift'),
             'columns differ')
    text = root / 'local.csv'
    text.write_bytes('Titre\nid;name;amount;code\n01;"é;té";1.234,50;NA\n02;autre;999;-9\n'.encode('latin-1'))
    read = {'encoding': 'latin-1', 'sep': ';', 'header': 1, 'quotechar': '"',
            'na_values': {'code': ['-9']}, 'decimal': ',', 'thousands': '.'}
    raw = prep.read_text_csv(text, read, ['id', 'name', 'amount', 'code'])
    assert raw['id'].tolist() == ['01', '02'] and raw['name'].iloc[0] == 'é;té'
    assert raw['code'].iloc[0] == 'NA' and pd.isna(raw['code'].iloc[1])
    assert raw['amount'].tolist() == ['1.234,50', '999']
    rejected(lambda: prep.read_text_csv(text, read, ['id', 'name']), 'columns differ')
    parsed = prep.numeric_tokens(['1.234,50', '999', '-9', '1.2E3', 'broken'],
                                 {'-9': 'refused'}, decimal=',', thousands='.')
    assert [row['value'] for row in parsed] == [1234.5, 999.0, None, None, None]
    assert [row['status'] for row in parsed] == ['observed', 'observed', 'refused', 'parse_failure', 'parse_failure']
    assert [row['raw'] for row in parsed][-2:] == ['1.2E3', 'broken']
    assert prep.parse_number('(15.4%)', suffix='%', factor='0.01') == -0.154
    assert math.isclose(prep.parse_number('1.230'), 1.23, abs_tol=0.0005, rel_tol=0)
    for token in ('1.2', '-1', '101'):
        rejected(lambda: prep.parse_number(token, integer=True, lower=0, upper=100), 'require' if token == '1.2' else 'range')
    categorical = pd.DataFrame({'code': pd.Categorical(['01', '02', None], categories=['02', '01'], ordered=True)})
    assert [row['value'] for row in prep.numeric_tokens(categorical['code'], {'': 'unreported'}, integer=True)] == [1, 2, None]
    steps = [{'op': 'category', 'input': 'code', 'output': 'status', 'mapping': {'01': 'active', '02': 'closed'}},
             {'op': 'indicator', 'input': 'status', 'output': 'active', 'values': ['active']}]
    code_units = {'code': {'unit': 'provider code'}, 'status': {'unit': 'category'}, 'active': {'unit': 'indicator'}}
    _, coded, _, _ = data.transform_table(['code'], categorical, steps, code_units, {'code': []})
    assert coded['active'].iloc[:2].tolist() == [1, 0] and pd.isna(coded['active'].iloc[2])
    assert coded['status'].value_counts().to_dict() == {'active': 1, 'closed': 1}
    random = output['random']
    ids = csv(root / stages['snapshot']['transactions'])['transaction_id'].tolist()
    assert random['seed'] == spec['preparation_seed']
    assert random['streams'] == prep.seeded_records(ids[::-1], ['draw-2', 'draw-1'], random['seed'])
    assert {tuple(stream['spawn_key']) for stream in random['streams'].values()} == {(0,), (1,)}
    task = next(task for task_id, task in read_json(root / STORE)['tasks'].items() if '-prepare-' in task_id)
    execution = task['outputs']['research:execution']['value']
    assert {'argv', 'runtime', 'producer'} <= set(execution)
    assert 'commit' in execution['producer'] and execution['argv'][2] == 'prepare'
    assert all(digest(root / item['path']) == item['sha256'] for item in execution['producer']['scripts'])


def check_table_relationships(prep, data):
    left = pd.DataFrame({'key': ['01', '01', '03', ''], 'period': ['2024'] * 4,
                         'group': ['policy', 'policy', 'reference', 'reference'], 'sales': [3, 5, 8, 13]})
    right = pd.DataFrame({'key': ['01', '04', ''], 'label': [None, 'new', 'blank']})
    attached, status = prep.checked_merge(left, right, ['key'], 'many_to_one', keep_missing=True,
                                         groups=['period', 'group'])
    assert len(attached) == len(left) and attached['sales'].sum() == left['sales'].sum()
    assert sorted(attached['key']) == sorted(left['key'])
    assert attached['_merge'].eq('both').sum() == 2 and attached['label'].isna().all()
    assert status['left_source'] == {'matched': 2, 'left_only': 1, 'key_missing': 1}
    assert status['right_source'] == {'matched': 1, 'right_only': 1, 'key_missing': 1}
    assert status['left_unmatched_keys'] == [{'key': '03'}, {'key': ''}]
    assert [item['match_rate'] for item in status['groups']] == [1, 0]
    assert len(prep.checked_merge(left, right, ['key'], 'many_to_one', how='inner', keep_missing=True)[0]) == 2
    assert len(prep.checked_merge(left, right, ['key'], 'many_to_one', how='outer', keep_missing=True)[0]) == 6
    rejected(lambda: prep.checked_merge(left, right, ['key'], 'many_to_one'), 'Missing keys')
    rejected(lambda: prep.checked_merge(left, right, ['key'], 'one_to_one', keep_missing=True), 'not unique')
    left_rows = left.iloc[:2]
    right_rows = right.iloc[[0, 0]].assign(product=['a', 'b'])
    rejected(lambda: prep.checked_merge(left_rows, right_rows, ['key'], 'many_to_many'), 'combination grain')
    assert len(prep.checked_merge(left_rows, right_rows, ['key'], 'many_to_many', bridge=True)[0]) == 4
    assert len(prep.checked_merge(left_rows.iloc[:1], right_rows, ['key'], 'one_to_many')[0]) == 2
    assert len(prep.checked_merge(left_rows.iloc[:1], right_rows.iloc[:1], ['key'], 'one_to_one')[0]) == 1
    observations = pd.DataFrame({'id': ['01', '01', '01'], 'when': ['2024-03-30', '2024-04-01', '2024-04-04'],
                                 'origin': ['2024-03-30', '2024-04-01', '2024-04-04']})
    history = pd.DataFrame({'id': ['01', '01'], 'start': ['2024-01-01', '2024-04-01'],
                            'end': ['2024-04-01', '2024-08-01'], 'posted': ['2024-01-01', '2024-04-03'],
                            'district': ['old', 'new']})
    settings = dict(entity='id', day='when', start='start', end='end', available='posted',
                    columns=['district'], origin='origin')
    linked = prep.dated_lookup(observations, history, **settings)
    assert linked['link_status'].tolist() == ['matched', 'unmatched', 'matched']
    assert linked['district'].iloc[[0, 2]].tolist() == ['old', 'new']
    rejected(lambda: prep.dated_lookup(observations, history.assign(end=['2024-04-02', '2024-08-01']), **settings),
             'overlap')
    copies = pd.DataFrame({'source': ['a', 'b', 'c'], 'firm': ['01', '01', '02'],
                           'revision': [1, 1, 1], 'amount': [3, 3, 12]})
    resolved, origin = prep.resolve_source_records(copies, key=['firm'], source_id='source')
    assert resolved['firm'].tolist() == ['01', '02'] and origin[1]['output_id'] == 'a'
    revised = copies.assign(revision=[1, 2, 1], amount=[3, 4, 12])
    assert prep.resolve_source_records(revised, key=['firm'], source_id='source', order=['revision'])[0]['amount'].tolist() == [4, 12]
    rejected(lambda: prep.resolve_source_records(revised.assign(revision=1), key=['firm'], source_id='source',
                                                  order=['revision']), 'untied')
    detail = revised.assign(revision=1)
    assert prep.resolve_source_records(detail, key=['firm'], source_id='source', sum_fields=['amount'])[0]['amount'].tolist() == [7, 12]
    events = detail.assign(event=['01', '02', '01'])
    assert len(prep.resolve_source_records(events, key=['firm', 'event'], source_id='source')[0]) == 3
    converted, remainder = prep.parse_measurements(['5 ft 8 in', '１７２ cm', '5 ft 8 in extra', '?', '?'], [
        ('feet_inches', r'(?P<feet>[0-9]) ft (?P<inch>[0-9]{1,2}) in', {'feet': 30.48, 'inch': 2.54}),
        ('cm', r'(?P<cm>[0-9]{3}) cm', {'cm': 1})])
    assert math.isclose(converted[0]['value'], 172.72) and converted[0]['components'] == {'feet': 5, 'inch': 8}
    assert converted[1]['value'] == 172 and converted[1]['rule'] == 'cm'
    assert remainder == [('?', 2), ('5 ft 8 in extra', 1)]
    names = pd.DataFrame({'id': ['source-a', 'source-b', 'source-c'],
                          'name': ['Ａ商店', 'Ｂ商店', 'nobody'], 'region': ['01', '02', '02']})
    master = pd.DataFrame({'id': ['001', '002', '003', '004'], 'name': ['a商店', 'b商店', 'b商店', 'a商店'],
                           'region': ['01', '02', '02', '03']})
    kwargs = dict(block='region', threshold=0.95, margin=0.05, version='v2')
    candidates, held = prep.candidates_and_crosswalk(names, master, reviewed={}, **kwargs)
    assert held[0]['right_id'] == '001' and held[0]['candidate_count'] == 1 and held[0]['rule'] == 'exact'
    assert held[1]['right_id'] is None and held[1]['runner_up_gap'] == 0
    assert '004' not in {row['right_id'] for row in candidates}
    _, accepted = prep.candidates_and_crosswalk(names, master, reviewed={'source-b': '002'}, **kwargs)
    assert accepted[1]['reviewed'] and accepted[1]['right_id'] == '002' and accepted[1]['source_version'] == 'v2'
    truth = pd.DataFrame({'left_id': ['source-a', 'source-b', 'source-c'], 'true_id': ['001', '003', None],
                          'region': ['01', '02', '02'], 'year': [2024, 2024, 2024]})
    quality = prep.evaluate_crosswalk(accepted, truth, ['region', 'year'])
    assert quality[['incorrect_links', 'missed_links']].values.tolist() == [[0, 0], [1, 1]]
    periods = prep.parse_period_columns(['sales_2024', 'workers_2024', 'sales_2025', 'workers_2025'],
                                        r'(?P<measure>[a-z]+)_(?P<year>[0-9]{4})')
    assert periods['2024'] == {'sales': 'sales_2024', 'workers': 'workers_2024'}
    rejected(lambda: prep.parse_period_columns(['sales_2024x'], r'(?P<measure>[a-z]+)_(?P<year>[0-9]{4})'),
             'encode')
    child = prep.expand_cells(pd.DataFrame({'id': ['01', '02'], 'products': ['010;020', '010']}), ['id'], 'products', ';')
    assert child['position'].tolist() == [1, 2, 1] and child['id'].nunique() == 2
    date_parts = pd.DataFrame({'date_raw': pd.DataFrame({'y': ['2024'], 'm': ['03'], 'd': ['04']}).agg('-'.join, axis=1)})
    _, dates, _, _ = data.transform_table(['date_raw'], date_parts, [
        {'op': 'date', 'input': 'date_raw', 'output': 'date', 'format': '%Y-%m-%d'}],
        {'date_raw': {'unit': 'source date'}, 'date': {'unit': 'calendar day'}}, {'date_raw': []})
    assert dates['date'].iloc[0] == '2024-03-04'
    roster = pd.DataFrame({'entity': ['01', '02'], 'first': ['2024-04', '2024-05'],
                           'last': ['2024-06', '2024-06'], 'exposure': [20, 30]})
    measured = pd.DataFrame({'entity': ['01', '01', '02'], 'period': ['2024-04', '2024-06', '2024-05'],
                             'events': [5, None, None], 'structural_zero': [False, False, True]})
    panel = prep.panel_skeleton(roster, measured, frequency='M', value='events')
    assert len(panel) == 5 and panel['observed'].sum() == 3 and panel['value_missing'].sum() == 1
    assert panel['structural_zero'].sum() == 1 and panel.loc[panel['structural_zero'], 'events'].iloc[0] == 0
    assert panel.groupby('entity')['exposure'].sum().to_dict() == {'01': 60, '02': 60}
    scenarios, counts = prep.scenario_rows(roster, 'entity', 'exposure',
                                           pd.DataFrame({'scenario_id': ['base', 'reform'], 'fee': [0, 2]}))
    assert len(scenarios) == 4 and not scenarios.duplicated(['entity', 'scenario_id']).any()
    assert counts == {'independent_units': 2, 'scenario_rows': 4, 'weight_sum_per_scenario': 50.0}


def check_measurement_and_samples(prep, data, output, root):
    measure = output['measurement']
    definitions = measure['definitions']
    assert definitions['order_value']['measurement']['formula'] == 'quantity * unit_price'
    assert measure['display'] == {'label': 'Nominal sales', 'currency': 'JPY'}
    assert measure['feature_columns'] == ['unit_price']
    origin = pd.DataFrame({'clock': ['2024-01-01'], 'later': ['2024-01-02'], 'price': [1], 'id': ['01']})
    definition = {'price': {'role': 'covariate', 'timing': {'available_as_of': 'later'}}, 'id': {'role': 'id'}}
    rejected(lambda: prep.clocked_features(origin, ['price'], 'clock', definition), 'unavailable')
    rejected(lambda: prep.clocked_features(origin, ['id'], 'clock', definition), 'incompatible role')
    posted = measure['available_samples']['posted']['row_ids']
    comparison = measure['available_samples']['comparison']['row_ids']
    common = measure['common_sample']['row_ids']
    assert posted == ['0001', '0002', '0003', '0007'] and comparison == ['0001', '0003', '0006', '0007']
    assert common == ['0001', '0003', '0007'] and set(common) == set(posted) & set(comparison)
    assert measure['corrections'][0]['old_value'] == 10000 and measure['corrections'][0]['new_value'] == 100
    assert measure['corrections'][0]['affected_rows'] == 1 and measure['corrections'][0]['evidence']
    assert sum(row['rows'] for row in measure['observation_support']) == 8
    assert sum(row['observed']['joint'] for row in measure['observation_support']) == 5
    assert measure['imputer']['fill']['comparison_price'] == 175
    assert measure['imputer']['training_ids'] == ['0001', '0002', '0003']
    assert next(row for row in measure['imputed'] if row['transaction_id'] == '0002') == {
        'transaction_id': '0002', 'comparison_price_filled': 175, 'comparison_price_missing': True}
    weights = measure['quantity_weights']
    assert weights['weight_sum'] == 9 and weights['weight_range'] == [0, 4]
    assert weights['maximum_weight_share'] == 4 / 9 and weights['value'] == 1500 / 9
    tail = measure['tail']
    assert (tail['minimum_id'], tail['maximum_id']) == ('0003', '0007')
    assert tail['thresholds'] == [150, 475] and tail['winsorized']['changed'] == 2
    assert tail['original']['n'] == tail['winsorized']['n'] == 4 and tail['trimmed']['n'] == 2
    assert math.isclose(sum(row['leverage'] for row in tail['rows']), 2)
    assert tail['rows'][0]['positive_log'] is None and tail['rows'][-1]['weighted_contribution'] == 4000
    assert math.isclose(tail['slope']['original'], 5/3) and math.isclose(tail['slope']['exclude_maximum_id'], -5/3)
    assert math.isclose(tail['slope']['winsorized'], 5/12)
    pairs = pd.DataFrame({'quantity': pd.array([None], dtype='Float64'), 'weight': [2]})
    assert prep.weighted_totals(pairs, 'quantity', 'weight')['weight_sum'] is None
    empty_denominator = prep.weighted_totals(pd.DataFrame({'quantity': [9], 'weight': [0]}), 'quantity', 'weight')
    assert empty_denominator['weight_sum'] == 0 and empty_denominator['value'] is None
    series = output['time_series']
    assert series['common_region_ids'] == ['01'] and series['base_period'] == '2024-04'
    assert series['coverage'] == [
        {'month': '2024-04', 'regions': 2, 'reporting_regions': 2, 'reported_total': 2000.50},
        {'month': '2024-05', 'regions': 2, 'reporting_regions': 1, 'reported_total': -75.25}]
    monthly = series['monthly']
    assert monthly[0]['total'] == 1200.50 and monthly[0]['base_100'] == 100
    assert monthly[1]['total'] == -75.25 and monthly[1]['prior_total'] == 1200.50
    assert math.isclose(monthly[1]['growth_percent'], 100 * (-75.25 / 1200.5 - 1))
    assert series['annualization']['factor'] == 6

    survey = root / 'survey.csv'
    survey.write_text('id,y,group,psu,stratum,w\n01,10,C,11,1,1\n02,30,T,21,2,3\n', encoding='utf-8')
    survey_spec = {'data': {'path': survey.name, 'sha256': digest(survey)},
                   'result_id': 'survey-design', 'specification': 'synthetic', 'row_id': 'id',
                   'observation_unit': 'participant', 'population': 'Synthetic survey', 'denominator': 'participants',
                   'sample': {'id': 'all', 'policy': 'available-case'}, 'period': '2024',
                   'group': {'column': 'group', 'levels': ['C', 'T'], 'missing': 'exclude'},
                   'variables': [{'name': 'y', 'unit': 'events'}],
                   'weights': {'kind': 'probability', 'column': 'w', 'normalization': 'none', 'variance': 'ML'},
                   'quantiles': {'probabilities': [0.5], 'method': 'i/n'},
                   'balance': {'treated': 'T', 'control': 'C', 'smd': {'denominator': 'pooled_sd'},
                               'inference': {'method': 'survey', 'confidence_level': 0.95,
                                             'ids': ['psu'], 'strata': ['stratum'], 'nest': True}}}

    class BridgeChecked(Exception):
        pass

    def survey_bridge(argv, **_):
        job = read_json(Path(argv[-2]))
        assert job['design_columns'] == {'ids1': 'psu', 'strata1': 'stratum'}
        assert job['weights']['column'] == 'w' and job['row_ids'] == ['01', '02']
        raise BridgeChecked

    with patch.object(data, 'companion_command', return_value=['Rscript']), patch.object(data.subprocess, 'run', side_effect=survey_bridge):
        try:
            data.describe(survey_spec, root, root)
        except BridgeChecked:
            pass
        else:
            raise AssertionError('Survey contract missed the R bridge')

def check_regulated_text(source):
    report = slop.count([source], policy=slop.dictionary())
    assert not report['block'], report


def registered_intake(entry, resources, stages, book):
    try:
        project = resources[entry['resource']]['source_path']
        original = ROOT / resources[entry['input_resource']]['source_path']
        output = stages[entry['stage']][entry['output']]
        return (entry['command'] == ['harness/research.py', '--profile', 'intake', project]
                and bool(entry['grain'] and entry['condition'] and output)
                and set(entry['key']) <= set(csv(original).columns)
                and any(row['name'] == entry['variable'] and row['unit'] and row['source_fields']
                        for table in book['tables'] for row in table['columns']))
    except (KeyError, TypeError, OSError):
        return False


def main():
    sys.path[:0] = [str(ROOT / TEMPLATES), str(ROOT / TEMPLATES / 'intake'), str(ROOT / 'skills/econ-data/scripts')]
    prep = importlib.import_module('prepare')
    data = importlib.import_module('research_data')
    project, spec = read_json(ROOT / PROJECT), read_json(ROOT / SPEC)
    project['stages'] = [stage for stage in project['stages'] if stage['id'] in project['profiles']['intake']['stages']]
    check_project_layout_and_contract(project, spec)
    check_key_diagnostics(importlib.import_module('data_audit'))
    with TemporaryDirectory(prefix='ers-intake-') as directory:
        root = Path(directory).resolve()
        sources = {name for stage in project['stages'] for name in stage['inputs']} | {str(PROJECT)}
        for name in sorted(sources):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, root / name)
        before = {name: digest(root / item['path']) for name, item in spec['raw'].items()}
        stages = run_project(root)
        tables = {name: csv(root / stages['receive'][name]) for name in spec['tables']}
        check_primary_and_foreign_keys(tables, spec)
        raw = check_raw_and_reconstruction(root, spec, stages, before)
        transactions, panel = [csv(root / stages['construct'][name]) for name in ('transactions', 'panel')]
        result, book = [read_json(root / stages['publish'][name]) for name in ('result', 'codebook')]
        operations = read_json(ROOT / 'registry/operations.json')['conditions']
        resources = read_json(ROOT / 'registry/resources.json')['resources']
        entry = operations['data_intake_normalization_and_codebook']['execution_example']
        assert registered_intake(entry, resources, stages, book), (entry, list(book))
        assert not registered_intake({'title': 'データ整理、可視化、分析'}, resources, stages, book)
        check_sample_and_derived_variables(raw, transactions, read_json(root / stages['construct']['transaction-record']),
                                           result, book)
        check_panel_states_and_roundtrip(csv(root / stages['snapshot']['panel']), panel,
                                         csv(root / stages['reshape']['long']),
                                         csv(root / stages['receive']['panel-wide']),
                                         read_json(root / stages['reshape']['roundtrip']), spec)
        check_panel_calendar(panel)
        check_denominators_and_codebook(root, stages, transactions, panel,
                                        csv(root / stages['aggregate']['table']), book, result, tables)
        output = read_json(root / stages['prepare']['audit'])
        check_source_intake(prep, data, root, stages, spec, output)
        check_table_relationships(prep, data)
        check_measurement_and_samples(prep, data, output, root)
        check_acquisition_pages(data, root)
        assert run_project(root, state='reused') == stages
        check_regulated_text(root / stages['publish']['source'])
    print('data intake: layout, audit, reconstruction, sample, panel, denominators, typed sources, links, weighting, missing values, tails, Quarto, paging, reuse, regulated text passed')


if __name__ == '__main__':
    main()
