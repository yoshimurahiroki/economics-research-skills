"""Run authorized delegation packages and collect their completion states."""

import argparse
import csv
import difflib
import fcntl
import json
import math
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime

if __package__:
    from . import delegate_ticket as ticket
else:
    import delegate_ticket as ticket

TERMINAL = {'done', 'refused', 'stalled', 'failed'}
POLL_SECONDS = 0.25
SHORT_RUN = 5000
REFUSAL = re.compile(
    r"できません|安全上の制約|安全上の理由|I can.t help|cannot help|"
    r"cannot assist|can.t assist|cannot comply|can.t comply|"
    r"unable to assist|unable to comply|safety policy|safety restrictions", re.IGNORECASE
)


def timestamp():
    return datetime.now().astimezone().isoformat(timespec='milliseconds')


def state_path(directory, package):
    return directory / 'status' / f'{package}.json'


def read_state(directory, package):
    path = state_path(directory, package)
    if not path.exists():
        return None
    record = json.loads(path.read_text(encoding='utf-8'))
    if record.get('package') != package or set(record) != set(ticket.STATE_COLUMNS):
        raise ValueError(f'{path}: invalid delegation state')
    if record['state'] not in TERMINAL | {'queued', 'running'}:
        raise ValueError(f'{path}: unknown state {record["state"]}')
    return record


def save_state(directory, record):
    path = state_path(directory, record['package'])
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                     dir=path.parent, suffix='.tmp', delete=False) as stream:
        temp = Path(stream.name)
        json.dump(record, stream, ensure_ascii=False)
        stream.write('\n')
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def run_lock(directory):
    (directory / 'status').mkdir(parents=True, exist_ok=True)
    with (directory / 'status' / '.run.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A zombie has exited even if its parent has not collected it.
    try:
        return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0] != 'Z'
    except (OSError, IndexError):
        return True


def signature(path):
    try:
        stat = path.stat()
        return stat.st_ino, stat.st_size, stat.st_mtime_ns
    except FileNotFoundError:
        return None


def git_snapshot(repo, cwd):
    lines = [f'time: {timestamp()}']
    for name, root in [('project', cwd), ('ers', repo)]:
        for title, args in [('branch', ['branch', '--show-current']),
                            ('HEAD', ['rev-parse', 'HEAD']),
                            ('status', ['status', '--porcelain'])]:
            command = ['git', '--no-optional-locks', '-C', str(root), *args]
            result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding='utf-8', errors='replace')
            lines.append(f'{name} {title}:\n{result.stdout.rstrip()}')
            if result.returncode:
                lines.append(f'git exit: {result.returncode}')
    return '\n'.join(lines) + '\n'


def archive_log(directory, package, attempt):
    log = directory / f'{package}.log'
    if log.exists():
        attempt = max(1, attempt)
        while (directory / f'{package}-attempt-{attempt}.log').exists():
            attempt += 1
        log.rename(directory / f'{package}-attempt-{attempt}.log')
    return attempt


def classify(log, code, report, original_report):
    """Return (state, reason, retry) for an exited worker."""
    content = log.read_text(encoding='utf-8', errors='replace')
    # Refusal wording without a current report is a terminal stop, not a
    # transient short run. Preserve the original brief and log for the lead.
    updated = signature(report) not in (None, original_report)
    if not updated and REFUSAL.search(content):
        return 'refused', 'explicit refusal; see log', False
    if code != 0:
        return 'failed', f'worker exit {code}; see log', False
    if updated:
        return 'done', 'worker exited 0 and report updated', False
    tokens = re.findall(r'(?m)^tokens used[ \t]*\n([0-9,]+)[ \t]*$', content)
    short = (int(tokens[-1].replace(',', '')) < SHORT_RUN if tokens
             else log.stat().st_size < SHORT_RUN)
    if short:
        return 'refused', 'short exit without an updated report', True
    return 'failed', 'worker exited 0 without an updated report', False


