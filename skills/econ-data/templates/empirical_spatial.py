"""Spatial coverage and partitioned SQL examples for district records."""

import math
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from pyproj import Transformer
from shapely import make_valid, union_all
from shapely.geometry import Point, Polygon, box, mapping
from shapely.ops import transform
from shapely.strtree import STRtree

from research_data import digest, sql_frame
from intake.prepare import seeded_records


def projection(source, target):
    return Transformer.from_crs(source, target, always_xy=True).transform


# Geography is data: boundaries and stations in the metric CRS, populations, buffer distance and versions.
# Another study supplies its own mapping, or builds one from files with `from_features`.
x0, y0 = 390000, 3960000
SYNTHETIC = {
    'crs': {'source': 'EPSG:4326', 'distance': 'EPSG:32654', 'area': 'EPSG:6933'},
    'key': 'region', 'precision_m': .001, 'distance_m': 600, 'boundary_version': 'synthetic-2024-v1',
    'population_year': 2024, 'population_method': 'uniform density within district',
    'regions': {'01': box(x0, y0, x0 + 1000, y0 + 1000), '02': box(x0 + 1000, y0, x0 + 2000, y0 + 1000)},
    'populations': {'01': 100, '02': 300},
    'stations': {'west': Point(x0 + 500, y0 + 500), 'central': Point(x0 + 1000, y0 + 500),
                 'east_outside': Point(x0 + 2150, y0 + 500), 'north_outside': Point(x0, y0 + 2500)},
    # Stations whose buffers lie inside the domain: the area gap to the union shows the double count.
    'inside_stations': ['west', 'central'],
    'invalid_shape': Polygon([(x0, y0), (x0 + 200, y0 + 200), (x0, y0 + 200), (x0 + 200, y0), (x0, y0)]),
}


def from_features(regions, stations, populations, *, crs, distance_m, key='region', version='1', year=0,
                  precision_m=.001, population_method='uniform density within region'):
    """Build a geography mapping from shapely geometries already in the metric CRS."""
    return {**SYNTHETIC, 'crs': crs, 'key': key, 'precision_m': precision_m, 'distance_m': distance_m,
            'boundary_version': version, 'population_year': year, 'population_method': population_method,
            'regions': regions, 'populations': populations, 'stations': stations,
            'inside_stations': [], 'invalid_shape': None}


