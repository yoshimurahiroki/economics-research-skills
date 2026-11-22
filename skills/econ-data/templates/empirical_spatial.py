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


def geography():
    source_crs, distance_crs, area_crs = 'EPSG:4326', 'EPSG:32654', 'EPSG:6933'
    to_metric = projection(source_crs, distance_crs)
    to_source = projection(distance_crs, source_crs)
    to_area = projection(distance_crs, area_crs)
    x, y = 390000, 3960000
    distance = 600
    districts = {'01': box(x, y, x+1000, y+1000), '02': box(x+1000, y, x+2000, y+1000)}
    stations = {'west': Point(x+500, y+500), 'central': Point(x+1000, y+500),
                'east_outside': Point(x+2150, y+500), 'north_outside': Point(x, y+2500)}
    raw_districts = {k: transform(to_source, g) for k, g in districts.items()}
    raw_stations = {k: transform(to_source, g) for k, g in stations.items()}
    roundtrip = {k: transform(to_metric, g) for k, g in raw_stations.items()}
    # Snap transformed coordinates to the adopted millimetre measurement precision.
    from shapely import set_precision
    clean = {k: set_precision(transform(to_metric, g), .001) for k, g in raw_districts.items()}
    projected_stations = {k: set_precision(g, .001) for k, g in roundtrip.items()}
    index = STRtree(list(clean.values()))
    station_matches = {}
    for k, point in projected_stations.items():
        station_matches[k] = {predicate: sorted(list(clean)[i] for i in index.query(point, predicate=predicate))
                              for predicate in ('within', 'covered_by', 'intersects')}
    populations = {'01': 100, '02': 300}
    buffers = [g.buffer(distance, quad_segs=32) for g in projected_stations.values()]
    union = union_all(buffers)
    domain = union_all(list(clean.values()))
    coverage = union.intersection(domain)
    per_district = []
    for k, region in clean.items():
        original_area = transform(to_area, region).area
        covered_area = transform(to_area, coverage.intersection(region)).area
        match_ids = sorted(station for station, record in station_matches.items() if k in record['intersects'])
        per_district.append({'region': k, 'population': populations[k], 'area_m2': original_area,
            'covered_area_m2': covered_area, 'coverage_share': covered_area / original_area,
            'covered_population': populations[k] * covered_area / original_area,
            'intersecting_station_ids': match_ids, 'intersecting_station_count': len(match_ids)})
    bow = Polygon([(x, y), (x+200, y+200), (x, y+200), (x+200, y), (x, y)])
    repaired = make_valid(bow)
    return {'geographic_key': 'region', 'source_crs': source_crs, 'distance_crs': distance_crs, 'area_crs': area_crs,
            'source_axis': ['longitude', 'latitude'], 'precision_m': .001, 'boundary_version': 'synthetic-2024-v1',
            'population_year': 2024, 'distance_m': distance, 'buffer_segments_per_quadrant': 32,
            'area_unit': 'm²', 'population_method': 'uniform density within district',
            'raw_stations': {key: mapping(g) for key, g in raw_stations.items()},
            'projected_stations': {key: mapping(g) for key, g in projected_stations.items()},
            'boundary': {'geographic_key': 'region', 'boundary_version': 'synthetic-2024-v1', 'crs': source_crs,
                         'rows': [{'region': key, 'geometry': mapping(g)} for key, g in raw_districts.items()]},
            'shape_repair': {'source_crs': distance_crs, 'original': mapping(bow), 'repaired': mapping(repaired),
                             'original_valid': bow.is_valid, 'repaired_valid': repaired.is_valid,
                             'original_area_m2': transform(to_area, bow).area,
                             'repaired_area_m2': transform(to_area, repaired).area},
            'matches': station_matches, 'coverage_geometry': mapping(transform(to_source, coverage)),
            'intersecting_district_population': sum(row['population'] for row in per_district if row['intersecting_station_ids']),
            'clipped_area_before_union_m2': sum(transform(to_area, buffer.intersection(domain)).area for buffer in buffers),
            'inside_only_area_m2': transform(to_area, union_all(buffers[:2]).intersection(domain)).area,
            'coverage_area_m2': transform(to_area, coverage).area, 'domain_area_m2': transform(to_area, domain).area,
            'districts': per_district,
            'population_coverage': sum(row['covered_population'] for row in per_district) / sum(populations.values())}


