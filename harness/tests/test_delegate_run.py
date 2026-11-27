#!/usr/bin/env python3
"""Exercise delegation with short shell workers and a temporary series."""

import json
import os
from pathlib import Path
import select
import shlex
import subprocess
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'harness'))
import delegate_run as runner
import delegate_ticket as ticket

CLI = REPO / 'harness' / 'delegate.py'


class DelegateRunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # Repository discovery uses the same markers as the brief generator.
        for name in ('hooks/conduct.py', 'runtime/HANDOFF.md'):
            marker = self.root / 'ers' / name
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        self.series = self.root / 'series'
        ticket.new_series(self.series)
        self.worker = self.root / 'worker.sh'
        self.env = dict(os.environ, ERS_DELEGATE_CMD=shlex.join(
            ['sh', str(self.worker), str(self.series)]), TZ='Asia/Tokyo')
        self.procs = []
        self.addCleanup(self.cleanup_processes)

    def cleanup_processes(self):
        for proc in reversed(self.procs):
            if proc.poll() is None:
                proc.send_signal(2)
                try:
                    proc.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()

    def setup_packages(self, packages, script, depends=None):
        depends = depends or {}
        with (self.series / 'packages.tsv').open('w', encoding='utf-8') as table:
            table.write('\t'.join(ticket.COLUMNS) + '\n')
            for pkg in packages:
                table.write(f'{pkg}\t1\t{pkg}\t{pkg}.py\tpython test.py\t{depends.get(pkg, "")}\n')
                (self.series / f'{pkg}-prompt.md').write_text(pkg + '\noriginal brief\n',
                                                             encoding='utf-8')
        self.worker.write_text('set -eu\ndir="$1"\nread -r pkg\n' + script, encoding='utf-8')

    def start(self, action, *args, env=None):
        proc = subprocess.Popen([sys.executable, str(CLI), action, str(self.series), *args],
                                cwd=self.root, env=env or self.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.procs.append(proc)
        return proc

    def finish(self, proc, expected=0):
        out, err = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, expected, out + err)
        return out, err

    def state(self, pkg):
        return json.loads((self.series / 'status' / f'{pkg}.json').read_text(encoding='utf-8'))

    def until(self, condition):
        deadline = time.monotonic() + 10
        while not condition():
            if time.monotonic() >= deadline:
                self.fail('condition did not become true')
            time.sleep(0.05)

    def test_slots_dependencies_and_completion_order(self):
        self.setup_packages(['A', 'B', 'C'], '''
case "$pkg" in
A) while [ ! -f "$dir/release-A" ]; do sleep 0.1; done ;;
C) test -f "$dir/reports/B.md" ;;
esac
printf 'done\n' > "$dir/reports/$pkg.md"
''', {'C': 'B'})
        run = self.start('run', 'A', 'B', 'C', '--max', '2', '--stall-seconds', '15')
        self.until(lambda: (self.series / 'status/A.json').exists()
                   and (self.series / 'status/C.json').exists()
                   and self.state('A')['state'] == 'running')
        self.assertTrue(runner.pid_alive(self.state('A')['pid']))
        wait = self.start('wait', 'A', 'B', 'C')
        ready, _, _ = select.select([wait.stdout], [], [], 10)
        self.assertTrue(ready, 'wait must report B before the held A finishes')
        self.assertIn('B: done', wait.stdout.readline())
        self.assertEqual(self.state('A')['state'], 'running')
        _, err = self.finish(self.start('run', 'A'), expected=1)
        self.assertIn('lock held', err)
        self.until(lambda: self.state('C')['state'] == 'done')
        self.assertLessEqual(self.state('B')['ended'], self.state('C')['started'])
        self.assertLessEqual(self.state('A')['started'], self.state('B')['ended'])
        (self.series / 'release-A').touch()
        self.finish(run)
        self.assertEqual(wait.wait(timeout=20), 0)
        # readline() may have buffered the following notification already.
        output = wait.stdout.read()
        wait.stderr.read()
        wait.stdout.close()
        wait.stderr.close()
        self.assertLess(output.index('C: done'), output.index('A: done'))
        self.assertTrue(self.state('A')['started'].endswith('+09:00'))
        for pkg in ('A', 'B', 'C'):
            self.assertEqual(set(self.state(pkg)), set(ticket.STATE_COLUMNS))
            for kind in ('before', 'after', 'diff'):
                self.assertTrue((self.series / f'{pkg}-git-{kind}.txt').is_file())

    def test_retry_preserves_original_brief_and_log(self):
        self.setup_packages(['R'], '''
cat > "$dir/$pkg-seen"
if [ ! -f "$dir/first" ]; then
    touch "$dir/first"
    cp "$dir/$pkg-seen" "$dir/$pkg-first"
    printf 'changed brief\n' > "$dir/$pkg-prompt.md"
    printf 'tokens used\n2,534\n'
else
    cmp "$dir/$pkg-first" "$dir/$pkg-seen"
    printf 'done\n' > "$dir/reports/$pkg.md"
fi
''')
        out, _ = self.finish(self.start('run', 'R'))
        self.assertIn('R: done', out)
        self.assertEqual(self.state('R')['attempt'], 2)
        self.assertIn('2,534', (self.series / 'R-attempt-1.log').read_text())
        self.assertEqual((self.series / 'R-seen').read_text(), 'original brief\n')

    def test_stops_and_exit_codes(self):
        self.setup_packages(['R', 'E', 'S', 'W', 'D'], '''
case "$pkg" in
R) printf '安全上の制約により実施できませんでした。\ntokens used\n2,869\n' ;;
E) printf 'lock held\n'; exit 7 ;;
S) printf 'tokens used\n1,000\n' ;;
W) printf 'warning: ignoring additionalContextLimit\n'; printf 'ok' > "$dir/reports/W.md" ;;
esac
''', {'D': 'R'})
        # An older report does not establish completion of this invocation.
        (self.series / 'reports/R.md').write_text('old report')
        self.finish(self.start('run', 'R', 'E', 'S', 'W', 'D', '--max', '3'), expected=1)
        self.assertEqual((self.state('R')['state'], self.state('R')['attempt']), ('refused', 1))
        self.assertEqual((self.state('E')['state'], self.state('E')['exit']), ('failed', 7))
        self.assertEqual((self.state('S')['state'], self.state('S')['attempt']), ('refused', 3))
        self.assertTrue((self.series / 'S-attempt-1.log').is_file())
        self.assertTrue((self.series / 'S-attempt-2.log').is_file())
        self.assertEqual(self.state('W')['state'], 'done')
        self.assertIn('dependency not done', self.state('D')['reason'])
        self.assertEqual(self.state('D')['attempt'], 0)
        self.finish(self.start('wait'), expected=1)
        invalid = dict(self.env, ERS_DELEGATE_CMD='/nonexistent-delegate-worker')
        self.finish(self.start('run', 'E', env=invalid), expected=1)
        self.assertIn('launch failed', self.state('E')['reason'])

    def test_stall_and_report_activity(self):
        self.setup_packages(['S', 'R'], '''
if [ "$pkg" = S ]; then
    sleep 30
else
    for step in 1 2 3 4 5 6; do
        printf '%s\n' "$step" > "$dir/reports/R.md"
        sleep 0.2
    done
fi
''')
        self.finish(self.start('run', 'S', 'R', '--max', '2', '--stall-seconds', '0.8'), expected=1)
        self.assertEqual(self.state('S')['state'], 'stalled')
        self.assertFalse(runner.pid_alive(self.state('S')['pid']))
        self.assertEqual(self.state('R')['state'], 'done')

    def test_wait_reconciles_abandoned_state(self):
        self.setup_packages(['A'], 'exit 0\n')
        runner.save_state(self.series, dict(package='A', state='running', pid=0, attempt=1,
                                          exit=None, started=runner.timestamp(), ended=None,
                                          reason='worker started'))
        output, _ = self.finish(self.start('wait', 'A'), expected=1)
        self.assertIn('runner missing; recorded PID exited', output)
        self.assertEqual(self.state('A')['state'], 'failed')


if __name__ == '__main__':
    unittest.main()
