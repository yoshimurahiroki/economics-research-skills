#!/usr/bin/env python3
"""Project registry: the project's own methods, derived data, variables and analysis contract.

The registry lives in ``<root>/registry/``:

- ``methods.json``  code the project owns beyond the ERS runners, called by ID
- ``data.tsv``      derived datasets with grain, producer and hash
- ``variables.tsv`` the X2 line per variable
- ``runs.tsv``      one line per ``call``
- ``analyses.json`` the analysis contract fixed at A4: the user's title, subtitle and question
  (``fixed``, checked against the listed manuscripts); per analysis its estimand, unit, weights,
  columns, implementation (runner method, package call or registered method), literature basis,
  the A2 descriptives it rests on, its runner spec and saved result, and the user-approved lineup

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
ROLES = ("main", "support", "robustness", "descriptive")
CLAIM_KINDS = ("causal", "descriptive", "structural", "prediction", "theory")
STATUSES = ("planned", "adopted", "dropped")
CONTRACT_FIELDS = ("id", "role", "status", "claim", "estimand", "population", "unit", "weights", "implementation")
# contract column -> the runner keys that hold it (methods name weights and clusters differently)
SPEC_COLUMNS = {"outcome": (("outcome",), ("specification", "outcome")),
                "entity": (("options", "entity"),), "time": (("options", "time"),),
                "cohort": (("options", "cohort"),),
                "weights": (("options", "weightsname"), ("options", "weights"), ("options", "columns", "weights")),
                "cluster": (("options", "clustervars"), ("options", "cluster"), ("options", "columns", "cluster"))}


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


def check(root: Path, results: Path | None = None) -> list[str]:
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
    return problems + contract_problems(root, results)


# ---------------------------------------------------------------- analysis contract (A4)

def load_contract(root: Path) -> dict:
    path = _reg(root) / "analyses.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"analyses": []}


def save_contract(root: Path, contract: dict) -> None:
    _reg(root).mkdir(parents=True, exist_ok=True)
    (_reg(root) / "analyses.json").write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _dig(value, keys):
    for key in keys:
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    return value


# design choices an analysis must fix before estimation, by runner method (DiD: Baker et al. 2026 steps)
DESIGN_REQUIRED = {"staggered_did": ("control_group", "base_period", "anticipation", "regressors", "aggregation"),
                   "drdid_panel": ("regressors",)}


ERS_ROOT = Path(__file__).resolve().parents[1]
GUIDES_PATH = ERS_ROOT / "registry" / "method_guides.json"


def load_guides(path: Path | None = None) -> list[dict]:
    path = path or Path(os.environ.get("ERS_METHOD_GUIDES", GUIDES_PATH))
    return json.loads(path.read_text(encoding="utf-8")).get("guides", []) if path.is_file() else []


def guides_for(analysis: dict, guides: list[dict]) -> list[dict]:
    """The method guides whose procedure an analysis follows: by runner method, by name, and clustering."""
    method = (analysis.get("implementation") or {}).get("method")
    named = set(analysis.get("guides") or [])
    clustered = bool((analysis.get("columns") or {}).get("cluster"))
    return [g for g in guides
            if g["id"] in named or (method and method in (g.get("ers") or {}).get("triggers", []))
            or (clustered and g.get("family") == "cluster_inference")]


def _runner_options(method: str) -> set[str] | None:
    """The options the ERS runner accepts for a method on its shared path; None for a package-native method,
    whose guide decisions stay on the printed checklist."""
    sys.path.insert(0, str(ERS_ROOT / "skills/econ-data/scripts"))
    try:
        import research_causal
        required, optional = research_causal.core_option_sets(method)
        return set(required) | set(optional)
    except Exception:
        return None
    finally:
        sys.path.remove(str(ERS_ROOT / "skills/econ-data/scripts"))


def _guide_problems(key: str, analysis: dict, guides: list[dict], root: Path) -> list[str]:
    """Each runner option a covering guide decides is set in the spec or recorded under guide_steps, once per option.

    The guide's other steps, diagnostics and inference rules are the checklist `guide` prints for choosing the design;
    a record of them under guide_steps is checked for its evidence path."""
    found, record = [], analysis.get("guide_steps") or {}
    spec_path = root / analysis["spec"] if analysis.get("spec") else None
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8")) if spec_path and spec_path.is_file() else {}
    except ValueError:
        spec = {}
    method = (analysis.get("implementation") or {}).get("method")
    accepted = _runner_options(method) if method else None
    wanted: dict[str, list[str]] = {}
    recorded: set[str] = set()
    for guide in guides_for(analysis, guides):
        steps, options = record.get(guide["id"]) or {}, (guide.get("ers") or {}).get("option_keys") or {}
        for item in [item for kind in ("steps", "diagnostics", "inference") for item in guide.get(kind, [])]:
            answer = steps.get(item["id"])
            if isinstance(answer, dict) and answer.get("evidence") and not (root / answer["evidence"]).exists():
                found.append(f"analysis {key}: guide {guide['id']} {item['id']}: evidence {answer['evidence']} is missing")
            if item["id"] not in options or item.get("required") is False:
                continue
            option = options[item["id"]]
            parts = option.split(".")
            if accepted is None or parts[0] != "options" or len(parts) < 2 or parts[1] not in accepted:
                continue
            if isinstance(answer, dict) and str(answer.get("decision", "")).strip():
                recorded.add(option)
            elif _dig(spec, parts) is None:
                wanted.setdefault(option, []).append(f"{guide['id']} {item['id']} ({item.get('page', '')})")
    for option, items in wanted.items():
        if option not in recorded:
            found.append(f"analysis {key}: set {option} in the spec, or record the choice under guide_steps.<guide>.<item>.decision; "
                         f"the guides deciding it: {'; '.join(items)} (project_registry.py guide {method or 'METHOD'} prints them)")
    return found


def _design_against(where: str, design: dict, spec: dict) -> list[str]:
    found = []
    options = spec.get("options") or {}
    for key, want in design.items():
        held = options[key] if key in options else spec.get(key)
        if held != want:
            found.append(f"{where}: design {key} is {held!r} in the spec, the contract fixes {want!r}")
    return found


def _held(record: dict, name: str):
    for keys in SPEC_COLUMNS[name]:
        value = _dig(record, keys)
        if value not in (None, "", []):
            return value
    return None


def _columns_against(where: str, columns: dict, record: dict, weights) -> list[str]:
    found = []
    held = _held(record, "weights")
    want = columns.get("weights") or (None if weights in ("none", "", None) else weights)
    if isinstance(held, str) or held is None:
        if (want or None) != (held or None):
            found.append(f"{where}: weights {held or 'none'} differ from the contract's {want or 'none'}; "
                         "keep the contracted weights (a package that cannot take them is the wrong package)")
    for name in ("outcome", "entity", "time", "cohort", "cluster"):
        if name not in columns:
            continue
        value, want = _held(record, name), columns[name]
        if value is None:
            continue
        ok = want in value if isinstance(value, list) else value == want
        if not ok:
            found.append(f"{where}: {name} {value!r} differs from the contract's {want!r}")
    return found


def _json(path: Path, label: str):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RegistryError(f"{label} {path} is not readable JSON ({exc}); point it at the runner's spec or saved result") from exc


ESTIMATION_CALL = re.compile(
    r"\b(?:feols|fepois|feglm|lm|glm|lm_robust|felm|ivreg|iv_robust|plm|att_gt|did_imputation|did2s|synthdid_estimate|"
    r"rdrobust|reghdfe|xtreg|regress|ivreg2|csdid|ols|OLS|WLS|PanelOLS|IV2SLS|IVGMM|Logit|Probit)\s*\(|"
    r"^\s*(?:reg|regress|xtreg|reghdfe|ivreg2|ivregress|csdid|rdrobust)\s", re.M)
SCRIPT_SUFFIXES = {".R", ".r", ".py", ".do", ".jl"}


def _scan(root: Path, results: Path | None, depth: int, suffixes: set[str]):
    base = results or root
    for level in range(depth + 1):
        for path in sorted(base.glob("/".join(["[!.]*"] * level + ["*"]))):
            try:
                if path.suffix not in suffixes or (results is None and path.relative_to(root).parts[0] in ("ers", "work")):
                    continue
                if path.is_file() and path.stat().st_size <= 5_000_000:
                    yield path
            except OSError:
                continue


def runner_results(root: Path, results: Path | None = None, depth: int = 3) -> list[str]:
    """Saved estimates a contract must cover, within `depth` folders of `results`: ERS runner results (a method and
    provenance.spec_sha256) and project scripts that call an estimator.

    `results` is the topic folder of the worksheet (work/<topic>/); without one the scan covers the project root
    outside work/, ers/ and hidden folders, so another topic's results leave this one unaffected."""
    found = []
    for path in _scan(root, results, depth, {".json"} | SCRIPT_SUFFIXES):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if path.suffix == ".json":
            try:
                data = json.loads(text)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("method") and (data.get("provenance") or {}).get("spec_sha256"):
                found.append(str(path.relative_to(root)))
        elif ESTIMATION_CALL.search(text):
            found.append(str(path.relative_to(root)))
    return found


