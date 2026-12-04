"""Smoke check of the research path: intake, one estimator, one figure and publication.

A synthetic project in a temporary directory runs through the research runner. Each protected
property has one case that must fail: a wrong key or denominator, a wrong estimate, a published
number that differs from the adopted result, and a stale pinned version. This file is also the
stage program of the project (`python smoke.py STAGE ...`).
"""
import csv
from collections import Counter
import hashlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
STORE = '.agents/state/smoke.json'
FILES = ['harness/research_artifacts.py', 'harness/research_evidence.py', 'harness/paragraph.py',
         'harness/state.py', 'harness/local_checks.py', 'skills/econ-data/scripts/research.py',
         'skills/econ-data/scripts/research_data.py', 'skills/econ-literature/scripts/research_sources.py',
         'skills/econ-data/templates/data_audit.py']
PROGRAM = 'work/smoke.py'
SOURCE = 'data/source/sales-v1.csv'
TEMPLATE = 'work/summary.md'
RELEASE = 'release.json'
UNIT = 'points per store'

# Two groups of four valid stores plus two voided rows. Each group has equally spaced outcomes, so
# the treated-control difference is 5, the control mean 13, and the HC1 variance of the difference
# is (20/16 + 20/16) * 8/6 = 10/3.
ROWS = ('id,treated,y,status\n'
        's1,0,10,ok\ns2,0,12,ok\ns3,0,14,ok\ns4,0,16,ok\n'
        's5,1,15,ok\ns6,1,17,ok\ns7,1,19,ok\ns8,1,21,ok\n'
        's9,1,90,void\ns10,0,-40,void\n')
EFFECT, CONSTANT, N, SE = 5.0, 13.0, 8, math.sqrt(10 / 3)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=1, sort_keys=True) + '\n', encoding='utf-8')


# ---- stage programs -------------------------------------------------------------------------

def stage_analysis(source, raw, analysis, record, spec, estimate, negatives):
    """Intake with the key audit, then one estimate; the same process runs the two wrong-input cases."""
    import pandas as pd
    sys.path.insert(0, str(ROOT / 'skills/econ-data/templates'))
    sys.path.insert(0, str(ROOT / 'skills/econ-data/scripts'))
    import data_audit
    import research
    frame = pd.read_csv(source, dtype='string', keep_default_na=False)
    codebook = {'status': {'allowed': ['ok', 'void']}}
    report = data_audit.audit(frame, ['id'], codebook, ['y'])
    if report['status'] == 'BLOCK':
        raise SystemExit('intake blocked: ' + '; '.join(report['blocks']))
    shutil.copyfile(source, raw)
    Path(raw).chmod(0o444)
    kept = frame[frame['status'].eq('ok')]
    kept[['id', 'treated', 'y']].to_csv(analysis, index=False)
    counts = kept['treated'].value_counts()
    write_json(record, {
        'version': Path(source).stem.rsplit('-', 1)[1], 'raw_sha256': sha(raw), 'key': ['id'],
        'rows_received': len(frame), 'rows_void': int(frame['status'].eq('void').sum()),
        'rows_analysis': len(kept), 'rows_treated': int(counts['1']), 'rows_control': int(counts['0']),
        'audit': {'status': report['status'], 'blocks': report['blocks']}})
    design = {'method': 'ols', 'id': 'id', 'outcome': 'y', 'exog': ['treated'],
              'population': 'stores with a valid record', 'period': 'one month', 'unit': UNIT,
              'sources': [{'description': 'synthetic sales table'}], 'covariance': {'type': 'HC1'}}
    write_json(spec, {**design, 'data': Path(analysis).name})
    write_json(estimate, research.estimate({**design, 'data': Path(analysis).name}, spec_path=Path(spec)))
    # Wrong inputs: a repeated key, and a sample that keeps the voided rows.
    repeated = frame.copy()
    repeated.loc[1, 'id'] = repeated.loc[0, 'id']
    wrong = Path(analysis).with_name('wrong.csv')
    frame.drop(columns='status').to_csv(wrong, index=False)
    write_json(negatives, {
        'repeated_key': data_audit.audit(repeated, ['id'], codebook, ['y']),
        'voided_sample': research.estimate({**design, 'data': wrong.name}, spec_path=Path(spec))})
    wrong.unlink()


