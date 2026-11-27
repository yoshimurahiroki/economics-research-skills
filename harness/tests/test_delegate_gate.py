#!/usr/bin/env python3
"""Exercise integration evidence with a disposable worktree and read-only Git fixture."""

import contextlib
import csv
import io
import json
import os
from pathlib import Path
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


BASE = 'a' * 40


class DelegateGateTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / 'ers'
        self.series = self.root / 'series'
        self.bin = self.root / 'bin'
        for directory in (self.repo / 'hooks', self.repo / 'runtime',
                          self.series / 'impl', self.series / 'reports', self.bin):
            directory.mkdir(parents=True)
        (self.repo / 'runtime/HANDOFF.md').touch()
        (self.series / 'impl/stage-base.txt').write_text(BASE + '\n')
        self.executable(self.bin / 'git', '''
import json, os, sys
args = sys.argv[1:]
if args[:1] == ['-C']:
    os.chdir(args[1])
    args = args[2:]
assert os.getcwd() == os.environ['GATE_REPO']
command = args[0]
if command == 'rev-parse':
    print(os.environ['GATE_BASE'])
elif command == 'diff':
    assert '-z' in args and os.environ['GATE_BASE'] in args
    sys.stdout.buffer.write(b''.join(os.fsencode(name) + b'\\0'
                                    for name in json.loads(os.environ['GATE_DIFF'])))
elif command == 'ls-files':
    assert '-z' in args and '--others' in args
    sys.stdout.buffer.write(b''.join(os.fsencode(name) + b'\\0'
                                    for name in json.loads(os.environ['GATE_UNTRACKED'])))
else:
    sys.exit('unexpected Git operation: ' + repr(args))
''')
        self.executable(self.bin / 'pixi', '''
import os, sys
assert os.getcwd() == os.environ['GATE_REPO']
assert sys.argv[1:3] == ['run', '--locked']
print('pixi test environment', flush=True)
os.execvp(sys.argv[3], sys.argv[3:])
''')
        (self.repo / 'hooks/conduct.py').write_text('''
import os, pathlib, sys
assert sys.argv[1] == 'report'
assert sys.argv[3:] == ['--repo', os.environ['GATE_REPO']]
assert os.getcwd() == os.environ['GATE_REPO']
body = pathlib.Path(sys.argv[2]).read_text()
print('report checked: ' + body)
sys.exit(3 if body == 'bad' else 0)
''')
        (self.repo / 'test input.py').write_text("print('Ran 1 test\\nOK')\n")
        (self.repo / 'zero.py').write_text("print('Ran 0 tests\\nNO TESTS RAN')\n")
        (self.repo / 'fail.py').write_text("import sys\nprint('assertion failed', file=sys.stderr)\nsys.exit(2)\n")
        self.env = {
            'PATH': str(self.bin) + os.pathsep + os.environ['PATH'],
            'GATE_REPO': str(self.repo),
            'GATE_BASE': BASE,
            'GATE_DIFF': json.dumps(['source dir/changed file.py']),
            'GATE_UNTRACKED': json.dumps(['peer.py']),
        }
        self.good = "python 'test input.py'"

    @staticmethod
    def executable(path, code):
        path.write_text(f'#!{sys.executable}\n' + code.lstrip(), encoding='utf-8')
        path.chmod(0o755)

    def table(self, *rows):
        with (self.series / 'packages.tsv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, delimiter='\t', lineterminator='\n')
            writer.writerow(delegate_ticket.COLUMNS)
            writer.writerows(rows)

    def report(self, package, body='ok'):
        (self.series / 'reports' / f'{package}.md').write_text(body, encoding='utf-8')

    def gate(self, *arguments):
        with patch.dict(os.environ, self.env), contextlib.redirect_stdout(io.StringIO()) as output:
            with contextlib.redirect_stderr(io.StringIO()):
                result = delegate.main(['gate', str(self.series), *arguments])
        return result, output.getvalue()

    def evidence(self, package):
        return self.series / 'impl' / package

    def receipt(self, package):
        return json.loads((self.evidence(package) / 'gate.json').read_text())

    def test_scope_and_chained_commands(self):
        self.table(
            ['P1', '1', 'Source', 'source dir', self.good + ' && pixi run --locked ' + self.good, ''],
            ['P2', '1', 'Peer', 'peer.py', self.good, ''],
        )
        self.report('P1')
        self.report('P2')
        result, output = self.gate()
        self.assertEqual(result, 0, output)
        receipt = self.receipt('P1')
        self.assertEqual(receipt['status'], 'passed')
        self.assertEqual(receipt['base'], BASE)
        self.assertEqual(Path(receipt['repo']), self.repo)
        self.assertEqual(receipt['scope']['owned'], ['source dir/changed file.py'])
        self.assertEqual(receipt['scope']['peers'], ['peer.py'])
        self.assertEqual(receipt['scope']['outside'], [])
        self.assertEqual(receipt['report']['exit'], 0)
        self.assertEqual(receipt['tests']['status'], 'passed')
        commands = receipt['tests']['commands']
        self.assertEqual(len(commands), 2)
        self.assertEqual([command['argv'] for command in commands],
                         [['pixi', 'run', '--locked', 'python', 'test input.py']] * 2)
        self.assertEqual(self.receipt('P2')['scope']['peers'], ['source dir/changed file.py'])
        self.assertEqual(self.receipt('P2')['scope']['owned'], ['peer.py'])
        evidence = self.evidence('P1')
        self.assertIn('source dir/changed file.py', (evidence / 'scope.log').read_text())
        self.assertIn('report checked: ok', (evidence / 'report.log').read_text())
        self.assertEqual((evidence / 'gate-tests.log').read_text().count('pixi test environment'), 2)
        summary = (self.series / 'gate-summary.md').read_text()
        self.assertIn('P1', summary)
        self.assertIn('P2', summary)
        self.assertIn('peer.py', summary)

    def test_outside_different_stage_and_report_failure(self):
        self.table(
            ['P1', '1', 'Source', 'source dir', self.good, ''],
            ['P2', '2', 'Later', 'peer.py', self.good, 'P1'],
        )
        self.report('P1', 'bad')
        self.env['GATE_UNTRACKED'] = json.dumps(['peer.py', 'source directory/outside.py'])
        result, output = self.gate('P1', '--repo', str(self.repo), '--base', BASE)
        self.assertNotEqual(result, 0, output)
        receipt = self.receipt('P1')
        self.assertEqual(receipt['status'], 'failed')
        self.assertEqual(receipt['scope']['peers'], [])
        self.assertEqual(set(receipt['scope']['outside']), {'peer.py', 'source directory/outside.py'})
        self.assertEqual(receipt['report']['exit'], 3)
        self.assertIn('report checked: bad', (self.evidence('P1') / 'report.log').read_text())
        self.assertFalse(self.evidence('P2').exists())

    def test_zero_nonzero_and_missing_report(self):
        self.env['GATE_DIFF'] = '[]'
        self.env['GATE_UNTRACKED'] = '[]'
        self.table(
            ['P1', '1', 'Zero', 'zero.py', 'python zero.py', ''],
            ['P2', '1', 'Fail', 'fail.py', 'python fail.py && ' + self.good, ''],
            ['P3', '1', 'Missing report', 'third.py', self.good, ''],
        )
        self.report('P1')
        self.report('P2')
        result, output = self.gate()
        self.assertNotEqual(result, 0, output)
        self.assertEqual(self.receipt('P1')['tests']['status'], 'no_tests')
        self.assertEqual(self.receipt('P1')['tests']['commands'][0]['exit'], 0)
        self.assertIn('NO TESTS RAN', (self.evidence('P1') / 'gate-tests.log').read_text())
        self.assertEqual(self.receipt('P2')['tests']['status'], 'failed')
        self.assertEqual(self.receipt('P2')['tests']['commands'][0]['exit'], 2)
        self.assertEqual(len(self.receipt('P2')['tests']['commands']), 1)
        self.assertIn('assertion failed', (self.evidence('P2') / 'gate-tests.log').read_text())
        self.assertEqual(self.receipt('P3')['status'], 'failed')
        self.assertEqual(self.receipt('P3')['report']['status'], 'missing')
        self.assertTrue((self.evidence('P3') / 'report.log').is_file())

    def test_test_launcher_missing(self):
        self.env['GATE_DIFF'] = '[]'
        self.env['GATE_UNTRACKED'] = '[]'
        self.env['PATH'] = str(self.bin)
        (self.bin / 'pixi').unlink()
        self.table(['P1', '1', 'Source', 'source dir', self.good, ''])
        self.report('P1')
        result, output = self.gate()
        self.assertNotEqual(result, 0, output)
        self.assertEqual(self.receipt('P1')['tests']['status'], 'launch_failed')
        self.assertIn('pixi', (self.evidence('P1') / 'gate-tests.log').read_text())

    def test_baseline_from_run_snapshot(self):
        (self.series / 'impl/stage-base.txt').unlink()
        self.table(['P1', '1', 'Source', 'source dir', self.good, ''],
                   ['P2', '1', 'Peer', 'peer.py', self.good, ''])
        self.report('P1')
        snapshot = self.series / 'P2-git-before.txt'
        snapshot.write_text(f'time: now\nproject HEAD:\n{"b" * 40}\ners HEAD:\n{BASE}\ners status:\n')
        result, output = self.gate('P1')
        self.assertEqual(result, 0, output)
        self.assertEqual(self.receipt('P1')['base'], BASE)
        snapshot.unlink()
        result, output = self.gate('P1')
        self.assertNotEqual(result, 0, output)
        self.assertEqual(self.receipt('P1')['scope']['status'], 'error')
        self.assertIn('missing baseline', self.receipt('P1')['scope']['error'])

    def test_argv_literals_and_quiet_pytest(self):
        self.assertEqual(list(delegate_gate.test_commands("python script.py '&&' '|' &&python other.py")),
                         [['pixi', 'run', '--locked', 'python', 'script.py', '&&', '|'],
                          ['pixi', 'run', '--locked', 'python', 'other.py']])
        with self.assertRaisesRegex(ValueError, 'unsupported shell operator'):
            list(delegate_gate.test_commands('python script.py; python other.py'))
        self.env['GATE_DIFF'] = '[]'
        self.env['GATE_UNTRACKED'] = '[]'
        self.executable(self.bin / 'pytest', 'import sys; sys.exit(5)')
        self.table(['P1', '1', 'Zero', 'zero.py', 'pytest -qq', ''])
        self.report('P1')
        result, output = self.gate('P1')
        self.assertNotEqual(result, 0, output)
        self.assertEqual(self.receipt('P1')['tests']['status'], 'no_tests')
        self.assertEqual(self.receipt('P1')['tests']['commands'][0]['exit'], 5)


if __name__ == '__main__':
    unittest.main()
