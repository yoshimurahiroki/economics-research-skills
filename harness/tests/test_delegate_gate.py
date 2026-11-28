#!/usr/bin/env python3
"""Accept finished tasks by their own changes since the start snapshot, run receipt and declared outputs."""

import contextlib
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'harness'))
import delegate
import delegate_gate
import delegate_ticket

HEADER = ('package', 'files', 'outputs', 'tests', 'depends')


class DelegateGateTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / 'ers'
        self.series = self.root / 'series'
        self.bin = self.root / 'bin'
        for directory in (self.repo, self.series / 'impl', self.series / 'reports', self.series / 'status', self.bin):
            directory.mkdir(parents=True)
        self.git('init', '-q')
        for name in ('owned.py', 'peer.py', 'other.py', 'legacy.py'):
            (self.repo / name).write_text('base\n')
        (self.repo / 'ok.py').write_text("print('Ran 1 test\\nOK')\n")
        (self.repo / 'zero.py').write_text("print('Ran 0 tests\\nNO TESTS RAN')\n")
        (self.repo / 'fail.py').write_text("import sys\nprint('assertion failed', file=sys.stderr)\nsys.exit(2)\n")
        self.git('add', '.')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'base')
        # The stand-in launcher keeps the pixi wrapper contract and counts executions.
        stub = self.bin / 'pixi'
        stub.write_text(f'#!{sys.executable}\nimport os, sys\nassert sys.argv[1:3] == ["run", "--locked"]\n'
                        f'open(os.environ["PIXI_COUNT"], "a").write("x")\nos.execvp(sys.argv[3], sys.argv[3:])\n')
        stub.chmod(0o755)
        self.count = self.root / 'count'
        self.env = {'PATH': str(self.bin) + os.pathsep + os.environ['PATH'], 'PIXI_COUNT': str(self.count)}
        self.good = 'python ok.py'

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.repo), *args], check=True, capture_output=True).stdout

    def table(self, *rows):
        with (self.series / 'packages.tsv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, delimiter='\t', lineterminator='\n')
            writer.writerow(HEADER)
            writer.writerows(rows)

    def report(self, package, body='ok'):
        (self.series / 'reports' / f'{package}.md').write_text(body, encoding='utf-8')

    def status(self, package, state='done', code=0):
        (self.series / 'status' / f'{package}.json').write_text(json.dumps(
            {'package': package, 'state': state, 'exit': code, 'attempt': 1}))

    def cli(self, *arguments):
        with patch.dict(os.environ, self.env), contextlib.redirect_stdout(io.StringIO()) as output:
            with contextlib.redirect_stderr(io.StringIO()):
                result = delegate.main(['gate', str(self.series), '--repo', str(self.repo), *arguments])
        return result, output.getvalue()

    def start(self, *packages):
        self.assertEqual(self.cli('--start', *packages)[0], 0)

    def end(self, *packages):
        self.assertEqual(self.cli('--end', *packages)[0], 0)

    def gate(self, *arguments):
        return self.cli(*arguments)

    def receipt(self, package):
        return json.loads((self.series / 'impl' / package / 'gate.json').read_text())

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def test_own_change_inside_owned_paths_is_accepted(self):
        self.table(['P1', 'owned.py', 'owned.py', self.good, ''])
        self.start('P1')
        self.write('owned.py', 'changed\n')
        self.report('P1')
        self.status('P1')
        result, output = self.gate()
        self.assertEqual(result, 0, output)
        receipt = self.receipt('P1')
        self.assertEqual(receipt['scope']['owned'], ['owned.py'])
        self.assertEqual(receipt['scope']['mode'], 'content')
        self.assertEqual({item['path'] for item in receipt['outputs']['items']}, {'reports/P1.md', 'owned.py'})
        self.assertTrue(all(item['version'] for item in receipt['outputs']['items']))
        self.assertEqual(receipt['run']['status'], 'passed')

    def test_changes_present_before_the_start_are_not_attributed(self):
        self.write('other.py', 'dirty before the task\n')
        (self.repo / 'untracked.py').write_text('x\n')
        self.table(['P1', 'owned.py', '', self.good, ''])
        self.start('P1')
        self.write('owned.py', 'changed\n')
        self.report('P1')
        result, output = self.gate()
        self.assertEqual(result, 0, output)
        scope = self.receipt('P1')['scope']
        self.assertEqual((scope['owned'], scope['outside']), (['owned.py'], []))

    def test_write_outside_owned_paths_is_rejected(self):
        self.table(['P1', 'owned.py', '', self.good, ''])
        self.start('P1')
        self.write('owned.py', 'changed\n')
        self.write('other.py', 'out of scope\n')
        (self.repo / 'new_outside.py').write_text('x\n')
        self.report('P1')
        result, output = self.gate()
        self.assertEqual(result, 1, output)
        receipt = self.receipt('P1')
        self.assertEqual(receipt['scope']['outside'], ['new_outside.py', 'other.py'])
        self.assertIn('2 writes outside the owned paths', receipt['reason'])
        self.assertIn('OUTSIDE other.py', (self.series / 'impl/P1/scope.log').read_text())

    def test_rewriting_a_path_that_was_already_dirty_is_attributed(self):
        self.write('other.py', 'dirty before\n')
        self.table(['P1', 'owned.py', '', self.good, ''])
        self.start('P1')
        self.write('other.py', 'dirty before and rewritten\n')
        self.report('P1')
        self.gate()
        self.assertEqual(self.receipt('P1')['scope']['outside'], ['other.py'])

    def test_committed_changes_count_through_the_head_move(self):
        self.table(['P1', 'owned.py', '', self.good, ''])
        self.start('P1')
        self.write('owned.py', 'changed\n')
        self.write('other.py', 'committed outside\n')
        self.git('add', '.')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'worker')
        self.report('P1')
        self.gate()
        scope = self.receipt('P1')['scope']
        self.assertEqual((scope['owned'], scope['outside']), (['owned.py'], ['other.py']))

    def test_concurrent_peer_changes_belong_to_the_peer(self):
        self.table(['P1', 'owned.py', '', self.good, ''], ['P2', 'peer.py', '', self.good, ''])
        self.start('P1', 'P2')
        self.write('owned.py', 'p1\n')
        self.write('peer.py', 'p2\n')
        self.end('P2')
        self.report('P1')
        self.report('P2')
        result, output = self.gate('P1', 'P2')
        self.assertEqual(result, 0, output)
        self.assertEqual(self.receipt('P1')['scope']['peers'], ['peer.py'])
        self.assertEqual(self.receipt('P2')['scope']['peers'], ['owned.py'])

    def test_peer_path_without_the_peers_own_change_is_outside(self):
        self.table(['P1', 'owned.py', '', self.good, ''], ['P2', 'peer.py', '', self.good, ''])
        self.start('P1')
        self.write('peer.py', 'written by P1\n')
        self.report('P1')
        self.gate('P1')
        self.assertEqual(self.receipt('P1')['scope']['outside'], ['peer.py'])

    def test_run_receipt_must_show_done_with_exit_zero(self):
        self.table(['P1', 'owned.py', '', self.good, ''], ['P2', 'peer.py', '', self.good, ''])
        self.start('P1', 'P2')
        self.report('P1')
        self.report('P2')
        self.status('P1', 'failed', 7)
        self.status('P2')
        result, _ = self.gate()
        self.assertEqual(result, 1)
        self.assertEqual(self.receipt('P1')['reason'], 'run: state failed, exit 7')
        self.assertEqual(self.receipt('P2')['status'], 'passed')

    def test_declared_outputs_must_exist_and_change(self):
        self.table(['P1', 'owned.py;made.py', 'owned.py;made.py', self.good, ''])
        (self.repo / 'made.py').write_text('present at start\n')
        self.start('P1')
        # The report is missing, made.py is unchanged and owned.py is untouched.
        result, _ = self.gate()
        self.assertEqual(result, 1)
        items = {item['path']: item['status'] for item in self.receipt('P1')['outputs']['items']}
        self.assertEqual(items, {'reports/P1.md': 'missing', 'owned.py': 'unchanged', 'made.py': 'unchanged'})
        (self.repo / 'made.py').unlink()
        result, _ = self.gate()
        self.assertEqual({item['path']: item['status'] for item in self.receipt('P1')['outputs']['items']}['made.py'],
                         'missing')

    def test_output_directory_version_follows_its_files(self):
        self.table(['P1', 'products', 'products', self.good, ''])
        (self.repo / 'products').mkdir()
        self.start('P1')
        self.assertIsNone(delegate_gate.version(self.repo / 'products'))
        (self.repo / 'products/a.csv').write_text('1\n')
        first = delegate_gate.version(self.repo / 'products')
        (self.repo / 'products/a.csv').write_text('2\n')
        self.assertNotEqual(first, delegate_gate.version(self.repo / 'products'))

    def test_zero_failing_and_missing_launcher_runs_are_rejected(self):
        self.table(['P1', 'owned.py', '', 'python zero.py', ''],
                   ['P2', 'peer.py', '', 'python fail.py && ' + self.good, ''])
        self.start('P1', 'P2')
        self.report('P1')
        self.report('P2')
        result, _ = self.gate()
        self.assertEqual(result, 1)
        self.assertEqual(self.receipt('P1')['tests']['status'], 'no_tests')
        self.assertEqual(self.receipt('P2')['tests']['status'], 'failed')
        self.assertEqual(len(self.receipt('P2')['tests']['commands']), 1)
        self.assertIn('assertion failed', (self.series / 'impl/P2/gate-tests.log').read_text())
        (self.bin / 'pixi').unlink()
        self.env['PATH'] = str(self.bin)
        self.table(['P1', 'owned.py', '', self.good, ''])
        self.gate('P1')
        self.assertEqual(self.receipt('P1')['tests']['status'], 'launch_failed')

    def test_passed_test_receipt_is_reused_for_same_command_and_inputs(self):
        self.table(['P1', 'owned.py', '', self.good, ''])
        self.start('P1')
        self.write('owned.py', 'changed\n')
        self.report('P1')
        self.gate()
        self.assertEqual(self.count.read_text(), 'x')
        self.gate()
        self.assertEqual(self.count.read_text(), 'x')
        self.assertTrue(self.receipt('P1')['tests']['reused'])
        self.write('owned.py', 'changed again\n')
        self.gate()
        self.assertEqual(self.count.read_text(), 'xx')
        self.assertNotIn('reused', self.receipt('P1')['tests'])

    def test_launcher_records_accepted_in_place_of_snapshots(self):
        self.table(['P1', 'owned.py', '', self.good, ''])
        head = self.git('rev-parse', 'HEAD').decode().strip()

        def porcelain(*names):
            return (f'time: now\nproject HEAD:\n{"b" * 40}\ners branch:\nmain\ners HEAD:\n{head}\ners status:\n'
                    + ''.join(f' M {name}\n' for name in names))
        (self.series / 'P1-git-before.txt').write_text(porcelain('legacy.py'))
        (self.series / 'P1-git-after.txt').write_text(porcelain('legacy.py', 'owned.py', 'other.py') + 'exit: 0\n')
        self.report('P1')
        self.gate()
        scope = self.receipt('P1')['scope']
        self.assertEqual((scope['mode'], scope['owned'], scope['outside']), ('paths', ['owned.py'], ['other.py']))
        self.assertNotIn('legacy.py', scope['outside'])

    def test_missing_start_snapshot_is_reported(self):
        self.table(['P1', 'owned.py', '', self.good, ''])
        self.report('P1')
        result, _ = self.gate()
        self.assertEqual(result, 1)
        self.assertIn('no start snapshot', self.receipt('P1')['reason'])

    def test_argv_literals_and_quiet_pytest(self):
        self.assertEqual(list(delegate_gate.test_commands("python script.py '&&' '|' &&python other.py")),
                         [['pixi', 'run', '--locked', 'python', 'script.py', '&&', '|'],
                          ['pixi', 'run', '--locked', 'python', 'other.py']])
        with self.assertRaisesRegex(ValueError, 'unsupported shell operator'):
            list(delegate_gate.test_commands('python script.py; python other.py'))
        (self.bin / 'pytest').write_text(f'#!{sys.executable}\nimport sys; sys.exit(5)\n')
        (self.bin / 'pytest').chmod(0o755)
        self.table(['P1', 'owned.py', '', 'pytest -qq', ''])
        self.start('P1')
        self.report('P1')
        self.gate()
        self.assertEqual(self.receipt('P1')['tests']['status'], 'no_tests')
        self.assertEqual(self.receipt('P1')['tests']['commands'][0]['exit'], 5)


if __name__ == '__main__':
    unittest.main()
