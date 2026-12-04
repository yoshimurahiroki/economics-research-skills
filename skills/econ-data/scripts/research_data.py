#!/usr/bin/env python3
"""Acquire official observations and build declared research tables."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import io
from html.parser import HTMLParser
import subprocess
import tempfile
import itertools
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
import unicodedata
from urllib.parse import urlencode, urljoin, urlsplit, quote

MISSING_VALUES = ('', '.', 'NA', ':')
MISSING_GROUP_LABEL = '（群欠損）'  # display label only; rows are matched through a missing mask


def source_module():
    for parent in Path(__file__).resolve().parents:
        for name in ('skills/econ-literature/scripts/research_sources.py',
                     '.agents/skills/econ-literature/scripts/research_sources.py',
                     'research_sources.py'):
            candidate = parent / name
            if candidate.is_file():
                spec = importlib.util.spec_from_file_location('data_research_sources', candidate)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                return module
    raise FileNotFoundError('Include the registered research source helper')


sources = source_module()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def companion_command(language, executable=None, *, default_options=()):
    """Use the same R or Julia prefix as the research runner's runtime capture."""
    variable = 'ERS_' + language.upper() + '_ARGV'
    bound = os.environ.get(variable)
    if bound is None:
        name = executable or {'r': 'Rscript', 'julia': 'julia'}[language]
        # The runner's own environment (pixi) carries the R and Julia packages it calls;
        # its executables come before PATH, which may hold a system R without them.
        sibling = Path(sys.executable).parent / name
        if executable is None and sibling.is_file() and os.access(sibling, os.X_OK):
            name = str(sibling)
        prefix = [name, *default_options]
    else:
        prefix = json.loads(bound)
        require(isinstance(prefix, list) and prefix
                and all(isinstance(arg, str) and arg for arg in prefix),
                variable + ' must contain the bound command prefix')
        if executable is not None:
            requested, selected = shutil.which(executable), shutil.which(prefix[0])
            require(requested is not None and selected is not None
                    and Path(requested).resolve() == Path(selected).resolve(),
                    'Explicit executable must match the declared ' + language + ' companion')
    binary = shutil.which(prefix[0])
    require(binary is not None, 'Selected runtime executable is unavailable: ' + prefix[0])
    return [binary, *prefix[1:]]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(path, value, *, compact=False):
    saved = sources.record_paths(value, path.parent, relative=True)
    text = (json.dumps(saved, ensure_ascii=False, separators=(',', ':'), allow_nan=False) if compact
            else json.dumps(saved, ensure_ascii=False, indent=2, allow_nan=False))
    sources.atomic_write(path, (text + '\n').encode())


def csv_header(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        header = next(csv.reader(stream), [])
    require(header and all(header) and len(header) == len(set(header)), 'Table needs distinct nonempty columns')
    return header


def read_frame(path, *, columns=None, string_columns=None):
    """Load the canonical table once, preserving typed inputs and semantic IDs."""
    import pandas as pd
    path = Path(path)
    selected = None if columns is None else list(columns)
    text_columns = [] if string_columns is True else list(string_columns or [])
    require(selected is None or len(selected) == len(set(selected)), 'Requested columns must be distinct')
    suffix = path.suffix.lower()
    if suffix == '.csv':
        header = csv_header(path)
        if string_columns is True:
            na_values = None
        else:
            from pandas._libs.parsers import STR_NA_VALUES
            # A column declared as text keeps the country code NA as a value; other columns use the default tokens.
            na_values = {name: sorted(STR_NA_VALUES - {'NA'} if name in text_columns else STR_NA_VALUES)
                         for name in (header if selected is None else selected)}
        frame = pd.read_csv(path, usecols=selected,
                            dtype='string' if string_columns is True else {name: 'string' for name in text_columns},
                            keep_default_na=False, na_values=na_values, float_precision='round_trip')
        require(isinstance(frame.index, pd.RangeIndex), 'CSV rows differ from the declared header')
    else:
        import pyarrow as pa
        if suffix == '.parquet':
            import pyarrow.parquet as pq
            table = pq.read_table(path, columns=selected)
        elif suffix in ('.arrow', '.feather', '.ipc'):
            import pyarrow.feather as feather
            table = feather.read_table(path, columns=selected, memory_map=True)
        else:
            raise ValueError('Use a CSV, Parquet or Arrow IPC table: ' + str(path))

        def nullable_dtype(dtype):
            if pa.types.is_integer(dtype):
                prefix = 'UInt' if pa.types.is_unsigned_integer(dtype) else 'Int'
                return getattr(pd, prefix + str(dtype.bit_width) + 'Dtype')()
            if pa.types.is_boolean(dtype):
                return pd.BooleanDtype()
            return None

        frame = table.to_pandas(types_mapper=nullable_dtype)
    require(frame.columns.is_unique, 'Table needs distinct columns')
    if selected is not None:
        frame = frame.loc[:, selected]
    for name in frame.columns if string_columns is True else text_columns:
        if name in frame:
            frame[name] = frame[name].astype('string')
    return frame


R_READ_TABLE = r'''
ers_read_table <- function(path, text_columns=character(), columns=NULL, col_classes=NULL) {
  ext <- tolower(tools::file_ext(path))
  if (ext == 'csv') {
    header <- names(read.csv(path, nrows=1, check.names=FALSE))
    classes <- setNames(rep(NA_character_, length(header)), header)
    if (length(col_classes)) classes[intersect(names(col_classes), header)] <- col_classes[intersect(names(col_classes), header)]
    classes[if (isTRUE(text_columns)) header else intersect(header, text_columns)] <- 'character'
    if (!is.null(columns)) {
      if (anyDuplicated(columns) || !all(columns %in% header)) stop('Invalid table columns')
      classes[setdiff(header, columns)] <- 'NULL'
    }
    result <- read.csv(path, check.names=FALSE, colClasses=classes,
                       na.strings=if (isTRUE(text_columns)) character() else "NA")
  } else if (ext == 'parquet') {
    result <- do.call(arrow::read_parquet, list(file=path, col_select=columns, as_data_frame=FALSE))
  } else if (ext %in% c('arrow','feather','ipc')) {
    result <- do.call(arrow::read_ipc_file, list(file=path, col_select=columns, as_data_frame=FALSE))
  } else stop('Use a CSV, Parquet or Arrow IPC table')
  if (ext != 'csv') {
    native <- result
    result <- as.data.frame(native)
    for (field in native$schema$fields) {
      if (grepl('^timestamp\\[', field$type$ToString())) {
        original <- native[[field$name]]$cast(arrow::int64())$as_vector()
        restored <- arrow::Array$create(result[[field$name]], type=field$type)$cast(arrow::int64())$as_vector()
        if (!identical(as.character(original), as.character(restored))) {
          stop(paste('Timestamp loses R POSIXct precision; construct an explicit string/integer clock:', field$name))
        }
      }
    }
  }
  if (!is.null(columns)) result <- result[,columns,drop=FALSE]
  for (name in if (isTRUE(text_columns)) names(result) else intersect(text_columns, names(result))) {
    result[[name]] <- as.character(result[[name]])
  }
  result
}
'''


JULIA_READ_TABLE = r'''
import Tables
using DataFrames
function ers_read_table(path; string_columns=String[], columns=nothing)
    ext = lowercase(splitext(path)[2])
    if ext == ".csv"
        @eval import CSV
        types = Dict(Symbol(name) => String for name in string_columns)
        result = Base.invokelatest() do
            columns === nothing ? CSV.read(path, DataFrame; types=types) :
                CSV.read(path, DataFrame; types=types, select=String.(columns))
        end
    elseif ext == ".parquet"
        @eval import Parquet2
        result = Base.invokelatest() do
            source = Parquet2.Dataset(path)
            for name in (columns === nothing ? Tables.columnnames(source) : columns)
                physical = Parquet2.parqtype(Parquet2.SchemaNode(source, String(name)))
                if physical isa Parquet2.ParqDateTime &&
                        (physical.exponent === nothing || physical.exponent < -3)
                    error("Parquet timestamp precision exceeds Julia DateTime; use the canonical Arrow table or an explicit string/integer clock: " * String(name))
                end
            end
            columns === nothing ? DataFrame(source; copycols=true) :
                DataFrame([Symbol(name) => Tables.getcolumn(source, Symbol(name)) for name in columns])
        end
    elseif ext in (".arrow", ".feather", ".ipc")
        @eval import Arrow
        result = Base.invokelatest() do
            source = Arrow.Table(path)
            physical = Arrow.Table(path; convert=false)
            selected = columns === nothing ? Tables.columnnames(source) : columns
            DataFrame([Symbol(name) => begin
                raw = Tables.getcolumn(physical, Symbol(name))
                kind = Base.nonmissingtype(eltype(raw))
                exact = kind <: Arrow.Timestamp && kind.parameters[1] in
                    (Arrow.Meta.TimeUnit.MICROSECOND, Arrow.Meta.TimeUnit.NANOSECOND)
                Vector(exact ? raw : Tables.getcolumn(source, Symbol(name)))
            end for name in selected])
        end
    else
        error("Use a CSV, Parquet or Arrow IPC table")
    end
    if columns !== nothing
        result = result[:, Symbol.(columns)]
    end
    for name in intersect(String.(string_columns), names(result))
        result[!, name] = Base.invokelatest(map,
            value -> ismissing(value) ? missing : string(value), result[!, name])
    end
    result
end
'''


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            if isinstance(rows, list):
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            else:
                rows.to_csv(stream, columns=fields, index=False, na_rep='', lineterminator='\r\n')
        with temporary.open('rb') as stream:
            sha256 = hashlib.file_digest(stream, 'sha256').hexdigest()
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {'path': path.name, 'sha256': sha256, 'rows': len(rows), 'fields': fields}


def write_frame(path, fields, rows):
    """Write one canonical table and retain its ordered physical schema."""
    import pandas as pd
    path = Path(path)
    frame = pd.DataFrame(rows, columns=fields)
    output_format = path.suffix.lower().lstrip('.')
    require(output_format in ('csv', 'parquet', 'arrow'), 'output_format must be csv, parquet or arrow')
    schema = [{'name': name, 'pandas_dtype': str(frame[name].dtype),
               'nullable': bool(frame[name].isna().any())} for name in fields]
    for field in schema:
        column = frame[field['name']]
        if isinstance(column.dtype, pd.CategoricalDtype):
            field['categories'] = [value if isinstance(value, (str, int, float, bool)) else str(value)
                                   for value in column.cat.categories.tolist()]
            field['category_dtype'] = str(column.cat.categories.dtype)
            field['ordered'] = column.cat.ordered
    if output_format == 'csv':
        return {**write_csv(path, fields, frame), 'format': output_format, 'schema': schema}
    import pyarrow as pa
    table = pa.Table.from_pandas(frame, preserve_index=False)
    for field, native in zip(schema, table.schema):
        field.update(type=str(native.type), nullable=native.nullable)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            if output_format == 'parquet':
                import pyarrow.parquet as pq
                pq.write_table(table, stream, version='2.6')
            else:
                import pyarrow.feather as feather
                feather.write_feather(table, stream, version=2)
        with temporary.open('rb') as stream:
            sha256 = hashlib.file_digest(stream, 'sha256').hexdigest()
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {'path': path.name, 'sha256': sha256, 'rows': len(frame), 'fields': fields,
            'format': output_format, 'schema': schema}


def numeric(value):
    if value is None or value in MISSING_VALUES:
        return None
    require(not isinstance(value, bool), 'Observation must be numeric or missing')
    result = float(value)
    require(math.isfinite(result), 'Observation must be finite')
    return result


def numeric_column(series):
    """Column form of numeric(): missing tokens become NaN and every other cell must be a finite number."""
    import numpy as np
    result = np.full(len(series), np.nan)
    present = ~series.isin(MISSING_VALUES).to_numpy(dtype=bool)
    if present.any():
        result[present] = [float(value) for value in series[present].tolist()]
        require(np.isfinite(result[present]).all(), 'Observation must be finite')
    return result


def json_row_keys(frame, columns):
    """Per-row JSON list of the string forms of `columns`, built one column at a time."""
    import numpy as np
    import pandas as pd
    joined = None
    for name in columns:
        codes, uniques = pd.factorize(pd.Series([str(value) for value in frame[name].tolist()], dtype=object))
        labels = np.array([json.dumps(value, ensure_ascii=False) for value in uniques.tolist()], dtype=object)
        part = labels[codes]
        joined = part if joined is None else joined + ',' + part
    return ('[' + joined + ']').tolist()


def census_acs_metadata(year, directory):
    """Select a published ACS five-year release without changing a pinned year."""
    require(year == 'latest' or type(year) is int, 'Census year must be an integer or latest')
    url = 'https://api.census.gov/data.json'
    payload, response = sources.get_json(url, Path(directory) / 'original', 'census-datasets.json')
    require(isinstance(payload, dict) and isinstance(payload.get('dataset'), list), 'Census dataset catalogue is missing')
    releases = [item for item in payload['dataset'] if item.get('c_dataset') == ['acs', 'acs5']
                and item.get('c_isAvailable') is True and type(item.get('c_vintage')) is int]
    require(releases, 'Census catalogue contains no published ACS five-year release')
    selected_year = max(item['c_vintage'] for item in releases) if year == 'latest' else year
    selected = [item for item in releases if item['c_vintage'] == selected_year]
    require(len(selected) == 1, f'Census catalogue does not identify one ACS five-year release for {selected_year}')
    dataset = selected[0]
    variables = dataset.get('c_variablesLink', '').replace('http://', 'https://', 1)
    require(variables == f'https://api.census.gov/data/{selected_year}/acs/acs5/variables.json',
            'Census ACS variable metadata does not match the selected release')
    return {'year': selected_year, 'selection': 'latest-published' if year == 'latest' else 'explicit',
            'period': {'start': selected_year - 4, 'end': selected_year},
            'metadata': url, 'dataset': dataset, 'variables_url': variables}, response


def census_directory_links(url, directory, name):
    """Extract file identities published in the official Population Estimates index."""
    raw, response = sources.retrieve(url, Path(directory) / 'original', name)
    parser = sources.DiscoveryHTML()
    parser.feed(raw.decode('utf-8'))
    parser.close()
    links = {urljoin(url, item['href']) for item in parser.links}
    return sorted(link for link in links if link.startswith(url) and link != url), response


def census_population_source(year, directory):
    """Locate a state population CSV from published vintage and file listings."""
    require(year == 'latest' or type(year) is int, 'Census year must be an integer or latest')
    index = 'https://www2.census.gov/programs-surveys/popest/datasets/'
    links, response = census_directory_links(index, directory, 'census-population-vintages.html')
    responses = [response]
    releases = []
    for url in links:
        match = re.fullmatch(r'(\d{4})-(\d{4})/', url[len(index):])
        if match and int(match[1]) <= int(match[2]) and (year == 'latest' or int(match[2]) == year):
            releases.append((int(match[2]), int(match[1]), url))
    require(releases, f'Census Population Estimates index has no published vintage for {year}')
    for vintage, start, url in sorted(releases, reverse=True):
        # Follow published directories so an incomplete new vintage cannot displace a released file.
        for suffix in ('state/', 'totals/'):
            links, response = census_directory_links(url, directory, f'census-population-{vintage}-{suffix[:-1]}.html')
            responses.append(response)
            target = url + suffix
            if target not in links:
                break
            url = target
        else:
            links, response = census_directory_links(url, directory, f'census-population-{vintage}-files.html')
            responses.append(response)
            files = [link for link in links if re.fullmatch(f'NST-EST{vintage}-ALLDATA\\.csv',
                     urlsplit(link).path.rsplit('/', 1)[-1], re.IGNORECASE)]
            require(len(files) <= 1, f'Census published multiple state population files for vintage {vintage}')
            if files:
                return {'vintage': vintage, 'selection': 'latest-published' if year == 'latest' else 'explicit',
                        'published_period': {'start': start, 'end': vintage},
                        'metadata': index, 'file_listing': url, 'source_url': files[0]}, responses
    raise ValueError(f'Census Population Estimates index has no state totals CSV for {year}')


def acquire(spec, directory):
    """Normalize the selected official series, retaining original response bytes."""
    require(isinstance(spec, dict), 'Acquisition specification must be an object')
    provider = spec.get('provider')
    allowed = {'provider', 'series', 'start', 'end', 'unit', 'definition', 'countries', 'filters', 'year', 'geography'}
    require(not set(spec) - allowed, 'Unknown acquisition fields')
    require(provider in ('fred', 'worldbank', 'imf', 'eurostat', 'census', 'dbnomics', 'estat'), 'Select a supported official provider')
    require(all(isinstance(spec.get(k), str) and spec[k].strip() for k in ('unit', 'definition')), 'Adopt the quantity unit and definition')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    responses, observations, definitions, pagination = [], [], {}, None
    if provider == 'dbnomics':
        # One DBnomics series 'PROVIDER/DATASET/SERIES' (ECB, OECD, IMF, BIS, Eurostat, BOJ, ESRI, METI, JILPT, ...).
        series = spec['series']
        require(isinstance(series, str) and series.count('/') == 2 and all(series.split('/')), 'DBnomics series is PROVIDER/DATASET/SERIES')
        provider_code, dataset_code, series_code = series.split('/')
        url = ('https://api.db.nomics.world/v22/series/' + '/'.join(quote(x, safe='') for x in (provider_code, dataset_code, series_code))
               + '?' + urlencode({'observations': 1, 'format': 'json'}))
        payload, response = sources.get_json(url, directory / 'original', 'dbnomics.json')
        responses.append(response)
        docs = (payload.get('series') or {}).get('docs') if isinstance(payload, dict) else None
        require(isinstance(docs, list) and len(docs) == 1, 'DBnomics returned no unique series: ' + str(payload.get('message', ''))[:200] if isinstance(payload, dict) else 'DBnomics response invalid')
        doc = docs[0]
        require(len(doc.get('period', [])) == len(doc.get('value', [])), 'DBnomics periods and values differ in length')
        for period, value in zip(doc['period'], doc['value']):
            if str(spec['start']) <= period <= str(spec['end']) + '~':
                observations.append({'entity': series, 'period': period, 'value': None if value == 'NA' else numeric(value),
                                     'status': 'NA' if value == 'NA' else '', 'unit': spec['unit']})
        definitions = {'series': series, 'series_name': doc.get('series_name'), 'dataset_name': doc.get('dataset_name'),
                       'frequency': doc.get('@frequency'), 'dimensions': doc.get('dimensions'), 'indexed_at': doc.get('indexed_at'),
                       'metadata': 'https://db.nomics.world/' + series}
        conditions = 'https://db.nomics.world/ (terms of the original provider apply)'
    elif provider == 'estat':
        # e-Stat getStatsData: series is the statsDataId; filters are e-Stat query parameters (cdArea, cdCat01, cdTime...).
        # Needs a free application ID in ESTAT_APP_ID.
        app_id = os.environ.get('ESTAT_APP_ID', '').strip()
        require(app_id, 'e-Stat needs a free application ID in ESTAT_APP_ID (https://www.e-stat.go.jp/api/)')
        series, filters = spec['series'], spec.get('filters') or {}
        require(isinstance(series, str) and re.fullmatch(r'\d{10}', series), 'e-Stat statsDataId has ten digits')
        require(isinstance(filters, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in filters.items()), 'e-Stat filters are string parameters')
        require('startPosition' not in filters, 'e-Stat paging uses startPosition; omit it from filters')
        period_years = None
        if spec.get('start') is not None or spec.get('end') is not None:
            bounds = [str(spec.get(k)) for k in ('start', 'end')]
            require(all(re.fullmatch(r'\d{4}', b) for b in bounds) and bounds[0] <= bounds[1],
                    'e-Stat start and end are ordered four-digit years')
            period_years = (int(bounds[0]), int(bounds[1]))
        # Follow RESULT_INF.NEXT_KEY through startPosition until the table is complete, then check the cell count.
        values, data, total, start_position, page = [], None, None, None, 1
        while True:
            query = {'statsDataId': series, 'lang': 'J', **filters, **({'startPosition': start_position} if start_position else {})}
            url = 'https://api.e-stat.go.jp/rest/3.0/app/json/getStatsData?' + urlencode(query)
            payload, response = sources.get_json(url, directory / 'original', 'estat.json' if page == 1 else f'estat-p{page}.json',
                                                 estat_app_id=app_id)
            responses.append(response)
            root = (payload or {}).get('GET_STATS_DATA', {})
            require(str(root.get('RESULT', {}).get('STATUS')) in ('0', '1'), 'e-Stat error: ' + str(root.get('RESULT', {}).get('ERROR_MSG')))
            page_data = root.get('STATISTICAL_DATA', {})
            data = page_data if data is None else data
            page_values = page_data.get('DATA_INF', {}).get('VALUE', [])
            page_values = page_values if isinstance(page_values, list) else [page_values]
            info = page_data.get('RESULT_INF') or root.get('RESULT_INF') or {}
            if page == 1:
                total = info.get('TOTAL_NUMBER')
            if info.get('FROM_NUMBER') is not None:
                require(int(info['FROM_NUMBER']) == len(values) + 1, 'e-Stat page does not continue from the cells already retrieved')
            values += page_values
            next_key = info.get('NEXT_KEY')
            if next_key in (None, ''):
                break
            require(int(next_key) > (start_position or 1) and (total is None or int(next_key) <= int(total)),
                    'e-Stat NEXT_KEY does not advance within TOTAL_NUMBER')
            start_position, page = int(next_key), page + 1
        if values or total is not None:
            require(total is not None and int(total) == len(values),
                    f'e-Stat returned {len(values)} cells but TOTAL_NUMBER is {total}; the table is incomplete')
        pagination = {'pages': page, 'total_number': None if total is None else int(total)}
        outside = 0
        for cell in values:
            period = cell.get('@time', '')
            if period_years is not None:
                code = re.fullmatch(r'(\d{4})\d{6}', period)
                require(code, f'e-Stat time code {period!r} is not a calendar code; select cells with cdTime in filters and omit start and end')
                if not period_years[0] <= int(code.group(1)) <= period_years[1]:
                    outside += 1
                    continue
            dims = {k[1:]: v for k, v in cell.items() if k.startswith('@') and k not in ('@time', '@unit')}
            raw_value = cell.get('$')
            missing = raw_value in (None, '', '-', '…', '***', 'x', 'X')
            observations.append({'entity': '|'.join(f'{k}={v}' for k, v in sorted(dims.items())) or series, 'period': period,
                                 'value': None if missing else numeric(raw_value), 'status': raw_value if missing else '',
                                 'unit': cell.get('@unit') or spec['unit']})
        pagination['cells_outside_period'] = outside
        definitions = {'statsDataId': series, 'table': data.get('TABLE_INF'), 'class': data.get('CLASS_INF'),
                       'metadata': 'https://www.e-stat.go.jp/dbview?sid=' + series}
        conditions = 'https://www.e-stat.go.jp/terms-of-use'
    elif provider == 'worldbank':
        result = sources.series(spec['series'], spec['countries'], int(spec['start']), int(spec['end']), directory / 'original')
        observations = [{'entity': row['country_code'], 'period': str(row['year']), 'value': row['value'], 'status': row['obs_status'], 'unit': spec['unit']} for row in result['observations']]
        responses = result['responses'] + result['definition_responses']
        definitions = result['indicator_definition']
        pagination = {'observations': result['pagination'], 'definition': result['definition_pagination']}
        conditions = 'https://data.worldbank.org/summary-terms-of-use'
    elif provider == 'fred':
        series = spec['series']
        require(isinstance(series, str) and re.fullmatch(r'[A-Za-z0-9_]+', series), 'Invalid FRED series ID')
        require(all(re.fullmatch(r'\d{4}-\d{2}-\d{2}', spec[k]) for k in ('start', 'end')) and spec['start'] <= spec['end'], 'FRED dates use ordered YYYY-MM-DD')
        url = 'https://fred.stlouisfed.org/graph/fredgraph.csv?' + urlencode({'id': series, 'cosd': spec['start'], 'coed': spec['end']})
        raw, response = sources.retrieve(url, directory / 'original', 'fred.csv')
        responses.append(response)
        reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
        require(reader.fieldnames == ['observation_date', series], 'FRED returned an unexpected series schema')
        for row in reader:
            require(spec['start'] <= row['observation_date'] <= spec['end'], 'FRED returned a date outside the adopted range')
            observations.append({'entity': series, 'period': row['observation_date'], 'value': numeric(row[series]), 'status': '', 'unit': spec['unit']})
        definitions = {'series': series, 'metadata': 'https://fred.stlouisfed.org/series/' + series}
        conditions = 'https://fred.stlouisfed.org/legal/'
    elif provider == 'imf':
        series, countries = spec['series'], spec['countries']
        require(re.fullmatch(r'[A-Za-z0-9_]+', series) and countries and all(re.fullmatch(r'[A-Z]{3}', c) for c in countries), 'Invalid IMF indicator or country IDs')
        begin, end = int(spec['start']), int(spec['end'])
        require(1 <= begin <= end <= 9999 and len(set(countries)) == len(countries), 'Invalid IMF years or repeated country IDs')
        url = 'https://www.imf.org/external/datamapper/api/v1/' + series + '/' + '/'.join(countries)
        payload, response = sources.get_json(url, directory / 'original', 'imf.json')
        responses.append(response)
        values = payload.get('values', {}).get(series)
        require(isinstance(values, dict) and set(countries) <= set(values), 'IMF response omitted requested country series')
        for country in countries:
            for year, value in values[country].items():
                if begin <= int(year) <= end:
                    observations.append({'entity': country, 'period': str(year), 'value': numeric(value), 'status': '', 'unit': spec['unit']})
        definitions = {'series': series, 'metadata': 'https://www.imf.org/external/datamapper/' + series}
        conditions = 'https://www.imf.org/external/terms.htm'
    elif provider == 'eurostat':
        series, filters = spec['series'], spec['filters']
        require(re.fullmatch(r'[a-zA-Z0-9_]+', series) and isinstance(filters, dict) and filters and all(isinstance(k, str) and isinstance(v, str) for k, v in filters.items()), 'Eurostat needs a dataset and explicit dimension filters')
        require(not {'lang', 'sinceTimePeriod', 'untilTimePeriod'} & set(filters), 'Use the declared period range and English metadata')
        url = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/' + series + '?' + urlencode({'lang': 'EN', **filters, 'sinceTimePeriod': spec['start'], 'untilTimePeriod': spec['end']})
        payload, response = sources.get_json(url, directory / 'original', 'eurostat.json')
        responses.append(response)
        ids, sizes, dimensions = payload.get('id'), payload.get('size'), payload.get('dimension')
        require(isinstance(ids, list) and isinstance(sizes, list) and len(ids) == len(sizes) and 'time' in ids and isinstance(dimensions, dict), 'Eurostat JSON-stat dimensions are missing')
        categories = []
        for key, size in zip(ids, sizes):
            index = dimensions[key]['category']['index']
            index = {v: i for i, v in enumerate(index)} if isinstance(index, list) else index
            require(isinstance(index, dict) and sorted(index.values()) == list(range(size)), 'Eurostat category positions are invalid')
            categories.append([k for k, _ in sorted(index.items(), key=lambda pair: pair[1])])
        values, statuses = payload.get('value', {}), payload.get('status', {})
        for flat, cells in enumerate(itertools.product(*categories)):
            row = dict(zip(ids, cells))
            value = values[flat] if isinstance(values, list) else values.get(str(flat))
            status = statuses[flat] if isinstance(statuses, list) and flat < len(statuses) else statuses.get(str(flat), '') if isinstance(statuses, dict) else ''
            entity = row.get('geo') or '|'.join(row[k] for k in ids if k != 'time')
            observations.append({'entity': entity, 'period': row['time'], 'value': numeric(value), 'status': status, 'unit': spec['unit'], **{'dimension_' + k: v for k, v in row.items() if k != 'time'}})
        definitions = {'label': payload.get('label'), 'updated': payload.get('updated'), 'dimensions': dimensions}
        conditions = 'https://ec.europa.eu/eurostat/about-us/policies/copyright'
    elif provider == 'census' and spec.get('series') == 'POPESTIMATE':
        geography = spec['geography']
        require(spec['unit'] == 'persons', 'Census population estimates are persons')
        require(isinstance(geography, str) and re.fullmatch(r'state:(?:\*|[0-9]{2}(?:,[0-9]{2})*)', geography),
                'Population Estimates require state FIPS codes')
        begin, end = int(spec['start']), int(spec['end'])
        require(1 <= begin <= end <= 9999, 'Population Estimates require ordered calendar years')
        requested = geography.split(':',1)[1].split(',')
        require(requested == ['*'] or len(set(requested)) == len(requested), 'Repeated state FIPS')
        release, responses = census_population_source(spec.get('year', 'latest'), directory)
        raw, response = sources.retrieve(release['source_url'], directory/'original','census-population.csv')
        responses.append(response)
        reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
        require(set(['SUMLEV','STATE','NAME']+[f'POPESTIMATE{y}' for y in range(begin,end+1)]) <= set(reader.fieldnames or []), 'Census population columns missing')
        available_years = sorted(int(field.removeprefix('POPESTIMATE')) for field in reader.fieldnames
                                 if re.fullmatch(r'POPESTIMATE\d{4}', field))
        matched = set()
        for row in reader:
            if row['SUMLEV'] != '040' or (requested != ['*'] and row['STATE'] not in requested): continue
            matched.add(row['STATE'])
            for y in range(begin,end+1):
                observations.append({'entity':row['STATE'],'period':str(y),'value':numeric(row[f'POPESTIMATE{y}']),
                    'status':'','unit':spec['unit'],'name':row['NAME']})
        require(requested == ['*'] or set(requested) == matched, 'Census omitted requested state FIPS')
        definitions = {'series':'POPESTIMATE', **release, 'geography':'state FIPS',
            'period': {'start': begin, 'end': end}, 'available_years': available_years,
            'source_fields': {str(y): f'POPESTIMATE{y}' for y in range(begin, end + 1)},
            'measurement': 'July 1 resident population estimate'}
        conditions = 'https://www.census.gov/about/policies/open-gov/open-data.html'
    else:
        series, geography = spec['series'], spec['geography']
        require(isinstance(series, str) and re.fullmatch(r'[A-Z0-9_]+', series), 'Invalid Census variable')
        require(isinstance(geography, str) and re.fullmatch(r'[a-z ]+:(?:\*|[0-9,]+)', geography), 'Census geography must name an official geography and codes')
        release, response = census_acs_metadata(spec.get('year', 'latest'), directory)
        responses.append(response)
        year = release['year']
        metadata_url = release['variables_url'].removesuffix('.json') + '/' + series + '.json'
        variable, response = sources.get_json(metadata_url, directory / 'original', 'census-variable.json')
        responses.append(response)
        require(isinstance(variable, dict) and variable.get('name') == series, 'Census variable metadata does not match the requested series')
        url = f'https://api.census.gov/data/{year}/acs/acs5?' + urlencode({'get': 'NAME,' + series, 'for': geography})
        key = os.environ.get('CENSUS_API_KEY', '').strip()
        payload, response = (sources.get_json(url, directory / 'original', 'census.json', census_api_key=key)
                             if key else sources.get_json(url, directory / 'original', 'census.json'))
        responses.append(response)
        require(isinstance(payload, list) and len(payload) >= 2 and payload[0][:2] == ['NAME', series], 'Census returned an unexpected variable schema')
        keys = payload[0][2:]
        for values in payload[1:]:
            require(len(values) == len(payload[0]), 'Census row width differs')
            sentinel = values[1] in {'-222222222','-333333333','-555555555','-666666666','-777777777','-888888888','-999999999'}
            observations.append({'entity': '|'.join(values[2:]), 'period': str(year), 'value': None if sentinel else numeric(values[1]), 'status': 'census_sentinel:'+values[1] if sentinel else '', 'unit': spec['unit'], 'name': values[0], **{'geo_' + k: v for k, v in zip(keys, values[2:])}})
        definitions = {**release, 'variable': series, 'variable_metadata': variable,
                       'variable_metadata_url': metadata_url, 'source_url': url, 'geography_keys': keys}
        conditions = 'https://www.census.gov/about/policies/open-gov/open-data.html'
    require(observations, 'Official source returned no observations in the adopted range')
    observations.sort(key=lambda row: (row['entity'], row['period'], json.dumps(row, sort_keys=True)))
    fields = ['entity', 'period', 'value', 'status', 'unit'] + sorted(set().union(*(set(row) for row in observations)) - {'entity', 'period', 'value', 'status', 'unit'})
    keys = [(row['entity'], row['period'], *(row.get(k) for k in fields[5:])) for row in observations]
    require(len(keys) == len(set(keys)), 'Official observations contain duplicate declared cells')
    table = write_csv(directory / 'observations.csv', fields, observations)
    record = {'provider': provider, 'specification': spec, 'definition': definitions, 'conditions': conditions, 'responses': responses, 'table': table,
              'missing_values': sum(row['value'] is None for row in observations), 'producer_sha256': digest(Path(__file__).read_bytes())}
    if pagination is not None:
        record['pagination'] = pagination
    write_json(directory / 'data-record.json', record)
    return record


def load_text_frame(root, ref, *, columns=None):
    """Read a snapshot as text columns with missing cells as empty strings."""
    return load_frame(root, ref, columns=columns).astype('string').fillna('')


def load_frame(root, ref, *, columns=None):
    """Validate a source snapshot without materializing its bytes or row dictionaries."""
    require(isinstance(ref, dict) and set(ref) == {'path', 'sha256'}, 'Table reference requires path and hash')
    path = (Path(root) / ref['path']).resolve()
    with path.open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == ref['sha256'], 'Table input hash differs: ' + str(path))
    frame = read_frame(path, columns=columns, string_columns=True if path.suffix.lower() == '.csv' else None)
    require(len(frame) > 0 and frame.columns.is_unique, 'Table is empty or malformed')
    return frame