def contract_problems(root: Path, results: Path | None = None) -> list[str]:
    if not (_reg(root) / "analyses.json").is_file():
        runs = runner_results(root, results)
        return [f"estimates need an analysis contract: write {_reg(root) / 'analyses.json'} (workflow A4) listing each analysis with its "
                f"implementation (the ERS runner, or the package function and the reason the runner leaves it uncovered), "
                f"columns and result ({len(runs)} runner results or estimation scripts, first {runs[0]})"] if runs else []
    contract = load_contract(root)
    analyses = contract.get("analyses", [])
    methods = {m.get("id"): m for m in load_methods(root)}
    guides = load_guides()
    problems, ids = [], [a.get("id") for a in analyses]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(f"analysis {dup}: listed twice")
    by_id = {a.get("id"): a for a in analyses}
    for a in analyses:
        key = a.get("id") or "?"
        missing = [f for f in CONTRACT_FIELDS if a.get(f) in (None, "", [], {})]
        if missing:
            problems.append(f"analysis {key}: fill {', '.join(missing)}")
        if a.get("role") not in ROLES:
            problems.append(f"analysis {key}: role is one of {', '.join(ROLES)}")
        if a.get("status") not in STATUSES:
            problems.append(f"analysis {key}: status is one of {', '.join(STATUSES)}")
        if a.get("role") == "main":
            if a.get("claim_kind") not in CLAIM_KINDS:
                problems.append(f"analysis {key}: claim_kind is one of {', '.join(CLAIM_KINDS)}; the title and answer "
                                "ask the question this kind of claim answers")
            elif a["claim_kind"] == "causal" and not a.get("variation"):
                problems.append(f"analysis {key}: variation names the assignment rule that moves treatment (date, units "
                                "moved and left, the record proving it), from designs.md Find the identifying variation")
        if a.get("status") == "dropped":
            if not a.get("reason"):
                problems.append(f"analysis {key}: dropped needs reason")
            continue
        impl = a.get("implementation") or {}
        if impl.get("registry"):
            m = methods.get(impl["registry"])
            if m is None:
                problems.append(f"analysis {key}: registry method {impl['registry']} is unregistered")
        elif impl.get("package"):
            if not (impl.get("function") and impl.get("reason")):
                problems.append(f"analysis {key}: a package implementation names function and reason "
                                "(why no ERS runner covers it)")
        elif not (impl.get("runner") and impl.get("method")):
            problems.append(f"analysis {key}: implementation names runner and method, package and function, or registry")
        if a.get("role") != "descriptive":
            covered = {m for g in guides for m in (g.get("ers") or {}).get("runner_methods", [])}
            if impl.get("method") in covered and a.get("role") in ("main", "support") and not guides_for(a, guides):
                problems.append(f"analysis {key}: name in guides the method guide whose procedure selects this design "
                                "(project_registry.py guide FAMILY prints one; method_guides.py check lists them)")
            problems += _guide_problems(key, a, guides, root)
            if not a.get("basis"):
                problems.append(f"analysis {key}: basis lists the model, theory or paper (with page) behind it")
            described = [d for d in a.get("descriptives", []) if (root / d).is_file()]
            if not described:
                problems.append(f"analysis {key}: descriptives lists the saved A2 comparison it rests on "
                                "(describe before estimating)")
        columns = a.get("columns") or {}
        spec = None
        if a.get("status") == "adopted" and a.get("role") != "descriptive" and not a.get("result"):
            problems.append(f"analysis {key}: adopted needs result, the saved output it rests on")
        if impl.get("runner") and a.get("role") != "descriptive" and not a.get("spec"):
            problems.append(f"analysis {key}: a runner implementation needs spec, the JSON passed to the runner")
        if a.get("spec"):
            spec_path = root / a["spec"]
            if not spec_path.is_file():
                problems.append(f"analysis {key}: spec {a['spec']} is missing")
            else:
                spec = _json(spec_path, f"analysis {key} spec")
                if impl.get("method") and spec.get("method") != impl["method"]:
                    problems.append(f"analysis {key}: spec method {spec.get('method')} differs from the contract's {impl['method']}")
                problems += _columns_against(f"analysis {key} spec", columns, spec, a.get("weights"))
                problems += _design_against(f"analysis {key}", a.get("design") or {}, spec)
            required = DESIGN_REQUIRED.get(impl.get("method"), ())
            if missing := [k for k in required if k not in (a.get("design") or {})]:
                problems.append(f"analysis {key}: design fixes {', '.join(missing)} for {impl.get('method')} "
                                "before estimation (the spec values they must equal)")
        if a.get("result"):
            result_path = root / a["result"]
            if not result_path.is_file():
                problems.append(f"analysis {key}: result {a['result']} is missing; run the contracted spec")
                continue
            result = _json(result_path, f"analysis {key} result")
            if impl.get("method") and result.get("method") != impl["method"]:
                problems.append(f"analysis {key}: result was produced by {result.get('method')}, the contract names "
                                f"{impl['method']}; rerun the contracted method (no substitute estimator)")
            recorded = _dig(result, ("provenance", "spec_sha256"))
            if spec is not None and impl.get("runner") and not recorded:
                problems.append(f"analysis {key}: result {a['result']} has no provenance.spec_sha256; "
                                "save the runner's own output file as the result")
            elif spec is not None and recorded and recorded != _sha(root / a["spec"]):
                problems.append(f"analysis {key}: result was produced from another version of {a['spec']}; rerun it")
            if isinstance(result.get("options"), dict):
                problems += _columns_against(f"analysis {key} result", columns, result, a.get("weights"))
        if a.get("role") == "robustness" and a.get("status") == "adopted":
            unsettled = [m for m, x in by_id.items() if x.get("role") == "main" and x.get("status") != "adopted"]
            if unsettled:
                problems.append(f"analysis {key}: robustness adopted while main {', '.join(unsettled)} is unsettled; "
                                "settle the main specification first (A6 follows the A5 loop)")
    fixed = contract.get("fixed") or {}
    for manuscript in fixed.get("manuscripts", []):
        path = root / manuscript
        if not path.is_file():
            problems.append(f"fixed: manuscript {manuscript} is missing")
            continue
        text = " ".join(path.read_text(encoding="utf-8", errors="replace").split())
        for field in ("title", "subtitle"):
            if fixed.get(field) and " ".join(fixed[field].split()) not in text:
                problems.append(f"fixed: {manuscript} lacks the user's {field} {fixed[field]!r}; restore it verbatim")
    approved = contract.get("approved")
    if approved and approved.get("fixed_sha256") and approved["fixed_sha256"] != _fixed_sha(fixed):
        problems.append("fixed: the title, subtitle or question changed after the user's approval; restore them "
                        "or record the user's new wording with approve")
    if approved:
        for aid in approved.get("ids", []):
            a = by_id.get(aid)
            if a is None:
                problems.append(f"analysis {aid}: in the user-approved lineup v{approved.get('version')} but removed; "
                                "restore it, or record status dropped with the user's reason")
            elif a.get("status") == "dropped" and a.get("dropped_by") != "user":
                problems.append(f"analysis {aid}: the approved lineup holds it; dropped_by must be user")
        for a in analyses:
            if a.get("id") not in approved.get("ids", []) and a.get("status") == "adopted":
                problems.append(f"analysis {a.get('id')}: adopted outside the approved lineup; ask the user, then approve")
    return problems


