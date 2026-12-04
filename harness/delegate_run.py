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
    from . import delegate_gate as gate
    from . import delegate_ticket as ticket
else:
    import delegate_gate as gate
    import delegate_ticket as ticket

TERMINAL = {'done', 'refused', 'stalled', 'failed'}
POLL_SECONDS = 0.25
SHORT_RUN = 5000
# Task type -> (reasoning effort, wall-clock cap in seconds per worker command).
# Effort stays at low or medium; high needs a stated hard judgment and ultra is
# unavailable here. Model names are host-specific: set ERS_DELEGATE_MODEL_<ROLE>
# (upper case) or ERS_DELEGATE_MODEL to pick one, otherwise the host default applies.
PROFILES = {
    'retriever': ('low', 300),
    'implementer': ('low', 600),
    'reviewer': ('medium', 600),
    'specialist': ('medium', 900),
    'lead': ('medium', 900),
}
DEFAULT_ROLE = 'implementer'
EFFORTS = ('low', 'medium', 'high')
# Workers often write the report first and keep editing it; 10 s stopped them mid-edit (2026-11-30).
REPORT_GRACE = 120.0
# A series may hold a legitimacy statement; an explicit refusal then reruns once with it placed first.
LEGITIMACY = 'legitimacy.md'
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


def watch_signature(paths):
    """Modification signature of progress and deliverable paths; a directory counts its files."""
    found = []
    for path in paths:
        files = [item for item in path.rglob('*') if item.is_file()] if path.is_dir() else [path]
        found.extend((str(item), signature(item)) for item in files)
    return tuple(found)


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


QUOTATION = re.compile(r'```[\s\S]*?(?:```|\Z)|^[ \t]*>[^\n]*|^(?: {4}|\t)[^\n]*'
                       r'|「[^」\n]*」|『[^』\n]*』|"[^"\n]*"|“[^”\n]*”|`[^`\n]*`', re.M)
TOKENS_LINE = re.compile(r'(?m)^tokens used[ \t]*\n[0-9,]+[ \t]*$')


def final_response(content):
    """The worker's own closing statement: text after the last token count, else the log's tail.

    Fenced code, block quotes, indented transcripts and quotation marks are left out, so a
    refusal wording that the worker only quotes or logs is not the worker's refusal."""
    marks = list(TOKENS_LINE.finditer(content))
    tail = content[marks[-1].end():] if marks else ''
    if not tail.strip():
        tail = content[:marks[-1].start()] if marks else content
    return QUOTATION.sub(' ', tail[-4000:] if len(tail) > 4000 else tail)


def classify(log, code, report, original_report):
    """Return (state, reason, retry) for an exited worker."""
    content = log.read_text(encoding='utf-8', errors='replace')
    # The worker's own refusal without a current report is a terminal stop, not a
    # transient short run. Preserve the original brief and log for the lead.
    updated = signature(report) not in (None, original_report)
    if not updated and REFUSAL.search(final_response(content)):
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


def split_selection(selection, default_role):
    """Return [(package, role)] from PKG or PKG:ROLE selections."""
    chosen = []
    for item in selection:
        package, _, role = item.partition(':')
        role = role or default_role
        if role not in PROFILES:
            raise ValueError(f'{item}: unknown task type {role}; use {", ".join(PROFILES)}')
        chosen.append((package, role))
    return chosen


def plan_worker(role, effort=None, hard_reason=None, cap=None, environ=None):
    """Return the launch plan (command, environment, effort, model, cap) for a task type."""
    environ = os.environ if environ is None else environ
    default_effort, default_cap = PROFILES[role]
    effort = effort or default_effort
    if effort not in EFFORTS:
        raise ValueError(f'effort {effort} is outside {", ".join(EFFORTS)}')
    if effort == 'high' and not hard_reason:
        raise ValueError('effort high needs --hard-reason naming the hard judgment')
    cap = cap or default_cap
    model = (environ.get(f'ERS_DELEGATE_MODEL_{role.upper()}')
             or environ.get('ERS_DELEGATE_MODEL') or '')
    custom = environ.get('ERS_DELEGATE_CMD')
    command = shlex.split(custom if custom is not None else 'codex exec')
    if not command:
        raise ValueError('ERS_DELEGATE_CMD is empty')
    if custom is None:
        command += ['-c', f'model_reasoning_effort="{effort}"']
        if model:
            command += ['-m', model]
    env = dict(environ, ERS_DELEGATE_ROLE=role, ERS_DELEGATE_EFFORT=effort,
               ERS_DELEGATE_MODEL_NAME=model, ERS_DELEGATE_TIMEOUT=f'{cap:g}')
    return command, env, effort, model, cap


