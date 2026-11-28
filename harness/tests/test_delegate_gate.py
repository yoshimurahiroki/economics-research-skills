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
import json, os, pathlib, re
REPORT = {'ja': ['結論', '分かったこと', '実施', '保存', '残り', '判断を求める事項'],
          'en': ['Result', 'Findings', 'Work', 'Saved', 'Remaining', 'Decisions']}
DIRTY = re.compile(r'(?:作業ツリー差分|working-tree changes)\\D{0,4}(\\d+)', re.I)

def sections(body):
    parts = re.split(r'^## (.+)$', body, flags=re.M)
    return [(name, content.strip()) for name, content in zip(parts[1::2], parts[2::2])]

def repository_state(cwd):
    assert pathlib.Path(cwd) == pathlib.Path(os.environ['GATE_REPO'])
    changed = json.loads(os.environ.get('GATE_DIRTY', os.environ['GATE_DIFF']))
    changed += json.loads(os.environ['GATE_UNTRACKED'])
    return pathlib.Path(cwd), 'academic-features', os.environ['GATE_BASE'], dict.fromkeys(changed, ['fixture'])

def lint_report(body, cwd, *, repository):
    assert pathlib.Path(cwd) == pathlib.Path(os.environ['GATE_REPO'])
    root, branch, head, changed = repository
    assert (root, branch, head) == (pathlib.Path(cwd), 'academic-features', os.environ['GATE_BASE'])
    print('report checked: ' + body)
    print('checked paths: ' + json.dumps(sorted(changed)))
    if body == 'bad':
        raise SystemExit(3)
    saved = dict(sections(body)).get('Saved', '')
    stated = DIRTY.search(saved)
    return [{'code': 'SAVED_CHANGES', 'expected': len(changed)}] if stated and int(stated[1]) != len(changed) else []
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

    def after_snapshot(self, package, *paths, head=BASE, branch='academic-features'):
        snapshot = self.series / f'{package}-git-after.txt'
        snapshot.write_text(f'time: now\ners branch:\n{branch}\ners HEAD:\n{head}\ners status:\n'
                            + ''.join(f' M {name}\n' for name in paths) + 'exit: 0\n')

    def report_log(self, package):
        return (self.evidence(package) / 'report.log').read_text()

    def test_each_report_counts_its_own_dirty_paths(self):
        self.table(['P1', '1', 'Source', 'source dir', self.good, ''],
                   ['P2', '1', 'Peer', 'peer.py', self.good, ''])
        self.env['GATE_DIFF'] = json.dumps(['source dir/changed file.py', 'source dir/committed.py'])
        self.env['GATE_DIRTY'] = json.dumps(['source dir/changed file.py'])
        for package in ('P1', 'P2'):
            self.report(package, '## Saved\npackage working-tree changes: 1\n')
        result, output = self.gate()
        self.assertEqual(result, 0, output)
        self.assertEqual(self.receipt('P1')['scope']['owned'],
                         ['source dir/changed file.py', 'source dir/committed.py'])
        self.assertIn('checked paths: ["source dir/changed file.py"]', self.report_log('P1'))
        self.assertIn('checked paths: ["peer.py"]', self.report_log('P2'))

    def test_legacy_report_count_is_verified_against_post_run_snapshot(self):
        self.table(['P1', '1', 'Source', 'source dir', self.good, ''],
                   ['P2', '1', 'Peer', 'peer.py;another.py', self.good, ''])
        original = '## Saved\nworking-tree changes: 2\n'
        self.report('P1', original)
        self.env['GATE_UNTRACKED'] = json.dumps(['peer.py', 'another.py'])
        self.after_snapshot('P1', 'source dir/changed file.py', 'peer.py')
        result, output = self.gate('P1')
        self.assertEqual(result, 0, output)
        self.assertIn('working-tree changes: 1', self.report_log('P1'))
        self.assertEqual((self.series / 'reports/P1.md').read_text(), original)
        self.assertEqual(self.receipt('P1')['report']['exit'], 0)

    def test_unverified_or_explicitly_wrong_count_still_fails(self):
        self.table(['P1', '1', 'Source', 'source dir', self.good, ''],
                   ['P2', '1', 'Peer', 'peer.py', self.good, ''])
        for scenario in ('no snapshot', 'wrong count', 'wrong head', 'wrong branch',
                         'different owned path', 'explicit package count'):
            with self.subTest(scenario=scenario):
                snapshot = self.series / 'P1-git-after.txt'
                if snapshot.exists():
                    snapshot.unlink()
                if scenario != 'no snapshot':
                    path = 'source dir/missing.py' if scenario == 'different owned path' else 'source dir/changed file.py'
                    self.after_snapshot('P1', path, 'peer.py',
                                        head='b' * 40 if scenario == 'wrong head' else BASE,
                                        branch='other' if scenario == 'wrong branch' else 'academic-features')
                count = 3 if scenario == 'wrong count' else 2
                qualifier = 'package ' if scenario == 'explicit package count' else ''
                self.report('P1', f'## Saved\n{qualifier}working-tree changes: {count}\n')
                result, output = self.gate('P1')
                self.assertNotEqual(result, 0, output)
                self.assertEqual(self.receipt('P1')['report']['status'], 'failed')
                self.assertIn('SAVED_CHANGES', self.report_log('P1'))

    def test_repo_contained_series_outputs_belong_to_their_packages(self):
        self.series = self.repo / 'series'
        (self.series / 'impl').mkdir(parents=True)
        (self.series / 'reports').mkdir()
        self.table(['P1', '1', 'Source', 'source dir', self.good, ''],
                   ['P2', '1', 'Peer', 'peer.py', self.good, ''])
        self.env['GATE_UNTRACKED'] = json.dumps(['peer.py', 'series/impl/P1/evidence.json',
                                                'series/P1-progress.md', 'series/reports/P1.md',
                                                'series/impl/P2/evidence.json', 'series/reports/P2.md'])
        self.report('P1', '## Saved\npackage working-tree changes: 4\n')
        self.report('P2', '## Saved\npackage working-tree changes: 3\n')
        result, output = self.gate('--repo', str(self.repo), '--base', BASE)
        self.assertEqual(result, 0, output)
        mine = ['series/P1-progress.md', 'series/impl/P1/evidence.json', 'series/reports/P1.md',
                'source dir/changed file.py']
        peers = ['peer.py', 'series/impl/P2/evidence.json', 'series/reports/P2.md']
        self.assertEqual(self.receipt('P1')['scope']['owned'], mine)
        self.assertEqual(self.receipt('P1')['scope']['peers'], peers)
        self.assertIn('checked paths: ' + json.dumps(mine), self.report_log('P1'))
        self.assertIn('checked paths: ' + json.dumps(peers), self.report_log('P2'))

    def test_actual_conduct_retains_other_report_checks_and_real_evidence_roots(self):
        self.table(['P1', '1', 'Source', 'source dir', self.good, ''],
                   ['P2', '1', 'Peer', 'peer.py;another.py', self.good, ''])
        row = delegate_ticket.load_packages(self.series)['P1']
        self.after_snapshot('P1', 'source dir/changed file.py', 'peer.py')
        (self.repo / 'peer.py').touch()
        (self.series / 'impl/P1').mkdir()
        (self.series / 'impl/P1/evidence.txt').touch()
        original = f'''## 結論
この係数は正である。

## 分かったこと
係数は0.5です。

## 実施
| 操作 | 対象 | 結果 | 証拠 |
| --- | --- | --- | --- |
| 記録 | `peer.py` | 追記 | `../series/impl/P1/evidence.txt` |
| 記録 | `missing.py` | 追記 | `../series/impl/P1/evidence.txt` |

## 保存
academic-features {BASE} 作業ツリー差分 2件

## 残り
1件
- 修正を担当者へ渡す。

## 判断を求める事項
0件
'''
        paths = dict.fromkeys(['source dir/changed file.py', 'peer.py', 'another.py'], ['fixture'])
        repository = (self.repo, 'academic-features', BASE, paths)
        conduct = delegate_ticket.load_conduct(REPO)
        before = conduct.lint_report(original, self.repo, repository=repository, runs={})
        scoped_text, scoped_repository, _ = delegate_gate.report_view(
            conduct, original, row, self.series, self.repo, repository)
        after = conduct.lint_report(scoped_text, self.repo, repository=scoped_repository, runs={})
        self.assertEqual(scoped_repository[:3], repository[:3])
        self.assertEqual(scoped_repository[3], {'source dir/changed file.py': ['fixture']})
        self.assertEqual(after, [problem for problem in before if problem['code'] != 'SAVED_CHANGES'])
        self.assertIn('SAVED_CHANGES', {problem['code'] for problem in before})
        self.assertTrue({'PROSE', 'MISSING_PATH', 'REMAINING_RESULT'} <= {problem['code'] for problem in after})
        self.assertEqual([problem['text'] for problem in after if problem['code'] == 'MISSING_PATH'], ['missing.py'])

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