def _fixed_sha(fixed: dict) -> str:
    kept = {k: fixed.get(k) for k in ("title", "subtitle", "question")}
    return hashlib.sha256(json.dumps(kept, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def cmd_guide(root: Path, args) -> int:
    guides = [g for g in load_guides() if args.name in (g["id"], g.get("family"))
              or args.name in (g.get("ers") or {}).get("triggers", [])]
    if not guides:
        known = sorted({g.get("family") for g in load_guides()})
        raise RegistryError(f"no method guide for {args.name}; name a runner method, a guide id or a family ({', '.join(known)})")
    for g in guides:
        c = g.get("citation", {})
        print(f"# {g['id']}: {c.get('authors')} ({c.get('year')}), {c.get('title')}. {c.get('journal')} {c.get('volume')}, {c.get('pages')}")
        for item in g.get("applies_when", []):
            print(f"applies when: {item['text']} ({item.get('page', '')})")
        for kind in ("steps", "diagnostics", "inference"):
            for item in g.get(kind, []):
                head = item.get("decision") or item.get("what") or item.get("rule")
                rule = item.get("criterion", "")
                print(f"{item['id']}\t{head}\t{rule}\t{item.get('page', '')}")
    return 0


def cmd_analyses(root: Path, args) -> int:
    contract = load_contract(root)
    approved = set((contract.get("approved") or {}).get("ids", []))
    for a in contract.get("analyses", []):
        impl = a.get("implementation") or {}
        how = impl.get("method") or impl.get("function") or impl.get("registry") or "?"
        print(f"{a.get('id')}\t{a.get('role')}\t{a.get('status')}\t{how}\t"
              f"{'approved' if a.get('id') in approved else 'unapproved'}\t{a.get('claim', '')}")
    return 0


def cmd_approve(root: Path, args) -> int:
    contract = load_contract(root)
    problems = contract_problems(root)
    if problems:
        for p in problems:
            print(p)
        raise RegistryError("fix the contract before recording the user's approval")
    version = (contract.get("approved") or {}).get("version", 0) + 1
    contract["approved"] = {"version": version, "ids": [a["id"] for a in contract["analyses"] if a.get("status") != "dropped"],
                            "note": args.note, "time": _dt.datetime.now().isoformat(timespec="seconds"),
                            **({"fixed_sha256": _fixed_sha(contract["fixed"])} if contract.get("fixed") else {})}
    save_contract(root, contract)
    print(json.dumps({"approved": version, "analyses": len(contract["approved"]["ids"])}))
    return 0


def cmd_check(root: Path, args) -> int:
    problems = check(root, Path(args.results).resolve() if args.results else None)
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
    p = sub.add_parser("check", help="contract of methods, data, variables and analyses")
    p.add_argument("--results", help="the topic folder (work/<topic>/) whose saved runner results need the contract")
    sub.add_parser("analyses", help="one line per contracted analysis")
    p = sub.add_parser("guide", help="the method guide checklist for a runner method, guide id or family")
    p.add_argument("name")
    p = sub.add_parser("approve", help="record the user's approval of the current analysis lineup")
    p.add_argument("--note", required=True, help="the user's words or the decision approved")
    p = sub.add_parser("scan", help="find copied scripts to register once")
    p.add_argument("directory")
    p.add_argument("--threshold", type=float, default=0.6)
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    handler = {"list": cmd_list, "show": cmd_show, "add": cmd_add, "call": cmd_call,
               "stage": cmd_stage, "check": cmd_check, "scan": cmd_scan,
               "analyses": cmd_analyses, "approve": cmd_approve, "guide": cmd_guide}[args.cmd]
    try:
        return handler(root, args)
    except RegistryError as exc:
        print(f"registry: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