def stage_adopt(estimate, record, result, registry):
    fit, intake = json.loads(Path(estimate).read_text()), json.loads(Path(record).read_text())
    effect, se = fit['coefficients']['treated'], fit['standard_errors']['treated']
    lower, upper = fit['inference']['confidence_intervals']['treated']
    write_json(result, {
        'result_id': 'effect-' + intake['version'],
        'input': {'version': intake['version'], 'sha256': intake['raw_sha256']},
        'statistics': {'effect': {'value': effect, 'unit': UNIT},
                       'n': {'value': fit['observations'], 'unit': 'stores'}}})
    spec = {'confidence_level': .95, 'interval_type': 'HC1 normal', 'specification': 'OLS on a treated dummy',
            'cluster': 'none', 'n': fit['observations'], 'n_clusters': fit['observations'], 'unit': UNIT,
            'sample': 'valid stores', 'fixed_effects': [], 'outcome': 'y'}
    rows = [{'term': 'treated', 'estimate': effect, 'se': se, 'lower': lower, 'upper': upper}]
    block = {'figure_id': 'fig-effect', 'kind': 'coefficient', 'rows': rows, 'metadata': {'coordinate_type': 'coefficient', **spec}}
    write_json(registry, {'schema': 'research-artifact-registry-v1', 'records': {
        'smoke': {'source_result': {'schema': 'smoke-v1', 'computation': {}, 'displays': {'effect': block}}}}})


def stage_pin(result, release):
    saved = json.loads(Path(result).read_text())
    write_json(release, {'result_id': saved['result_id'], 'result_sha256': sha(result),
                         'input_sha256': saved['input']['sha256']})


# ---- checks ---------------------------------------------------------------------------------

def read_rows(path):
    with Path(path).open(encoding='utf-8', newline='') as handle:
        return list(csv.DictReader(handle))


def check_key(audit):
    assert audit['status'] != 'BLOCK', 'key: ' + '; '.join(audit['blocks'])


def check_intake(source, out):
    rows = read_rows(source)
    ids = [row['id'] for row in rows]
    assert '' not in ids and len(set(ids)) == len(ids), 'key: id is not unique'
    record = json.loads(out['record'].read_text())
    check_key(record['audit'])
    counts = (len(rows), sum(row['status'] == 'void' for row in rows), sum(row['status'] == 'ok' for row in rows))
    assert (record['rows_received'], record['rows_void'], record['rows_analysis']) == counts, 'denominator differs from the source'
    assert record['rows_treated'] + record['rows_control'] == record['rows_analysis'] == N, 'denominator is not the analysis sample'
    analysis = read_rows(out['analysis'])
    assert len(analysis) == record['rows_analysis'] and Counter(row['id'] for row in analysis) == Counter(
        row['id'] for row in rows if row['status'] == 'ok'), 'analysis rows differ from the record'
    assert record['raw_sha256'] == sha(out['raw']) == sha(source), 'saved raw data differs from the source'
    assert not out['raw'].stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH), 'saved raw data is writable'


def check_estimate(fit):
    c, se = fit['coefficients'], fit['standard_errors']
    assert math.isclose(c['treated'], EFFECT, abs_tol=1e-9), f"estimate: effect {c['treated']} != {EFFECT}"
    assert math.isclose(c['const'], CONSTANT, abs_tol=1e-9), f"estimate: constant {c['const']} != {CONSTANT}"
    assert math.isclose(se['treated'], SE, rel_tol=1e-9), f"estimate: se {se['treated']} != {SE}"
    assert fit['observations'] == N, f"estimate: n {fit['observations']} != {N}"