def emit(record):
    print(f'{record["package"]}: {record["state"]} '
          f'(attempt {record["attempt"]}, exit {record["exit"]}) — {record["reason"]}',
          flush=True)


class Package:
    def __init__(self, directory, package, prompt, prior, repo, cwd, plan, role, watch=()):
        self.directory, self.package = directory, package
        self.watch = list(watch)
        self.prompt, self.repo, self.cwd = prompt, repo, cwd
        self.command, self.env, self.effort, self.model, self.cap = plan
        self.role = role
        self.report_seen = None
        self.restart_reason = ''
        self.legitimacy_used = False
        self.label = f'{role}, effort {self.effort}, cap {self.cap:g}s'
        if self.model:
            self.label += f', model {self.model}'
        self.report_stable_since = None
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
            try:
                gate.record(self.directory, self.package, 'end', self.repo)
            except (OSError, ValueError, subprocess.CalledProcessError) as error:
                state, reason = 'failed', reason + f'; end snapshot failed: {error}'
        if self.tries > 1 and self.restart_reason:
            reason += f'; restart: {self.restart_reason}'
        self.update(state=state, exit=code, ended=timestamp(), reason=reason)
        emit(self.record)

    def launch(self):
        command = self.command
        try:
            if not self.tries:
                self.before.write_text(git_snapshot(self.repo, self.cwd), encoding='utf-8')
                gate.record(self.directory, self.package, 'start', self.repo)
            number = archive_log(self.directory, self.package, self.record['attempt']) + 1
            self.tries += 1
            self.update(attempt=number, started=timestamp(), ended=None, exit=None)
            self.original_report = signature(self.report)
            with tempfile.TemporaryFile() as prompt, self.log.open('wb') as output:
                prompt.write(self.prompt)
                prompt.seek(0)
                self.process = subprocess.Popen(command, cwd=self.cwd, stdin=prompt,
                                                stdout=output, stderr=subprocess.STDOUT,
                                                env=self.env, start_new_session=True)
            self.last_signatures = (signature(self.log), self.original_report, watch_signature(self.watch))
            self.last_activity = self.started_at = time.monotonic()
            self.report_stable_since = None
            note = f'worker started ({self.label})'
            if self.restart_reason and self.record['attempt'] > 1:
                note += f'; restart: {self.restart_reason}'
            self.update(state='running', pid=self.process.pid, reason=note)
        except (OSError, subprocess.CalledProcessError) as error:
            code = stop_worker(self.process) if self.process is not None else None
            self.process = None
            self.update(pid=None)
            self.finish('failed', f'launch failed: {error}', code)

    def poll(self, stall_seconds, max_attempts, grace):
        code = self.process.poll()
        if code is not None:
            state, reason, retry = classify(self.log, code, self.report, self.original_report)
            self.process = None
            legitimacy = self.directory / LEGITIMACY
            if state == 'refused' and not retry and not self.legitimacy_used:
                if legitimacy.is_file():
                    self.legitimacy_used = True
                    self.prompt = legitimacy.read_bytes().rstrip() + b'\n\n' + self.prompt
                    self.restart_reason = (self.restart_reason + '; ' if self.restart_reason else '') + \
                        f'explicit refusal; {LEGITIMACY} placed before the brief'
                    self.update(state='queued', pid=os.getpid(), exit=code, reason=reason + '; retrying with ' + LEGITIMACY)
                    self.launch()
                    return
                reason += f'; write {LEGITIMACY} in the series to rerun once with it'
            if retry and self.tries < max_attempts:
                self.update(state='queued', pid=os.getpid(), exit=code, reason=reason + '; retrying')
                self.launch()
            else:
                if retry:
                    reason += '; attempt limit reached'
                self.finish(state, reason, code)
            return
        now = time.monotonic()
        report = signature(self.report)
        if report not in (None, self.original_report):
            # The report is the deliverable: end the worker once it has been stable.
            if report != self.report_seen:
                self.report_seen, self.report_stable_since = report, now
            elif now - self.report_stable_since >= grace:
                code = stop_worker(self.process)
                self.process = None
                # The runner ended the worker after its deliverable settled: a normal end (exit 0)
                # whose signal code stays in the reason; the gate still checks the declared outputs.
                self.finish('done', f'report written; worker ended after {grace:g} seconds '
                            f'without report changes (stop code {code})', 0)
                return
        if now - self.started_at >= self.cap:
            code = stop_worker(self.process)
            self.process = None
            self.finish('failed', f'time cap of {self.cap:g} seconds reached ({self.label})', code)
            return
        signatures = (signature(self.log), report, watch_signature(self.watch))
        if signatures != self.last_signatures:
            self.last_signatures, self.last_activity = signatures, now
        elif now - self.last_activity >= stall_seconds:
            code = stop_worker(self.process)
            self.process = None
            self.finish('stalled', f'no log, report, progress or deliverable update for {stall_seconds:g} seconds', code)


