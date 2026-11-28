#!/usr/bin/env python3
"""Accept a finished delegation by three records: its own changes since its start snapshot (inside the
ticket's owned paths), its run receipt, and its declared outputs with their versions."""

import argparse
import codecs
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import tempfile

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
LEGACY_SNAPSHOT = re.compile(r"^ers branch:\n([^\n]*)\ners HEAD:\n([0-9a-f]{40,64})\ners status:\n(.*?)(?:^exit: \d+\n?)?\Z",
                             re.M | re.S)


def git(repo, *args, stdin=None):
    result = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], input=stdin,
                            capture_output=True, check=True)
    return result.stdout


# --- snapshots -------------------------------------------------------------------------------------

def blob_id(path, algorithm):
    """The Git object id the file would have, so a working file compares with a committed one."""
    try:
        if path.is_symlink():
            data = os.fsencode(os.readlink(path))
        elif path.is_dir():
            return "tree"
        else:
            data = path.read_bytes()
    except FileNotFoundError:
        return None
    digest = hashlib.new(algorithm)
    digest.update(b"blob %d\0" % len(data))
    digest.update(data)
    return digest.hexdigest()


def snapshot(repo):
    """HEAD plus the content id of every path that differs from HEAD (None marks a deleted path)."""
    repo = Path(repo)
    head = git(repo, "rev-parse", "--verify", "HEAD").decode().strip()
    algorithm = "sha256" if len(head) == 64 else "sha1"
    tracked = git(repo, "diff", "--no-renames", "--name-only", "-z", "HEAD", "--")
    untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    names = sorted({os.fsdecode(name) for name in (tracked + untracked).split(b"\0") if name})
    return {"head": head, "algorithm": algorithm,
            "dirty": {name: blob_id(repo / name, algorithm) for name in names}}


def blobs_at(repo, head, paths):
    """Content ids at a commit; None for a path absent from it."""
    paths = sorted(paths)
    if not paths:
        return {}
    request = "".join(f"{head}:{path}\n" for path in paths if "\n" not in path).encode()
    lines = git(repo, "cat-file", "--batch-check", stdin=request).decode().splitlines()
    found = {}
    for path, line in zip((path for path in paths if "\n" not in path), lines):
        fields = line.split()
        found[path] = fields[0] if fields[1:2] == ["blob"] else "tree" if fields[1:2] == ["tree"] else None
    return found


def version(path):
    """Content version of a file, or of a directory as the digest of its files; None when absent or empty."""
    path = Path(path)
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    if path.is_dir():
        files = sorted(item for item in path.rglob("*") if item.is_file() and "__pycache__" not in item.parts)
        if not files:
            return None
        digest = hashlib.sha256()
        for item in files:
            digest.update(item.relative_to(path).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(item.read_bytes()).digest())
        return digest.hexdigest()
    return None


def output_targets(directory, repo, row):
    """Declared outputs of a ticket as (label, absolute path): the series report and the ticket outputs."""
    package = row["package"]
    targets = [(f"reports/{package}.md", Path(directory) / "reports" / f"{package}.md")]
    targets += [(path.as_posix(), Path(repo) / path) for path in ticket.output_paths(row)]
    return targets


