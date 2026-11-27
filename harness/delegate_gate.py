#!/usr/bin/env python3
"""Check delegation reports, stage ownership and package acceptance commands."""

import argparse
import csv
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys

sys.dont_write_bytecode = True
if __package__:
    from . import delegate_ticket as ticket
else:
    import delegate_ticket as ticket


ZERO_TESTS = re.compile(
    rb"^\s*Ran 0 tests?\b|^.*\bno tests ran(?: in [\d.]+s)?\s*[=\s]*$"
    rb"|^collected 0 items?\b|^.*\b0 tests collected(?: in [\d.]+s)?\s*[=\s]*$",
    re.IGNORECASE | re.MULTILINE,
)
LAUNCH_ERROR = re.compile(
    rb"can't open file .*\[Errno 2\]|(?:^|\n).*command not found\b",
    re.IGNORECASE,
)
SHELL_TOKEN = re.compile(r"""'[^']*'|"(?:[^"\\]|\\.)*"|\\.|&&|[&|;<>]""")


def git(repo, *args):
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)
    return result.stdout


def stage_changes(repo, base):
    """Use the stage's fixed commit, including both sides of renamed paths."""
    revision = git(repo, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").decode().strip()
    tracked = git(repo, "diff", "--no-renames", "--name-only", "-z", revision, "--")
    untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    return revision, sorted({os.fsdecode(path) for path in (tracked + untracked).split(b"\0") if path})


def stage_base(directory, rows, stage, explicit=None):
    """Use the lead's baseline or the ERS HEAD recorded by run before dispatch."""
    if explicit is not None:
        return explicit
    baseline = directory / "impl" / "stage-base.txt"
    if baseline.is_file():
        return baseline.read_text(encoding="utf-8").strip()
    revisions = set()
    for package, row in rows.items():
        if row["stage"] != stage:
            continue
        snapshot = directory / f"{package}-git-before.txt"
        if snapshot.is_file():
            match = re.search(r"^ers HEAD:\n([0-9a-f]{40,64})$", snapshot.read_text(encoding="utf-8"), re.M)
            if match:
                revisions.add(match[1])
    if len(revisions) == 1:
        return revisions.pop()
    raise ValueError(f"stage {stage}: {'conflicting' if revisions else 'missing'} baseline; supply --base")


def scope_for(package, rows, changed):
    mine = ticket.owned_paths(rows[package])
    peers = {
        other: ticket.owned_paths(row)
        for other, row in rows.items()
        if other != package and row["stage"] == rows[package]["stage"]
    }

    def matches(path, owners):
        path = PurePosixPath(path)
        return any(path == owner or owner in path.parents for owner in owners)

    scope = {"owned": [], "peers": [], "outside": [], "peer_owners": {}}
    for path in changed:
        if matches(path, mine):
            scope["owned"].append(path)
        else:
            owner = next((other for other, paths in peers.items() if matches(path, paths)), None)
            if owner is None:
                scope["outside"].append(path)
            else:
                scope["peers"].append(path)
                scope["peer_owners"][path] = owner
    scope["status"] = "failed" if scope["outside"] else "passed"
    return scope


def test_commands(value):
    """Read ticket argv and the supported conjunction without evaluating shell code."""
    commands, start = [], 0
    for match in SHELL_TOKEN.finditer(value):
        token = match[0]
        if token == "&&":
            commands.append(shlex.split(value[start:match.start()]))
            start = match.end()
        elif token in ("&", "|", ";", "<", ">"):
            raise ValueError(f"unsupported shell operator: {token}")
    commands.append(shlex.split(value[start:]))
    if not all(command and command[0] for command in commands):
        raise ValueError("empty acceptance command")
    for command in commands:
        if command[0] == "pixi":
            if command[:2] != ["pixi", "run"]:
                raise ValueError("acceptance commands must use pixi run")
            if command[2:3] == ["--locked"]:
                if len(command) == 3:
                    raise ValueError("empty pixi run command")
                yield command
            elif len(command) > 2:
                yield ["pixi", "run", "--locked", *command[2:]]
            else:
                raise ValueError("empty pixi run command")
        else:
            yield ["pixi", "run", "--locked", *command]


def pytest_no_tests(record):
    argv = record["argv"][3:]
    return record["exit"] == 5 and (
        Path(argv[0]).name == "pytest"
        or (Path(argv[0]).name.startswith("python") and
            any(argv[index:index + 2] == ["-m", "pytest"] for index in range(1, len(argv))))
    )


def run_logged(argv, repo, log, timeout=None):
    log.write(f"$ {shlex.join(argv)}\n".encode())
    log.flush()
    start = log.tell()
    try:
        result = subprocess.run(argv, cwd=repo, stdout=log, stderr=subprocess.STDOUT,
                                timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        log.seek(0, os.SEEK_END)
        log.write(f"\n{error}\n".encode(errors="backslashreplace"))
        log.flush()
        return {"argv": argv, "exit": None,
                "status": "timeout" if isinstance(error, subprocess.TimeoutExpired) else "launch_failed"}
    log.seek(start)
    output = log.read()
    log.seek(0, os.SEEK_END)
    log.write(f"\nexit: {result.returncode}\n".encode())
    log.flush()
    return {"argv": argv, "exit": result.returncode, "status": "passed" if result.returncode == 0 else "failed",
            "output": output}


def check_report(repo, report, target):
    with target.open("w+b") as log:
        if not report.is_file():
            log.write(f"Missing report: {report}\n".encode())
            return {"status": "missing", "exit": None, "file": str(report)}
        record = run_logged([sys.executable, str(repo / "hooks/conduct.py"), "report",
                             str(report), "--repo", str(repo)], repo, log)
        record.pop("output", None)
        record["file"] = str(report)
        return record


def check_tests(repo, value, target):
    records = []
    with target.open("w+b") as log:
        try:
            commands = list(test_commands(value))
        except ValueError as error:
            log.write(f"{error}\n".encode())
            return {"status": "invalid", "commands": records}
        for command in commands:
            record = run_logged(command, repo, log, timeout=1800)
            output = record.pop("output", b"")
            if ZERO_TESTS.search(output) or pytest_no_tests(record):
                record["status"] = "no_tests"
            elif record["status"] == "failed" and LAUNCH_ERROR.search(output):
                record["status"] = "launch_failed"
            records.append(record)
            if record["status"] != "passed":
                log.write(f"gate: {record['status']}\n".encode())
                break
    return {"status": records[-1]["status"], "commands": records}


def gate_package(directory, repo, base, rows, package, changed, scope_error):
    target = directory / "impl" / package
    target.mkdir(parents=True, exist_ok=True)
    scope = scope_for(package, rows, changed)
    if scope_error:
        scope.update(status="error", error=scope_error)
    with (target / "scope.log").open("w", encoding="utf-8", errors="backslashreplace") as log:
        log.write(f"{package}: base {base}, changed {len(changed)}, owned {len(scope['owned'])}\n")
        if scope_error:
            log.write(scope_error + "\n")
        for kind in ("owned", "peers", "outside"):
            for path in scope[kind]:
                owner = f" ({scope['peer_owners'][path]})" if kind == "peers" else ""
                log.write(f"{kind.upper()} {path}{owner}\n")
    report = check_report(repo, directory / "reports" / f"{package}.md", target / "report.log")
    tests = check_tests(repo, rows[package]["tests"], target / "gate-tests.log")
    reasons = []
    if scope["status"] != "passed":
        reasons.append(f"scope: {scope_error or str(len(scope['outside'])) + ' outside paths'}")
    if report["status"] != "passed":
        reasons.append(f"report: {report['status']}")
    if tests["status"] != "passed":
        reasons.append(f"tests: {tests['status']}")
    record = {"package": package, "repo": str(repo), "base": base, "status": "failed" if reasons else "passed",
              "scope": scope, "report": report, "tests": tests, "reason": "; ".join(reasons)}
    (target / "gate.json").write_text(json.dumps(record, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    return record


def write_summary(directory, records):
    passed = [record["package"] for record in records if record["status"] == "passed"]
    failed = [record for record in records if record["status"] != "passed"]
    lines = ["# Delegation gate", "", f"Passed ({len(passed)}): {', '.join(passed) or '-'}",
             "", f"Failed ({len(failed)}):"]
    lines.extend(f"- {record['package']}: {record['reason']}" for record in failed)
    owned = sorted({path for record in records if record["status"] == "passed" for path in record["scope"]["owned"]})
    outside = sorted({path for record in records for path in record["scope"]["outside"]})
    lines.extend(["", f"Integration files from passed packages ({len(owned)}):"])
    lines.extend(f"- {path}" for path in owned)
    lines.extend(["", f"Outside paths for lead review ({len(outside)}):"])
    lines.extend(f"- {path}" for path in outside)
    summary = "\n".join(lines) + "\n"
    (directory / "gate-summary.md").write_text(summary, encoding="utf-8", errors="backslashreplace")
    print(summary, end="")
    return int(bool(failed))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("packages", nargs="*")
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--base", help="stage baseline commit (default: DIR/impl/stage-base.txt)")
    args = parser.parse_args(argv)
    directory = args.directory.resolve()
    try:
        rows = ticket.load_packages(directory)
        packages = list(dict.fromkeys(args.packages or rows))
        if not packages:
            raise ValueError("no packages in ticket")
        unknown = set(packages) - rows.keys()
        if unknown:
            raise ValueError(f"unknown packages: {', '.join(sorted(unknown))}")
        repo = args.repo.resolve() if args.repo else ticket.find_repo(directory)
        if not repo.is_dir():
            raise ValueError(f"ERS worktree not found: {repo}")
    except (OSError, ValueError, csv.Error) as error:
        print(error, file=sys.stderr)
        return 1

    snapshots = {}
    for stage in dict.fromkeys(rows[package]["stage"] for package in packages):
        base, changed, scope_error = None, [], None
        try:
            base = stage_base(directory, rows, stage, args.base)
            if not base:
                raise ValueError(f"stage {stage}: empty baseline")
            base, changed = stage_changes(repo, base)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            scope_error = " ".join(str(error).splitlines())
            if isinstance(error, subprocess.CalledProcessError) and error.stderr:
                scope_error += ": " + " ".join(error.stderr.decode(errors="replace").splitlines())
        snapshots[stage] = (base, changed, scope_error)
    try:
        records = []
        for package in packages:
            base, changed, scope_error = snapshots[rows[package]["stage"]]
            records.append(gate_package(directory, repo, base, rows, package, changed, scope_error))
        return write_summary(directory, records)
    except OSError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