def geography(spec=SYNTHETIC):
    source_crs, distance_crs, area_crs = spec['crs']['source'], spec['crs']['distance'], spec['crs']['area']
    key_name, distance, precision = spec['key'], spec['distance_m'], spec['precision_m']
    to_metric = projection(source_crs, distance_crs)
    to_source = projection(distance_crs, source_crs)
    to_area = projection(distance_crs, area_crs)
    districts, stations = spec['regions'], spec['stations']
    raw_districts = {k: transform(to_source, g) for k, g in districts.items()}
    raw_stations = {k: transform(to_source, g) for k, g in stations.items()}
    roundtrip = {k: transform(to_metric, g) for k, g in raw_stations.items()}
    # Snap transformed coordinates to the adopted millimetre measurement precision.
    from shapely import set_precision
    clean = {k: set_precision(transform(to_metric, g), precision) for k, g in raw_districts.items()}
    projected_stations = {k: set_precision(g, precision) for k, g in roundtrip.items()}
    index = STRtree(list(clean.values()))
    station_matches = {}
    for k, point in projected_stations.items():
        station_matches[k] = {predicate: sorted(list(clean)[i] for i in index.query(point, predicate=predicate))
                              for predicate in ('within', 'covered_by', 'intersects')}
    populations = spec['populations']
    buffers = [g.buffer(distance, quad_segs=32) for g in projected_stations.values()]
    union = union_all(buffers)
    domain = union_all(list(clean.values()))
    coverage = union.intersection(domain)
    per_district = []
    for k, region in clean.items():
        original_area = transform(to_area, region).area
        covered_area = transform(to_area, coverage.intersection(region)).area
        match_ids = sorted(station for station, record in station_matches.items() if k in record['intersects'])
        per_district.append({key_name: k, 'population': populations[k], 'area_m2': original_area,
            'covered_area_m2': covered_area, 'coverage_share': covered_area / original_area,
            'covered_population': populations[k] * covered_area / original_area,
            'intersecting_station_ids': match_ids, 'intersecting_station_count': len(match_ids)})
    bow = spec['invalid_shape']
    repaired = make_valid(bow) if bow is not None else None
    return {'geographic_key': key_name, 'source_crs': source_crs, 'distance_crs': distance_crs, 'area_crs': area_crs,
            'source_axis': ['longitude', 'latitude'], 'precision_m': precision, 'boundary_version': spec['boundary_version'],
            'population_year': spec['population_year'], 'distance_m': distance, 'buffer_segments_per_quadrant': 32,
            'area_unit': 'm²', 'population_method': spec['population_method'],
            'raw_stations': {key: mapping(g) for key, g in raw_stations.items()},
            'projected_stations': {key: mapping(g) for key, g in projected_stations.items()},
            'boundary': {'geographic_key': key_name, 'boundary_version': spec['boundary_version'], 'crs': source_crs,
                         'rows': [{key_name: key, 'geometry': mapping(g)} for key, g in raw_districts.items()]},
            'shape_repair': None if bow is None else {
                             'source_crs': distance_crs, 'original': mapping(bow), 'repaired': mapping(repaired),
                             'original_valid': bow.is_valid, 'repaired_valid': repaired.is_valid,
                             'original_area_m2': transform(to_area, bow).area,
                             'repaired_area_m2': transform(to_area, repaired).area},
            'matches': station_matches, 'coverage_geometry': mapping(transform(to_source, coverage)),
            'intersecting_district_population': sum(row['population'] for row in per_district if row['intersecting_station_ids']),
            'clipped_area_before_union_m2': sum(transform(to_area, buffer.intersection(domain)).area for buffer in buffers),
            'inside_only_area_m2': transform(to_area, union_all(
                [buffer for name, buffer in zip(projected_stations, buffers) if name in spec['inside_stations']]
                ).intersection(domain)).area if spec['inside_stations'] else None,
            'coverage_area_m2': transform(to_area, coverage).area, 'domain_area_m2': transform(to_area, domain).area,
            'districts': per_district,
            'population_coverage': sum(row['covered_population'] for row in per_district) / sum(populations.values())}


# Partition design: the unit and time columns that form the key, the analysed value, the scanned window and
# the time windows saved as separate files. Another study names its own columns.
PARTITION = {'unit': 'district', 'time': 'month', 'value': 'wage', 'carry': ['id', 'x'], 'window': (0, 7),
             'windows': {'period-00': (0, 1), 'period-01': (2, 7), 'period-02': (8, 8)}, 'seed': 1709}


def partition(d, source_digest, output, design=PARTITION):
    import pyarrow.dataset as ds

    unit, time, value, (first, last) = design['unit'], design['time'], design['value'], design['window']
    columns = [design['carry'][0], unit, time, *design['carry'][1:], value]
    selected = d.loc[d[time].between(first, last), columns].copy()
    if selected.duplicated([unit, time]).any():
        raise ValueError(f'{unit}-{time} must be a unique partition key')
    windows = design['windows']
    draws = seeded_records(selected[design['carry'][0]].tolist(), list(windows), design['seed'])
    records = {}
    for name, (start, end) in sorted(windows.items()):
        rows = selected.loc[selected[time].between(start, end)]
        file = output / (name + '.parquet')
        rows.to_parquet(file, index=False)
        y = rows[value]
        records[name] = {'path': file.name, 'input_sha256': source_digest, 'sha256': digest(file.read_bytes()),
            'window': [start, end], 'status': 'complete', 'ids': rows[design['carry'][0]].tolist(), 'n': len(rows),
            'sum': math.fsum(y), 'sum_square': math.fsum(y * y),
            'centered_sum_square': math.fsum((y - y.mean())**2) if len(y) else 0., 'random_stream': draws[name]}
    paths = [str(output / record['path']) for record in records.values()]
    reconstructed = ds.dataset(paths, format='parquet').to_table(
        columns=columns, filter=ds.field(time) <= last).to_pandas()
    reconstructed = reconstructed.sort_values([unit, time])
    if reconstructed.duplicated([unit, time]).any():
        raise ValueError(f'Partition outputs overlap on the {unit}-{time} key')
    id_column = design['carry'][0]
    if len(reconstructed) != len(selected) or set(reconstructed[id_column]) != set(selected[id_column]):
        raise ValueError('Partition windows do not reconstruct the selected rows: '
                         f'{len(reconstructed)} rows against {len(selected)} selected')
    by_unit = reconstructed.groupby(unit)
    lag = by_unit[value].shift().where(by_unit[time].diff().eq(1))
    n = sum(entry['n'] for entry in records.values())
    if not n:
        raise ValueError('Partition aggregate requires a populated analysis window')
    total = math.fsum(entry['sum'] for entry in records.values())
    sum_square = math.fsum(entry['sum_square'] for entry in records.values())
    # The merge uses each partition's centered variance and a between-partition term.
    mean = total / n
    variance = math.fsum(entry['centered_sum_square'] + entry['n'] * (entry['sum']/entry['n'] - mean)**2
                        for entry in records.values() if entry['n']) / n
    return {'inputs': {'sha256': source_digest, 'columns': list(selected), 'window': [first, last]},
            'partitions': records, 'scan_order': [Path(path).name for path in paths],
            'n': n, 'sum': total, 'sum_square': sum_square, 'mean': mean, 'variance': variance,
            'quantiles': reconstructed[value].quantile([.05, .5, .95]).tolist(),
            'lag': [{'id': identity, 'previous': float(previous)}
                    for identity, previous in zip(reconstructed[design['carry'][0]], lag)
                    if pd.notna(previous)]}