def check_figure(root, gallery_path, fit):
    import research_artifacts as artifacts
    from matplotlib.collections import LineCollection
    _, gallery = artifacts.gallery_registry(root, gallery_path)
    item = gallery['items']['fig-effect']
    marks = {row['mark']: row for row in item['coordinate_table']['rows']}
    lower, upper = fit['inference']['confidence_intervals']['treated']
    effect = fit['coefficients']['treated']
    assert math.isclose(marks['point']['y'], effect, abs_tol=1e-12), 'figure: saved point differs from the estimate'
    assert (marks['interval']['lower'], marks['interval']['upper']) == (lower, upper), 'figure: saved interval differs from the estimate'
    axis = artifacts.gallery_plot(item).axes[0]
    drawn = [tuple(s[:, 0]) for c in axis.collections if isinstance(c, LineCollection) for s in c.get_segments()]
    assert drawn == [(lower, upper)], f'figure: drawn interval {drawn} differs from the saved coordinates'
    points = [c.get_offsets()[0][0] for c in axis.collections if not isinstance(c, LineCollection)]
    assert len(points) == 1 and math.isclose(points[0], marks['point']['y'], abs_tol=1e-12), 'figure: drawn point differs from the saved coordinates'


def check_publication(published, result_path):
    result = json.loads(result_path.read_text())
    effect, count = result['statistics']['effect']['value'], result['statistics']['n']['value']
    numbers = [float(value) for value in re.findall(r'-?\d+\.\d+|-?\d+', published.read_text())]
    assert numbers == [round(effect, 2), count], f'publication: numbers {numbers} differ from the adopted result'


def check_pin(pins, result_path):
    result = json.loads(result_path.read_text())
    assert pins['result_id'] == result['result_id'], f"version: result {result['result_id']} is not the pinned {pins['result_id']}"
    assert pins['result_sha256'] == sha(result_path), 'version: result bytes differ from the pin'
    assert pins['input_sha256'] == result['input']['sha256'], 'version: input data differs from the pin'


def must_fail(operation, phrase):
    try:
        operation()
    except (AssertionError, SystemExit, ValueError) as error:
        assert phrase in str(error), f'rejected for another reason: {error}'
        print(f'  rejected: {error}')
    else:
        raise AssertionError('accepted a violation: ' + phrase)


# ---- driver ---------------------------------------------------------------------------------

def manifest(python):
    def stage(stage_id, inputs, depends, outputs, argv):
        return {'id': stage_id, 'inputs': inputs, 'depends': depends, 'outputs': outputs,
                'argv': [python, *argv], 'inherit_env': ['PATH']}
    program = '{root}/' + PROGRAM
    return {'pipeline': 'smoke', 'stages': [
        stage('analysis', [PROGRAM, SOURCE, *FILES[5:]], {},
              {'raw': 'raw/sales.csv', 'analysis': 'analysis.csv', 'record': 'record.json', 'spec': 'spec.json',
               'estimate': 'estimate.json', 'negatives': 'negatives.json'},
              [program, 'analysis', '{root}/' + SOURCE, '{out:raw}', '{out:analysis}', '{out:record}', '{out:spec}',
               '{out:estimate}', '{out:negatives}']),
        stage('adopt', [PROGRAM], {'analysis': ['estimate', 'record']}, {'result': 'result.json', 'registry': 'registry.json'},
              [program, 'adopt', '{dep:analysis:estimate}', '{dep:analysis:record}', '{out:result}', '{out:registry}']),
        stage('gallery', FILES[:5], {'adopt': ['registry']}, {'gallery': 'gallery.json'},
              ['{root}/harness/research_artifacts.py', 'gallery', 'register', '--root', '{root}',
               '--registry', '{dep:adopt:registry}', '--output', '{out:gallery}', '--no-render']),
        stage('pin', [PROGRAM], {'adopt': ['result']}, {'release': 'release.json'},
              [program, 'pin', '{dep:adopt:result}', '{out:release}']),
        {'id': 'publish', 'inputs': [TEMPLATE], 'depends': {'adopt': ['result']}, 'outputs': {'source': 'summary.md'},
         'render': {'template': TEMPLATE, 'output': 'source', 'statistics': {
             'effect': {'stage': 'adopt', 'output': 'result', 'key': ['statistics', 'effect'], 'unit': UNIT, 'format': '.2f'},
             'n': {'stage': 'adopt', 'output': 'result', 'key': ['statistics', 'n'], 'unit': 'stores', 'format': '.0f'}}}},
    ]}


