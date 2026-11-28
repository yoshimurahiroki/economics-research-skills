"""Independent numerical stages: equivalence, overlap and DAG resource allocation."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))
import research


STORE = '.agents/state/team.json'
FIT = '''import json, os, sys, time
from pathlib import Path

mode, *args = sys.argv[1:]
if mode == 'sum':
    values = [json.loads(Path(p).read_text())['slope'] for p in args[1:]]
    Path(args[0]).write_text(json.dumps({'sum': sum(values), 'fits': len(values)}))
else:
    i, output, timing, delay = args
    start = time.monotonic_ns()
    # Closed-form OLS on a constructed sample; a fixed wait gives identical
    # independent jobs with measurable wall-clock intervals on any interpreter.
    x = range(-100, 101)
    slope = sum(j * ((int(i) + 1) * j + 3) for j in x) / sum(j*j for j in x)
    time.sleep(float(delay))
    if mode == 'fail':
        sys.exit(7)
    end = time.monotonic_ns()
    Path(output).write_text(json.dumps({'slope': slope,
        'threads': {name: os.environ.get(name) for name in (
            'RESEARCH_WORKERS', 'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS')}}))
    Path(timing).write_text(json.dumps([start, end]))
'''


def fit_stage(sid, index, *, delay=0.8, mode='fit', **fields):
    return {'id': sid, 'inputs': ['fit_fixture.py'], 'depends': {},
            'outputs': {'result': 'fit.json', 'timing': 'timing.json'},
            'argv': [sys.executable, '{root}/fit_fixture.py', mode, str(index),
                     '{out:result}', '{out:timing}', str(delay)], **fields}


def prepare(root, stages, pipeline='parallel-fixture'):
    root.mkdir()
    (root / 'fit_fixture.py').write_text(FIT)
    manifest = {'pipeline': pipeline, 'stages': stages}
    (root / 'manifest.json').write_text(json.dumps(manifest))
    return manifest


def output(root, result, name):
    return json.loads((root / result['outputs'][name]).read_text())


def max_usage(intervals):
    events = [(start, amount) for start, _, amount in intervals]
    events.extend((end, -amount) for _, end, amount in intervals)
    current = peak = 0
    for _, amount in sorted(events):
        current += amount
        peak = max(current, peak)
    return peak


class ParallelStages(unittest.TestCase):
    def execute(self, root, workers):
        started = time.monotonic()
        proc = subprocess.run([sys.executable, str(HARNESS / 'research.py'), '--root', str(root),
                               '--workers', str(workers), 'manifest.json'], capture_output=True, text=True)
        elapsed = time.monotonic() - started
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        return json.loads(proc.stdout), elapsed

    def test_four_fits_and_reuse(self):
        ids = [f'fit-{i}' for i in range(4)]

        def stages(delay):
            rows = [fit_stage(sid, i, delay=delay) for i, sid in enumerate(ids)]
            rows.append({'id': 'sum', 'inputs': ['fit_fixture.py'],
                         'depends': {sid: ['result'] for sid in ids}, 'outputs': {'result': 'sum.json'},
                         'argv': [sys.executable, '{root}/fit_fixture.py', 'sum', '{out:result}',
                                  *['{dep:' + sid + ':result}' for sid in ids]]})
            return rows
        with tempfile.TemporaryDirectory() as directory:
            serial_root, parallel_root = (Path(directory) / name for name in ('serial', 'parallel'))
            # The serial run needs no overlap; the parallel jobs wait 0.5 s, and the recorded start
            # and end times of the four jobs show whether their intervals overlap.
            prepare(serial_root, stages(0))
            prepare(parallel_root, stages(0.5))
            serial, serial_seconds = self.execute(serial_root, 1)
            parallel, parallel_seconds = self.execute(parallel_root, 4)
            peaks = []
            for root, result in ((serial_root, serial), (parallel_root, parallel)):
                self.assertEqual(list(result), [*ids, 'sum'])
                self.assertTrue(all(row['status'] == 'executed' for row in result.values()), result)
                peaks.append(max_usage([(*output(root, result[sid], 'timing'), 1) for sid in ids]))
                self.assertEqual(output(root, result['sum'], 'result'), {'sum': 10.0, 'fits': 4})
            for i, sid in enumerate(ids):
                a = output(serial_root, serial[sid], 'result')
                b = output(parallel_root, parallel[sid], 'result')
                self.assertEqual(a, b)
                self.assertEqual(b['slope'], i + 1)
                self.assertEqual(set(b['threads'].values()), {'1'})
            bound = research.available_resources('cpu', 4, 0, 0)['bounded_workers']
            self.assertEqual(peaks[0], 1)
            self.assertLessEqual(peaks[1], bound)
            if bound > 1:
                self.assertGreater(peaks[1], 1)
            print(f'4 synthetic fits: serial={serial_seconds:.3f}s, parallel={parallel_seconds:.3f}s, '
                  f'peak={peaks[0]}->{peaks[1]}, bounded_workers={bound}, estimates_equal=4/4', flush=True)
            reused, _ = self.execute(parallel_root, 4)
            self.assertEqual({sid: row['task'] for sid, row in reused.items()},
                             {sid: row['task'] for sid, row in parallel.items()})
            self.assertTrue(all(row['status'] == 'reused' for row in reused.values()), reused)

    def test_resource_budgets_and_independent_failure(self):
        budgets = {'cpu-a': (3, 64), 'cpu-b': (2, 64), 'ram-a': (1, 300), 'ram-b': (1, 300)}
        stages = [fit_stage(sid, i, resources={'cpus': cpu, 'memory_mb': memory}, env=env)
                  for i, ((sid, (cpu, memory)), env) in enumerate(zip(budgets.items(), (
                      {'OMP_NUM_THREADS': '3'}, {'RESEARCH_WORKERS': '2'}, {}, {})))]
        stages.extend((fit_stage('failure', 0, mode='fail'),
                       fit_stage('blocked', 0, depends={'failure': ['result']})))
        resources = {'device': 'cpu', 'available_cpus': 4, 'available_memory_bytes': 512 * 1024 * 1024,
                     'minimum_memory_mb': 0, 'memory_per_worker_mb': 0,
                     'requested_workers': 4, 'bounded_workers': 4}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'resources'
            manifest = prepare(root, stages)
            with patch.object(research, 'available_resources', return_value=resources):
                result, failed = research.run(root, STORE, manifest, workers=4)
            self.assertTrue(failed)
            self.assertEqual({key: row['status'] for key, row in result.items()},
                             {**dict.fromkeys(budgets, 'executed'), 'failure': 'failed', 'blocked': 'blocked'})
            intervals = {sid: output(root, result[sid], 'timing') for sid in budgets}
            peak_cpus, peak_memory = (max_usage([(*intervals[sid], requirement[column])
                                               for sid, requirement in budgets.items()]) for column in (0, 1))
            self.assertLessEqual(peak_cpus, 4)
            self.assertLessEqual(peak_memory, 512)
            self.assertEqual(output(root, result['cpu-a'], 'result')['threads'],
                             {'RESEARCH_WORKERS': '1', 'OMP_NUM_THREADS': '3',
                              'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1'})
            self.assertEqual(output(root, result['cpu-b'], 'result')['threads'],
                             {'RESEARCH_WORKERS': '2', 'OMP_NUM_THREADS': '1',
                              'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1'})
            tasks = research.load(root, STORE)
            self.assertEqual(tasks[result['failure']['task']]['outputs']['research:execution']['value']['returncode'], 7)
            print(f'Resource example: peak_cpus={peak_cpus}/4, peak_declared_memory_mib={peak_memory}/512, '
                  'four independent outputs retained, failed descendant blocked', flush=True)


    def test_reproduction_uses_parallel_runner(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / 'project'
            stages = [fit_stage('fit-a', 0, delay=0.25), fit_stage('fit-b', 1, delay=0.25)]
            prepare(root, stages)
            for name in ('harness/research.py', 'harness/state.py', 'harness/local_checks.py',
                         'harness/research_evidence.py', 'harness/paragraph.py', 'scripts/route_registry.py'):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(HARNESS.parent / name, target)
            results, _ = self.execute(root, 2)
            config = {'manifest': 'manifest.json', 'tasks': {sid: row['task'] for sid, row in results.items()},
                      'outputs': {sid: {'result': {'method': 'sha256'}} for sid in results},
                      'allow_inputs': ['fit_fixture.py'], 'allow_env': [], 'interpreters': {}}
            (root / 'package.json').write_text(json.dumps(config))
            package = base / 'package'
            tool = [sys.executable, str(HARNESS / 'reproduction.py')]
            build = subprocess.run([*tool, 'build', '--root', str(root), '--config', 'package.json',
                                    str(package)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
            replay = subprocess.run([*tool, 'reproduce', str(package), '--workers', '2', '--output',
                                     str(base / 'replay')], capture_output=True, text=True)
            self.assertEqual(replay.returncode, 0, replay.stderr + replay.stdout)
            receipt = json.loads(replay.stdout)
            self.assertEqual(set(receipt['compared']), {'fit-a:result', 'fit-b:result'})
            self.assertEqual(receipt['resources']['requested_workers'], 2)
            replay_root = Path(receipt['project'])
            for sid in results:
                self.assertEqual(output(root, results[sid], 'result'),
                                 output(replay_root, receipt['stages'][sid], 'result'))
            print('Reproduction: two packaged parallel-fit outputs match on replay', flush=True)


if __name__ == '__main__':
    unittest.main()