def partition(d, source_digest, output):
    import pyarrow.dataset as ds

    selected = d.loc[d.month.between(0, 7), ['id', 'district', 'month', 'x', 'wage']].copy()
    if selected.duplicated(['district', 'month']).any():
        raise ValueError('District-month must be a unique partition key')
    windows = {'period-00': (0, 1), 'period-01': (2, 7), 'period-02': (8, 8)}
    draws = seeded_records(selected.id.tolist(), list(windows), 1709)
    records = {}
    for name, (start, end) in sorted(windows.items()):
        rows = selected.loc[selected.month.between(start, end)]
        file = output / (name + '.parquet')
        rows.to_parquet(file, index=False)
        y = rows.wage
        records[name] = {'path': file.name, 'input_sha256': source_digest, 'sha256': digest(file.read_bytes()),
            'window': [start, end], 'status': 'complete', 'ids': rows.id.tolist(), 'n': len(rows),
            'sum': math.fsum(y), 'sum_square': math.fsum(y * y),
            'centered_sum_square': math.fsum((y - y.mean())**2) if len(y) else 0., 'random_stream': draws[name]}
    paths = [str(output / record['path']) for record in records.values()]
    reconstructed = ds.dataset(paths, format='parquet').to_table(
        columns=['id', 'district', 'month', 'x', 'wage'], filter=ds.field('month') <= 7).to_pandas()
    reconstructed = reconstructed.sort_values(['district', 'month'])
    if reconstructed.duplicated(['district', 'month']).any():
        raise ValueError('Partition outputs overlap on the district-month key')
    by_district = reconstructed.groupby('district')
    lag = by_district.wage.shift().where(by_district.month.diff().eq(1))
    n = sum(entry['n'] for entry in records.values())
    if not n:
        raise ValueError('Partition aggregate requires a populated analysis window')
    total = math.fsum(entry['sum'] for entry in records.values())
    sum_square = math.fsum(entry['sum_square'] for entry in records.values())
    # The merge uses each partition's centered variance and a between-partition term.
    mean = total / n
    variance = math.fsum(entry['centered_sum_square'] + entry['n'] * (entry['sum']/entry['n'] - mean)**2
                        for entry in records.values() if entry['n']) / n
    return {'inputs': {'sha256': source_digest, 'columns': list(selected), 'window': [0, 7]},
            'partitions': records, 'scan_order': [Path(path).name for path in paths],
            'n': n, 'sum': total, 'sum_square': sum_square, 'mean': mean, 'variance': variance,
            'quantiles': reconstructed.wage.quantile([.05, .5, .95]).tolist(),
            'lag': [{'id': identity, 'previous': float(previous)} for identity, previous in zip(reconstructed.id, lag)
                    if pd.notna(previous)]}


def query(d, output):
    score_min = 20
    unavailable_month = 3
    panel = d[['district', 'month', 'id']].reset_index(drop=True)
    attributes = d.loc[d.capacity.ge(score_min) & d.month.ne(unavailable_month), ['id', 'capacity']].rename(columns={'capacity': 'score'})
    version = 'synthetic-workforce-v1'
    statements = '''SELECT p.month, COUNT(*) AS n_rows, COUNT(DISTINCT p.district) AS n_districts,
     COUNT(a.score) AS n_score,
     COUNT(CASE WHEN a.score >= 34 THEN 1 END) AS high_count,
     COUNT(CASE WHEN a.score >= 34 THEN 1 END) * 1.0 / NULLIF(COUNT(a.score), 0) AS high_share
     FROM panel AS p LEFT JOIN attributes AS a ON p.id = a.id
     WHERE p.month BETWEEN 0 AND 7 GROUP BY p.month ORDER BY p.month'''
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
        pilot_panel = panel.loc[panel.month.le(1)]
        pilot_attributes = attributes.loc[attributes.id.isin(pilot_panel.id)]
        for name, table in [('panel', pilot_panel), ('attributes', pilot_attributes)]:
            table.to_parquet(pilot / tables[name]['path'], index=False)
        pilot_spec = {**spec, 'tables': {k: {**v, 'sha256': digest((pilot / v['path']).read_bytes())}
                                       for k, v in tables.items()}}
        pilot_result, _, _ = sql_frame(pilot, pilot_spec)
    return {'version': version, 'right_filter': {'score_gte': score_min, 'unavailable_month': unavailable_month}, 'execution': trace,
            'rows': reduced.astype(object).where(pd.notna(reduced), None).to_dict('records'),
            'pilot': pilot_result.astype(object).where(pd.notna(pilot_result), None).to_dict('records')}, times