# Query design: the right-hand attribute and its eligibility rule, the high-score cut and the scanned window.
QUERY = {'unit': 'district', 'time': 'month', 'attribute': 'capacity', 'score_min': 20, 'unavailable_time': 3,
         'high': 34, 'window': (0, 7), 'version': 'synthetic-workforce-v1'}


def query(d, output, design=QUERY):
    unit, time, attribute = design['unit'], design['time'], design['attribute']
    score_min, unavailable_month, (first, last) = design['score_min'], design['unavailable_time'], design['window']
    panel = d[[unit, time, 'id']].reset_index(drop=True)
    attributes = d.loc[d[attribute].ge(score_min) & d[time].ne(unavailable_month), ['id', attribute]].rename(columns={attribute: 'score'})
    version = design['version']
    statements = f'''SELECT p.{time}, COUNT(*) AS n_rows, COUNT(DISTINCT p.{unit}) AS n_districts,
     COUNT(a.score) AS n_score,
     COUNT(CASE WHEN a.score >= {design['high']} THEN 1 END) AS high_count,
     COUNT(CASE WHEN a.score >= {design['high']} THEN 1 END) * 1.0 / NULLIF(COUNT(a.score), 0) AS high_share
     FROM panel AS p LEFT JOIN attributes AS a ON p.id = a.id
     WHERE p.{time} BETWEEN {first} AND {last} GROUP BY p.{time} ORDER BY p.{time}'''
    tables = {}
    for name, table in [('panel', panel), ('attributes', attributes)]:
        path = output / (name + '.parquet')
        table.to_parquet(path, index=False)
        tables[name] = {'path': path.name, 'sha256': digest(path.read_bytes())}
    spec = {'query': statements, 'tables': tables, 'joins': [{'left_table': 'panel', 'right_table': 'attributes',
        'left': ['id'], 'right': ['id'], 'cardinality': 'one_to_one', 'unmatched': 'keep', 'join_type': 'LEFT'}]}
    reduced, _, trace = sql_frame(output, spec, measure=True)
    times = trace.pop('timing_ns')
    with TemporaryDirectory() as temporary:
        pilot = Path(temporary)
        pilot_panel = panel.loc[panel[time].le(first + 1)]
        pilot_attributes = attributes.loc[attributes.id.isin(pilot_panel.id)]
        for name, table in [('panel', pilot_panel), ('attributes', pilot_attributes)]:
            table.to_parquet(pilot / tables[name]['path'], index=False)
        pilot_spec = {**spec, 'tables': {k: {**v, 'sha256': digest((pilot / v['path']).read_bytes())}
                                       for k, v in tables.items()}}
        pilot_result, _, _ = sql_frame(pilot, pilot_spec)
    return {'version': version, 'right_filter': {'score_gte': score_min, 'unavailable_month': unavailable_month}, 'execution': trace,
            'rows': reduced.astype(object).where(pd.notna(reduced), None).to_dict('records'),
            'pilot': pilot_result.astype(object).where(pd.notna(pilot_result), None).to_dict('records')}, times