def stop_worker(process):
    """Stop only the process group created for this attempt."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
    return process.returncode


def emit(record):
    print(f'{record["package"]}: {record["state"]} '
          f'(attempt {record["attempt"]}, exit {record["exit"]}) — {record["reason"]}',
          flush=True)


class Package:
    def __init__(self, directory, package, prompt, prior, repo, cwd):
        self.directory, self.package = directory, package
        self.prompt, self.repo, self.cwd = prompt, repo, cwd
        self.log = directory / f'{package}.log'
        self.report = directory / 'reports' / f'{package}.md'
        self.before = directory / f'{package}-git-before.txt'
        self.after = directory / f'{package}-git-after.txt'
        self.diff = directory / f'{package}-git-diff.txt'
        self.record = dict(package=package, state='queued', pid=os.getpid(),
                           attempt=prior['attempt'] if prior else 0, exit=None,
                           started=None, ended=None, reason='waiting for a slot')
        self.process = None
        self.tries = 0
        self.update()

    def update(self, **fields):
        self.record.update(fields)
        save_state(self.directory, self.record)

    def finish(self, state, reason, code):
        if self.tries:
            after = git_snapshot(self.repo, self.cwd)
            self.after.write_text(after + f'exit: {code}\n', encoding='utf-8')
            self.diff.write_text(''.join(difflib.unified_diff(
                self.before.read_text(encoding='utf-8').splitlines(keepends=True)[1:],
                after.splitlines(keepends=True)[1:],
                fromfile=self.before.name, tofile=self.after.name)), encoding='utf-8')
        self.update(state=state, exit=code, ended=timestamp(), reason=reason)
        emit(self.record)

    def launch(self, command):
        try:
            if not self.tries:
                self.before.write_text(git_snapshot(self.repo, self.cwd), encoding='utf-8')
            number = archive_log(self.directory, self.package, self.record['attempt']) + 1
            self.tries += 1
            self.update(attempt=number, started=timestamp(), ended=None, exit=None)
            self.original_report = signature(self.report)
            with tempfile.TemporaryFile() as prompt, self.log.open('wb') as output:
                prompt.write(self.prompt)
                prompt.seek(0)
                self.process = subprocess.Popen(command, cwd=self.cwd, stdin=prompt,
                                                stdout=output, stderr=subprocess.STDOUT,
                                                start_new_session=True)
            self.last_signatures = (signature(self.log), self.original_report)
            self.last_activity = time.monotonic()
            self.update(state='running', pid=self.process.pid, reason='worker started')
        except OSError as error:
            code = stop_worker(self.process) if self.process is not None else None
            self.process = None
            self.update(pid=None)
            self.finish('failed', f'launch failed: {error}', code)

    def poll(self, command, stall_seconds, max_attempts):
        code = self.process.poll()
        if code is not None:
            state, reason, retry = classify(self.log, code, self.report, self.original_report)
            self.process = None
            if retry and self.tries < max_attempts:
                self.update(state='queued', pid=os.getpid(), exit=code, reason=reason + '; retrying')
                self.launch(command)
            else:
                if retry:
                    reason += '; attempt limit reached'
                self.finish(state, reason, code)
            return
        signatures = (signature(self.log), signature(self.report))
        if signatures != self.last_signatures:
            self.last_signatures, self.last_activity = signatures, time.monotonic()
        elif time.monotonic() - self.last_activity >= stall_seconds:
            code = stop_worker(self.process)
            self.process = None
            self.finish('stalled', f'no log or report update for {stall_seconds:g} seconds', code)


def run(directory, packages, maximum, stall_seconds, max_attempts):
    rows = ticket.load_packages(directory)
    repo, cwd = ticket.find_repo(directory), Path.cwd()
    command = shlex.split(os.environ.get('ERS_DELEGATE_CMD', 'codex exec'))
    if not command:
        raise ValueError('ERS_DELEGATE_CMD is empty')
    if len(set(packages)) != len(packages):
        raise ValueError('duplicate package selection')
    for package in packages:
        if package not in rows:
            raise ValueError(f'unknown package: {package}')
    prompts = {p: (directory / f'{p}-prompt.md').read_bytes() for p in packages}
    (directory / 'reports').mkdir(exist_ok=True)
    with run_lock(directory) as acquired:
        if not acquired:
            raise ValueError(f'{directory}: delegation run already active (lock held)')
        prior = {p: read_state(directory, p) for p in rows}
        for package in packages:
            record = prior[package]
            if (record and (record['state'] not in TERMINAL
                            or record['reason'].startswith('runner missing;'))
                    and pid_alive(record['pid'])):
                raise ValueError(f'{package}: previous execution PID {record["pid"]} still alive')
        tasks = {p: Package(directory, p, prompts[p], prior[p], repo, cwd) for p in packages}
        active = {}
        pending = list(packages)
        try:
            while pending or active:
                for package, task in list(active.items()):
                    task.poll(command, stall_seconds, max_attempts)
                    if task.record['state'] in TERMINAL:
                        del active[package]
                for package in pending[:]:
                    dependencies = ticket.split_list(rows[package]['depends'])
                    records = [(tasks[d].record if d in tasks else prior[d]) for d in dependencies]
                    blocked = [d for d, record in zip(dependencies, records)
                               if record is None or record['state'] in TERMINAL - {'done'}
                               or (d not in tasks and record['state'] != 'done')]
                    task = tasks[package]
                    if blocked:
                        task.finish('failed', 'dependency not done: ' + ', '.join(blocked), None)
                    elif len(active) < maximum and all(r['state'] == 'done' for r in records):
                        task.launch(command)
                        if task.record['state'] == 'running':
                            active[package] = task
                    else:
                        continue
                    pending.remove(package)
                if active or pending:
                    time.sleep(POLL_SECONDS)
        except BaseException:
            for task in tasks.values():
                if task.record['state'] not in TERMINAL:
                    code = stop_worker(task.process) if task.process is not None else None
                    task.finish('failed', 'delegate run interrupted', code)
            raise
    return int(any(task.record['state'] != 'done' for task in tasks.values()))


def wait(directory, packages):
    if not packages:
        packages = sorted(path.stem for path in (directory / 'status').glob('*.json'))
    if not packages:
        raise ValueError(f'{directory}: no delegation states')
    if any(not ticket.IDENTIFIER.fullmatch(p) for p in packages):
        raise ValueError('invalid package selection')
    outstanding = list(dict.fromkeys(packages))
    failed = False
    while outstanding:
        terminal = []
        for package in outstanding:
            record = read_state(directory, package)
            if record is None:
                raise ValueError(f'{package}: no delegation state; start run first')
            if record['state'] not in TERMINAL:
                # The worker can exit before the runner saves its final snapshot.
                # Only reconcile an active record after acquiring the runner lock.
                with run_lock(directory) as acquired:
                    if acquired:
                        record = read_state(directory, package)
                        if record['state'] not in TERMINAL:
                            alive = pid_alive(record['pid'])
                            record.update(state='failed', ended=timestamp(),
                                          reason='runner missing; recorded PID ' +
                                          ('still alive' if alive else 'exited'))
                            save_state(directory, record)
            if record['state'] in TERMINAL:
                terminal.append(record)
        for record in sorted(terminal, key=lambda r: r['ended'] or ''):
            emit(record)
            failed |= record['state'] != 'done'
            outstanding.remove(record['package'])
        if outstanding:
            time.sleep(POLL_SECONDS)
    return int(failed)


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError('must be positive and finite')
    return number


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError('must be positive')
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='operation', required=True)
    launch = commands.add_parser('run')
    launch.add_argument('directory', type=Path)
    launch.add_argument('packages', nargs='+')
    launch.add_argument('--max', type=positive_int, default=1)
    launch.add_argument('--stall-seconds', type=positive, default=1800)
    launch.add_argument('--max-attempts', type=positive_int, default=3)
    collect = commands.add_parser('wait')
    collect.add_argument('directory', type=Path)
    collect.add_argument('packages', nargs='*')
    args = parser.parse_args(argv)
    try:
        if args.operation == 'run':
            previous = signal.getsignal(signal.SIGTERM)

            def interrupt(signum, frame):
                raise KeyboardInterrupt

            signal.signal(signal.SIGTERM, interrupt)
            try:
                return run(args.directory.resolve(), args.packages, args.max,
                           args.stall_seconds, args.max_attempts)
            finally:
                signal.signal(signal.SIGTERM, previous)
        return wait(args.directory.resolve(), args.packages)
    except (OSError, ValueError, csv.Error) as error:
        print(error, file=sys.stderr, flush=True)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    # The standalone entry and the shared CLI both run in the foreground.
    sys.exit(main())