def write_json(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as stream:
        temp = Path(stream.name)
        json.dump(record, stream, ensure_ascii=False, indent=1)
        stream.write("\n")
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def record(directory, package, phase, repo=None):
    """Record the worktree when a task starts ('start') or ends ('end'). The runner calls this around a launch."""
    directory = Path(directory).resolve()
    rows = ticket.load_packages(directory)
    repo = Path(repo).resolve() if repo else ticket.find_repo(directory)
    state = snapshot(repo)
    state["package"] = package
    state["outputs"] = {label: version(path) for label, path in output_targets(directory, repo, rows[package])}
    write_json(directory / f"{package}-{phase}.json", state)
    return state


def legacy_snapshot(path):
    """Read a launcher's porcelain record. It carries the dirty paths but not their content."""
    text = Path(path).read_text(encoding="utf-8")
    match = LEGACY_SNAPSHOT.search(text)
    if not match:
        raise ValueError(f"{path}: no ers branch/HEAD/status record")
    names, directories = set(), set()
    for line in match[3].splitlines():
        if not line.strip():
            continue
        if not re.fullmatch(r"[ MADRCUT?!]{2} .+", line):
            raise ValueError(f"{path}: invalid porcelain line {line!r}")
        if line[:2] == "!!":
            continue
        for name in line[3:].split(" -> ") if line[0] in "RC" else [line[3:]]:
            if name.startswith('"') and name.endswith('"'):
                name = os.fsdecode(codecs.escape_decode(os.fsencode(name[1:-1]))[0])
            (directories if name.endswith("/") else names).add(name.rstrip("/") if name.endswith("/") else name)
    return {"head": match[2], "legacy": True, "dirty": dict.fromkeys(names, "?"), "dirs": sorted(directories)}


def load_snapshot(directory, package, phase, repo):
    """A recorded snapshot, else the launcher's porcelain record, else (for the end) the live worktree."""
    named = Path(directory) / f"{package}-{phase}.json"
    if named.is_file():
        return json.loads(named.read_text(encoding="utf-8"))
    legacy = Path(directory) / f"{package}-git-{'before' if phase == 'start' else 'after'}.txt"
    if legacy.is_file():
        return legacy_snapshot(legacy)
    if phase == "end":
        return snapshot(repo)
    raise ValueError(f"{package}: no start snapshot ({named.name} or {legacy.name}); record one when the task starts")


def covered(path, state):
    return path in state["dirty"] or any(path == d or path.startswith(d + "/") for d in state.get("dirs", ()))


def committed_paths(repo, start, end):
    if start["head"] == end["head"]:
        return set()
    out = git(repo, "diff", "--no-renames", "--name-only", "-z", start["head"], end["head"], "--")
    return {os.fsdecode(name) for name in out.split(b"\0") if name}


def window(repo, start, end):
    """Paths the task changed between its two snapshots, and paths dirty at both ends whose content is unknown."""
    committed = committed_paths(repo, start, end)
    if start.get("legacy") or end.get("legacy"):
        later = set(end["dirty"]) | set(end.get("dirs", ())) | committed
        changed = {path for path in later if not covered(path, start)} | committed
        shared = {path for path in end["dirty"] if covered(path, start)} - committed
        return {"mode": "paths", "changed": sorted(changed), "shared": sorted(shared)}
    candidates = set(start["dirty"]) | set(end["dirty"]) | committed
    before, after = blobs_at(repo, start["head"], candidates), blobs_at(repo, end["head"], candidates)
    changed = [path for path in candidates
               if start["dirty"].get(path, before.get(path)) != end["dirty"].get(path, after.get(path))]
    return {"mode": "content", "changed": sorted(changed), "shared": []}


# --- scope -----------------------------------------------------------------------------------------

def owners_for(row, directory=None, repo=None):
    owners = ticket.owned_paths(row)
    if directory is not None and repo is not None:
        package = row["package"]
        for output in (directory / "impl" / package,
                       directory / f"{package}-progress.md",
                       directory / f"{package}-start.json",
                       directory / f"{package}-end.json",
                       directory / "reports" / f"{package}.md"):
            try:
                owners.append(PurePosixPath(output.relative_to(repo).as_posix()))
            except ValueError:
                # A series outside the worktree leaves no trace in it.
                pass
    return owners


def matches(path, owners):
    path = PurePosixPath(path)
    return any(path == owner or owner in path.parents for owner in owners)


def window_for(directory, repo, package):
    start = load_snapshot(directory, package, "start", repo)
    end = load_snapshot(directory, package, "end", repo)
    return window(repo, start, end), start, end


def scope_for(package, rows, span, directory, repo):
    mine = owners_for(rows[package], directory, repo)
    peers = {}
    for other, row in rows.items():
        if other == package:
            continue
        try:
            other_span = window_for(directory, repo, other)[0]
        except (OSError, ValueError, subprocess.CalledProcessError):
            continue
        peers[other] = (owners_for(row, directory, repo), set(other_span["changed"]) | set(other_span["shared"]))
    scope = {"mode": span["mode"], "owned": [], "peers": [], "outside": [], "peer_owners": {}, "unverified": []}
    for path in span["changed"]:
        if matches(path, mine):
            scope["owned"].append(path)
            continue
        owner = next((other for other, (paths, touched) in peers.items()
                      if path in touched and matches(path, paths)), None)
        if owner is None:
            scope["outside"].append(path)
        else:
            scope["peers"].append(path)
            scope["peer_owners"][path] = owner
    scope["unverified"] = [path for path in span["shared"] if matches(path, mine)]
    scope["owned"] = sorted(set(scope["owned"]) | set(scope["unverified"]))
    scope["status"] = "failed" if scope["outside"] else "passed"
    return scope


# --- run receipt and outputs -------------------------------------------------------------------------

def run_receipt(directory, package):
    """The runner's state record: a finished task is state done with exit 0."""
    path = Path(directory) / "status" / f"{package}.json"
    if not path.is_file():
        return {"status": "absent"}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "failed", "reason": "unreadable run state"}
    ok = state.get("state") == "done" and state.get("exit") == 0
    return {"status": "passed" if ok else "failed", "state": state.get("state"), "exit": state.get("exit"),
            "attempt": state.get("attempt"), "ended": state.get("ended")}