def sql_frame(root, specification, *, measure=False):
    """Reduce hashed source scans in DuckDB before collecting the analysis table."""
    import duckdb
    import pyarrow.dataset as ds
    from time import perf_counter_ns

    started = perf_counter_ns() if measure else None
    require(isinstance(specification, dict) and {'query', 'tables'} <= set(specification)
            <= {'query', 'tables', 'joins'}, 'sql requires query, tables and declared joins')
    tables = specification['tables']
    require(isinstance(tables, dict) and tables and all(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name)
            for name in tables), 'SQL source aliases must be distinct identifiers')
    require(len({name.lower() for name in tables}) == len(tables),
            'SQL source aliases must be distinct under DuckDB identifier matching')
    paths = {}
    for name, reference in tables.items():
        require(isinstance(reference, dict) and set(reference) == {'path', 'sha256'}, 'SQL tables require path and hash')
        path = (Path(root) / reference['path']).resolve()
        with path.open('rb') as stream:
            require(hashlib.file_digest(stream, 'sha256').hexdigest() == reference['sha256'],
                    'SQL input hash differs: ' + str(path))
        require(path.suffix.lower() in ('.csv', '.parquet', '.arrow', '.feather', '.ipc'),
                'SQL inputs must be CSV, Parquet or Arrow IPC')
        paths[name] = path

    def identifier(name):
        return '"' + name.replace('"', '""') + '"'

    with duckdb.connect(config={'autoinstall_known_extensions': False,
                                'autoload_known_extensions': False}) as connection:
        connection.execute('LOAD json')
        connection.execute('SET allowed_paths = ?', [[str(path) for path in paths.values()]])
        connection.execute('SET enable_external_access = false')
        query = specification['query']
        require(isinstance(query, str) and query.strip(), 'SQL query must be nonempty')
        statements = connection.extract_statements(query)
        require(len(statements) == 1 and statements[0].type == duckdb.StatementType.SELECT,
                'SQL assembly accepts exactly one SELECT statement')
        declared_names = {name.lower(): name for name in tables}
        source_tables = {}
        for name, path in paths.items():
            if path.suffix.lower() == '.csv':
                fields = csv_header(path)
                connection.read_csv(str(path), header=True, all_varchar=True,
                                    force_not_null=fields).create_view(name)
            else:
                source = ds.dataset(str(path), format='parquet' if path.suffix.lower() == '.parquet' else 'ipc')
                fields = source.schema.names
                connection.register(name, source)
            require(len({field.lower() for field in fields}) == len(fields),
                    'SQL source columns must be distinct under identifier matching: ' + name)
            relation = connection.table(name)
            source_tables[name] = {'reference': tables[name], 'fields': relation.columns,
                                  'types': [str(value) for value in relation.types]}
        joins = specification.get('joins', [])
        require(isinstance(joins, list), 'sql.joins must be a list')
        for join in joins:
            require(isinstance(join, dict) and {'left_table', 'right_table', 'left', 'right', 'cardinality', 'unmatched'} <= set(join)
                    <= {'left_table', 'right_table', 'left', 'right', 'cardinality', 'unmatched', 'join_type'},
                    'SQL joins declare table aliases, keys, cardinality and unmatched treatment')
            left_name, right_name = join['left_table'], join['right_table']
            require(left_name in tables and right_name in tables and left_name != right_name,
                    'SQL joins must name distinct declared source aliases')
            for side, name in (('left', left_name), ('right', right_name)):
                keys = join[side]
                require(isinstance(keys, list) and keys and all(isinstance(key, str) for key in keys)
                        and len(keys) == len(set(keys)) and set(keys) <= set(source_tables[name]['fields']),
                        'SQL join keys must be distinct source fields')
            require(len(join['left']) == len(join['right']), 'SQL join key counts differ')
            require(join['cardinality'] in ('one_to_one', 'many_to_one') and join['unmatched'] in ('error', 'keep'),
                    'SQL join requires one_to_one or many_to_one and error or keep')
            require('join_type' not in join or join['join_type'] in ('LEFT', 'INNER'),
                    'SQL join_type must be LEFT or INNER')
            for left, right in zip(join['left'], join['right']):
                left_type = source_tables[left_name]['types'][source_tables[left_name]['fields'].index(left)]
                right_type = source_tables[right_name]['types'][source_tables[right_name]['fields'].index(right)]
                require(left_type == right_type,
                        'SQL join key types differ; normalize the declared source keys before joining')

        # Inspect DuckDB's own parsed query, so the checked keys are the executed keys.
        parsed = json.loads(connection.execute('SELECT json_serialize_sql(?)', [query]).fetchall()[0][0])
        require(not parsed.get('error') and len(parsed.get('statements', [])) == 1,
                'DuckDB could not serialize the adopted SQL query')
        remaining = set(range(len(joins)))
        used = set()
        executed_joins = {}
        join_inputs = {}

        def aliases(reference):
            if reference.get('type') == 'JOIN':
                left = aliases(reference['left'])
                right = aliases(reference['right'])
                require(not set(left) & set(right), 'SQL join aliases must be distinct')
                return {**left, **right}
            require(reference.get('type') == 'BASE_TABLE'
                    and reference.get('table_name', '').lower() in declared_names
                    and not reference.get('column_name_alias') and not reference.get('sample'),
                    'Join declared source tables directly; construct derived join inputs in an earlier assembly')
            name = declared_names[reference['table_name'].lower()]
            return {(reference.get('alias') or name).lower(): name}

        def column(expression, scope):
            require(expression.get('class') == 'COLUMN_REF', 'SQL join keys must be direct column references')
            names = expression['column_names']
            require(len(names) in (1, 2), 'SQL join keys must use a column or table-qualified column')
            candidates = [name for alias, name in scope.items()
                          if (len(names) == 1 or alias == names[0].lower())
                          and names[-1].lower() in {field.lower() for field in source_tables[name]['fields']}]
            require(len(candidates) == 1, 'SQL join key must identify one declared source column')
            name = candidates[0]
            field = next(field for field in source_tables[name]['fields'] if field.lower() == names[-1].lower())
            return name, field

        def equalities(expression):
            require(isinstance(expression, dict), 'SQL join needs its declared equality condition')
            if expression.get('type') == 'CONJUNCTION_AND':
                return [pair for child in expression['children'] for pair in equalities(child)]
            require(expression.get('type') == 'COMPARE_EQUAL', 'SQL join must use exactly the declared key equalities')
            return [(expression['left'], expression['right'])]

        def join_keys(value):
            require(value.get('ref_type') == 'REGULAR' and value.get('join_type') in ('LEFT', 'INNER'),
                    'SQL joins must preserve the declared left population with LEFT or matched INNER joins')
            left_scope, right_scope = aliases(value['left']), aliases(value['right'])
            require(value['right'].get('type') == 'BASE_TABLE' and not set(left_scope) & set(right_scope)
                    and not set(left_scope.values()) & set(right_scope.values()),
                    'SQL lookup joins require a distinct declared right source table')
            using = value.get('using_columns', [])
            if using:
                require(len(left_scope) == 1 and not value.get('condition'),
                        'Use qualified ON keys for a SQL join chain')
                pairs = [(column({'class': 'COLUMN_REF', 'column_names': [key]}, left_scope),
                          column({'class': 'COLUMN_REF', 'column_names': [key]}, right_scope)) for key in using]
            else:
                scope = {**left_scope, **right_scope}
                pairs = []
                for first, second in equalities(value.get('condition')):
                    a, b = column(first, scope), column(second, scope)
                    if a[0] in right_scope.values() and b[0] in left_scope.values():
                        a, b = b, a
                    require(a[0] in left_scope.values() and b[0] in right_scope.values(),
                            'SQL equality must connect its declared left and right sources')
                    pairs.append((a, b))
            return left_scope, right_scope, pairs

        def qualified(key, scope):
            alias = next(alias for alias, name in scope.items() if name == key[0])
            return identifier(alias) + '.' + identifier(key[1])

        def source_sql(reference):
            if reference.get('type') == 'BASE_TABLE':
                alias, name = next(iter(aliases(reference).items()))
                return identifier(name) + ' AS ' + identifier(alias)
            left_scope, right_scope, pairs = join_keys(reference)
            condition = ' AND '.join(qualified(a, left_scope) + ' = ' + qualified(b, right_scope) for a, b in pairs)
            return (source_sql(reference['left']) + ' ' + reference['join_type'] + ' JOIN '
                    + source_sql(reference['right']) + ' ON ' + condition)

        def inspect(value, ctes=frozenset()):
            if isinstance(value, list):
                for child in value:
                    inspect(child, ctes)
                return
            if not isinstance(value, dict):
                return
            local_ctes = {entry['key'].lower() for entry in value.get('cte_map', {}).get('map', [])}
            require(not local_ctes & set(declared_names), 'SQL CTE names must not shadow declared source aliases')
            ctes = ctes | local_ctes
            if value.get('type') == 'BASE_TABLE':
                name = value['table_name'].lower()
                require(name in declared_names or name in ctes,
                        'SQL query must use exactly its declared source aliases')
                if name not in ctes:
                    used.add(declared_names[name])
            if value.get('type') == 'JOIN':
                left_scope, right_scope, pairs = join_keys(value)
                matches = [index for index in remaining if len(pairs) == len(joins[index]['left'])
                           and set(pairs) == {((joins[index]['left_table'], a), (joins[index]['right_table'], b))
                                             for a, b in zip(joins[index]['left'], joins[index]['right'])}]
                require(len(matches) == 1, 'Executed SQL join differs from its declared keys or multiplicity')
                index = matches[0]
                require(joins[index].get('join_type', value['join_type']) == value['join_type'],
                        'Executed SQL join type differs from its declaration')
                require(joins[index]['unmatched'] != 'keep' or value['join_type'] == 'LEFT',
                        'SQL unmatched=keep requires a LEFT JOIN')
                remaining.remove(index)
                executed_joins[index] = value['join_type']
                join_inputs[index] = (source_sql(value['left']), left_scope,
                                      source_sql(value['right']), right_scope)
            for child in value.values():
                inspect(child, ctes)

        inspect(parsed['statements'][0])
        require(used == set(tables), 'SQL query must use exactly its declared source aliases')
        require(not remaining, 'SQL join declarations must each match one executed join')
        joined = set()
        join_records = []
        for index, join in enumerate(joins):
            left_name, right_name = join['left_table'], join['right_table']
            left, right = join['left'], join['right']
            left_sql, left_scope, right_sql, right_scope = join_inputs[index]
            for name, keys, unique, table_sql, scope in (
                    (left_name, left, join['cardinality'] == 'one_to_one', left_sql, left_scope),
                    (right_name, right, True, right_sql, right_scope)):
                columns = [qualified((name, key), scope) for key in keys]
                missing = ' OR '.join(key + " IS NULL OR CAST(" + key + " AS VARCHAR) = ''" for key in columns)
                require(connection.sql('SELECT count(*) FROM ' + table_sql + ' WHERE ' + missing).fetchall()[0][0] == 0,
                        'SQL join keys must be complete: ' + name)
                if unique:
                    grouped = ', '.join(columns)
                    duplicates = connection.sql('SELECT count(*) FROM (SELECT ' + grouped + ' FROM ' + table_sql
                                                + ' GROUP BY ' + grouped + ' HAVING count(*) > 1)').fetchall()[0][0]
                    require(duplicates == 0, 'SQL join keys must be unique: ' + name)
            condition = ' AND '.join(qualified((left_name, a), left_scope) + ' = '
                                     + qualified((right_name, b), right_scope) for a, b in zip(left, right))
            unmatched = connection.sql('SELECT count(*) FROM ' + left_sql
                + ' WHERE NOT EXISTS (SELECT 1 FROM ' + right_sql + ' WHERE ' + condition + ')').fetchall()[0][0]
            require(join['unmatched'] == 'keep' or unmatched == 0, 'SQL join has unmatched left keys: ' + left_name)
            joined.update((left_name, right_name))
            join_records.append({**join, 'join_type': executed_joins[index], 'unmatched_rows': unmatched})
        require(len(used) == 1 or joined == used, 'Every joined SQL source requires its key/cardinality declaration')
        for name in tables:
            source_tables[name]['rows'] = connection.sql('SELECT count(*) FROM ' + identifier(name)).fetchall()[0][0]
        bound = perf_counter_ns() if measure else None
        relation = connection.sql(query)
        require(len(relation.columns) == len(set(relation.columns)), 'SQL output columns must be distinct')
        table = relation.to_arrow_table()
        require(table.num_rows > 0, 'SQL construction returned no rows')
        frame = table.to_pandas(integer_object_nulls=True)
        collected = perf_counter_ns() if measure else None
    execution = {'operation': {'op': 'sql', **specification}, 'source_tables': source_tables,
                 'rows_after': len(frame), 'output_columns': list(frame.columns), 'joins': join_records,
                 'source_dependencies': list(tables.values()), 'engine': {'name': 'duckdb', 'version': duckdb.__version__}}
    if measure:
        execution['timing_ns'] = {'prepare': bound - started, 'execute_and_collect': collected - bound}
    return frame, list(tables.values()), execution


