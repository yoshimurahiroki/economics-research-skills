#!/usr/bin/env python3
"""Check delegation reports, stage ownership and package acceptance commands."""

import argparse
import codecs
import contextlib
import csv
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import traceback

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


def owners_for(row, directory=None, repo=None):
    owners = ticket.owned_paths(row)
    if directory is not None and repo is not None:
        package = row["package"]
        for output in (directory / "impl" / package,
                       directory / f"{package}-progress.md",
                       directory / "reports" / f"{package}.md"):
            try:
                owners.append(PurePosixPath(output.relative_to(repo).as_posix()))
            except ValueError:
                # A sibling series is outside the ERS worktree and does not
                # contribute to its dirty count. Its evidence paths stay real.
                pass
    return owners


def matches(path, owners):
    path = PurePosixPath(path)
    return any(path == owner or owner in path.parents for owner in owners)


def scope_for(package, rows, changed, directory=None, repo=None):
    mine = owners_for(rows[package], directory, repo)
    peers = {
        other: owners_for(row, directory, repo)
        for other, row in rows.items()
        if other != package and row["stage"] == rows[package]["stage"]
    }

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


def worker_snapshot(path):
    """Read the launcher's final porcelain record, never the report's claims."""
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^ers branch:\n([^\n]+)\ners HEAD:\n([0-9a-f]{40,64})\n"
                      r"ers status:\n(.*?)\nexit: 0\n?$", text, re.M | re.S)
    if not match:
        raise ValueError("missing successful worker Git snapshot")
    branch, head, status = match.groups()
    paths = set()
    for line in status.splitlines():
        if not re.fullmatch(r"[ MADRCUT?!]{2} .+", line) or line[:2] == "!!":
            raise ValueError("invalid worker porcelain record")
        # Old snapshots use porcelain v1 with rename detection and may collapse
        # untracked directories. Neither represents the per-file dirty set.
        if any(code in line[:2] for code in "RC") or line.endswith("/"):
            raise ValueError("ambiguous worker porcelain record; use a package count")
        name = line[3:]
        if name.startswith('"'):
            if not name.endswith('"'):
                raise ValueError("invalid quoted worker path")
            name = os.fsdecode(codecs.escape_decode(os.fsencode(name[1:-1]))[0])
        if not name or PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts or name in paths:
            raise ValueError("invalid or duplicate worker path")
        paths.add(name)
    return branch, head, paths


def report_view(conduct, text, row, directory, repo, repository):
    """Project the real dirty set to the ticket; retain root, tip and evidence."""
    root, branch, head, changed = repository
    owners = owners_for(row, directory, repo)
    owned = {name: value for name, value in changed.items() if matches(name, owners)}
    scoped = (root, branch, head, owned)
    audit = {"basis": "package", "owned_paths": sorted(owned), "count": len(owned)}
    saved_headings = {headings[3] for headings in conduct.REPORT.values()}
    saved_sections = [body for name, body in conduct.sections(text) if name in saved_headings]
    if len(saved_sections) != 1:
        return text, scoped, audit
    saved = saved_sections[0]
    stated = conduct.DIRTY.search(saved)
    if not stated:
        return text, scoped, audit
    count = int(stated.group(1))
    audit["stated_count"] = count
    if count == len(owned) or re.search(r"(?:担当(?:の)?\s*|package\s+)$", saved[:stated.start()], re.I):
        return text, scoped, audit

    # REPORT.md historically asked workers for the full worktree count. A
    # legacy claim is convertible only with independent evidence of that count
    # and the same package-owned dirty set. Never infer a count from prose.
    snapshot = directory / f"{row['package']}-git-after.txt"
    audit["legacy_snapshot"] = str(snapshot)
    try:
        old_branch, old_head, old_paths = worker_snapshot(snapshot)
        audit["snapshot_count"] = len(old_paths)
        old_owned = {name for name in old_paths if matches(name, owners)}
        if (old_branch, old_head) != (branch, head):
            raise ValueError("worker branch or tip changed")
        if len(old_paths) != count:
            raise ValueError("stated total differs from worker snapshot")
        if old_owned != owned.keys():
            raise ValueError("package dirty paths differ from worker snapshot")
        if text.count(saved) != 1:
            raise ValueError("ambiguous Saved section")
    except (OSError, UnicodeError, ValueError) as error:
        audit["legacy_error"] = str(error)
        return text, scoped, audit

    start, end = stated.span(1)
    offset = text.index(saved)
    # Only the verified legacy numeric claim is expressed in package units for
    # lint_report. Keep the original report on disk and every other character.
    projected = text[:offset + start] + str(len(owned)) + text[offset + end:]
    audit["basis"] = "verified-worker-snapshot"
    return projected, scoped, audit


def check_report(repo, report, target, directory, row, conduct, repository):
    with target.open("w", encoding="utf-8", errors="backslashreplace") as log:
        if not report.is_file():
            log.write(f"Missing report: {report}\n")
            return {"status": "missing", "exit": None, "file": str(report)}
        checker = str(repo / "hooks/conduct.py") + ":lint_report"
        record = {"checker": checker, "file": str(report)}
        log.write(f"{checker} {report} (repo {repo})\n")
        try:
            text, scoped, audit = report_view(conduct, report.read_text(encoding="utf-8"),
                                               row, directory, repo, repository)
            record["changes"] = audit
            log.write(json.dumps(audit, ensure_ascii=True, indent=2) + "\n")
            with contextlib.chdir(repo), contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                problems = conduct.lint_report(text, repo, repository=scoped)
            code = int(bool(problems))
            log.write(json.dumps({"status": "blocked" if problems else "ok", "problems": problems},
                                 ensure_ascii=False, indent=1) + "\n")
        except SystemExit as error:
            code = error.code if isinstance(error.code, int) and error.code else 1
            log.write(f"Report checker terminated: {error}\n")
        except Exception:
            code = 1
            traceback.print_exc(file=log)
        log.write(f"\nexit: {code}\n")
        record.update(exit=code, status="passed" if code == 0 else "failed")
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


def gate_package(directory, repo, base, rows, package, changed, scope_error, conduct, repository):
    target = directory / "impl" / package
    target.mkdir(parents=True, exist_ok=True)
    scope = scope_for(package, rows, changed, directory, repo)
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
    report = check_report(repo, directory / "reports" / f"{package}.md", target / "report.log",
                          directory, rows[package], conduct, repository)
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
        conduct = ticket.load_conduct(repo)
        # Capture the current dirty paths once, before any gate output or
        # acceptance command changes the shared worktree. Stage diffs may also
        # contain committed changes and are not the Saved dirty count.
        with contextlib.chdir(repo):
            repository = conduct.repository_state(repo)
        root, branch, head, _ = repository
        if root != repo or not branch or not head:
            raise ValueError(f"cannot read repository state: {repo}")
        records = []
        for package in packages:
            base, changed, scope_error = snapshots[rows[package]["stage"]]
            records.append(gate_package(directory, repo, base, rows, package, changed, scope_error,
                                        conduct, repository))
        return write_summary(directory, records)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