def check_outputs(directory, repo, row, start):
    """Each declared output exists and, when its start version is known, differs from it."""
    began = start.get("outputs") or {}
    results = []
    for label, path in output_targets(directory, repo, row):
        current = version(path)
        earlier = began.get(label)
        status = "missing" if current is None else "unchanged" if earlier == current else "passed"
        results.append({"path": label, "version": current, "start_version": earlier, "status": status})
    return {"status": "passed" if all(item["status"] == "passed" for item in results) else "failed",
            "items": results}


# --- acceptance commands -----------------------------------------------------------------------------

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


def pytest_no_tests(item):
    argv = item["argv"][3:]
    return item["exit"] == 5 and (
        Path(argv[0]).name == "pytest"
        or (Path(argv[0]).name.startswith("python") and
            any(argv[index:index + 2] == ["-m", "pytest"] for index in range(1, len(argv))))
    )


def run_logged(argv, repo, log, timeout=None):
    log.write(f"$ {shlex.join(argv)}\n".encode())
    log.flush()
    start = log.tell()
    try:
        result = subprocess.run(argv, cwd=repo, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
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


def tests_key(value, end):
    """Same command, same revision and same worktree content give the same key."""
    state = json.dumps([value, end["head"], sorted(end["dirty"].items())], sort_keys=True)
    return hashlib.sha256(state.encode()).hexdigest()


def reusable(earlier, argvs, key, allow_unkeyed, log):
    """A passed receipt for the same command and inputs stands; an older receipt without a key stands on request."""
    tests = (earlier or {}).get("tests") or {}
    if tests.get("status") != "passed" or [c.get("argv") for c in tests.get("commands", ())] != argvs:
        return False
    if tests.get("key") is not None:
        return tests["key"] == key
    if not allow_unkeyed or not log.is_file():
        return False
    return not ZERO_TESTS.search(log.read_bytes())


def check_tests(repo, value, target, earlier=None, key=None, allow_unkeyed=False):
    try:
        commands = list(test_commands(value))
    except ValueError as error:
        target.write_text(f"{error}\n", encoding="utf-8")
        return {"status": "invalid", "commands": [], "key": key}
    if reusable(earlier, commands, key, allow_unkeyed, target):
        return {"status": "passed", "commands": earlier["tests"]["commands"], "key": key, "reused": True}
    records = []
    with target.open("w+b") as log:
        for command in commands:
            item = run_logged(command, repo, log, timeout=1800)
            output = item.pop("output", b"")
            if ZERO_TESTS.search(output) or pytest_no_tests(item):
                item["status"] = "no_tests"
            elif item["status"] == "failed" and LAUNCH_ERROR.search(output):
                item["status"] = "launch_failed"
            records.append(item)
            if item["status"] != "passed":
                log.write(f"gate: {item['status']}\n".encode())
                break
    return {"status": records[-1]["status"], "commands": records, "key": key}


# --- gate ------------------------------------------------------------------------------------------

def gate_package(directory, repo, rows, package, reuse=False):
    target = directory / "impl" / package
    target.mkdir(parents=True, exist_ok=True)
    gate_file = target / "gate.json"
    earlier = json.loads(gate_file.read_text(encoding="utf-8")) if gate_file.is_file() else None
    reasons = []
    try:
        span, start, end = window_for(directory, repo, package)
        scope = scope_for(package, rows, span, directory, repo)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        detail = " ".join(str(error).splitlines())
        start, end = {}, None
        scope = {"mode": None, "owned": [], "peers": [], "outside": [], "unverified": [], "peer_owners": {},
                 "status": "error", "error": detail}
        reasons.append(f"scope: {detail}")
    if scope["status"] == "failed":
        shown = ", ".join(scope["outside"][:5]) + (" ..." if len(scope["outside"]) > 5 else "")
        reasons.append(f"scope: {len(scope['outside'])} writes outside the owned paths ({shown})")
    with (target / "scope.log").open("w", encoding="utf-8", errors="backslashreplace") as log:
        log.write(f"{package}: mode {scope['mode']}, start {start.get('head')}, owned {len(scope['owned'])}, "
                  f"outside {len(scope['outside'])}\n")
        if scope.get("error"):
            log.write(scope["error"] + "\n")
        for kind in ("owned", "peers", "outside", "unverified"):
            for path in scope[kind]:
                owner = f" ({scope['peer_owners'][path]})" if kind == "peers" else ""
                log.write(f"{kind.upper()} {path}{owner}\n")
    run = run_receipt(directory, package)
    if run["status"] == "failed":
        reasons.append(f"run: state {run.get('state')}, exit {run.get('exit')}")
    outputs = check_outputs(directory, repo, rows[package], start)
    for item in outputs["items"]:
        if item["status"] != "passed":
            reasons.append(f"outputs: {item['path']} {item['status']}")
    key = tests_key(rows[package]["tests"], end) if end is not None and not end.get("legacy") else None
    tests = check_tests(repo, rows[package]["tests"], target / "gate-tests.log", earlier, key, reuse)
    if tests["status"] != "passed":
        reasons.append(f"tests: {tests['status']}")
    result = {"package": package, "repo": str(repo), "start": start.get("head"),
              "status": "failed" if reasons else "passed", "scope": scope, "run": run, "outputs": outputs,
              "tests": tests, "reason": "; ".join(reasons)}
    write_json(gate_file, result)
    return result


def write_summary(directory, records):
    passed = [item["package"] for item in records if item["status"] == "passed"]
    failed = [item for item in records if item["status"] != "passed"]
    lines = ["# Delegation gate", "", f"Passed ({len(passed)}/{len(records)}): {', '.join(passed) or '-'}",
             "", f"Failed ({len(failed)}):"]
    lines.extend(f"- {item['package']}: {item['reason']}" for item in failed)
    owned = sorted({path for item in records if item["status"] == "passed" for path in item["scope"]["owned"]})
    outside = sorted({path for item in records for path in item["scope"]["outside"]})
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
    parser.add_argument("--start", action="store_true", help="record the start snapshot of the packages")
    parser.add_argument("--end", action="store_true", help="record the end snapshot of the packages")
    parser.add_argument("--reuse", action="store_true",
                        help="accept a recorded passing test receipt that carries no input key")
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
        if args.start or args.end:
            for package in packages:
                phase = "start" if args.start else "end"
                print(f"{package}: {phase} snapshot at {record(directory, package, phase, repo)['head']}")
            return 0
        return write_summary(directory, [gate_package(directory, repo, rows, package, args.reuse)
                                         for package in packages])
    except (OSError, ValueError, csv.Error, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