def validate_geometry(geometry):
    require(isinstance(geometry,dict) and geometry.get('type') in ('Point','Polygon','MultiPolygon'), 'GeoJSON requires point or region geometries')
    coordinates = geometry.get('coordinates')
    def point(p):
        require(isinstance(p,list) and 2 <= len(p) <= 3 and all(type(x) in (int,float) and math.isfinite(x) for x in p), 'GeoJSON position requires finite coordinates')
        require(-180 <= p[0] <= 180 and -90 <= p[1] <= 90, 'GeoJSON coordinates must be longitude and latitude')
    def polygon(p):
        require(isinstance(p,list) and bool(p), 'GeoJSON polygon requires rings')
        for ring in p:
            require(isinstance(ring,list) and len(ring)>=4 and ring[0]==ring[-1], 'GeoJSON polygon rings must be closed and have at least four positions')
            for value in ring: point(value)
    if geometry['type']=='Point': point(coordinates)
    elif geometry['type']=='Polygon': polygon(coordinates)
    else:
        require(isinstance(coordinates,list) and bool(coordinates), 'GeoJSON multipolygon requires polygons')
        for value in coordinates: polygon(value)


def construction_mask(frame, rule):
    """Evaluate a declared column comparison without executing expressions."""
    require(isinstance(rule, dict) and set(rule) <= {'column', 'op', 'value', 'values', 'reason'},
            'A filter needs a column and an explicit comparison')
    name = rule.get('column')
    require(name in frame.columns, 'Filter column is absent: ' + str(name))
    values = frame[name]
    missing = values.isna() | values.eq('')
    op = rule.get('op', 'in' if 'values' in rule else None)
    if op == 'missing':
        return missing
    if op == 'nonmissing':
        return ~missing
    if op in ('in', 'not_in'):
        require(isinstance(rule.get('values'), list), 'Membership filters require values')
        selected = values.isin(rule['values'])
        return ~missing & (~selected if op == 'not_in' else selected)
    require(op in ('eq', 'ne', 'lt', 'le', 'gt', 'ge') and 'value' in rule,
            'Filter op must be eq/ne/lt/le/gt/ge/in/not_in/missing/nonmissing')
    return ~missing & getattr(values, op)(rule['value'])


def construction_columns(frame, names, *, empty=False):
    require(isinstance(names, list) and (empty or names) and len(set(names)) == len(names)
            and all(isinstance(name, str) and name in frame.columns for name in names),
            'Declare distinct existing input columns')
    return names


def construction_numeric(frame, name):
    import pandas as pd
    import numpy as np
    require(name in frame.columns, 'Numeric input column is absent: ' + str(name))
    column = frame[name]
    if isinstance(column.dtype, pd.StringDtype):
        return pd.Series(numeric_column(column.fillna('')), index=column.index, name=column.name)
    if pd.api.types.is_numeric_dtype(column.dtype) and not pd.api.types.is_bool_dtype(column.dtype):
        values = column.to_numpy(dtype=float, na_value=np.nan)
        require(np.isfinite(values[~np.isnan(values)]).all(), 'Observation must be finite')
        return pd.Series(values, index=column.index, name=column.name)
    return column.map(lambda value: None if pd.isna(value) else numeric(value)).astype(float)


def calendar_label(value):
    """Preserve integer year labels after an explicitly requested numeric conversion."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value == int(value):
        return str(int(value))
    return str(value)


def calendar_ordinals(values, frequency):
    """Calendar ordinals of the labels; each distinct label is parsed once."""
    import pandas as pd
    codes, uniques = pd.factorize(values, use_na_sentinel=False)
    periods = pd.PeriodIndex(pd.Series(uniques).map(calendar_label), freq=frequency)
    return periods.asi8[codes], periods.freq


def group_codes(frame, by):
    """Group numbers in first-appearance order, the group count and each group's first row."""
    import numpy as np
    if not by:
        return np.zeros(len(frame), dtype=np.int64), 1, np.zeros(min(len(frame), 1), dtype=np.int64)
    codes = frame.groupby(by, sort=False, dropna=False).ngroup().to_numpy()
    first = np.unique(codes, return_index=True)[1]
    return codes, len(first), first


def group_keys(frame, by, first):
    """Key tuple of every group, read from its first row."""
    if not by:
        return [()] * max(len(first), 1)
    return list(zip(*(frame[name].iloc[first].tolist() for name in by)))


def construction_clock(frame, step, cache=None):
    """Give every observed entity-period cell its calendar position."""
    import pandas as pd
    by = construction_columns(frame, step.get('by', []), empty=True)
    time = step.get('time')
    require(time in frame.columns and isinstance(step.get('frequency'), str),
            'Calendar operations require time and frequency')
    key = (tuple(by), time, step['frequency'])
    if cache is not None and key in cache:
        return cache[key]
    require(not frame[by + [time]].isna().any().any()
            and not frame[by + [time]].eq('').any().any(), 'Calendar keys must be complete')
    ordinals, freq = calendar_ordinals(frame[time], step['frequency'])
    require(freq.n == 1, 'Use a base calendar frequency; set periods/window for multiples')
    codes, _, first = group_codes(frame, by)
    require(not pd.DataFrame({'group': codes, 'period': ordinals}).duplicated().any(),
            'Calendar operations require unique entity-period keys')
    clock = {'codes': codes, 'ordinals': ordinals, 'stride': freq.n, 'first': first}
    if cache is not None:
        cache[key] = clock
    return clock


def calendar_lookup(values, codes, ordinals, shift):
    """Value of the same entity at the period `shift` ordinals away, NaN where that cell is not observed."""
    import numpy as np
    import pandas as pd
    cells = pd.MultiIndex.from_arrays([codes, ordinals])
    position = cells.get_indexer(pd.MultiIndex.from_arrays([codes, ordinals + shift]))
    found = np.asarray(values, dtype=float)[position]
    return np.where(position >= 0, found, np.nan)


def sorted_cells(codes, ordinals):
    """Row order by (group, period), the first position of every group and of each row's group in that order."""
    import numpy as np
    order = np.lexsort((ordinals, codes))
    sorted_codes = codes[order]
    new = np.ones(len(order), dtype=bool)
    new[1:] = sorted_codes[1:] != sorted_codes[:-1]
    begin = np.flatnonzero(new)
    return order, sorted_codes, begin, begin[np.cumsum(new) - 1]


def reduce_rows(matrix, stat):
    """Row-wise reduction by the NumPy loops Series.sum/mean/min/max apply to a complete vector."""
    import numpy as np
    if stat in ('sum', 'mean'):
        total = np.add.reduce(matrix, axis=1)
        return total / matrix.shape[1] if stat == 'mean' else total
    return (np.minimum if stat == 'min' else np.maximum).reduce(matrix, axis=1)


def reduce_vector(vector, stat):
    import numpy as np
    if stat in ('sum', 'mean'):
        total = np.add.reduce(vector)
        return total / len(vector) if stat == 'mean' else total
    return (np.minimum if stat == 'min' else np.maximum).reduce(vector)


def segment_reduce(values, usable, order, codes, count, stat, groups):
    """Reduction of values[usable] in row order for each listed group, NaN elsewhere."""
    import numpy as np
    chosen = usable[order]
    pooled, pooled_codes = values[order][chosen], codes[order][chosen]
    sizes = np.bincount(pooled_codes, minlength=count)
    ends = np.cumsum(sizes)
    result = np.full(count, np.nan)
    for group in groups.tolist():
        result[group] = reduce_vector(pooled[ends[group] - sizes[group]:ends[group]], stat)
    return result


def optional_list(values, defined):
    """Python list with None where the value is undefined, so that pandas infers the column type from the same objects."""
    result = values.tolist()
    for position in (~defined).nonzero()[0].tolist():
        result[position] = None
    return result