def run(directory, selection, maximum, stall_seconds, max_attempts, role=DEFAULT_ROLE,
        effort=None, hard_reason=None, cap=None, grace=REPORT_GRACE, restart_reason=None,
        dry_run=False):
    rows = ticket.load_packages(directory)
    repo, cwd = ticket.find_repo(directory), Path.cwd()
    chosen = split_selection(selection, role)
    packages = [package for package, _ in chosen]
    if len(set(packages)) != len(packages):
        raise ValueError('duplicate package selection')
    for package in packages:
        if package not in rows:
            raise ValueError(f'unknown package: {package}')
    if max_attempts > 1 and not restart_reason:
        raise ValueError('--max-attempts above 1 needs --restart-reason (the reason or change)')
    plans = {p: plan_worker(r, effort, hard_reason, cap) for p, r in chosen}
    roles = dict(chosen)
    if dry_run:
        for package in packages:
            _, _, used_effort, model, limit = plans[package]
            print(f'{package}: role {roles[package]}, effort {used_effort}, '
                  f'model {model or "host default"}, time cap {limit:g}s, '
                  f'report grace {grace:g}s, attempts {max_attempts}', flush=True)
        return 0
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
        # Progress notes and declared deliverables show that a worker is still working.
        tasks = {p: Package(directory, p, prompts[p], prior[p], repo, cwd, plans[p], roles[p],
                            [directory / f'{p}-progress.md',
                             *(repo / path for path in ticket.output_paths(rows[p]))])
                 for p in packages}
        for task in tasks.values():
            task.restart_reason = restart_reason or ''
        active = {}
        pending = list(packages)
        try:
            while pending or active:
                for package, task in list(active.items()):
                    task.poll(stall_seconds, max_attempts, grace)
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
                        task.launch()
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
    launch.add_argument('packages', nargs='+', help='PKG or PKG:TASK_TYPE '
                        f'({", ".join(PROFILES)})')
    launch.add_argument('--max', type=positive_int, default=1)
    launch.add_argument('--role', choices=sorted(PROFILES), default=DEFAULT_ROLE,
                        help='task type for packages without PKG:TASK_TYPE')
    launch.add_argument('--effort', choices=EFFORTS,
                        help='override the task type effort (high needs --hard-reason)')
    launch.add_argument('--hard-reason', help='the declared hard judgment that justifies high')
    launch.add_argument('--timeout-seconds', type=positive,
                        help='per-command time cap (default by task type)')
    launch.add_argument('--stall-seconds', type=positive, default=600)
    launch.add_argument('--report-grace', type=positive, default=REPORT_GRACE,
                        help='seconds of unchanged report after which the worker is ended')
    launch.add_argument('--max-attempts', type=positive_int, default=1,
                        help='above 1 allows restarts and needs --restart-reason')
    launch.add_argument('--restart-reason',
                        help='the reason or change that justifies a restart')
    launch.add_argument('--dry-run', action='store_true',
                        help='print the effort and time cap per package and exit')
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
                           args.stall_seconds, args.max_attempts, args.role, args.effort,
                           args.hard_reason, args.timeout_seconds, args.report_grace,
                           args.restart_reason, args.dry_run)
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
