#!/usr/bin/env python3
"""Project registry: the project's own methods, derived data and variables.

The registry lives in ``<root>/registry/``:

- ``methods.json``  code the project owns beyond the ERS runners, called by ID
- ``data.tsv``      derived datasets with grain, producer and hash
- ``variables.tsv`` the X2 line per variable
- ``runs.tsv``      one line per ``call``

``list`` prints one line per method, so a session reads the catalogue and
opens a method only when it calls it.  An adopted result runs through the
pipeline runner: ``stage`` prints the manifest stage for a method.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

KINDS = ("data", "describe", "estimate", "exhibit", "util")
ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
PLACEHOLDER = re.compile(r"\{(root|entry|param:[A-Za-z0-9_]+|out:[A-Za-z0-9_]+)\}")
DATA_COLUMNS = ["id", "path", "grain", "produced_by", "sha256", "description"]
VARIABLE_COLUMNS = ["variable", "table", "source", "population", "unit", "period",
                    "definition", "missing", "produced_by"]
LIBRARY_DIRS = {"Rlib", "renv", "site-packages", "dist-packages", ".venv", "venv", "node_modules",
                ".git", "__pycache__", ".pixi", "library", "src"}
RUN_COLUMNS = ["time", "method", "params", "entry_sha256", "rc", "outputs"]


class RegistryError(Exception):
    pass


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _reg(root: Path) -> Path:
    return root / "registry"


def load_methods(root: Path) -> list[dict]:
    path = _reg(root) / "methods.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get("methods", [])


def save_methods(root: Path, methods: list[dict]) -> None:
    _reg(root).mkdir(parents=True, exist_ok=True)
    text = json.dumps({"methods": sorted(methods, key=lambda m: m["id"])}, indent=2, ensure_ascii=False)
    (_reg(root) / "methods.json").write_text(text + "\n", encoding="utf-8")


def load_tsv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def get_method(root: Path, method_id: str) -> dict:
    for m in load_methods(root):
        if m["id"] == method_id:
            return m
    raise RegistryError(f"no method {method_id} in {_reg(root) / 'methods.json'}")


def method_problems(root: Path, m: dict) -> list[str]:
    """Contract problems of one method entry; an empty list means it is usable."""
    out = []
    mid = m.get("id", "")
    if not ID_RE.match(mid or ""):
        out.append(f"{mid or '?'}: id must use letters, digits, _ or -")
    if m.get("kind") not in KINDS:
        out.append(f"{mid}: kind must be one of {', '.join(KINDS)}")
    if not str(m.get("description", "")).strip():
        out.append(f"{mid}: description line is empty")
    if m.get("kind") == "estimate":
        if not str(m.get("package", "")).strip():
            out.append(f"{mid}: estimate names the runner or package it calls in `package`")
        if not str(m.get("reason", "")).strip():
            out.append(f"{mid}: estimate states in `reason` the step the runner and package leave uncovered")
    entry = root / str(m.get("entry", ""))
    if not m.get("entry") or not entry.is_file():
        out.append(f"{mid}: entry {m.get('entry')} is missing")
    elif m.get("sha256") and _sha(entry) != m["sha256"]:
        out.append(f"{mid}: entry changed since registration; review it and run `add --update`")
    argv = m.get("argv")
    if not isinstance(argv, list) or not argv:
        out.append(f"{mid}: argv is an empty template")
    else:
        params = set((m.get("params") or {}).keys())
        outs = set((m.get("outputs") or {}).keys())
        for token in argv:
            for ph in PLACEHOLDER.findall(str(token)):
                kind, _, name = ph.partition(":")
                if kind == "param" and name not in params:
                    out.append(f"{mid}: argv uses undeclared param {name}")
                if kind == "out" and name not in outs:
                    out.append(f"{mid}: argv uses undeclared output {name}")
    return out


def expand(root: Path, m: dict, values: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    params = m.get("params") or {}
    unknown = set(values) - set(params)
    if unknown:
        raise RegistryError(f"{m['id']}: unknown params {', '.join(sorted(unknown))}")
    resolved = {}
    for name, spec in params.items():
        if name in values:
            resolved[name] = values[name]
        elif isinstance(spec, dict) and "default" in spec:
            resolved[name] = str(spec["default"])
        else:
            raise RegistryError(f"{m['id']}: param {name} has no value and no default")

    def sub(text: str) -> str:
        def one(match: re.Match) -> str:
            kind, _, name = match.group(1).partition(":")
            if kind == "root":
                return str(root)
            if kind == "entry":
                return str(root / m["entry"])
            if kind == "param":
                return resolved[name]
            return str(root / sub(m["outputs"][name]))
        return PLACEHOLDER.sub(one, str(text))

    argv = [sub(t) for t in m["argv"]]
    outputs = {name: str(root / sub(path)) for name, path in (m.get("outputs") or {}).items()}
    return argv, outputs


def cmd_list(root: Path, args) -> int:
    for m in sorted(load_methods(root), key=lambda m: (m.get("kind", ""), m["id"])):
        if args.kind and m.get("kind") != args.kind:
            continue
        params = " ".join(f"{k}={v.get('default', '?') if isinstance(v, dict) else '?'}"
                          for k, v in (m.get("params") or {}).items())
        print(f"{m['id']}\t{m.get('kind')}\t{m.get('description', '')}\t{params}")
    return 0


def cmd_show(root: Path, args) -> int:
    print(json.dumps(get_method(root, args.id), indent=2, ensure_ascii=False))
    return 0


def cmd_add(root: Path, args) -> int:
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    methods = load_methods(root)
    exists = any(m["id"] == spec.get("id") for m in methods)
    if exists and not args.update:
        raise RegistryError(f"{spec.get('id')} is registered; pass --update to replace it")
    if args.copy:
        src = Path(args.copy)
        dest = _reg(root) / "code" / f"{spec['id']}{src.suffix}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        spec["entry"] = dest.relative_to(root).as_posix()
        spec.setdefault("origin", str(src))
    entry = root / str(spec.get("entry", ""))
    if entry.is_file():
        spec["sha256"] = _sha(entry)
    problems = method_problems(root, spec)
    if problems:
        raise RegistryError("; ".join(problems))
    spec.setdefault("registered", _dt.date.today().isoformat())
    methods = [m for m in methods if m["id"] != spec["id"]] + [spec]
    save_methods(root, methods)
    print(f"registered {spec['id']} -> {spec['entry']}")
    return 0


def _parse_values(pairs: list[str]) -> dict[str, str]:
    values = {}
    for pair in pairs:
        if "=" not in pair:
            raise RegistryError(f"param {pair} needs NAME=VALUE")
        k, v = pair.split("=", 1)
        values[k] = v
    return values


def cmd_call(root: Path, args) -> int:
    m = get_method(root, args.id)
    problems = method_problems(root, m)
    if problems:
        raise RegistryError("; ".join(problems))
    values = _parse_values(args.values)
    argv, outputs = expand(root, m, values)
    if args.dry_run:
        print(json.dumps({"argv": argv, "outputs": outputs}, ensure_ascii=False))
        return 0
    for path in outputs.values():
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    rc = subprocess.run(argv, cwd=root).returncode
    hashes = {k: _sha(Path(p))[:12] for k, p in outputs.items() if Path(p).is_file()}
    missing = sorted(set(outputs) - set(hashes))
    log = _reg(root) / "runs.tsv"
    new = not log.exists()
    with log.open("a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t")
        if new:
            w.writerow(RUN_COLUMNS)
        w.writerow([_dt.datetime.now().isoformat(timespec="seconds"), m["id"],
                    json.dumps(values, ensure_ascii=False, sort_keys=True), m.get("sha256", "")[:12], rc,
                    json.dumps(hashes, sort_keys=True)])
    if rc == 0 and missing:
        print(f"{m['id']}: declared outputs missing after exit 0: {', '.join(missing)}", file=sys.stderr)
        return 1
    return rc


def cmd_stage(root: Path, args) -> int:
    m = get_method(root, args.id)
    values = _parse_values(args.values)
    params = m.get("params") or {}
    resolved = {k: values.get(k, v.get("default") if isinstance(v, dict) else None) for k, v in params.items()}
    if any(v is None for v in resolved.values()):
        raise RegistryError(f"{m['id']}: give every param without a default")

    def sub(text: str) -> str:
        def one(match: re.Match) -> str:
            kind, _, name = match.group(1).partition(":")
            if kind == "entry":
                return "{root}/" + m["entry"]
            if kind == "param":
                return str(resolved[name])
            return match.group(0)
        return PLACEHOLDER.sub(one, str(text))

    stage = {
        "id": args.stage_id or m["id"],
        "inputs": sorted({m["entry"], *m.get("inputs", [])}),
        "depends": {},
        "outputs": {k: Path(sub(v)).name for k, v in (m.get("outputs") or {}).items()},
        "argv": [sub(t) for t in m["argv"]],
        "inherit_env": ["PATH"],
    }
    print(json.dumps(stage, indent=2, ensure_ascii=False))
    return 0


def check(root: Path) -> list[str]:
    problems = []
    methods = load_methods(root)
    ids = [m.get("id") for m in methods]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(f"{dup}: registered twice")
    for m in methods:
        problems.extend(method_problems(root, m))
    known = set(ids)
    data = load_tsv(_reg(root) / "data.tsv")
    tables = set()
    for row in data:
        tables.add(row.get("id"))
        path = root / (row.get("path") or "")
        if row.get("produced_by") and row["produced_by"] not in known:
            problems.append(f"data {row.get('id')}: producer {row['produced_by']} is unregistered")
        if not path.is_file():
            problems.append(f"data {row.get('id')}: {row.get('path')} is missing")
        elif row.get("sha256") and not _sha(path).startswith(row["sha256"]):
            problems.append(f"data {row.get('id')}: bytes differ from the recorded sha256; rerun its producer and update the row")
    for row in load_tsv(_reg(root) / "variables.tsv"):
        name = row.get("variable")
        for col in ("source", "unit", "definition"):
            if not (row.get(col) or "").strip():
                problems.append(f"variable {name}: {col} is empty")
        if row.get("table") and row["table"] not in tables:
            problems.append(f"variable {name}: table {row['table']} is not in data.tsv")
        if row.get("produced_by") and row["produced_by"] not in known:
            problems.append(f"variable {name}: producer {row['produced_by']} is unregistered")
    return problems


def cmd_check(root: Path, args) -> int:
    problems = check(root)
    for p in problems:
        print(p)
    print(json.dumps({"methods": len(load_methods(root)), "problems": len(problems)}))
    return 1 if problems else 0


def scan(directory: Path, threshold: float = 0.6) -> list[dict]:
    """Groups of same-named scripts with similar text: candidates for one registered method."""
    by_name: dict[str, list[Path]] = {}
    for path in directory.rglob("*"):
        if LIBRARY_DIRS & set(path.relative_to(directory).parts[:-1]):
            continue
        if path.suffix in {".py", ".R", ".r", ".jl", ".do", ".sh"} and path.is_file():
            by_name.setdefault(path.name, []).append(path)
    groups = []
    for name, paths in sorted(by_name.items()):
        if len(paths) < 2:
            continue
        texts = [p.read_text(encoding="utf-8", errors="replace") for p in paths]
        ratios = [difflib.SequenceMatcher(None, texts[0], t, autojunk=False).quick_ratio() for t in texts[1:]]
        similar = [str(paths[0])] + [str(p) for p, r in zip(paths[1:], ratios) if r >= threshold]
        if len(similar) >= 2:
            groups.append({"name": name, "copies": len(similar), "paths": similar})
    return sorted(groups, key=lambda g: -g["copies"])


def cmd_scan(root: Path, args) -> int:
    groups = scan(Path(args.directory), args.threshold)
    for g in groups:
        print(f"{g['copies']}\t{g['name']}\t{g['paths'][0]}")
    print(json.dumps({"groups": len(groups), "copies": sum(g["copies"] for g in groups)}))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".", help="project root holding registry/")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list", help="one line per method")
    p.add_argument("--kind", choices=KINDS)
    p = sub.add_parser("show", help="full entry of one method")
    p.add_argument("id")
    p = sub.add_parser("add", help="register a method from a JSON entry")
    p.add_argument("spec")
    p.add_argument("--copy", help="copy this script into registry/code/ and use it as the entry")
    p.add_argument("--update", action="store_true")
    for name in ("call", "stage"):
        p = sub.add_parser(name, help="run a method" if name == "call" else "print its pipeline stage")
        p.add_argument("id")
        p.add_argument("values", nargs="*", metavar="NAME=VALUE")
        if name == "call":
            p.add_argument("--dry-run", action="store_true")
        else:
            p.add_argument("--stage-id")
    sub.add_parser("check", help="contract of methods, data and variables")
    p = sub.add_parser("scan", help="find copied scripts to register once")
    p.add_argument("directory")
    p.add_argument("--threshold", type=float, default=0.6)
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    handler = {"list": cmd_list, "show": cmd_show, "add": cmd_add, "call": cmd_call,
               "stage": cmd_stage, "check": cmd_check, "scan": cmd_scan}[args.cmd]
    try:
        return handler(root, args)
    except RegistryError as exc:
        print(f"registry: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