def window_statistic(values, codes, ordinals, *, window, start, stat, missing, min_periods):
    """Statistic of the observed values in the calendar cells start..period (the trailing window when set) of every row.

    Returns the values and a validity mask. Each statistic comes from the NumPy reduction that
    Series.dropna().sum/mean/min/max applies to the usable cells, so results equal the row-wise definition bitwise.
    """
    import numpy as np
    count = len(values)
    order, sorted_codes, begin, row_begin = sorted_cells(codes, ordinals)
    sorted_ordinals, sorted_values = ordinals[order], np.asarray(values, dtype=float)[order]
    result, valid = np.full(count, np.nan), np.zeros(count, dtype=bool)
    if count == 0:
        return result, valid
    if window:
        offset = int(sorted_ordinals.min())
        span = int(sorted_ordinals.max()) - offset + 1 + 2 * window
        key = sorted_codes.astype(np.int64) * span + (sorted_ordinals - offset + window)
        for low in range(0, count, max(1, 4_000_000 // window)):
            high = min(count, low + max(1, 4_000_000 // window))
            grid = np.empty((high - low, window))
            for column in range(window):
                target = key[low:high] + (column - window + 1)
                found = np.minimum(np.searchsorted(key, target), count - 1)
                grid[:, column] = np.where(key[found] == target, sorted_values[found], np.nan)
            absent = np.isnan(grid)
            present = window - absent.sum(axis=1)
            complete = present == window
            usable = (present >= min_periods) & (complete | (missing == 'available'))
            full = usable & complete
            if full.any():
                result[low:high][full] = reduce_rows(grid[full], stat)
            for row in (usable & ~complete).nonzero()[0].tolist():
                result[low + row] = reduce_vector(grid[row][~absent[row]], stat)
            valid[low:high] = usable
    else:
        first = sorted_ordinals[row_begin] if start is None else start
        require(bool(np.all(first <= sorted_ordinals)), 'Cumulative start is after an observation')
        observed = ~np.isnan(sorted_values)
        running = np.cumsum(observed)
        before = np.where(row_begin > 0, running[np.maximum(row_begin - 1, 0)], 0)
        usable_count = running - before
        usable = (usable_count >= min_periods) & ((usable_count == sorted_ordinals - first + 1) | (missing == 'available'))
        position = np.arange(count) - row_begin + 1
        clean = usable_count == position
        rows = np.flatnonzero(usable & clean)
        lengths = position[rows]
        rows, lengths = rows[np.argsort(lengths, kind='stable')], np.sort(lengths)
        cuts = np.flatnonzero(np.diff(lengths)) + 1
        for chunk in np.split(rows, cuts) if len(rows) else []:
            length = int(position[chunk[0]])
            for low in range(0, len(chunk), max(1, 4_000_000 // length)):
                part = chunk[low:low + max(1, 4_000_000 // length)]
                result[part] = reduce_rows(sorted_values[row_begin[part][:, None] + np.arange(length)], stat)
        for row in np.flatnonzero(usable & ~clean).tolist():
            segment = sorted_values[row_begin[row]:row + 1]
            result[row] = reduce_vector(segment[~np.isnan(segment)], stat)
        valid = usable
    out, out_valid = np.empty(count), np.empty(count, dtype=bool)
    out[order], out_valid[order] = result, valid
    return out, out_valid


def treatment_columns(active, codes, ordinals, stride, step, names, group_tuples):
    """Treatment history columns and the history bounds of every group, from segment arithmetic on the sorted cells."""
    import numpy as np
    import pandas as pd
    count, frequency = len(active), step['frequency']
    declared = {key: pd.Period(str(step[key]), freq=frequency).ordinal for key in ('history_start', 'history_end') if key in step}
    if count == 0:
        return {name: [] for name in names}, []
    order, sorted_codes, begin, row_begin = sorted_cells(codes, ordinals)
    sorted_ordinals, now = ordinals[order], active[order]
    groups = len(begin)
    last = np.r_[begin[1:], count] - 1
    low, high = sorted_ordinals[begin], sorted_ordinals[last]
    initial, anticipation = step.get('initial_state'), step.get('anticipation', 0)
    ones, observed = now == 1, ~np.isnan(now)
    first_row = np.full(groups, -1)
    one_rows = np.flatnonzero(ones)
    first_row[sorted_codes[one_rows][::-1]] = one_rows[::-1]
    ever = first_row >= 0
    start, end = low, high
    if 'history_start' in declared:
        require(bool(np.all(declared['history_start'] <= low)), 'history_start follows an input observation')
        start = np.full(groups, declared['history_start'])
    if 'history_end' in declared:
        require(bool(np.all(declared['history_end'] >= high)), 'history_end precedes an input observation')
        end = np.full(groups, declared['history_end'])

    def within_group(flag):
        running = np.cumsum(flag)
        return running - np.r_[0, running[begin[1:] - 1]][sorted_codes]

    seen, treated_before = within_group(observed), within_group(ones)
    total = seen[last]
    whole = total == end - start + 1
    never = np.where(whole, (treated_before[last] == 0).astype(int), -1)
    labels = {}

    def label(ordinal):
        if ordinal not in labels:
            labels[ordinal] = str(pd.Period(ordinal=ordinal, freq=frequency))
        return labels[ordinal]

    bounds = [{'group': [str(value) for value in group], 'start': label(int(start[g])), 'end': label(int(end[g]))}
              for g, group in enumerate(group_tuples)]
    anchor = np.maximum(first_row, 0)
    onset = sorted_ordinals[anchor]
    if step.get('history', 'propagate') == 'propagate':
        adopted = ever & ((onset != start) | (initial == 0)) & (seen[anchor] == onset - start + 1)
    else:
        adopted = ever
    start_row, onset_row, has_onset = start[sorted_codes], onset[sorted_codes], adopted[sorted_codes]
    complete = seen == sorted_ordinals - start_row + 1
    event = (sorted_ordinals - onset_row) // stride
    adjacent = np.zeros(count, dtype=bool)
    adjacent[1:] = (sorted_codes[1:] == sorted_codes[:-1]) & (sorted_ordinals[1:] == sorted_ordinals[:-1] + stride)
    previous = np.full(count, np.nan)
    previous[1:] = now[:-1]
    previous = np.where(adjacent, previous, np.nan)
    if initial in (0, 1):
        previous = np.where(~adjacent & (sorted_ordinals == start_row), float(initial), previous)
    both = ~np.isnan(previous) & observed
    derived = {}
    for name in names:
        if name == 'active':
            derived[name] = None
        elif name == 'first_treated':
            lookup, inverse = np.unique(onset_row[has_onset], return_inverse=True)
            text = np.empty(count, dtype=object)
            text[has_onset] = np.array([label(int(value)) for value in lookup], dtype=object)[inverse]
            derived[name] = text.tolist()
        elif name == 'event_time':
            derived[name] = (event, has_onset)
        elif name == 'ever_observed':
            derived[name] = (ever[sorted_codes].astype(int), np.ones(count, dtype=bool))
        elif name == 'never_treated':
            derived[name] = (never[sorted_codes], never[sorted_codes] >= 0)
        elif name == 'not_yet_treated':
            derived[name] = (np.where(has_onset, sorted_ordinals < onset_row, treated_before == 0).astype(int), has_onset | complete)
        elif name == 'cumulative':
            derived[name] = (treated_before.astype(float), complete | (step.get('history') == 'observed'))
        elif name == 'switch_on':
            derived[name] = ((previous == 0) & (now == 1)).astype(int), both
        elif name == 'switch_off':
            derived[name] = ((previous == 1) & (now == 0)).astype(int), both
        else:
            derived[name] = ((-anticipation <= event) & (event < 0)).astype(int), has_onset
    columns = {}
    for name, value in derived.items():
        if name == 'active':
            columns[name] = active
            continue
        if name == 'first_treated':
            restored = np.empty(count, dtype=object)
            restored[order] = np.array(value, dtype=object)
            columns[name] = restored.tolist()
            continue
        array, defined = value
        full, full_defined = np.empty(count, dtype=array.dtype), np.empty(count, dtype=bool)
        full[order], full_defined[order] = array, defined
        column = optional_list(full, full_defined)
        if name == 'cumulative':
            empty = np.empty(count, dtype=bool)
            empty[order] = seen == 0
            for position in (empty & full_defined).nonzero()[0].tolist():
                column[position] = 0
        columns[name] = column
    return columns, bounds


def transform_table(fields, rows, transformations, definitions, column_sources):
    """Apply the adopted operations in order and retain their actual dependencies."""
    import numpy as np
    import pandas as pd
    require(isinstance(transformations, list), 'transformations must be a list')
    frame = pd.DataFrame(rows, columns=fields)
    records, known_fields = [], set(fields)
    clocks = {}
    for index, step in enumerate(transformations, 1):
        require(isinstance(step, dict) and isinstance(step.get('op'), str), 'Each transformation needs op')
        op = step['op']
        before = len(frame)
        inputs, outputs, detail = [], [], {}
        clock = None
        common = {'op', 'id', 'replace', 'on_invalid'}
        options = {
            'date': {'input', 'output', 'format', 'output_format', 'timezone'},
            'period': {'input', 'output', 'frequency'},
            'string': {'input', 'output', 'strip', 'case', 'unicode', 'width', 'pad'},
            'category': {'input', 'output', 'mapping', 'unknown', 'breaks', 'labels', 'right', 'include_lowest'},
            'indicator': {'input', 'output', 'values'},
            'arithmetic': {'inputs', 'output', 'function'},
            'ratio': {'numerator', 'denominator', 'output', 'scale'},
            'log': {'input', 'output'}, 'log1p': {'input', 'output'}, 'exp': {'input', 'output'}, 'ihs': {'input', 'output'},
            'polynomial': {'input', 'output', 'power'},
            'interaction': {'inputs', 'output'},
            'standardize': {'input', 'output', 'by', 'reference', 'ddof'},
            'lag': {'input', 'output', 'by', 'time', 'frequency', 'periods'},
            'lead': {'input', 'output', 'by', 'time', 'frequency', 'periods'},
            'diff': {'input', 'output', 'by', 'time', 'frequency', 'periods'},
            'growth': {'input', 'output', 'by', 'time', 'frequency', 'periods', 'scale'},
            'cumulative': {'input', 'output', 'by', 'time', 'frequency', 'stat', 'missing', 'start'},
            'rolling': {'input', 'output', 'by', 'time', 'frequency', 'stat', 'missing', 'window', 'min_periods'},
            'baseline': {'input', 'output', 'by', 'time', 'frequency', 'period', 'mode', 'scale'},
            'duplicates': {'keys', 'policy', 'order_by', 'keep'},
            'aggregate': {'by', 'metrics'},
            'wide_to_long': {'id', 'columns', 'names_to', 'values_to'},
            'long_to_wide': {'id', 'names_from', 'values_from', 'columns'},
            'index': {'inputs', 'output', 'weights', 'missing', 'normalize'},
            'real': {'input', 'deflator', 'base', 'output'},
            'treatment': {'input', 'by', 'time', 'frequency', 'active_values', 'outputs', 'anticipation', 'history', 'initial_state', 'history_start', 'history_end'},
            'exposure': {'input', 'weight', 'output', 'by', 'time', 'frequency', 'window', 'missing'},
            'row_id': {'columns', 'output'},
        }
        require(op in options and not set(step) - common - options[op], 'Unsupported transformation or option: ' + op)
        require(type(step.get('replace', False)) is bool, 'replace must be Boolean')
        invalid = step.get('on_invalid', 'error')
        require(invalid in ('error', 'missing'), 'on_invalid must be error or missing')

        def put(name, values):
            require(isinstance(name, str) and name and (name not in frame.columns or step.get('replace', False)),
                    'Output already exists; declare replace: true: ' + str(name))
            frame[name] = pd.Series(values, index=frame.index)
            outputs.append(name)

        def domain(values, valid, name):
            bad = values.notna() & ~valid
            require(not bad.any() or invalid == 'missing', name + ' outside declared domain at rows ' + str(frame.index[bad].tolist()))
            return values.mask(bad)

        if op in ('date', 'period', 'string', 'category', 'indicator'):
            inputs = construction_columns(frame, [step.get('input')])
            values = frame[inputs[0]].astype('string').replace('', pd.NA)
            if op == 'date':
                require(isinstance(step.get('format'), str), 'date requires the source format')
                dates = pd.to_datetime(values, format=step['format'], errors='raise')
                if step.get('timezone'):
                    dates = (dates.dt.tz_localize(step['timezone'], ambiguous='raise', nonexistent='raise')
                             if dates.dt.tz is None else dates.dt.tz_convert(step['timezone']))
                values = dates.dt.strftime(step.get('output_format', '%Y-%m-%d'))
                clock = {key: step[key] for key in ('format', 'timezone') if key in step}
            elif op == 'period':
                require(isinstance(step.get('frequency'), str), 'period requires frequency')
                codes, uniques = pd.factorize(frame[inputs[0]], use_na_sentinel=False)
                values = pd.Series(uniques).map(lambda value: pd.NA if pd.isna(value) or value == ''
                    else str(pd.Period(calendar_label(value), freq=step['frequency']))).take(codes)
                values.index = frame.index
                clock = {'frequency': step['frequency']}
            elif op == 'string':
                if step.get('unicode'):
                    require(step['unicode'] in ('NFC', 'NFD', 'NFKC', 'NFKD'), 'Unknown Unicode normalization')
                    values = values.map(lambda value: pd.NA if pd.isna(value) else unicodedata.normalize(step['unicode'], value)).astype('string')
                if step.get('strip', False):
                    values = values.str.strip().replace('', pd.NA)
                case = step.get('case')
                require(case in (None, 'lower', 'upper', 'casefold'), 'String case must be lower/upper/casefold')
                if case:
                    values = getattr(values.str, case)()
                if 'width' in step:
                    require(type(step['width']) is int and step['width'] > 0 and len(step.get('pad', '0')) == 1,
                            'Code padding needs positive width and one pad character')
                    values = values.str.pad(step['width'], side='left', fillchar=step.get('pad', '0'))
                pairs = pd.DataFrame({'original': frame[inputs[0]], 'normalized': values}).dropna()
                detail['merged_labels'] = {str(key): list(group['original'].unique())
                                           for key, group in pairs.groupby('normalized', sort=False)
                                           if group['original'].nunique() > 1}
            elif op == 'category':
                require(('mapping' in step) != ('breaks' in step), 'category requires mapping or breaks')
                if 'mapping' in step:
                    mapping = step['mapping']
                    require(isinstance(mapping, dict) and mapping, 'category mapping must be a nonempty object')
                    unknown = values.notna() & ~values.isin(mapping)
                    policy = step.get('unknown', 'error')
                    require(policy in ('error', 'missing', 'keep'), 'Unknown category policy')
                    require(not unknown.any() or policy != 'error', 'Unmapped category values: ' + str(values[unknown].unique().tolist()))
                    mapped = values.map(mapping)
                    values = mapped.where(~unknown, values) if policy == 'keep' else mapped
                else:
                    require(isinstance(step.get('labels'), list), 'Category bins require labels')
                    source = construction_numeric(frame, inputs[0])
                    values = pd.cut(source, bins=step['breaks'], labels=step['labels'],
                                    right=step.get('right', True), include_lowest=step.get('include_lowest', False)).astype(object)
                    require(not (source.notna() & values.isna()).any() or invalid == 'missing', 'Category value lies outside declared bins')
            else:
                require(isinstance(step.get('values'), list), 'indicator requires values')
                values = frame[inputs[0]].isin(step['values']).astype(float).mask(values.isna())
            put(step.get('output'), values)
        elif op in ('arithmetic', 'interaction', 'ratio', 'log', 'log1p', 'exp', 'ihs', 'polynomial', 'real', 'index'):
            if op in ('arithmetic', 'interaction', 'index'):
                operands = step.get('inputs')
                require(isinstance(operands, list) and operands, 'Declare input columns or numeric constants')
            elif op == 'ratio':
                operands = [step.get('numerator'), step.get('denominator')]
            elif op == 'real':
                operands = [step.get('input'), step.get('deflator')]
            else:
                operands = [step.get('input')]
            inputs = list(dict.fromkeys(value for value in operands if isinstance(value, str)))
            construction_columns(frame, inputs, empty=True)
            require(all(isinstance(value, str) or type(value) in (int, float) and math.isfinite(value) for value in operands),
                    'Arithmetic operands must be columns or finite constants')
            values = [construction_numeric(frame, value) if isinstance(value, str)
                      else pd.Series(float(value), index=frame.index) for value in operands]
            result = values[0]
            if op in ('arithmetic', 'interaction'):
                function = 'multiply' if op == 'interaction' else step.get('function')
                require(function in ('add', 'subtract', 'multiply', 'divide', 'min', 'max'), 'Unknown arithmetic function')
                for value in values[1:]:
                    if function == 'divide':
                        value = domain(value, value.ne(0), 'Division denominator')
                    if function == 'min':
                        result = pd.concat([result, value], axis=1).min(axis=1, skipna=False)
                    elif function == 'max':
                        result = pd.concat([result, value], axis=1).max(axis=1, skipna=False)
                    else:
                        result = getattr(result, {'subtract': 'sub', 'multiply': 'mul', 'divide': 'div'}.get(function, function))(value)
            elif op in ('ratio', 'real'):
                denominator = domain(values[1], values[1].gt(0) if op == 'real' else values[1].ne(0), 'Denominator')
                factor = step.get('base') if op == 'real' else step.get('scale', 1)
                require(type(factor) in (int, float) and math.isfinite(factor), 'Declare finite ratio scale or deflator base')
                result = result / denominator * factor
            elif op in ('log', 'log1p'):
                result = domain(result, result.gt(0 if op == 'log' else -1), op)
                fn = math.log if op == 'log' else math.log1p
                result = result.map(lambda value: fn(value) if pd.notna(value) else None)
            elif op == 'ihs':
                result = result.map(lambda value: math.asinh(value) if pd.notna(value) else None)
            elif op == 'exp':
                result = domain(result, result.le(math.log(sys.float_info.max)), 'Exponential representable range')
                result = result.map(lambda value: math.exp(value) if pd.notna(value) else None)
            elif op == 'polynomial':
                require(type(step.get('power')) is int and step['power'] >= 0, 'Polynomial power must be a nonnegative integer')
                result = result.pow(step['power']).mask(result.isna())
            elif op == 'index':
                weights = step.get('weights')
                require(isinstance(weights, list) and len(weights) == len(values)
                        and all(type(weight) in (int, float) and math.isfinite(weight) for weight in weights),
                        'Index requires one finite weight per input')
                missing = step.get('missing', 'propagate')
                require(missing in ('propagate', 'available') and type(step.get('normalize', False)) is bool, 'Declare index missing policy and normalization')
                matrix = pd.concat(values, axis=1)
                result = matrix.mul(weights).sum(axis=1, min_count=len(values) if missing == 'propagate' else 1)
                if step.get('normalize', False):
                    denominator = matrix.notna().mul(weights).sum(axis=1)
                    denominator = domain(denominator, denominator.ne(0), 'Index weight denominator')
                    result = result / denominator
                detail['weights'] = weights
            put(step.get('output'), result)
        elif op == 'standardize':
            inputs = construction_columns(frame, [step.get('input')] + step.get('by', []))
            by = step.get('by', [])
            ddof = step.get('ddof')
            require(ddof in (0, 1) and type(ddof) is int, 'standardize requires ddof 0 or 1')
            reference = pd.Series(True, index=frame.index)
            for rule in step.get('reference', []):
                reference &= construction_mask(frame, rule)
                if rule['column'] not in inputs:
                    inputs.append(rule['column'])
            values = construction_numeric(frame, step['input']).to_numpy(dtype=float)
            detail['reference_groups'] = []
            codes, count, first = group_codes(frame, by)
            keys = group_keys(frame, by, first)
            order = np.argsort(codes, kind='stable')
            chosen = (reference.to_numpy(dtype=bool, na_value=False) & ~np.isnan(values))[order]
            pooled, pooled_codes = values[order][chosen], codes[order][chosen]
            sizes = np.bincount(pooled_codes, minlength=count)
            ends = np.cumsum(sizes)
            means, scales, usable = np.full(count, np.nan), np.full(count, np.nan), np.zeros(count, dtype=bool)
            for group in range(count):
                selected, n = pooled[ends[group] - sizes[group]:ends[group]], int(sizes[group])
                mean = sd = np.nan
                if n:
                    mean = np.add.reduce(selected) / n
                    if n > ddof:
                        sd = np.sqrt(np.add.reduce((mean - selected) ** 2) / (n - ddof))
                valid = n > ddof and not np.isnan(sd) and sd > 0
                require(valid or invalid == 'missing', 'Standardization reference has no positive defined scale')
                means[group], scales[group], usable[group] = mean, sd, valid
                key = keys[group]
                detail['reference_groups'].append({'group': [str(value) for value in key],
                                                   'n': n, 'mean': None if np.isnan(mean) else float(mean),
                                                   'sd': None if np.isnan(sd) else float(sd)})
            with np.errstate(divide='ignore', invalid='ignore'):
                result = np.where(usable[codes], (values - means[codes]) / scales[codes], np.nan)
            put(step.get('output'), result)
        elif op in ('lag', 'lead', 'diff', 'growth', 'cumulative', 'rolling', 'baseline', 'treatment', 'exposure'):
            clock_cells = construction_clock(frame, step, clocks)
            codes, ordinals, stride = clock_cells['codes'], clock_cells['ordinals'], clock_cells['stride']
            time, by = step['time'], step.get('by', [])
            inputs = construction_columns(frame, list(dict.fromkeys([step.get('input'), *by, time]
                                        + ([step['weight']] if op == 'exposure' and step.get('weight') else []))))
            clock = {'time': time, 'frequency': step['frequency'], 'by': by, 'alignment': 'calendar_key'}
            values = construction_numeric(frame, step['input']) if op != 'treatment' else frame[step['input']]
            if op in ('lag', 'lead', 'diff', 'growth'):
                horizon = step.get('periods', 1)
                require(type(horizon) is int and horizon > 0, 'Calendar horizon must be a positive integer')
                shift = stride * horizon * (1 if op == 'lead' else -1)
                previous = pd.Series(calendar_lookup(values, codes, ordinals, shift), index=frame.index)
                result = previous if op in ('lag', 'lead') else values - previous
                if op == 'growth':
                    require(type(step.get('scale', 1)) in (int, float) and math.isfinite(step.get('scale', 1)), 'Growth scale must be finite')
                    previous = domain(previous, previous.ne(0), 'Growth base')
                    result = (values / previous - 1) * step.get('scale', 1)
                put(step.get('output'), result)
            elif op == 'baseline':
                require('period' in step and step.get('mode', 'value') in ('value', 'difference', 'ratio', 'index'), 'Declare baseline period and mode')
                base_period = pd.Period(str(step['period']), freq=step['frequency']).ordinal
                base = pd.Series(calendar_lookup(values, codes, ordinals, base_period - ordinals), index=frame.index)
                mode = step.get('mode', 'value')
                result = base if mode == 'value' else values - base
                if mode in ('ratio', 'index'):
                    require(type(step.get('scale', 100)) in (int, float) and math.isfinite(step.get('scale', 100)), 'Baseline scale must be finite')
                    base = domain(base, base.ne(0), 'Baseline denominator')
                    result = values / base * (step.get('scale', 100) if mode == 'index' else 1)
                clock['baseline'] = str(step['period'])
                put(step.get('output'), result)
            elif op in ('cumulative', 'rolling', 'exposure'):
                missing = step.get('missing', 'propagate')
                require(missing in ('propagate', 'available'), 'Window missing policy must be propagate or available')
                stat = step.get('stat', 'sum')
                require(stat in ('sum', 'mean', 'min', 'max'), 'Window statistic must be sum/mean/min/max')
                if op == 'exposure' and step.get('weight'):
                    values = values * construction_numeric(frame, step['weight'])
                window = step.get('window')
                require(op != 'rolling' or type(window) is int and window > 0, 'rolling requires a positive calendar window')
                require(window is None or type(window) is int and window > 0, 'window must be positive')
                min_periods = step.get('min_periods', window or 1)
                require(type(min_periods) is int and 1 <= min_periods <= (window or min_periods), 'Invalid min_periods')
                declared_start = pd.Period(str(step['start']), freq=step['frequency']).ordinal if 'start' in step else None
                computed, defined = window_statistic(values.to_numpy(dtype=float), codes, ordinals, window=window,
                                                     start=declared_start, stat=stat, missing=missing, min_periods=min_periods)
                result = optional_list(computed, defined)
                clock['start'] = step.get('start', 'first_observed_period_per_entity') if not window else None
                put(step.get('output'), result)
            else:
                require(isinstance(step.get('active_values'), list) and step['active_values'], 'Treatment needs declared active_values')
                named = step.get('outputs')
                supported = {'active', 'first_treated', 'event_time', 'ever_observed', 'never_treated', 'not_yet_treated', 'cumulative', 'switch_on', 'switch_off', 'anticipation'}
                require(isinstance(named, dict) and named and set(named) <= supported and len(set(named.values())) == len(named), 'Declare distinct treatment output columns')
                require(step.get('history', 'propagate') in ('propagate', 'observed'), 'Treatment history must be propagate or observed')
                anticipation = step.get('anticipation', 0)
                require(type(anticipation) is int and anticipation >= 0, 'Anticipation periods must be nonnegative')
                initial = step.get('initial_state')
                require(initial in (None, 0, 1), 'initial_state must be 0 or 1 when declared')
                active = values.isin(step['active_values']).astype(float).mask(values.isna() | values.eq(''))
                derived, bounds = treatment_columns(active.to_numpy(dtype=float), codes, ordinals, stride, step, named,
                                                    group_keys(frame, by, clock_cells['first']))
                clock['history_bounds'] = bounds
                detail['history_scope'] = 'observed input coverage'
                detail['adoption_clock'] = ('first observed active period' if step.get('history') == 'observed'
                                            else 'first active period with complete observed prior history; initial_state=0 for adoption at coverage start')
                for name, output in named.items():
                    put(output, derived[name])
        elif op == 'duplicates':
            inputs = construction_columns(frame, step.get('keys'))
            policy = step.get('policy')
            require(policy in ('error', 'identical', 'select'), 'duplicates policy must be error/identical/select')
            repeated = frame.duplicated(inputs, keep=False)
            detail['duplicate_rows'] = int(repeated.sum())
            require(policy != 'error' or not repeated.any(), 'Duplicate keys under the error policy')
            if policy == 'identical':
                require(not frame.loc[repeated].drop_duplicates().duplicated(inputs).any(),
                        'Conflicting rows cannot be removed as identical ingestion')
                frame = frame.drop_duplicates().reset_index(drop=True)
            elif policy == 'select':
                order = construction_columns(frame, step.get('order_by'))
                require(not frame[inputs + order].isna().any().any() and not frame[inputs + order].eq('').any().any()
                        and step.get('keep') in ('first', 'last') and not frame.duplicated(inputs + order).any(),
                        'Version selection needs first/last and untied explicit order keys')
                frame = frame.sort_values(order, kind='stable').drop_duplicates(inputs, keep=step['keep']).reset_index(drop=True)
                inputs = list(dict.fromkeys(inputs + order))
            detail['grain_change'] = True
        elif op == 'aggregate':
            by = construction_columns(frame, step.get('by', []), empty=True)
            metrics = step.get('metrics')
            require(isinstance(metrics, dict) and metrics and not set(metrics) & set(by), 'aggregate requires named metrics')
            declared_outputs = list(metrics)
            for metric in metrics.values():
                require(isinstance(metric, dict), 'Aggregate metrics must be objects')
                if metric.get('stat') in ('weighted_mean', 'rate'):
                    declared_outputs.extend([metric.get('numerator_output'), metric.get('denominator_output')])
            require(all(isinstance(name, str) and name for name in declared_outputs)
                    and len(declared_outputs) == len(set(declared_outputs)) and not set(declared_outputs) & set(by),
                    'All aggregate outputs must be distinct from grouping keys and other outputs')
            inputs = list(by)
            numerics = {}
            codes, count, first = group_codes(frame, by)
            keys = group_keys(frame, by, first)
            order = np.argsort(codes, kind='stable')
            sizes = np.bincount(codes, minlength=count)
            columns = {name: [key[i] for key in keys] for i, name in enumerate(by)}
            support = []
            for output, metric in metrics.items() if count else []:
                require(isinstance(metric, dict) and set(metric) <= {'stat', 'input', 'weight', 'numerator', 'denominator', 'missing', 'numerator_output', 'denominator_output', 'scale'}, 'Unknown aggregate metric fields')
                stat, missing = metric.get('stat'), metric.get('missing', 'propagate')
                require(stat in ('sum', 'mean', 'min', 'max', 'count', 'rows', 'weighted_mean', 'rate') and missing in ('propagate', 'complete'), 'Declare aggregate statistic and missing policy')
                if stat == 'rows':
                    columns[output] = sizes.tolist()
                    continue
                names = [metric.get('numerator'), metric.get('denominator')] if stat == 'rate' else [metric.get('input')]
                if stat == 'weighted_mean':
                    names.append(metric.get('weight'))
                construction_columns(frame, names)
                inputs.extend(name for name in names if name not in inputs)
                if stat == 'count':
                    column = frame[names[0]]
                    usable = (column.notna() & ~column.astype(object).isin(MISSING_VALUES)).to_numpy(dtype=bool)
                    n_usable = np.bincount(codes[usable], minlength=count)
                    columns[output] = n_usable.tolist()
                else:
                    for name in names:
                        if name not in numerics:
                            numerics[name] = construction_numeric(frame, name).to_numpy(dtype=float)
                    series = [numerics[name] for name in names]
                    usable = np.logical_and.reduce([~np.isnan(values) for values in series])
                    n_usable = np.bincount(codes[usable], minlength=count)
                    valid = (n_usable > 0) & ((n_usable == sizes) | (missing == 'complete'))
                    reducible = np.flatnonzero(valid)
                    if stat in ('rate', 'weighted_mean'):
                        numerator_output, denominator_output = metric.get('numerator_output'), metric.get('denominator_output')
                        require(not (series[1][~np.isnan(series[1])] < 0).any(), 'Exposure and aggregation weights must be nonnegative')
                        scale = metric.get('scale', 1)
                        require(type(scale) in (int, float) and math.isfinite(scale), 'Aggregate rate scale must be finite')
                        denominator = segment_reduce(series[1], usable, order, codes, count, 'sum', reducible)
                        numerator = segment_reduce((series[0] * series[1]) if stat == 'weighted_mean' else series[0],
                                                   usable, order, codes, count, 'sum', reducible)
                        with np.errstate(divide='ignore', invalid='ignore'):
                            rate = numerator / denominator * scale
                        columns[numerator_output] = optional_list(numerator, valid)
                        columns[denominator_output] = optional_list(denominator, valid)
                        columns[output] = optional_list(rate, valid & (denominator > 0))
                    else:
                        columns[output] = optional_list(segment_reduce(series[0], usable, order, codes, count, stat, reducible), valid)
                support.append((output, n_usable.tolist()))
            detail['support'] = []
            sizes = sizes.tolist()
            for group, key in enumerate(keys):
                for output, n_usable in support:
                    detail['support'].append({'group': [str(value) for value in key], 'output': output,
                                              'source_rows': sizes[group], 'usable_rows': n_usable[group]})
            result_rows = [dict(zip(columns, values)) for values in zip(*columns.values())]
            frame = pd.DataFrame(result_rows)
            outputs = [name for name in frame.columns if name not in by]
            detail['grain_change'] = True
        elif op == 'wide_to_long':
            identities = construction_columns(frame, step.get('id'))
            columns = step.get('columns')
            require(isinstance(columns, dict) and columns, 'wide_to_long requires a declared column mapping')
            names_to = step.get('names_to')
            require(isinstance(names_to, str) and names_to and names_to not in identities, 'Declare a distinct long dimension column')
            if all(isinstance(mapping, dict) for mapping in columns.values()):
                value_names = list(next(iter(columns.values())))
                require(value_names and all(set(mapping) == set(value_names) for mapping in columns.values())
                        and not set(value_names) & set(identities + [names_to]), 'Paired long values/statuses require the same distinct output fields in every period')
                source_names = [source for mapping in columns.values() for source in mapping.values()]
                inputs = construction_columns(frame, identities + source_names)
                pieces = []
                for label, mapping in columns.items():
                    piece = frame[identities].copy()
                    piece[names_to] = label
                    for output, source in mapping.items():
                        piece[output] = frame[source]
                    pieces.append(piece)
                frame = pd.concat(pieces, ignore_index=True)
                outputs = [names_to, *value_names]
            else:
                require(all(isinstance(label, str) for label in columns.values()) and len(set(columns.values())) == len(columns), 'Single-value long mapping needs distinct dimension labels')
                inputs = construction_columns(frame, identities + list(columns))
                values_to = step.get('values_to')
                require(isinstance(values_to, str) and values_to and values_to not in identities + [names_to], 'Declare a distinct long value column')
                frame = frame.melt(id_vars=identities, value_vars=list(columns), var_name=names_to, value_name=values_to)
                frame[names_to] = frame[names_to].map(columns)
                outputs = [names_to, values_to]
            detail['grain_change'] = True
        elif op == 'long_to_wide':
            identities = construction_columns(frame, step.get('id'))
            name, value, columns = step.get('names_from'), step.get('values_from'), step.get('columns')
            values = value if isinstance(value, list) else [value]
            inputs = construction_columns(frame, identities + [name] + values)
            require(isinstance(columns, dict) and columns, 'long_to_wide requires a declared column mapping')
            paired = all(isinstance(mapping, dict) for mapping in columns.values())
            if paired:
                require(all(set(mapping) == set(values) for mapping in columns.values()), 'Wide mapping must carry every declared value/status field')
                outputs = [output for mapping in columns.values() for output in mapping.values()]
            else:
                require(len(values) == 1, 'Multiple value/status fields require paired wide mappings')
                outputs = list(columns.values())
            require(all(isinstance(output, str) and output for output in outputs) and len(set(outputs)) == len(outputs)
                    and not set(outputs) & set(identities), 'Wide output columns must be distinct')
            require(not frame[identities + [name]].isna().any().any() and not frame.duplicated(identities + [name]).any(), 'Wide cell keys must be complete and unique')
            require(set(frame[name].unique()) <= set(columns), 'Wide mapping omits observed dimension values')
            require(all(set(group[name]) == set(columns) for _, group in frame.groupby(identities, sort=False, dropna=False)),
                    'Wide reshape requires declared cell support for every ID; retain explicit missing/status rows')
            if paired:
                wide = frame.pivot(index=identities, columns=name, values=values)
                reshaped = pd.DataFrame(index=wide.index)
                for label, mapping in columns.items():
                    for source, output in mapping.items():
                        reshaped[output] = wide[(source, label)]
                frame = reshaped.reset_index()
            else:
                frame = frame.pivot(index=identities, columns=name, values=values[0]).reindex(columns=list(columns)).rename(columns=columns).reset_index()
                frame.columns.name = None
            detail['grain_change'] = True
        elif op == 'row_id':
            inputs = construction_columns(frame, step.get('columns'))
            require(not frame[inputs].isna().any().any() and not frame[inputs].eq('').any().any(), 'row_id inputs must be complete')
            values = json_row_keys(frame, inputs)
            require(len(values) == len(set(values)), 'row_id inputs must identify rows uniquely')
            put(step.get('output'), values)
        if step.get('replace', False) or op in ('duplicates', 'aggregate', 'wide_to_long', 'long_to_wide'):
            clocks.clear()
        for name in outputs:
            nonfinite = frame[name].map(lambda value: isinstance(value, (int, float)) and not pd.isna(value) and not math.isfinite(value))
            require(not nonfinite.any() or invalid == 'missing', 'Transformation produced a nonfinite output: ' + name)
            frame[name] = frame[name].mask(nonfinite)
        require(set(inputs + outputs) <= set(definitions), 'Define units and versions for transformation inputs and outputs: ' + ', '.join(sorted(set(inputs + outputs) - set(definitions))))
        dependencies = []
        for name in inputs:
            for source in column_sources.get(name, []):
                if source not in dependencies:
                    dependencies.append(source)
        for name in outputs:
            column_sources[name] = list(dependencies)
        known_fields.update(frame.columns)
        records.append({'step': index, 'operation': step, 'input_columns': inputs, 'output_columns': outputs,
                        'rows_before': before, 'rows_after': len(frame), 'units': {name: definitions[name]['unit'] for name in dict.fromkeys(inputs + outputs)},
                        'reference_clock': clock, 'source_dependencies': dependencies,
                        'missing_outputs': {name: int((frame[name].isna() | frame[name].eq('')).sum()) for name in outputs}, **detail})
    return list(frame.columns), frame, records, known_fields


def construction_sample(fields, frame, sample, grain):
    import pandas as pd
    require(isinstance(sample, dict) and set(sample) <= {'id', 'row_id', 'filters', 'complete_cases', 'require_common', 'accounting'}, 'Unknown construction sample fields')
    if sample:
        require(isinstance(sample.get('id'), str) and sample['id'] and sample.get('row_id') in fields,
                'A declared sample requires id and an existing row_id column')
    require(type(sample.get('require_common', False)) is bool, 'require_common must be Boolean')
    row_id = sample.get('row_id')
    if row_id:
        require(not frame[row_id].isna().any() and not frame[row_id].eq('').any(), 'Sample IDs must be complete')
        ids = frame[row_id].map(str)
    else:
        ids = pd.Series(json_row_keys(frame, grain), index=frame.index, dtype=object)
    require(ids.is_unique, 'Sample IDs must be unique')
    accounting = sample.get('accounting')
    if accounting is not None:
        require(isinstance(accounting, dict) and 'entity' in accounting
                and set(accounting) <= {'entity', 'region', 'cluster', 'group', 'period'},
                'Sample accounting requires entity and supports region, cluster, group and period')
        for field in accounting.values():
            require(isinstance(field, str) and field in fields, 'Sample accounting requires existing columns')

    def account(step, removed):
        if accounting is None:
            return
        kept = frame.loc[selected]
        entered = step['rows_before']
        step.update(removed_ids=ids[removed].tolist(),
                    share_of_initial=len(kept) / len(frame) if len(frame) else None,
                    share_removed_of_entered=step['newly_excluded_rows'] / entered if entered else None)
        for role in ('entity', 'region', 'cluster'):
            if role in accounting:
                step['retained_' + role + '_count'] = int(kept[accounting[role]].replace('', pd.NA).nunique())
        if 'group' in accounting:
            step['retained_by_group'] = [
                {'group': None if pd.isna(group) or group == '' else str(group), 'rows': len(rows),
                 'entities': int(rows[accounting['entity']].replace('', pd.NA).nunique())}
                for group, rows in kept.groupby(accounting['group'], sort=False, dropna=False)
            ]
        if 'period' in accounting:
            periods = sorted(kept[accounting['period']].replace('', pd.NA).dropna().unique())
            step['retained_periods'] = [str(period) for period in periods]

    selected = pd.Series(True, index=frame.index)
    flow = [{'step': 'constructed', 'rows_before': len(frame), 'rows_after': len(frame),
             'newly_excluded_rows': 0, 'cumulative_excluded_rows': 0}]
    account(flow[0], ~selected)
    exclusions = []
    rules = sample.get('filters', [])
    require(isinstance(rules, list), 'sample.filters must be a list')
    complete = construction_columns(frame, sample.get('complete_cases', []), empty=True)
    rules = rules + [{'column': name, 'op': 'nonmissing', 'reason': 'complete_case:' + name} for name in complete]
    for index, rule in enumerate(rules, 1):
        keep = construction_mask(frame, rule)
        reason = rule.get('reason', 'filter:' + str(index))
        before = int(selected.sum())
        removed = selected & ~keep
        selected &= keep
        after = int(selected.sum())
        flow.append({'step': reason, 'rule': rule, 'rows_before': before, 'rows_after': after,
                     'newly_excluded_rows': before - after, 'cumulative_excluded_rows': len(frame) - after})
        account(flow[-1], removed)
        exclusions.append({'reason': reason, 'excluded_ids': ids[~keep].tolist()})
    return frame.loc[selected], {
        'id': sample.get('id', 'all_constructed_rows'), 'row_id': row_id, 'row_ids': ids[selected].tolist(),
        'policy': 'explicit', 'require_common': sample.get('require_common', False), 'flow': flow, 'exclusions': exclusions}


def panel_balance(rows, panel):
    """Judge balance against the declared calendar; without one, against the observed periods."""
    import numpy as np
    import pandas as pd
    entity, time = panel['entity'], panel['time']
    calendar = panel.get('calendar')
    if calendar is None:
        times = rows[time].unique().tolist()
        per_entity = rows.groupby(entity, sort=False)[time].nunique()
        balanced = bool(per_entity.eq(len(times)).all())
        require(not panel['balanced'] or balanced, 'Panel is missing declared entity-time cells')
        return {'entities': len(per_entity),
                'periods': [value if isinstance(value, (str, int, float, bool)) else str(value)
                            for value in sorted(times, key=str)], 'balanced': balanced}
    require(isinstance(calendar, dict) and set(calendar) == {'start', 'end', 'frequency'}
            and isinstance(calendar['frequency'], str), 'Panel calendar requires start, end and frequency')
    expected = pd.period_range(pd.Period(calendar_label(calendar['start']), freq=calendar['frequency']),
                               pd.Period(calendar_label(calendar['end']), freq=calendar['frequency']), freq=calendar['frequency'])
    require(len(expected) > 0, 'Panel calendar must end no earlier than it starts')
    observed, _ = calendar_ordinals(rows[time], calendar['frequency'])
    require(np.isin(observed, expected.asi8).all(), 'Panel has periods outside the declared calendar')
    per_entity = pd.Series(observed, index=rows.index).groupby(rows[entity], sort=False).nunique()
    balanced = bool(per_entity.eq(len(expected)).all())
    require(not panel['balanced'] or balanced, 'Panel is missing declared entity-time cells')
    return {'entities': len(per_entity), 'periods': [str(period) for period in expected], 'balanced': balanced}


def assemble(spec, root, directory, *, specification_sha256=None):
    """Construct the declared variables and sample, then validate their grain."""
    import pandas as pd
    root, directory = Path(root), Path(directory)
    design_fields = {'question', 'population', 'observation_unit', 'economic_model', 'mechanism', 'estimand', 'identification'}
    require(set(spec) <= {'base', 'joins', 'definitions', 'grain', 'panel', 'geography', 'rename', 'numeric', 'scale',
                          'transformations', 'sample', 'analyses', 'output_format', 'clusters', 'weights', 'sql'} | design_fields,
            'Unknown table construction fields')
    definitions = spec['definitions']
    definition_fields = {'unit', 'definition', 'version', 'source_fields', 'role', 'causal_role', 'timing', 'rationale', 'measurement', 'inputs'}
    require(isinstance(definitions, dict) and all(isinstance(value, dict) and set(value) <= definition_fields
            and all(isinstance(value.get(key), str) and value[key] for key in ('unit', 'definition', 'version'))
            for value in definitions.values()), 'Define every variable unit, meaning and version')
    require(('base' in spec) != ('sql' in spec), 'Assembly requires exactly one of base or sql')
    if 'sql' in spec:
        rows, provenance, execution = sql_frame(root, spec['sql'])
        column_sources = {name: list(provenance) for name in rows.columns}
        transformations = [execution]
    else:
        rows = load_frame(root, spec['base'])
        provenance = [spec['base']]
        column_sources = {name: [{**spec['base'], 'field': name}] for name in rows.columns}
        transformations = []
    fields = list(rows.columns)
    for join in spec.get('joins', []):
        require(set(join) == {'table', 'left', 'right', 'columns', 'cardinality', 'unmatched'}, 'Join must declare keys, fields, cardinality and unmatched treatment')
        left, right, columns = join['left'], join['right'], join['columns']
        require(isinstance(left, list) and left and len(left) == len(right) and set(left) <= set(fields), 'Join columns differ from source tables')
        require(not set(columns) & set(fields) and join['cardinality'] in ('one_to_one', 'many_to_one') and join['unmatched'] in ('error', 'keep'), 'Join cardinality or output columns invalid')
        extra = load_frame(root, join['table'], columns=list(dict.fromkeys(right + columns)))
        require(not extra[right].isna().any().any() and not extra[right].eq('').any().any()
                and not extra.duplicated(right).any(), 'Right join keys must be complete and unique')
        require(not rows[left].isna().any().any() and not rows[left].eq('').any().any(), 'Left join keys must be complete')
        if join['cardinality'] == 'one_to_one':
            require(not rows.duplicated(left).any(), 'One-to-one left keys must be unique')
        left_index = pd.MultiIndex.from_frame(rows[left])
        right_index = pd.MultiIndex.from_frame(extra[right])
        unmatched = ~left_index.isin(right_index)
        require(join['unmatched'] == 'keep' or not unmatched.any(),
                'Unmatched join keys: ' + str(left_index[unmatched].tolist()[:10]))
        extra.index = right_index
        attached = extra[columns].reindex(left_index)
        attached.index = rows.index
        rows = pd.concat([rows, attached], axis=1)
        fields += columns
        provenance.append(join['table'])
        for name in columns:
            column_sources[name] = [{**join['table'], 'field': name}]
        transformations.append({'operation': {'op': 'join', **join}, 'rows_before': len(rows), 'rows_after': len(rows),
                                'input_columns': left + right, 'output_columns': columns,
                                'source_dependencies': list(provenance), 'reference_clock': None,
                                'unmatched_rows': int(unmatched.sum()),
                                'units': {name: definitions.get(spec.get('rename', {}).get(name, name), {}).get('unit') for name in columns}})
    rename = spec.get('rename', {})
    require(set(rename) <= set(fields) and all(isinstance(k, str) and k for k in rename.values()), 'Rename requires existing fields and nonempty names')
    fields = [rename.get(k, k) for k in fields]
    require(len(set(fields)) == len(fields), 'Renaming creates duplicate columns')
    if rename:
        rows = rows.rename(columns=rename)
    column_sources = {rename.get(name, name): value for name, value in column_sources.items()}
    if rename:
        transformations.append({'operation': {'op': 'rename', 'columns': rename}, 'rows_before': len(rows), 'rows_after': len(rows),
                                'input_columns': list(rename), 'output_columns': list(rename.values()), 'reference_clock': None,
                                'units': {name: definitions.get(name, {}).get('unit') for name in rename.values()},
                                'source_dependencies': list(provenance)})
    for name in spec.get('numeric', []):
        require(name in fields, 'Numeric column is absent')
        rows[name] = rows[name].map(lambda value: None if pd.isna(value) else numeric(value))
        transformations.append({'operation': {'op': 'numeric', 'column': name}, 'rows_before': len(rows), 'rows_after': len(rows),
                                'input_columns': [name], 'output_columns': [name], 'reference_clock': None,
                                'units': {name: definitions.get(name, {}).get('unit')}, 'source_dependencies': column_sources[name]})
    for name, factor in spec.get('scale', {}).items():
        require(name in fields and type(factor) in (int, float) and math.isfinite(factor), 'Scaling requires a column and finite factor')
        values = rows[name].map(lambda value: None if pd.isna(value) else numeric(value))
        rows[name] = values * factor
        require(rows[name].dropna().map(math.isfinite).all(), 'Scale produced a nonfinite value: ' + name)
        transformations.append({'operation': {'op': 'scale', 'column': name, 'factor': factor}, 'rows_before': len(rows), 'rows_after': len(rows),
                                'input_columns': [name], 'output_columns': [name], 'reference_clock': None,
                                'units': {name: definitions.get(name, {}).get('unit')}, 'source_dependencies': column_sources[name]})
    if spec.get('transformations'):
        fields, rows, executed, known_fields = transform_table(fields, rows, spec['transformations'], definitions, column_sources)
        transformations.extend(executed)
    else:
        known_fields = set(fields)
        rows = pd.DataFrame(rows, columns=fields)
    require(set(fields) <= set(definitions) <= known_fields, 'Define every output column; extra definitions must belong to constructed intermediate columns')
    if 'clusters' in spec:
        require(isinstance(spec['clusters'], list) and set(spec['clusters']) <= set(fields),
                'clusters must name final-table columns')
    if 'weights' in spec:
        weights = spec['weights']
        require(isinstance(weights, dict) and (weights.get('kind') == 'none' or weights.get('column') in fields),
                'weights must declare kind none or an existing column with its adopted meaning')
    grain = spec['grain']
    require(isinstance(grain, list) and grain and set(grain) <= set(fields), 'Declare the generated observation grain')
    require(not rows[grain].isna().any().any() and not rows[grain].eq('').any().any()
            and not rows.duplicated(grain).any(), 'Generated observation grain must be complete and unique')
    rows, sample = construction_sample(fields, rows, spec.get('sample', {}), grain)
    variable_design = None
    if spec.get('analyses'):
        require(design_fields <= set(spec), 'Prepared analyses require all seven adopted research design fields')
    if (design_fields - {'observation_unit'}) & set(spec):
        paths = [parent / name for parent in Path(__file__).resolve().parents
                 for name in ('skills/econ-design/scripts/research_design.py',
                              '.agents/skills/econ-design/scripts/research_design.py', 'research_design.py')]
        path = next((candidate for candidate in paths if candidate.is_file()), None)
        require(path is not None, 'Include the registered research design helper')
        module_spec = importlib.util.spec_from_file_location('assembly_research_design', path)
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
        variable_design = module.variable_design(spec)
        for analysis in variable_design['analyses']:
            for name, columns in analysis['fields'].items():
                require(set(columns) <= set(fields), 'Analysis ' + analysis['id'] + ' uses a removed intermediate column in ' + name)
    if 'analyses' in spec:
        require(isinstance(spec['analyses'], list), 'analyses must be a list')
    panel_result = None
    if spec.get('panel'):
        panel = spec['panel']
        require(set(panel) in ({'entity', 'time', 'balanced'}, {'entity', 'time', 'balanced', 'calendar'}) and type(panel['balanced']) is bool and {panel['entity'], panel['time']} <= set(grain), 'Panel requires entity/time grain and balanced flag')
        require(not rows.duplicated([panel['entity'],panel['time']]).any(), 'Panel entity-time keys must be unique')
        panel_result = panel_balance(rows, panel)
    geo_result = None
    if spec.get('geography'):
        geo = spec['geography']
        require(set(geo) == {'path', 'sha256', 'data_key', 'feature_key'}, 'Geography requires hashed GeoJSON and matching key fields')
        require(geo['data_key'] in fields, 'Geography data key is absent')
        raw = (root / geo['path']).read_bytes()
        require(digest(raw) == geo['sha256'], 'GeoJSON input hash differs')
        payload = json.loads(raw)
        require(payload.get('type') == 'FeatureCollection' and isinstance(payload.get('features'), list), 'Use a GeoJSON FeatureCollection')
        geometry = {}
        for feature in payload['features']:
            require(isinstance(feature,dict) and feature.get('type') == 'Feature' and isinstance(feature.get('properties'),dict) and geo['feature_key'] in feature['properties'], 'GeoJSON feature key is absent')
            key = str(feature['properties'][geo['feature_key']])
            require(key not in geometry, 'GeoJSON requires unique feature keys')
            validate_geometry(feature['geometry'])
            geometry[key] = feature
        require(rows[geo['data_key']].astype(str).isin(geometry).all(), 'Geographical data keys lack geometry')
        selected = sorted(rows[geo['data_key']].astype(str).unique())
        geo_path = directory / 'geography.geojson'
        write_json(geo_path, {'type': 'FeatureCollection', 'features': [geometry[key] for key in selected]})
        geo_result = {'path': geo_path.name, 'sha256': digest(geo_path.read_bytes()), 'features': len(selected), 'join': geo}
        provenance.append({'path': geo['path'], 'sha256': geo['sha256']})
    output_format = spec.get('output_format', 'csv')
    require(output_format in ('csv', 'parquet', 'arrow'), 'output_format must be csv, parquet or arrow')
    table = write_frame(directory / ('analysis.' + output_format), fields, rows)
    record = {'specification': spec, 'inputs': provenance, 'table': table, 'definitions': {name: definitions[name] for name in fields},
              'grain': grain, 'panel': panel_result, 'geography': geo_result, 'sample': sample, 'transformations': transformations,
              'variable_design': {key: value for key, value in (variable_design or {}).items() if key not in design_fields},
              'producer_sha256': digest(Path(__file__).read_bytes())}
    for name in ('observation_unit', 'clusters', 'weights'):
        if name in spec:
            record[name] = spec[name]
    if specification_sha256 is not None:
        record['specification_sha256'] = specification_sha256
    write_json(directory / 'data-record.json', record)
    write_analysis_inputs(record, directory, rows)
    return record


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.tables = []
        self.current = []
        self.row = None
        self.cell = None
        self.span = None
        self.caption = None
        self.caption_parts = None

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.depth += 1
            if self.depth == 1:
                self.current, self.caption = [], None
        elif self.depth == 1 and tag == 'caption':
            self.caption_parts = []
        elif self.depth == 1 and tag == 'tr':
            self.row = []
        elif self.depth == 1 and self.row is not None and tag in ('td', 'th'):
            self.cell = []
            self.span = dict(attrs)

    def handle_data(self, data):
        if self.depth == 1 and self.cell is not None:
            self.cell.append(data)
        if self.depth == 1 and self.caption_parts is not None:
            self.caption_parts.append(data)

    def handle_endtag(self, tag):
        if self.depth == 1 and tag == 'caption' and self.caption_parts is not None:
            self.caption = ' '.join(''.join(self.caption_parts).split())
            self.caption_parts = None
        elif self.depth == 1 and tag in ('td', 'th') and self.cell is not None:
            self.row.append((' '.join(''.join(self.cell).split()), self.span))
            self.cell = None
        elif self.depth == 1 and tag == 'tr' and self.row is not None:
            if self.row:
                self.current.append(self.row)
            self.row = None
        elif tag == 'table' and self.depth:
            if self.depth == 1:
                self.tables.append((self.caption, self.current))
            self.depth -= 1


def html_table(cells, header_rows):
    require(type(header_rows) is int and 0 < header_rows < len(cells), 'HTML table needs heading and data rows')
    grid = [{} for _ in cells]
    for index, entries in enumerate(cells):
        column = 0
        for text, attrs in entries:
            while column in grid[index]:
                column += 1
            height, width = (int(attrs.get(name, '1')) for name in ('rowspan', 'colspan'))
            require(0 < height <= len(grid) - index and 0 < width <= 1000, 'Invalid HTML cell span')
            for row in grid[index:index + height]:
                for destination in range(column, column + width):
                    require(destination not in row, 'Overlapping HTML cell spans')
                    row[destination] = text
            column += width
    positions = list(range(len(grid[0])))
    require(all(sorted(row) == positions for row in grid), 'HTML table must be rectangular')
    header = [' / '.join(dict.fromkeys(row[column] for row in grid[:header_rows] if row[column]))
              for column in positions]
    require(header and len(set(header)) == len(header) and all(header), 'HTML table requires distinct nonempty headers')
    return header, [{name: row[column] for column, name in enumerate(header)} for row in grid[header_rows:]]


def extract_table(spec, root, directory):
    """Extract an explicitly located HTML table or exact PDF row."""
    ref = spec['source']; path = Path(root)/ref['path']; raw = path.read_bytes()
    require(digest(raw)==ref['sha256'], 'Document input hash differs')
    unit = spec['unit']; definition = spec['definition']
    require(isinstance(unit,str) and unit and isinstance(definition,str) and definition, 'Document unit and definition required')
    if spec['format']=='html':
        parser = _TableParser(); parser.feed(raw.decode('utf-8-sig'))
        require(('table_index' in spec) != ('caption' in spec), 'Select HTML by table_index or caption')
        if 'caption' in spec:
            candidates = [index for index, (caption, _) in enumerate(parser.tables) if caption == spec['caption']]
            require(len(candidates) == 1, 'HTML caption must select one table')
            index = candidates[0]
        else:
            index = int(spec['table_index'])
            require(0 <= index < len(parser.tables), 'HTML table index is absent')
        caption, cells = parser.tables[index]
        fields, rows = html_table(cells, spec.get('header_rows', 1))
        require(spec.get('expected_columns', fields) == fields, 'HTML columns differ from the adopted headings')
        if spec.get('row_regex'):
            rx = re.compile(spec['row_regex'])
            rows = [row for row in rows if rx.search(' | '.join(row.values()))]
        location = {'table_index': index}
        if caption:
            location['caption'] = caption
        engine = 'Python html.parser'
    elif spec['format']=='pdf':
        page = int(spec['page'])
        require(page>=1, 'PDF page is one-based')
        completed = subprocess.run(['pdftotext','-layout','-f',str(page),'-l',str(page),str(path),'-'],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        lines = completed.stdout.decode('utf-8').splitlines()
        matches = [(i+1,line,re.fullmatch(spec['row_regex'],line)) for i,line in enumerate(lines)]
        matches = [(i,line,m) for i,line,m in matches if m is not None and line == spec['exact_line']]
        require(len(matches)==1 and matches[0][2].groupdict(), 'PDF declared page, exact line and named row captures must select exactly one row')
        line_number, line, match = matches[0]; rows = [match.groupdict()]; fields = list(rows[0]); location = {'page':page,'line_number':line_number,'exact_line':line}
        version = subprocess.run(['pdftotext','-v'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,check=True).stdout.splitlines()[0]
        engine = {'name':'pdftotext','version':version,'executable':shutil.which('pdftotext')}
    else: raise ValueError('format must be html or pdf')
    require(bool(rows), 'Table selection returned no rows')
    for column in spec.get('numeric',[]):
        require(column in fields, 'Numeric extraction column is absent')
        for row in rows: row[column] = numeric(row[column])
    table = write_csv(Path(directory)/'observations.csv',fields,rows)
    result = {'source':ref,'format':spec['format'],'location':location,'engine':engine,'unit':unit,'definition':definition,
        'specification':spec,'table':table,'producer_sha256':digest(Path(__file__).read_bytes())}
    write_json(Path(directory)/'data-record.json',result)
    return result


def catalog(spec, directory):
    provider, query = spec['provider'], spec['query']
    limit = int(spec.get('limit',20))
    require(isinstance(query,str) and query.strip() and 1 <= limit <= 100, 'Catalog query and limit 1–100 required')
    if provider == 'imf':
        url='https://www.imf.org/external/datamapper/api/v1/indicators'
        payload,response=sources.get_json(url,Path(directory)/'original','imf-indicators.json')
        entries=payload['indicators']
    elif provider == 'census':
        release, metadata_response = census_acs_metadata(spec.get('year', 'latest'), directory)
        payload,response=sources.get_json(release['variables_url'],Path(directory)/'original','census-variables.json')
        entries=payload['variables']
    else: raise ValueError('catalog supports imf and census; World Bank uses research_sources indicators')
    words=query.casefold().split()
    matches=[]
    for name,data in entries.items():
        text=(name+' '+str(data.get('label',''))+' '+str(data.get('description',''))+' '+str(data.get('concept',''))).casefold()
        if all(word in text for word in words): matches.append({'id':name,'metadata':data})
    conditions = 'https://www.imf.org/external/terms.htm' if provider == 'imf' else 'https://www.census.gov/about/policies/open-gov/open-data.html'
    result={'provider':provider,'query':query,'conditions':conditions,'matching_total':len(matches),'returned':min(limit,len(matches)),
        'entries':matches[:limit],'response':response,'producer_sha256':digest(Path(__file__).read_bytes())}
    if provider == 'census':
        result.update(specification=spec, definition=release, responses=[metadata_response, response])
    write_json(Path(directory)/'catalog.json',result)
    return result


def dataset_mentions(spec, root, directory):
    """Locate adopted dataset-name patterns in a selected paper's original PDF pages."""
    ref=spec['source']; path=Path(root)/ref['path']; raw=path.read_bytes()
    require(digest(raw)==ref['sha256'], 'Paper input hash differs')
    first,last=int(spec['first_page']),int(spec['last_page'])
    require(1<=first<=last and last-first<=50, 'Select at most 51 ordered PDF pages')
    patterns=spec['datasets']
    require(isinstance(patterns,list) and patterns and all(set(x)=={'id','regex'} and x['id'] and x['regex'] for x in patterns), 'Adopt dataset IDs and search expressions')
    require(len({x['id'] for x in patterns})==len(patterns), 'Dataset IDs must be unique')
    completed=subprocess.run(['pdftotext','-layout','-f',str(first),'-l',str(last),str(path),'-'],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    pages=completed.stdout.decode('utf-8').split('\f')
    matches=[]
    for page_index,page in enumerate(pages):
        if page_index>last-first: break
        normalized=' '.join(page.split())
        for entry in patterns:
            for match in re.finditer(entry['regex'],normalized,flags=re.IGNORECASE):
                left=max(0,match.start()-150); right=min(len(normalized),match.end()+150)
                matches.append({'dataset_id':entry['id'],'page':first+page_index,'matched_text':match.group(),
                    'normalized_start':match.start(),'normalized_end':match.end(),'context':normalized[left:right],
                    'normalized_page_sha256':digest(normalized.encode())})
    require(bool(matches), 'No adopted dataset pattern appears on the selected pages')
    version=subprocess.run(['pdftotext','-v'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,check=True).stdout.splitlines()[0]
    result={'source':ref,'paper':spec['paper'],'pages':[first,last],'patterns':patterns,'matches':matches,
        'meaning':'dataset-name mentions in selected source pages; inspect context for actual use',
        'engine':version,'producer_sha256':digest(Path(__file__).read_bytes())}
    write_json(Path(directory)/'dataset-mentions.json',result)
    return result


DESCRIBE_R = R_READ_TABLE + r'''
args <- commandArgs(trailingOnly=TRUE)
suppressPackageStartupMessages(library(jsonlite))
suppressPackageStartupMessages(library(modelsummary))
suppressPackageStartupMessages(library(ggplot2))
job <- fromJSON(args[1], simplifyVector=TRUE)
weighted <- job$weights$kind != "none"
source <- ers_read_table(job$data_path,
    text_columns=if (tolower(tools::file_ext(job$data_path)) == "csv") TRUE else character(),
    columns=job$columns)
match_labels <- function(values, labels) {
    if (is.double(values) && !inherits(values, c("integer64", "Date", "POSIXt"))) {
        match(values, suppressWarnings(as.numeric(labels)))
    } else match(as.character(values), labels)
}
source_ids <- source[[job$row_id]]
selected <- if (is.double(source_ids) && !inherits(source_ids, c("integer64", "Date", "POSIXt"))) {
    match(suppressWarnings(as.numeric(job$row_ids)), source_ids)
} else match(job$row_ids, as.character(source_ids))
rm(source_ids)
if (anyNA(selected)) stop("Descriptive sample identities differ from the canonical table")
numeric_values <- function(x) {
    if (is.numeric(x)) return(as.numeric(x))
    x <- as.character(x)
    x[x %in% c("", ".", "NA", ":")] <- NA_character_
    as.numeric(x)
}
prepare_rows <- function(raw) {
    group <- if (is.null(job$group_column)) rep("全体", nrow(raw)) else job$groups[match_labels(raw[[job$group_column]], job$groups)]
    group[is.na(group) | group == ""] <- "（群欠損）"
    result <- data.frame(group=group,
        period=if (is.null(job$period_column)) rep(job$periods[[1]], nrow(raw)) else job$periods[match_labels(raw[[job$period_column]], job$periods)],
        weight=if (weighted) numeric_values(raw[[job$weights$column]]) else rep(1, nrow(raw)),
        stringsAsFactors=FALSE)
    if (!is.null(job$entity_column)) result$entity <- as.character(raw[[job$entity_column]])
    for (key in names(job$design_columns)) {
        value <- raw[[job$design_columns[[key]]]]
        result[[key]] <- if (startsWith(key, "fpc")) numeric_values(value) else as.character(value)
    }
    for (i in seq_len(nrow(job$variables))) {
        variable <- job$variables[i, ]
        value <- numeric_values(raw[[variable$name]])
        if (!is.null(variable$status) && !is.na(variable$status)) {
            value[is.na(match_labels(raw[[variable$status]], unlist(variable$observed_statuses)))] <- NA_real_
        }
        result[[variable$key]] <- value
    }
    result
}
d <- prepare_rows(source[selected, , drop=FALSE])
survey_source <- NULL
if (!is.null(job$balance) && job$balance$inference$method == "survey") {
    survey_source <- prepare_rows(source)
    survey_source$in_domain <- !is.na(match_labels(source[[job$row_id]], job$row_ids))
    survey_source <- survey_source[!is.na(survey_source$weight) & survey_source$weight > 0, , drop=FALSE]
    for (key in job$variables$key) survey_source[[key]][!survey_source$in_domain] <- NA_real_
}
rm(source)
if (weighted && !requireNamespace("Hmisc", quietly=TRUE)) stop("Weighted summaries require Hmisc")
qprobs <- as.numeric(job$quantiles$probabilities)
qnames <- paste0("q", gsub("[.]", "p", format(qprobs * 100, scientific=FALSE, trim=TRUE, digits=15)))
groups <- as.character(job$groups)
summary_rows <- list()
trends <- list()
distributions <- list()
balance_rows <- list()
summarize <- function(x, w) {
    usable <- !is.na(x) & !is.na(w) & w > 0
    x <- x[usable]; w <- w[usable]
    if (!length(x)) return(as.list(setNames(c(rep(NA_real_, 5 + length(qprobs)), 0), c("mean", "sd", "median", qnames, "min", "max", "n"))))
    e <- new.env(parent=environment())
    e$Mean <- if (weighted) function(x) stats::weighted.mean(x, w) else base::mean
    e$SD <- if (weighted) function(x) sqrt(Hmisc::wtd.var(x, w, normwt=job$weights$normalization == "sum_to_n", method=job$weights$variance)) else stats::sd
    quantile_at <- function(p) {
        force(p)
        if (weighted) function(x) as.numeric(Hmisc::wtd.quantile(x, w, probs=p, normwt=job$weights$normalization == "sum_to_n", type=job$quantiles$method))
        else function(x) as.numeric(stats::quantile(x, probs=p, type=job$quantiles$type, names=FALSE))
    }
    e$Median <- quantile_at(0.5)
    e$Min <- base::min
    e$Max <- base::max
    e$N <- length
    for (j in seq_along(qprobs)) e[[qnames[j]]] <- quantile_at(qprobs[j])
    formula <- stats::reformulate(c("Mean", "SD", "Median", qnames, "Min", "Max", "N"), response="value", env=e)
    tab <- modelsummary::datasummary(formula, data=data.frame(value=x), output="data.frame",
                                    fmt=function(x) if (is.numeric(x)) sprintf("%.17g", x) else x)
    values <- lapply(tab[1, -1, drop=FALSE], function(value) as.numeric(value[[1]]))
    names(values) <- c("mean", "sd", "median", qnames, "min", "max", "n")
    values
}
if (anyNA(d$period)) stop("Descriptive sample has rows outside the adopted periods")
entity_code <- if (isTRUE(job$has_entity)) match(d$entity, unique(d$entity))
weight_all <- as.numeric(d$weight)
display_groups <- if (isTRUE(job$grouped)) c(NA_character_, groups) else NA_character_
group_index <- lapply(display_groups, function(group) if (is.na(group)) seq_len(nrow(d)) else which(d$group == group))
cell_index <- lapply(group_index, function(index) lapply(job$periods, function(period) index[d$period[index] == period]))
counts <- function(x, w, index) {
    usable <- !is.na(x) & !is.na(w) & w > 0
    list(n_observations=length(x), n_entities=if (isTRUE(job$has_entity)) length(unique(entity_code[index][usable])) else NA_integer_,
         n_observed=sum(!is.na(x)), n_missing=sum(is.na(x)), n_zero=sum(x == 0, na.rm=TRUE),
         n_missing_weight=sum(is.na(w)), n_zero_weight=sum(w == 0, na.rm=TRUE),
         weight_sum=sum(w[usable]), frequency_n=if (job$weights$kind == "frequency") sum(w[usable]) else NA_real_)
}
balance_inference <- function(xall, variable_key) {
    b <- job$balance
    valid <- !is.na(xall) & !is.na(d$weight) & d$weight > 0 & d$group %in% c(b$control, b$treated)
    bd <- d[valid, , drop=FALSE]
    bd$value <- xall[valid]
    bd$treated <- as.numeric(bd$group == b$treated)
    control <- summarize(bd$value[bd$treated == 0], bd$weight[bd$treated == 0])
    treated <- summarize(bd$value[bd$treated == 1], bd$weight[bd$treated == 1])
    difference <- treated$mean - control$mean
    scale <- if (b$smd$denominator == "control_sd") control$sd else sqrt((treated$sd^2 + control$sd^2) / 2)
    out <- list(control=b$control, treated=b$treated, mean_control=control$mean, mean_treated=treated$mean,
                mean_difference=difference, difference=difference, standard_error=NA_real_, statistic=NA_real_, df=NA_real_, p_value=NA_real_,
                conf_low=NA_real_, conf_high=NA_real_, smd=if (is.finite(scale) && scale > 0) difference / scale else NA_real_,
                smd_scale=scale, n_control=control$n, n_treated=treated$n,
                weight_sum_control=sum(bd$weight[bd$treated == 0]), weight_sum_treated=sum(bd$weight[bd$treated == 1]),
                inference_n=NA_real_, inference_method=b$inference$method)
    method <- b$inference$method
    if (method == "none") return(out)
    level <- b$inference$confidence_level
    if (method == "welch") {
        if (job$weights$kind == "frequency") bd <- bd[rep(seq_len(nrow(bd)), bd$weight), , drop=FALSE]
        fit <- stats::t.test(bd$value[bd$treated == 1], bd$value[bd$treated == 0], conf.level=level)
        out$difference <- unname(diff(rev(fit$estimate)))
        out$standard_error <- unname(fit$stderr)
        out$statistic <- unname(fit$statistic)
        out$df <- unname(fit$parameter)
        out$p_value <- fit$p.value
        out$conf_low <- fit$conf.int[1]
        out$conf_high <- fit$conf.int[2]
        out$inference_n <- nrow(bd)
    } else if (method == "estimatr") {
        if (!requireNamespace("estimatr", quietly=TRUE)) stop("Declared mean-difference inference requires estimatr")
        args <- list(formula=value ~ treated, data=bd, condition1=0, condition2=1, alpha=1-level)
        if (!is.null(b$inference$clusters)) args$clusters <- bd$clusters
        if (!is.null(b$inference$blocks)) args$blocks <- bd$blocks
        fit <- do.call(estimatr::difference_in_means, args)
        out$difference <- unname(fit$coefficients)
        out$standard_error <- unname(fit$std.error)
        out$statistic <- unname(fit$statistic)
        out$df <- unname(fit$df)
        out$p_value <- unname(fit$p.value)
        out$conf_low <- unname(fit$conf.low)
        out$conf_high <- unname(fit$conf.high)
        out$inference_n <- unname(fit$nobs)
        out$inference_design <- fit$design
    } else {
        if (method == "survey") {
            if (!requireNamespace("survey", quietly=TRUE)) stop("Probability-weight inference requires survey")
            survey_data <- survey_source
            survey_data$value <- as.numeric(survey_data[[variable_key]])
            survey_data$treated <- as.numeric(survey_data$group == b$treated)
            args <- list(ids=if (length(b$inference$ids)) stats::reformulate(paste0("ids", seq_along(b$inference$ids))) else ~1,
                         weights=~weight, data=survey_data, nest=b$inference$nest)
            for (field in c("strata", "fpc")) if (length(b$inference[[field]])) args[[field]] <- stats::reformulate(paste0(field, seq_along(b$inference[[field]])))
            design <- do.call(survey::svydesign, args)
            design <- subset(design, in_domain & group %in% c(b$control, b$treated) & !is.na(value))
            fit <- survey::svyglm(value ~ treated, design=design, family=stats::gaussian())
            info <- summary(fit)
            interval <- stats::confint(fit, parm="treated", level=level, method="Wald")
        } else {
            fit <- stats::lm(value ~ treated, data=bd, weights=weight)
            info <- summary(fit)
            interval <- stats::confint(fit, parm="treated", level=level)
        }
        out$difference <- unname(stats::coef(fit)["treated"])
        out$standard_error <- unname(info$coefficients["treated", 2])
        out$statistic <- unname(info$coefficients["treated", 3])
        out$df <- fit$df.residual
        out$p_value <- unname(info$coefficients["treated", 4])
        out$conf_low <- unname(interval[1])
        out$conf_high <- unname(interval[2])
        out$inference_n <- stats::nobs(fit)
    }
    out
}
for (i in seq_len(nrow(job$variables))) {
    variable <- job$variables[i, ]
    xall <- as.numeric(d[[variable$key]])
    if (!is.null(job$balance)) balance_rows[[length(balance_rows) + 1]] <- c(list(variable=variable$name, unit=variable$unit), balance_inference(xall, variable$key))
    trend_rows <- list()
    plot_rows <- list(histogram=list(), density=list(), ecdf=list(), box=list())
    for (g in seq_along(display_groups)) {
        group <- display_groups[g]
        index <- group_index[[g]]
        group_label <- if (is.na(group)) "全体" else group
        group_role <- if (is.na(group)) "full" else if (!is.null(job$balance) && group == job$balance$treated) "treated" else if (!is.null(job$balance) && group == job$balance$control) "control" else "group"
        x <- xall[index]; w <- weight_all[index]
        stats <- summarize(x, w)
        row <- c(list(variable=variable$name, group=group_label, group_role=group_role), stats, counts(x, w, index), list(unit=variable$unit))
        summary_rows[[length(summary_rows) + 1]] <- row
        for (j in seq_along(job$periods)) {
            period <- job$periods[[j]]
            period_index <- cell_index[[g]][[j]]
            period_stats <- summarize(xall[period_index], weight_all[period_index])
            trend_rows[[length(trend_rows) + 1]] <- c(list(variable=variable$name, group=group_label, group_role=group_role, period=period),
                period_stats, counts(xall[period_index], weight_all[period_index], period_index), list(unit=variable$unit))
        }
        usable <- !is.na(x) & !is.na(w) & w > 0
        x <- x[usable]; w <- w[usable]
        if (!length(x)) next
        pd <- data.frame(value=x, weight=w)
        options <- job$distributions[[variable$name]]
        if (is.null(options)) next
        save_layer <- function(layer, type, unit) {
            for (j in seq_len(nrow(layer))) {
                one <- as.list(layer[j, , drop=FALSE])
                plot_rows[[type]][[length(plot_rows[[type]]) + 1]] <<- c(list(variable=variable$name, group=group_label, group_role=group_role), one, list(n=length(x), weight_sum=sum(w), unit=unit))
            }
        }
        if (!is.null(options$histogram)) {
            h <- options$histogram
            if (min(x) < min(h$breaks) || max(x) > max(h$breaks)) stop("Histogram breaks must cover the selected values")
            p <- ggplot(pd, aes(x=value, weight=weight)) + geom_histogram(breaks=h$breaks, closed=h$closed)
            layer <- ggplot2::layer_data(p)
            layer <- data.frame(bin_mid=layer$x, bin_low=layer$xmin, bin_high=layer$xmax, count=layer$count, density=layer$density)
            save_layer(layer, "histogram", if (weighted) "weight" else "observations")
        }
        if (!is.null(options$density) && length(x) >= 2) {
            de <- options$density
            p <- ggplot(pd, aes(x=value, weight=weight)) + geom_density(bw=de$bw, adjust=de$adjust, n=de$n, kernel="gaussian")
            layer <- ggplot2::layer_data(p)
            save_layer(data.frame(x=layer$x, value=layer$density), "density", paste0("1/(", variable$unit, ")"))
        }
        if (!is.null(options$ecdf)) {
            if (weighted) {
                ec <- Hmisc::wtd.Ecdf(x, w, normwt=FALSE, type="i/n")
                layer <- data.frame(x=ec$x, value=ec$ecdf)
            } else {
                p <- ggplot(pd, aes(x=value)) + stat_ecdf(pad=FALSE)
                built <- ggplot2::layer_data(p)
                layer <- data.frame(x=built$x, value=built$y)
            }
            layer <- layer[order(layer$x), , drop=FALSE]
            save_layer(layer, "ecdf", "share")
        }
        if (!is.null(options$box)) {
            if (weighted && !requireNamespace("quantreg", quietly=TRUE)) stop("Weighted ggplot2 box plots require quantreg")
            mapping <- if (weighted) aes(x=factor(1), y=value, weight=weight) else aes(x=factor(1), y=value)
            p <- ggplot(pd, mapping) + geom_boxplot(coef=options$box$coef, outlier.shape=NA)
            built <- ggplot2::layer_data(p)
            layer <- data.frame(ymin=built$ymin, lower=built$lower, middle=built$middle,
                                upper=built$upper, ymax=built$ymax,
                                n_outliers=vapply(built$outliers, length, integer(1)))
            save_layer(layer, "box", variable$unit)
        }
    }
    trends[[variable$name]] <- trend_rows
    distributions[[variable$name]] <- plot_rows
}
packages <- c("modelsummary", "ggplot2", "jsonlite", if (weighted) "Hmisc")
if (tolower(tools::file_ext(job$data_path)) != "csv") packages <- c(packages, "arrow")
if (!is.null(job$balance) && job$balance$inference$method %in% c("estimatr", "survey")) packages <- c(packages, job$balance$inference$method)
if (weighted && any(vapply(job$distributions, function(x) !is.null(x$box), logical(1)))) packages <- c(packages, "quantreg")
versions <- setNames(lapply(packages, function(p) as.character(packageVersion(p))), packages)
write_json(list(rows=summary_rows, balance=balance_rows, trends=trends, distributions=distributions,
                engine=list(R=R.version.string, packages=versions)), args[2], auto_unbox=TRUE, digits=NA, na="null", dataframe="rows", pretty=TRUE)
'''


def bind_data_record(spec, root):
    """Retrieve one saved construction contract before its existing consumer runs."""
    reference = spec['data_record']
    require(isinstance(reference, dict) and set(reference) == {'path', 'sha256'},
            'data_record requires its path and sha256')
    root = Path(root).resolve()
    path = (root / reference['path']).resolve()
    raw = path.read_bytes()
    require(digest(raw) == reference['sha256'], 'Data construction record hash differs')
    record = sources.read_record(path, raw)
    require(isinstance(record.get('sample'), dict) and record['sample'].get('row_id'),
            'data_record consumers require an explicit sample.row_id in the assembly specification')
    table = record['table']
    data_path = Path(table['path'])
    data_path = (data_path if data_path.is_absolute() else path.parent / data_path).resolve()
    with data_path.open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == table['sha256'],
                'Constructed analysis table hash differs')
    clean = {key: value for key, value in spec.items() if key != 'data_record'}
    if 'data' in clean:
        supplied = clean['data']['path'] if isinstance(clean['data'], dict) else clean['data']
        require((root / supplied).resolve() == data_path, 'Analysis data differs from the construction record')
        if isinstance(clean['data'], dict):
            require(clean['data'].get('sha256') == table['sha256'], 'Analysis data hash differs from the construction record')
    clean['data'] = str(data_path)
    construction = {'record': {'path': str(path), 'sha256': reference['sha256']},
                    'table': dict(table),
                    'grain': record['grain']}
    for key in ('sample', 'sample_flow', 'transformations', 'design', 'variable_design',
                'parent_record', 'analysis_id', 'analysis_specification', 'observation_unit', 'clusters', 'weights'):
        if key in record:
            construction[key] = record[key]
    adopted = {**record.get('specification', {}), **record.get('analysis_specification', {})}
    for key in ('question', 'population', 'observation_unit', 'economic_model', 'mechanism', 'estimand', 'identification'):
        if key in adopted:
            construction[key] = adopted[key]
    return clean, record, construction


def attach_data_record(result, record, construction):
    """Preserve construction definitions beside the official fitted sample."""
    result['variables'] = record['definitions']
    result['data_construction'] = construction
    sample = record.get('sample') or {}
    fitted = result.get('sample') or {}
    expected = sample.get('row_ids')
    actual = fitted.get('included_ids', fitted.get('row_ids'))
    if expected is not None and actual is not None and fitted.get('included_ids_available', True):
        expected, actual = [str(value) for value in expected], [str(value) for value in actual]
        require(len(actual) == len(set(actual)) and set(actual) <= set(expected),
                'Official fitted identities differ from the constructed sample')
        actual_set = set(actual)
        same_membership = actual_set == set(expected)
        require(not sample.get('require_common', False) or same_membership,
                'The official estimator changed the required common sample')
        construction['fitted_sample'] = {'observations': len(actual),
            'shared_observations': len(expected), 'same_membership': same_membership,
            'additional_excluded_ids': [value for value in expected if value not in actual_set]}
    else:
        require(not sample.get('require_common', False),
                'A required common sample needs official fitted row identities')
        construction['fitted_sample'] = {'included_ids_available': False,
            'observations': fitted.get('observations', result.get('observations'))}
    return result


def execute_with_data_record(operation, spec, spec_path):
    """Register the shared input, call the existing estimator, and attach its definitions."""
    clean, record, construction = bind_data_record(spec, Path(spec_path).resolve().parent)
    analyses = record.get('specification', {}).get('analyses', [])
    if analyses:
        supplied = {key: value for key, value in clean.items() if key != 'data'}
        adopted = [analysis for analysis in analyses if analysis['specification'] == supplied
                   and (record.get('analysis_id') is None or analysis['id'] == record['analysis_id'])]
        require(len(adopted) == 1, 'Estimation input must match one declared analysis in the construction specification')
        construction['analysis_id'] = adopted[0]['id']
    sample = record.get('sample') or {}
    if sample.get('row_id'):
        require(clean.get('id') == sample['row_id'], 'Estimator ID differs from the shared sample identity')
    result = operation(clean, spec_path=Path(spec_path))
    return attach_data_record(result, record, construction)


def write_analysis_inputs(record, directory, frame):
    """Materialize declared existing-runner inputs against the final saved record."""
    analyses = record.get('specification', {}).get('analyses', [])
    if not analyses:
        return
    require(record.get('sample', {}).get('row_id'), 'Prepared analyses require sample.row_id')
    directory = Path(directory).resolve()
    record_path = directory / 'data-record.json'
    reference_hash = digest(record_path.read_bytes())
    names = set()
    for analysis in analyses:
        require(isinstance(analysis, dict) and {'id', 'runner', 'specification'} <= set(analysis)
                <= {'id', 'runner', 'specification', 'sample'},
                'Each analysis declares id, runner, specification and an optional sample')
        name = analysis['id']
        require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name)
                and name not in names, 'Analysis IDs must be distinct file-safe names')
        names.add(name)
        require(analysis['runner'] in ('research', 'causal'), 'Select an existing research or causal runner')
        specification = analysis['specification']
        require(isinstance(specification, dict) and not {'data', 'data_record'} & set(specification),
                'Assembly owns the analysis data and construction reference')
        require(specification.get('id') == record['sample']['row_id'],
                'Analysis ID column differs from sample.row_id')
        table, selected_record_path, table_directory = record['table'], record_path, directory
        selected_hash = reference_hash
        if 'sample' in analysis:
            require(not record['sample'].get('require_common'),
                    'A required common sample applies to every analysis; declare its selection at assembly level')
            sample = analysis['sample']
            require(isinstance(sample, dict), 'Analysis sample must be an object')
            sample = {'row_id': record['sample']['row_id'], **sample}
            require(sample['row_id'] == record['sample']['row_id'],
                    'Analysis sample must preserve the constructed row identity')
            selected, sample_record = construction_sample(table['fields'], frame, sample, record['grain'])
            analysis_directory = directory / 'analyses' / name
            table = write_frame(analysis_directory / ('analysis.' + table.get('format', 'csv')), table['fields'], selected)
            selected_record = {key: record[key] for key in (
                'specification', 'specification_sha256', 'inputs', 'definitions', 'grain',
                'transformations', 'variable_design', 'producer_sha256', 'observation_unit', 'clusters', 'weights') if key in record}
            selected_record.update(parent_record={'path': os.path.relpath(record_path, analysis_directory),
                                                  'sha256': reference_hash}, analysis_id=name,
                analysis_specification=specification, table=table, sample=sample_record)
            selected_record_path = analysis_directory / 'data-record.json'
            write_json(selected_record_path, selected_record)
            selected_hash = digest(selected_record_path.read_bytes())
            table_directory = analysis_directory
        path = directory / 'analyses' / (name + '.json')
        path.parent.mkdir(parents=True, exist_ok=True)
        selected_reference = {'path': os.path.relpath(selected_record_path, path.parent), 'sha256': selected_hash}
        write_json(path, {**specification, 'data': os.path.relpath(table_directory / table['path'], path.parent),
                          'data_record': selected_reference})


def describe_numeric(job, selected_rows):
    """Compute type-7 summaries for unit or literal frequency weights."""
    import numpy as np
    from scipy.stats import norm

    weighted = job['weights']['kind'] == 'frequency'
    require(job['balance'] is None and job['weights']['kind'] in ('none', 'frequency'),
            'Numeric descriptive engine expects unit or frequency weights and summary output')
    require((job['quantiles'].get('method') == 'quantile' if weighted else job['quantiles']['type'] == 7),
            'Numeric descriptive engine uses type-7 quantiles of frequency-expanded values')
    engine = 'NumPy frequency-weight summaries and SciPy Gaussian density'
    computed = {'rows': [], 'trends': {}, 'distributions': {}, 'engine': engine}
    weights = (numeric_column(selected_rows[job['weights']['column']]) if weighted
               else np.ones(len(selected_rows)))
    group_values = group_missing = None
    if job['grouped']:
        raw_group = selected_rows[job['group_column']].astype(object).where(selected_rows[job['group_column']].notna(), '')
        group_values = raw_group.to_numpy(dtype=object)
        group_missing = raw_group.eq('').to_numpy(dtype=bool)
    missing_label = job.get('missing_group_label')
    slots = [(None, np.ones(len(selected_rows), dtype=bool))]
    if job['grouped']:
        levels = job['groups'][:-1] if missing_label is not None else job['groups']
        slots += [(level, ~group_missing & (group_values == level)) for level in levels]
        if missing_label is not None:
            slots.append((missing_label, group_missing))

    def in_period(period):
        return (selected_rows[job['period_column']] == period).to_numpy(dtype=bool)

    for variable in job['variables']:
        name = variable['name']
        by_period = computed['trends'][name] = []
        distributions = computed['distributions'][name] = {kind: [] for kind in job['distributions'].get(name, {})}

        raw = np.full(len(selected_rows), np.nan)
        observed = (selected_rows[variable['status']].isin(variable['observed_statuses']).to_numpy(dtype=bool)
                    if 'status' in variable else np.ones(len(selected_rows), dtype=bool))
        raw[observed] = numeric_column(selected_rows[name][observed])

        def measures(selection):
            values, frequency = raw[selection], weights[selection]
            usable = ~np.isnan(values) & ~np.isnan(frequency) & (frequency > 0)
            order = np.argsort(values[usable], kind='stable')
            x = values[usable][order]
            weight_float = frequency[usable][order]
            limit = 2 ** 63 - 1
            require(bool(np.isfinite(weight_float).all() and (weight_float % 1 == 0).all()),
                    'Frequency weights must be finite integer counts')
            require(not len(weight_float) or float(weight_float.max()) < 2.0 ** 63,
                    'Frequency weights must fit in int64')
            w = weight_float.astype(np.int64)
            # The float sum bounds the exact total except near the limit, where the exact Python-integer sum decides.
            require(float(weight_float.sum()) < 2.0 ** 62 or sum(w.tolist()) <= limit,
                    'Cumulative frequency total must fit in int64')
            counts = np.cumsum(w, dtype=np.int64)
            total = int(counts[-1]) if len(x) else 0

            def quantile(p):
                if not total:
                    return None
                rank = (total - 1) * p
                lo, hi = math.floor(rank), math.ceil(rank)
                endpoints = x[np.searchsorted(counts, [lo, hi], side='right')]
                return float(endpoints[0] + (rank - lo) * (endpoints[1] - endpoints[0]))

            mean = np.average(x, weights=w) if total else None
            divisor = total - (job['weights'].get('variance', 'unbiased') == 'unbiased')
            sd = float(np.sqrt(np.sum(w * (x - mean)**2) / divisor)) if divisor > 0 else None
            quantiles = {f'q{100 * p:.15g}'.replace('.', 'p'): quantile(p) for p in job['quantiles']['probabilities']}
            n_missing = int(np.isnan(values).sum())
            result = {'n': len(x), 'mean': mean, 'sd': sd, 'median': quantile(.5), **quantiles,
                      'min': float(x[0]) if total else None, 'max': float(x[-1]) if total else None,
                      'n_observations': int(selection.sum()), 'n_observed': len(values) - n_missing,
                      'n_missing': n_missing, 'n_zero': int((values == 0).sum()),
                      'n_missing_weight': int(np.isnan(frequency).sum()), 'n_zero_weight': int((frequency == 0).sum()),
                      'weight_sum': total, 'frequency_n': total if weighted else None,
                      'n_entities': int(selected_rows[job['entity_column']][selection][usable].nunique()) if job['has_entity'] else None}
            return result, x, w, quantile

        for group, in_group in slots:
            metadata = {'variable': name, 'group': '全体' if group is None else group,
                        'group_role': 'full' if group is None else 'group'}
            measures_all, x, w, quantile = measures(in_group)
            computed['rows'].append({**metadata, **measures_all, 'unit': variable['unit']})
            for period in job['periods']:
                subset = in_group & (in_period(period) if job['period_column'] else True)
                by_period.append({**metadata, 'period': period, **measures(subset)[0], 'unit': variable['unit']})
            if not len(x):
                continue
            total = int(w.sum())
            options = job['distributions'].get(name, {})

            def add(kind, unit, records):
                distributions[kind].extend({**metadata, **record, 'unit': unit,
                                            'n': len(x), 'weight_sum': total} for record in records)

            if 'histogram' in options:
                spec = options['histogram']
                edges = np.asarray(spec['breaks'])
                require(edges[0] <= x[0] and x[-1] <= edges[-1], 'Histogram breaks must cover the selected values')
                side = 'right' if spec['closed'] == 'left' else 'left'
                index = np.searchsorted(edges, x, side=side).clip(1, len(edges) - 1) - 1
                bins = np.bincount(index, weights=w, minlength=len(edges) - 1)
                add('histogram', 'weight' if weighted else 'observations', (
                    {'bin_mid': (lo + hi) / 2, 'bin_low': float(lo), 'bin_high': float(hi),
                     'count': count, 'density': count / (total * (hi - lo))}
                    for lo, hi, count in zip(edges, edges[1:], bins)))
            if 'density' in options and len(x) >= 2:
                spec = options['density']
                require(spec['bw'] != 'nrd0', 'Numeric density requires a fixed bandwidth')
                bw = spec['bw'] * spec['adjust']
                grid = np.linspace(x[0] - 4 * bw, x[-1] + 4 * bw, spec['n'])
                add('density', '1/(' + variable['unit'] + ')', (
                    {'x': point, 'value': np.average(norm.pdf((point - x) / bw), weights=w) / bw}
                    for point in grid))
            if 'ecdf' in options:
                values, starts = np.unique(x, return_index=True)
                cumulative = np.cumsum(np.add.reduceat(w, starts)) / total
                add('ecdf', 'share', ({'x': value, 'value': share} for value, share in zip(values, cumulative)))
            if 'box' in options:
                low, middle, high = (quantile(p) for p in (.25, .5, .75))
                fence = options['box']['coef'] * (high - low)
                inside = (x >= low - fence) & (x <= high + fence)
                whiskers = x[inside] if inside.any() else np.array([low, high])
                add('box', variable['unit'], [{'ymin': float(min(whiskers[0], low)), 'lower': low, 'middle': middle,
                                               'upper': high, 'ymax': float(max(whiskers[-1], high)),
                                               'n_outliers': int((~inside).sum())}])
    return computed


def describe(spec, root, directory, rscript=None):
    """Calculate adopted display aggregates from the validated sample."""
    if isinstance(spec, dict) and 'data_record' in spec:
        clean, record, construction = bind_data_record(spec, root)
        clean['data'] = {'path': clean['data'],
                         'sha256': record['table']['sha256']}
        shared = record.get('sample') or {}
        adopted = {**record.get('specification', {}), **record.get('analysis_specification', {})}
        for key in ('population', 'observation_unit'):
            if key in adopted:
                require(key not in clean or clean[key] == adopted[key],
                        'Descriptive ' + key + ' differs from the constructed definition')
                clean[key] = adopted[key]
        if shared.get('row_id'):
            require('row_id' not in clean or clean['row_id'] == shared['row_id'],
                    'Descriptive row identity differs from the shared sample')
            clean['row_id'] = shared['row_id']
        if 'sample' not in clean and shared.get('id'):
            clean['sample'] = {'id': shared['id'], 'policy': 'available-case'}
        variables = []
        for variable in clean.get('variables', []):
            item = {'name': variable} if isinstance(variable, str) else dict(variable)
            definition = record['definitions'].get(item['name'])
            require(definition is not None, 'Descriptive variable lacks a constructed definition')
            require('unit' not in item or item['unit'] == definition['unit'],
                    'Descriptive unit differs from the constructed variable')
            item['unit'] = definition['unit']
            variables.append(item)
        clean['variables'] = variables
        result = describe(clean, root, directory, rscript)
        return attach_data_record(result, record, construction)
    allowed = {'result_id', 'specification', 'data', 'row_id', 'population', 'sample',
               'period', 'group', 'variables', 'weights', 'quantiles', 'denominator', 'distributions',
               'observation_unit', 'entity', 'balance', 'engine'}
    require(isinstance(spec, dict) and not set(spec) - allowed, 'Unknown descriptive specification fields')
    for key in ('result_id', 'specification', 'row_id', 'population', 'denominator'):
        require(isinstance(spec.get(key), str) and spec[key], 'Adopt descriptive ' + key)
    root = Path(root).resolve()
    data_path = Path(spec['data']['path'])
    variables = spec.get('variables')
    require(isinstance(variables, list) and variables, 'Select descriptive variables')
    for variable in variables:
        require(isinstance(variable, dict) and set(variable) <= {'name', 'unit', 'label', 'status', 'observed_statuses'} and all(isinstance(variable.get(key), str) and variable[key] for key in ('name', 'unit')), 'Variable needs its saved name and unit')
    sample = spec.get('sample', {})
    require(isinstance(sample, dict) and sample.get('id') and sample.get('policy') in ('available-case', 'complete-case', 'fitted'), 'Adopt sample id and available-case, complete-case or fitted policy')
    require(not set(sample) - {'id', 'policy', 'filters', 'result', 'ids_key'} and isinstance(sample.get('filters', []), list), 'Sample uses explicit filters or a saved fitted-result identity list')
    read_columns = [spec['row_id'], *[v['name'] for v in variables], *[v['status'] for v in variables if 'status' in v]]
    for field in ('period', 'group', 'weights'):
        value = spec.get(field)
        if isinstance(value, dict) and value.get('column'):
            read_columns.append(value['column'])
    if spec.get('entity'):
        read_columns.append(spec['entity'])
    for condition in sample.get('filters', []):
        require(isinstance(condition, dict) and set(condition) == {'column', 'values'} and isinstance(condition['column'], str) and isinstance(condition['values'], list), 'Sample filters require a column and explicit values')
        read_columns.append(condition['column'])
    balance = spec.get('balance')
    require(balance is None or isinstance(balance, dict), 'Balance must be an object')
    inference = (balance or {}).get('inference', {})
    require(isinstance(inference, dict), 'Balance inference must be an object')
    for key in ('clusters', 'blocks', 'ids', 'strata', 'fpc'):
        names = inference.get(key, [])
        names = [names] if isinstance(names, str) else names
        require(isinstance(names, list) and all(isinstance(name, str) for name in names), 'Inference design must name data columns')
        read_columns.extend(names)
    read_columns = list(dict.fromkeys(read_columns))
    rows = load_text_frame(root, spec['data'], columns=read_columns)
    fields = list(rows.columns)
    input_rows = rows
    require(spec['row_id'] in fields, 'Row identity column is absent')
    identities = rows[spec['row_id']]
    require(identities.ne('').all() and identities.is_unique, 'Row identities must be complete and unique')
    observation_unit = spec.get('observation_unit', 'records')
    require(isinstance(observation_unit, str) and observation_unit, 'Observation unit must be a nonempty label')
    entity = spec.get('entity')
    if entity is not None:
        require(isinstance(entity, str) and entity in fields and rows[entity].ne('').all(), 'Entity column must contain complete identities')

    previous_count = len(rows)

    def sample_count(stage, selected):
        nonlocal previous_count
        count = len(selected)
        result = {'stage': stage, 'n': count, 'n_observations': count,
                  'newly_excluded_rows': previous_count - count,
                  'cumulative_excluded_rows': len(identities) - count,
                  'n_entities': int(selected[entity].nunique()) if entity else None, 'unit': observation_unit}
        previous_count = count
        return result

    for variable in variables:
        require(variable['name'] in fields, 'Descriptive variable is absent: ' + variable['name'])
        if 'status' in variable:
            require(variable['status'] in fields and isinstance(variable.get('observed_statuses'), list) and variable['observed_statuses'], 'Status fields require adopted observed_statuses')
    require(len({variable['name'] for variable in variables}) == len(variables), 'Descriptive variable names must be distinct')
    flow = [sample_count('input', rows)]
    for condition in sample.get('filters', []):
        values = {str(value) for value in condition['values']}
        rows = rows[rows[condition['column']].isin(values)]
        flow.append(sample_count('filter:' + condition['column'], rows))
    if sample['policy'] == 'fitted':
        reference = sample['result']
        path = Path(reference['path'])
        require(not path.is_absolute() and '..' not in path.parts, 'Fitted result path must be project-relative')
        raw = (root / path).read_bytes()
        require(digest(raw) == reference['sha256'], 'Fitted sample result hash differs')
        selected = json.loads(raw)
        for key in sample['ids_key']:
            selected = selected[key]
        require(isinstance(selected, list), 'Fitted sample key must contain the recorded row IDs')
        selected_ids = {str(value) for value in selected}
        require(selected_ids <= set(identities), 'Fitted row identities are absent from the input snapshot')
        rows = rows[rows[spec['row_id']].isin(selected_ids)]
        require(set(rows[spec['row_id']]) == selected_ids, 'Sample filters changed the adopted fitted sample')
        flow.append(sample_count('fitted sample', rows))
    period = spec.get('period')
    if isinstance(period, dict):
        require(set(period) == {'column', 'values', 'label'} and period['column'] in fields and isinstance(period['values'], list) and period['values'], 'Period requires column, values and label')
        periods = [str(value) for value in period['values']]
        rows = rows[rows[period['column']].isin(periods)]
        period_label = period['label']
    else:
        require(isinstance(period, str) and period, 'Adopt the descriptive period')
        periods, period_label = [period], period
    flow.append(sample_count('period', rows))
    group = spec.get('group')
    if group:
        require(set(group) == {'column', 'levels', 'missing'} and group['column'] in fields and group['missing'] in ('include', 'exclude') and isinstance(group['levels'], list) and group['levels'], 'Group requires column, levels and missing policy')
        groups = [str(value) for value in group['levels']]
        require(len(groups) == len(set(groups)) and all(groups), 'Group levels must be distinct and nonempty')
        raw_group = rows[group['column']]
        keep = raw_group.isin(groups)
        if group['missing'] == 'include':
            require(MISSING_GROUP_LABEL not in groups, 'A group level equals the display label of missing groups; use missing=exclude or rename the level')
            groups.append(MISSING_GROUP_LABEL)
            keep = keep | raw_group.astype(object).where(raw_group.notna(), '').eq('')
        rows = rows[keep]
    else:
        groups = ['全体']
    flow.append(sample_count('groups', rows))
    weights = spec.get('weights')
    require(isinstance(weights, dict) and weights.get('kind') in ('none', 'frequency', 'population', 'reliability', 'probability', 'analytic'), 'Adopt the weight meaning')
    weighted = weights['kind'] != 'none'
    if weighted:
        require(set(weights) == {'kind', 'column', 'normalization', 'variance'} and weights['column'] in fields and weights['normalization'] in ('none', 'sum_to_n') and weights['variance'] in ('unbiased', 'ML'), 'Weights require column, normalization and variance convention')
        require(weights['kind'] != 'frequency' or weights['normalization'] == 'none', 'Frequency weights retain their original counts')
        require(weights['kind'] != 'reliability' or weights['normalization'] == 'sum_to_n', 'Reliability weights normalize to the usable observation count')
        require(weights['kind'] != 'analytic' or weights['normalization'] == 'sum_to_n', 'Analytic-weight descriptive dispersion uses normalized relative weights')
        require(weights['kind'] != 'population' or weights['variance'] == 'ML', 'Population-weight dispersion uses the adopted population variance')
        require(weights['kind'] != 'probability' or weights['normalization'] == 'none' and weights['variance'] == 'ML', 'Probability-weight summaries retain sampling weights and use population dispersion')
    else:
        require(set(weights) == {'kind'}, 'Unweighted summaries require weights.kind=none')
    design_columns = {}
    if balance is not None:
        require(isinstance(balance, dict) and set(balance) <= {'treated', 'control', 'inference', 'smd', 'plot_smd'} and group, 'Balance requires named treated/control groups and an adopted group definition')
        require(balance.get('treated') in groups and balance.get('control') in groups and balance['treated'] != balance['control'], 'Balance treated and control must be distinct adopted levels')
        require('observation_unit' in spec, 'Balance requires the observation unit')
        require(isinstance(balance.get('smd'), dict) and set(balance['smd']) == {'denominator'} and balance['smd']['denominator'] in ('pooled_sd', 'control_sd'), 'Adopt pooled_sd or control_sd for SMD')
        require(type(balance.get('plot_smd', False)) is bool, 'plot_smd must be a boolean')
        inference = balance.get('inference')
        require(isinstance(inference, dict) and inference.get('method') in ('none', 'welch', 'estimatr', 'survey', 'analytic_wls'), 'Adopt the mean-difference inference method')
        method = inference['method']
        allowed_inference = {'method'} if method == 'none' else {'method', 'confidence_level'}
        if method == 'estimatr':
            allowed_inference |= {'clusters', 'blocks'}
        if method == 'survey':
            allowed_inference |= {'ids', 'strata', 'fpc', 'nest'}
        require(not set(inference) - allowed_inference, 'Unknown mean-difference inference fields')
        if method != 'none':
            require(type(inference.get('confidence_level')) in (int, float) and 0 < inference['confidence_level'] < 1, 'Adopt the mean-difference confidence level')
        compatible = {'none': {'none', 'welch', 'estimatr'}, 'frequency': {'none', 'welch'},
                      'probability': {'none', 'survey'}, 'analytic': {'none', 'analytic_wls'},
                      'reliability': {'none', 'analytic_wls'}, 'population': {'none'}}
        require(method in compatible[weights['kind']], 'Inference method does not match the declared weight type')
        for field in ('clusters', 'blocks'):
            if field in inference:
                require(isinstance(inference[field], str) and inference[field] in fields, field + ' must name a data column')
                design_columns[field] = inference[field]
        if method == 'survey':
            require('ids' in inference and type(inference.get('nest')) is bool, 'Survey inference requires ids and an explicit nest flag; ids=[] declares independent sampling')
            for field in ('ids', 'strata', 'fpc'):
                columns = inference.get(field, [])
                require(isinstance(columns, list) and all(isinstance(column, str) and column in fields for column in columns), 'Survey ' + field + ' must list existing columns')
                design_columns.update({field + str(i + 1): column for i, column in enumerate(columns)})
    quantiles = spec.get('quantiles')
    require(isinstance(quantiles, dict) and isinstance(quantiles.get('probabilities'), list) and quantiles['probabilities'] and all(type(p) in (int, float) and 0 <= p <= 1 for p in quantiles['probabilities']), 'Adopt quantile probabilities')
    require(len(set(quantiles['probabilities'])) == len(quantiles['probabilities']), 'Quantile probabilities must be distinct')
    if weighted:
        require(quantiles.get('method') in ('quantile', '(i-1)/(n-1)', 'i/(n+1)', 'i/n'), 'Adopt the Hmisc weighted quantile convention')
        require(weights['kind'] != 'probability' or quantiles['method'] == 'i/n', 'Probability-weight quantiles use the scale-invariant weighted ECDF i/n convention')
    else:
        require(type(quantiles.get('type')) is int and 1 <= quantiles['type'] <= 9, 'Adopt an R quantile type from 1 to 9')

    import numpy as np

    def check_design_columns(frame):
        for key, column in design_columns.items():
            if key.startswith('fpc'):
                require(not np.isnan(numeric_column(frame[column])).any(), 'Inference design column has missing values: ' + column)
            else:
                require(frame[column].ne('').all(), 'Inference design column has missing values: ' + column)

    if weighted:
        weight = numeric_column(rows[weights['column']])
        defined = ~np.isnan(weight)
        failed = defined & ((weight < 0) | (weights['kind'] == 'frequency') & (weight % 1 != 0))
        require(not failed.any(), 'Weights must be nonnegative' if failed.any() and weight[failed][0] < 0 else 'Frequency weights must be integer counts')
    else:
        weight = np.ones(len(rows))
    check_design_columns(rows)
    values, status_counts = {}, {}
    for variable in variables:
        name = variable['name']
        if 'status' in variable:
            status = rows[variable['status']]
            observed = status.isin(variable['observed_statuses']).to_numpy(dtype=bool)
            value = np.full(len(rows), np.nan)
            value[observed] = numeric_column(rows[name][observed])
            counts = status.value_counts(sort=False)
            status_counts[name] = {key: int(counts[key]) for key in status.unique()}
        else:
            value = numeric_column(rows[name])
            missing = int(np.isnan(value).sum())
            tally = [('observed', len(rows) - missing), ('missing', missing)]
            status_counts[name] = {key: count for key, count in (tally[::-1] if len(rows) and np.isnan(value[0]) else tally) if count}
        values[name] = value
    if len(rows) == 0:
        status_counts = {}
    selected = np.ones(len(rows), dtype=bool)
    if sample['policy'] == 'complete-case':
        selected = ~np.isnan(weight) & (weight != 0) & ~np.isnan(np.column_stack([values[v['name']] for v in variables])).any(axis=1)
    selected_rows = rows[selected]
    row_ids = selected_rows[spec['row_id']].tolist()
    flow.append(sample_count(sample['policy'], selected_rows))
    if sample['policy'] == 'fitted':
        require(set(row_ids) == selected_ids, 'Period or group selection changed the adopted fitted sample')
    require(row_ids, 'The adopted sample has no rows')
    survey_count = None
    if balance is not None and balance['inference']['method'] == 'survey':
        survey_weight = numeric_column(input_rows[weights['column']])
        require((survey_weight[~np.isnan(survey_weight)] >= 0).all(), 'Survey weights must be nonnegative')
        kept = ~np.isnan(survey_weight) & (survey_weight != 0)
        check_design_columns(input_rows[kept])
        survey_count = int(kept.sum())
    distributions = spec.get('distributions', {})
    require(isinstance(distributions, dict) and not set(distributions) - {v['name'] for v in variables}, 'Distribution variables must be selected summaries')
    for name, options in distributions.items():
        require(isinstance(options, dict) and not set(options) - {'histogram', 'density', 'ecdf', 'box'}, 'Unknown distribution type')
        if 'histogram' in options:
            h = options['histogram']; breaks = h.get('breaks', [])
            require(set(h) == {'breaks', 'closed'} and len(breaks) >= 2 and all(type(x) in (int, float) and math.isfinite(x) for x in breaks) and all(a < b for a, b in zip(breaks, breaks[1:])) and h['closed'] in ('left', 'right'), 'Histogram requires increasing breaks and closed side')
        if 'density' in options:
            d = options['density']
            require(set(d) == {'bw', 'adjust', 'n'} and (d['bw'] == 'nrd0' or type(d['bw']) in (int, float) and d['bw'] > 0) and type(d['adjust']) in (int, float) and d['adjust'] > 0 and type(d['n']) is int and d['n'] >= 2, 'Density requires adopted bw, adjust and n')
        if 'box' in options:
            require(set(options['box']) == {'coef'} and type(options['box']['coef']) in (int, float) and options['box']['coef'] >= 0, 'Box plot requires its adopted whisker coefficient')
        if 'ecdf' in options:
            require(options['ecdf'] == {}, 'ECDF uses the saved empirical distribution without padding')
    job = {'data_path': str((root / data_path).resolve()), 'columns': read_columns,
           'row_id': spec['row_id'], 'row_ids': row_ids, 'design_columns': design_columns,
           'group_column': group['column'] if group else None,
           'period_column': period['column'] if isinstance(period, dict) else None, 'entity_column': entity,
           'groups': groups, 'periods': periods, 'weights': weights, 'quantiles': quantiles,
           'variables': [{'key': 'v' + str(i), **v} for i, v in enumerate(variables)], 'distributions': distributions,
           'balance': balance, 'grouped': bool(group), 'has_entity': entity is not None,
           'missing_group_label': MISSING_GROUP_LABEL if group and group['missing'] == 'include' else None}
    engine = spec.get('engine', 'r')
    require(engine in ('r', 'numeric'), 'Descriptive engine must be r or numeric')
    provenance = {'data_sha256': spec['data']['sha256'], 'script_sha256': digest(Path(__file__).read_bytes())}
    if engine == 'numeric':
        computed = describe_numeric(job, selected_rows)
        method = summary_engine = computed['engine']
    else:
        r_argv = companion_command('r', rscript, default_options=('--vanilla',))
        with tempfile.TemporaryDirectory(prefix='.describe-', dir=directory) as temporary:
            temporary = Path(temporary)
            write_json(temporary / 'input.json', job, compact=True)
            (temporary / 'describe.R').write_text(DESCRIBE_R, encoding='utf8')
            subprocess.run([*r_argv, str(temporary / 'describe.R'), str(temporary / 'input.json'), str(temporary / 'output.json')], check=True)
            computed = json.loads((temporary / 'output.json').read_text())
        method = 'modelsummary descriptive statistics and ggplot2 saved display data'
        summary_engine = 'modelsummary::datasummary'
        provenance.update(r_script_sha256=digest(DESCRIBE_R.encode()), rscript=str(Path(r_argv[0]).resolve()),
                          rscript_options=r_argv[1:])
    with (root / data_path).open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == spec['data']['sha256'], 'Input snapshot changed during descriptive calculation')
    metadata = {'population': spec['population'], 'sample': sample['id'], 'sample_policy': sample['policy'],
                'period': period_label, 'weights': weights, 'denominator': spec['denominator'],
                'specification': spec['specification'], 'outcome': [v['name'] for v in variables],
                'quantile_method': quantiles, 'group': group or 'all', 'observation_unit': observation_unit,
                'entity': entity, 'time': period, 'weight_type': weights['kind'],
                'n_definition': 'usable source records with positive observed weight',
                'summary_engine': summary_engine,
                'units': {v['name']: v['unit'] for v in variables}}
    units = {variable['unit'] for variable in variables}
    if len(units) == 1:
        metadata['unit'] = next(iter(units))
    display = {'kind': 'table1', 'rows': computed['rows'], 'metadata': metadata,
               'sample_flow': {'kind': 'sample-flow', 'rows': flow, 'metadata': metadata},
               'trends': {}, 'distributions': {}}
    if balance is not None:
        balance_metadata = {**metadata, 'treated': balance['treated'], 'control': balance['control'],
                            'treatment_group': balance['treated'], 'control_group': balance['control'],
                            'contrast': 'treated minus control', 'inference': balance['inference'],
                            'smd_definition': {'numerator': 'unadjusted treated minus control mean',
                                               'denominator': balance['smd']['denominator'],
                                               'pooled_sd': 'sqrt((treated_variance + control_variance) / 2)'},
                            'difference_in_means': True}
        if balance['inference']['method'] != 'none':
            balance_metadata['confidence_level'] = balance['inference']['confidence_level']
            balance_metadata.update(official_function={'welch': 'stats::t.test', 'estimatr': 'estimatr::difference_in_means',
                'survey': 'survey::svyglm', 'analytic_wls': 'stats::lm'}[balance['inference']['method']],
                interval_type='two-sided pointwise t', reference_distribution='t',
                inference_unit=balance['inference'].get('clusters') or balance['inference'].get('ids') or observation_unit)
            if survey_count is not None:
                balance_metadata['survey_design_scope'] = 'all positive-weight input records; adopted sample is a survey domain'
                balance_metadata['survey_design_observations'] = survey_count
        display['balance'] = {'kind': 'balance', 'rows': computed['balance'], 'metadata': balance_metadata}
        if balance.get('plot_smd'):
            display['smd'] = {'kind': 'smd', 'rows': [{key: row[key] for key in ('variable', 'control', 'treated', 'smd', 'smd_scale', 'n_control', 'n_treated')} for row in computed['balance']],
                              'metadata': {**balance_metadata, 'unit': 'standard deviations', 'smd_scale': balance['smd']['denominator']}}
    else:
        display['balance'] = {'kind': 'balance',
                              'rows': [row for row in computed['rows'] if not group or row['group_role'] != 'full'],
                              'metadata': {**metadata, 'table_type': 'group_summary', 'difference_in_means': False}}
    if isinstance(period, dict):
        display['by_year'] = {'kind': 'table1', 'rows': [row for rows_for_variable in computed['trends'].values() for row in rows_for_variable],
                              'metadata': metadata}
    for variable in variables:
        name = variable['name']
        shared = {**metadata, 'outcome': name, 'unit': variable['unit']}
        display['trends'][name] = {'kind': 'trend', 'rows': computed['trends'][name], 'metadata': shared}
        display['distributions'][name] = {}
        for kind, saved_rows in computed['distributions'][name].items():
            if saved_rows:
                unit = saved_rows[0]['unit']
                display['distributions'][name][kind] = {'kind': 'distribution', 'rows': saved_rows,
                    'metadata': {**shared, 'unit': unit, 'outcome_unit': variable['unit'],
                                 'distribution_type': kind, 'distribution_definition': distributions[name][kind],
                                 **({'outliers': 'count_only'} if kind == 'box' else {})}}
    return {'result_id': spec['result_id'], 'specification': spec['specification'], 'status': 'completed',
            'method': method,
            'adopted': spec, 'sample': {'id': sample['id'], 'row_ids': row_ids, 'status_counts': status_counts,
                'n_observations': len(selected_rows), 'n_entities': int(selected_rows[entity].nunique()) if entity else None},
            'display': display, 'statistics': {}, 'engine': computed['engine'],
            'provenance': provenance}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('acquire', 'assemble', 'extract', 'catalog', 'dataset-use', 'describe'))
    parser.add_argument('specification', type=Path)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--output-record', action='store_true')
    parser.add_argument('--rscript')
    args = parser.parse_args(argv)
    if args.output_record:
        if args.command != 'assemble' or args.output.name != 'data-record.json': parser.error('--output-record requires assemble output named data-record.json')
        args.output = args.output.parent
    raw = args.specification.read_bytes()
    spec = json.loads(raw)
    args.output.mkdir(parents=True, exist_ok=True)
    require(not any(path.is_file() or path.is_symlink() for path in args.output.rglob('*')),
            'Output directory must be fresh; existing files are preserved')
    if args.command == 'describe':
        result = describe(spec, args.root, args.output, args.rscript)
        result['provenance']['spec_sha256'] = digest(raw)
        write_json(args.output / 'result.json', result, compact=True)
        print(json.dumps({'result': str((args.output / 'result.json').resolve()), 'result_id': result['result_id']}))
        return
    record_name = 'catalog.json' if args.command == 'catalog' else 'dataset-mentions.json' if args.command == 'dataset-use' else 'data-record.json'
    if args.command == 'acquire': result = acquire(spec,args.output)
    elif args.command == 'assemble': result = assemble(spec,args.root,args.output,specification_sha256=digest(raw))
    elif args.command == 'extract': result = extract_table(spec,args.root,args.output)
    elif args.command == 'dataset-use': result = dataset_mentions(spec,args.root,args.output)
    else: result = catalog(spec,args.output)
    if args.command != 'assemble':
        result['specification_sha256'] = digest(raw)
        write_json(args.output/record_name,result)
    analyses = [{'id': item['id'], 'runner': item['runner'],
                 'path': str((args.output / 'analyses' / (item['id'] + '.json')).resolve())}
                for item in spec.get('analyses', [])] if args.command == 'assemble' else []
    print(json.dumps({'record':str((args.output/record_name).resolve()),'table':result.get('table'),
                      'returned':result.get('returned'), 'analyses': analyses}))


if __name__ == '__main__':
    main()