def run_project(root):
    command = [sys.executable, str(ROOT / 'harness/research.py'), '--root', str(root), '--store', STORE, 'project.json']
    # The state CLI builds a large argparse tree; a C locale skips its gettext catalogue search.
    done = subprocess.run(command, capture_output=True, text=True, env={**os.environ, 'LC_ALL': 'C', 'LANGUAGE': ''})
    if done.returncode:
        raise AssertionError(done.stdout + done.stderr)
    return json.loads(done.stdout)


def prepare(root):
    for name in FILES:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, root / name)
    (root / SOURCE).parent.mkdir(parents=True)
    (root / SOURCE).write_text(ROWS, encoding='utf-8')
    (root / PROGRAM).parent.mkdir(parents=True)
    shutil.copyfile(Path(__file__), root / PROGRAM)
    (root / TEMPLATE).write_text('The treated mean exceeds the control mean by {{stat:effect}} (n = {{stat:n}}).\n', encoding='utf-8')
    write_json(root / 'project.json', manifest(sys.executable))


def preload():
    """Import the figure libraries while the runner executes; the environment is slow to read."""
    sys.path.insert(0, str(ROOT / 'harness'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot
    import research_artifacts


def main():
    loader = threading.Thread(target=preload)
    loader.start()
    with TemporaryDirectory(prefix='ers-smoke-', dir='/tmp') as directory:
        root = Path(directory).resolve()
        prepare(root)
        run = run_project(root)
        assert all(stage['status'] == 'executed' for stage in run.values()), run
        loader.join()
        out = {stage: {name: root / path for name, path in done['outputs'].items()} for stage, done in run.items()}
        fit = json.loads(out['analysis']['estimate'].read_text())
        source = root / SOURCE

        check_intake(source, out['analysis'])
        check_estimate(fit)
        check_figure(root, run['gallery']['outputs']['gallery'], fit)
        check_publication(out['publish']['source'], out['adopt']['result'])
        check_pin(json.loads(out['pin']['release'].read_text()), out['adopt']['result'])
        print('smoke: intake, estimate, figure and publication pass')

        print('negative cases')
        negatives = json.loads(out['analysis']['negatives'].read_text())
        must_fail(lambda: check_key(negatives['repeated_key']), 'share a key')
        record = out['analysis']['record']
        original = record.read_text()
        tampered = json.loads(original)
        tampered['rows_analysis'] += 1
        record.write_text(json.dumps(tampered))
        must_fail(lambda: check_intake(source, out['analysis']), 'denominator')
        record.write_text(original)
        must_fail(lambda: check_estimate(negatives['voided_sample']), 'estimate: effect')
        published = out['publish']['source']
        text = published.read_text()
        published.write_text(text.replace('5.00', '5.50'))
        must_fail(lambda: check_publication(published, out['adopt']['result']), 'differ from the adopted result')
        published.write_text(text)
        # The data are revised to version 2; the pin still names version 1.
        revised = root / 'data/source/sales-v2.csv'
        revised.write_text(ROWS.replace('s8,1,21', 's8,1,22'))
        newer = json.loads(out['adopt']['result'].read_text())
        newer.update(result_id='effect-v2', input={'version': 'v2', 'sha256': sha(revised)})
        newer['statistics']['effect']['value'] = 5.25
        current = root / 'result-v2.json'
        write_json(current, newer)
        must_fail(lambda: check_pin(json.loads(out['pin']['release'].read_text()), current), 'version:')
        print('smoke negatives: 5 of 5 rejected for the intended reason')


if __name__ == '__main__':
    stages = {'analysis': stage_analysis, 'adopt': stage_adopt, 'pin': stage_pin}
    if len(sys.argv) > 1 and sys.argv[1] in stages:
        stages[sys.argv[1]](*sys.argv[2:])
    else:
        main()
