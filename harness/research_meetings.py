#!/usr/bin/env python3
"""Edit and render portable meeting sources from explicitly selected saved results.

The render and Google Slides paths use only this module, the meeting bundle and
the document renderer. They never import the analysis runner or open raw data.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote, urlsplit


SECTION = re.compile(r"^<!-- section:([A-Za-z][A-Za-z0-9_-]*) -->\s*$", re.MULTILINE)
NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
LAYOUTS = {"stack", "figure-left", "figure-right", "figures"}
TABLE_KINDS = {"table", "table1", "regression", "regression_table", "descriptive",
               "descriptive_table", "sample_composition", "balance", "sample-flow"}
CLOSURE_LISTS = ("revised_claims", "open_issues", "continued", "stopped")
CLOSURE_FIELDS = (*CLOSURE_LISTS, "target_state")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_text(path, text):
    """Publish one edited source or completed document with an atomic rename."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(text)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def verified_asset(bundle, entry, role):
    """Bundled file for one exhibit role, checked against the SHA-256 saved in content_versions."""
    files = entry.get("files", {})
    if not isinstance(files, dict) or role not in files:
        raise ValueError("Exhibit has no saved file for role: " + str(role))
    path = bundled_path(bundle, files[role])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    expected = entry.get("content_versions", {}).get(role)
    if expected and expected != digest:
        raise ValueError("Saved exhibit changed; select its current display version: " + files[role])
    return path, digest


@contextlib.contextmanager
def bundle_locked(bundle):
    """Hold one lock across load, revision check, edit and save of a bundle's two source files."""
    from state import locked

    with locked(bundle_lock_path(bundle)):
        yield


def bundle_lock_path(bundle):
    """Lock file name beside the bundle, so edits of its two source files serialize without a file inside it."""
    bundle = Path(bundle).resolve()
    return bundle.parent / (bundle.name + ".json")


def bundled_path(bundle, relative):
    path = Path(relative)
    root = Path(bundle).resolve()
    if path.is_absolute() or ".." in path.parts or path.parts[:1] != ("assets",):
        raise ValueError("Meeting assets must be stored inside assets/: " + str(relative))
    target = root / path
    if not target.resolve().is_relative_to(root) or target.is_symlink():
        raise ValueError("Meeting asset escapes its bundle: " + str(relative))
    return target


def load_meeting(bundle):
    bundle = Path(bundle)
    specification = (bundle / "meeting.json").read_bytes()
    manuscript = (bundle / "content.md").read_bytes()
    meeting = json.loads(specification)
    if meeting.get("schema") != "ers-meeting-v1":
        raise ValueError("Expected an ers-meeting-v1 source")
    if meeting.get("document_type", "slides") not in {"slides", "article"}:
        raise ValueError("document_type must be slides or article")
    export_formats(meeting)
    sections = meeting.get("sections", [])
    identities = [row["id"] for row in sections]
    if len(set(identities)) != len(identities) or any(not NAME.fullmatch(key) for key in identities):
        raise ValueError("Section IDs must be distinct simple names")
    bodies = split_content(manuscript.decode("utf-8"))
    for section in sections:
        if section.get("layout", "stack") not in LAYOUTS:
            raise ValueError("Unknown section layout: " + str(section.get("layout")))
        if section["id"] not in bodies:
            raise ValueError("Missing content section: " + section["id"])
        for artifact_id in section.get("artifacts", []):
            if artifact_id not in meeting.get("artifacts", {}):
                raise ValueError("Unknown selected artifact: " + artifact_id)
    revision = hashlib.sha256(specification + b"\0" + manuscript).hexdigest()
    return meeting, bodies, revision


def export_formats(meeting):
    formats = meeting.get("cloud_formats", ["html"])
    if (not isinstance(formats, list) or not formats or
            any(value not in ("html", "pdf", "markdown") for value in formats) or
            len(set(formats)) != len(formats)):
        raise ValueError("cloud_formats must select distinct html, pdf or markdown outputs")
    return formats


def split_content(markdown):
    matches = list(SECTION.finditer(markdown))
    bodies = {}
    for index, match in enumerate(matches):
        key = match.group(1)
        if key in bodies:
            raise ValueError("Duplicate Markdown section: " + key)
        end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
        bodies[key] = markdown[match.end():end].strip()
    return bodies


def content_text(sections, bodies):
    return "\n\n".join("<!-- section:" + row["id"] + " -->\n\n" + bodies.get(row["id"], "")
                        for row in sections) + "\n"


def replace_section_body(markdown, section_id, body):
    """Replace one section, retaining the other sections and removed drafts."""
    if not isinstance(body, str) or SECTION.search(body):
        raise ValueError("Section prose must be text without structural section markers")
    matches = list(SECTION.finditer(markdown))
    for index, match in enumerate(matches):
        if match.group(1) == section_id:
            end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
            return markdown[:match.end()] + body.rstrip() + "\n\n" + markdown[end:]
    separator = "" if not markdown or markdown.endswith("\n\n") else "\n\n"
    return markdown + separator + "<!-- section:" + section_id + " -->\n\n" + body.rstrip() + "\n"


def template_path(root, name, family="slides"):
    root = Path(root)
    candidates = [root / "tex" / family / name, root / ".agents/tex" / family / name,
                  Path(__file__).resolve().parent.parent / "tex" / family / name,
                  Path(__file__).resolve().parent / name]
    if name == "pandoc_template.latex":
        candidates.append(Path(__file__).resolve().parent / (family + "_pandoc_template.latex"))
    return next((path for path in candidates if path.is_file()), None)


def task_lines(tasks):
    lines = []
    for task in tasks:
        title = task.get("title") or task.get("name") or task.get("id", "")
        url = task.get("url") or task.get("html_url") or task.get("issue_url")
        label = "[" + title + "](" + url + ")" if url else title
        owners = task.get("assignees", task.get("owner", []))
        if isinstance(owners, str):
            owners = [owners]
        owners = [item.get("login", "") if isinstance(item, dict) else str(item) for item in owners]
        details = [", ".join(owners), task.get("due_date") or task.get("due") or ""]
        stage = task.get("publication_stage")
        if stage is not None and stage != "":
            details.append("投稿段階: " + str(stage))
        lines.append("- " + label + (" — " + " / ".join(str(x) for x in details if x) if any(details) else ""))
    return "\n".join(lines)


def summary_lines(values):
    if isinstance(values, str):
        return values
    if isinstance(values, dict):
        values = [values]
    lines = []
    for item in values or []:
        if isinstance(item, str):
            text = item
        else:
            value = item.get("value", item)
            text = str(value.get("text") or value.get("choice") or value.get("title") or value.get("summary") or "")
            if value.get("reason"):
                text += " — " + str(value["reason"])
        if text:
            lines.append("- " + text)
    return "\n".join(lines)


def action_lines(tasks, language):
    from genre_structures import registry

    labels = registry()["meeting_content"]["labels"]["next"][language]
    if not tasks:
        return "- なし" if language == "ja" else "- None"
    blocks = []
    for task in tasks:
        title = task.get("title") or task.get("name") or todo_id(task) or ""
        url = task.get("url") or task.get("html_url") or task.get("issue_url")
        if url:
            title = f"[{title}]({url})"
        values = [title, task.get("owner", ""), task.get("due", ""), task.get("deliverable", "")]
        blocks.append("\n".join(f"- {label}: {value or ''}" for label, value in zip(labels, values)))
    return "\n\n".join(blocks)


def decision_lines(view, language):
    from genre_structures import registry

    labels = registry()["meeting_content"]["labels"]["decisions"][language]
    empty = "なし" if language == "ja" else "None"
    values = [view.get("adopted_decisions", view.get("decisions", [])), *(view[key] for key in CLOSURE_LISTS)]
    values = [" / ".join(line.removeprefix("- ") for line in summary_lines(value).splitlines()) or empty
              for value in values]
    actions = view.get("next", view.get("next_actions", []))
    values.append(" / ".join(", ".join(str(task.get(key) or "") for key in ("owner", "due", "deliverable"))
                             for task in actions) or empty)
    values.append(view["target_state"])
    return "\n".join(f"- {label}: {value or ''}" for label, value in zip(labels, values))


def exhibit_role(entry):
    role = entry.get("metadata", {}).get("report_role")
    if role:
        return role
    kind = entry.get("kind")
    if kind in {"descriptive", "sample_composition", "group_comparison"}:
        return "descriptive"
    if kind in {"raw_plot", "raw_series", "binned_scatter"} or entry.get("plot_type") == "binned_scatter":
        return "raw"
    if kind == "event_study":
        return "event_study"
    if kind in {"robustness", "alternative_specification"}:
        return "additional"
    return "main"


def storyline_sections(view, entries, bodies, genre, *, legacy_storyline=False):
    from genre_structures import genre_entry, registry, slot_rows

    research_type = view.get("research_type", "empirical" if genre == "research_meeting" else "general")
    language = view.get("language", "ja")
    entry = genre_entry(genre, research_type)
    roles = registry()["roles"]
    aliases = {roles[slot].get("meeting_id", slot): slot for slot in entry["default_order"]}
    story = copy.deepcopy(view.get("storyline") or {
        "schema": "ers-storyline-v1", "research_question": "", "identification": "",
        "driving_assumptions": "", "answer": {"text": "", "quantity_ids": [], "exhibit_ids": []},
        "main_results": [], "mechanism": "", "contribution": "", "economic_consequence": "",
    })
    fields = {aliases.get(slot, slot): body for slot, body in bodies.items() if body}
    for slot in ("agenda", "hypotheses", "discussion", "decisions"):
        if view.get(slot):
            fields[slot] = summary_lines(view[slot])
    if view.get("open_decisions") and "discussion" not in fields:
        fields["discussion"] = summary_lines(view["open_decisions"])
    if view.get("adopted_decisions"):
        fields.setdefault("decisions", summary_lines(view["adopted_decisions"]))
    if genre == "research_meeting" and all(key in view for key in CLOSURE_FIELDS):
        fields["decisions"] = decision_lines(view, language)
    story["slots"] = {slot: value for slot, value in fields.items() if slot in entry["default_order"]}
    story["slots"].update({aliases.get(slot, slot): value
                           for slot, value in (view.get("storyline") or {}).get("slots", {}).items()})
    for result in story["main_results"]:
        if result.get("slot") in aliases:
            result["slot"] = aliases[result["slot"]]
    gallery_slots = {roles[slot]["artifact_role"]: slot for slot in entry["default_order"]
                     if "artifact_role" in roles[slot]}
    destinations = {}
    for item in entries:
        role = exhibit_role(item)
        if role == "main" and not legacy_storyline and not is_regression(item):
            role = "additional"
        requested = item.get("metadata", {}).get("report_slot")
        if requested and requested not in entry["default_order"]:
            raise ValueError("Unknown exhibit report_slot: " + requested)
        destination = requested or gallery_slots.get(role) or gallery_slots.get("additional")
        if destination:
            destinations[str(item["id"])] = destination
    included = (set(destinations.values()) | set(view.get("included_slots", []))) & set(entry["optional_slots"])
    rows = slot_rows(genre, research_type, language, story, included)
    assigned = {key for row in rows for key in row["exhibit_ids"]}
    for key, slot in destinations.items():
        targets = [row for row in rows if row["slot"] == slot]
        if key not in assigned and len(targets) == 1:
            targets[0]["exhibit_ids"].append(key)
            assigned.add(key)
    if {str(item["id"]) for item in entries} - assigned:
        raise ValueError("Assign each selected exhibit to a result or report_slot")
    layers = {slot: layer for layer, slots in entry.get("layers", {}).items() for slot in slots}
    sections, content, counts = [], {}, {}
    for row in rows:
        slot = row["slot"]
        counts[slot] = counts.get(slot, 0) + 1
        base = roles[slot].get("meeting_id", slot) if legacy_storyline else slot
        key = base if counts[slot] == 1 else f"{base}-{counts[slot]}"
        sections.append({**row, "id": key, "artifacts": row["exhibit_ids"], "visible": True,
                         **({"layer": layers[slot]} if slot in layers else {})})
        del sections[-1]["body"], sections[-1]["exhibit_ids"]
        content[key] = row["body"]
    return sections, content, {"genre": genre, "research_type": research_type,
                               "exhibit_ids": sorted(assigned)}


def is_regression(entry):
    return entry.get("metadata", {}).get("table_type") == "regression" or any(
        "term" in row and "estimate" in row for row in entry.get("rows", []))


def meeting_exhibits(entries, sections, bodies, language, *, legacy_storyline=False):
    from research_artifacts import gallery_regression_comparison
    from genre_structures import registry

    by_id = {str(entry["id"]): entry for entry in entries}
    slots = {section["slot"] for section in sections if bodies.get(section["id"]) or section["artifacts"]}
    raw = set()
    for section in sections:
        slot = section["slot"]
        for key in section["artifacts"]:
            if key not in by_id:
                raise ValueError("Unknown selected exhibit: " + key)
            entry = by_id[key]
            rows = entry.get("rows", [])
            metadata = entry.get("metadata", {})
            definitions = metadata.get("result_definitions", {})
            if slot == "descriptive_summary":
                columns = {column if isinstance(column, str) else column["key"]:
                           {} if isinstance(column, str) else column for column in entry.get("columns", [])}
                def definition(row):
                    return {**metadata, **definitions.get(row.get("result_id"), {}), **row}
                has_n = any(field in columns for field in ("n", "observations", "count"))
                has_unit = "unit" in columns or any(column.get("unit") for column in columns.values())
                if not rows or not (has_n and has_unit) or any(
                    not any(type(definition(row).get(field)) is int for field in ("n", "observations", "count"))
                    or not (definition(row).get("unit") or any(column.get("unit") for column in columns.values()))
                    for row in rows
                ):
                    raise ValueError("Descriptive summary needs saved and displayed N and units: " + key)
            elif slot == "raw_plot":
                plot = entry.get("display", {}).get("plot_type", entry.get("plot_type"))
                raw_kind = entry.get("kind") in {"raw_plot", "raw_series", "time_series", "binned_scatter"}
                has_image = any(Path(path).suffix.lower() in {".png", ".svg", ".pdf", ".jpg", ".jpeg"}
                                for path in entry.get("files", []))
                if (raw_kind or plot == "binned_scatter") and plot != "table" and (has_image or legacy_storyline):
                    raw.add(key)
                else:
                    raise ValueError("Use a raw time series or binned scatter: " + key)
            elif slot == "main_estimate" and (is_regression(entry) or not legacy_storyline):
                rows = entry.pop("regression_rows", rows)
                display = {**entry.get("display", {}), "plot_type": "table", "show_se": True}
                names = registry()["meeting_regression_rows"]
                fields = {row["field"]: row["label"] for row in display.get("statistic_rows", [])}
                fields.update({field: label[language] for field, label in names.items()})
                display["statistic_rows"] = [{"field": field, "label": label} for field, label in fields.items()]
                terms = [row for row in rows if "term" in row]
                if not terms or any(row.get("estimate") is None or all(row.get(field) is None
                    for field in ("se", "standard_error", "std.error")) for row in terms):
                    raise ValueError("Main estimate needs saved coefficients and standard errors: " + key)
                entry.update(rows=rows, display=display)
                entry["presentation"] = gallery_regression_comparison(
                    [entry], labels=registry()["meeting_regression_labels"][language])["presentation"]
                footer = entry["presentation"]["footer"]
                n = next((row["cells"] for row in footer if row["label"] == fields["n"]), [])
                if not n or not all(n):
                    raise ValueError("Main estimate needs saved N for every model: " + key)
    if ("comparison" in slots or any(entry.get("kind") == "group_comparison" for entry in entries)) and not raw:
        raise ValueError("An empirical comparison needs a saved raw time series or binned scatter")


def create_bundle(root, output, entries, *, title="", kind="meeting", project_view=None,
                  previous=None, date="", issue_url="", github_source="", agenda=None, hypotheses=None,
                  project_id=None):
    """Copy an explicit exhibit selection into an independently editable edition."""
    root = Path(root).resolve()
    output = (root / output).resolve()
    if output.exists():
        raise ValueError("Choose a new meeting directory; previous editions are retained")
    templates = template_path(root, "meeting_templates.json")
    if templates is None:
        raise ValueError("Missing tex/slides/meeting_templates.json")
    formats = read_json(templates)
    genre = {"meeting": "research_meeting", "data_verification_sheet": kind, "research_handback": kind}.get(kind)
    if kind not in formats and genre is None:
        raise ValueError("Unknown meeting template: " + kind)
    view = dict(project_view or {})
    project_id = project_id or view.get("project_id")
    legacy_storyline = "storyline" in view and project_id is None and kind == "meeting"
    if "storyline" in view and genre is None and formats[kind].get("document_type", "slides") == "slides":
        genre = "research_meeting"
    structured = genre is not None
    managed = genre == "research_meeting"
    if agenda is not None:
        view["agenda"] = agenda
    if hypotheses is not None:
        view["hypotheses"] = hypotheses
    if kind == "meeting" and project_id and previous is None:
        path = ledger_path(root, project_id)
        confirmed = read_ledger(path, project_id)["meetings"]
        if confirmed:
            previous = confirmed[-1]["meeting_id"]
    previous = (root / previous).resolve() if previous else None
    if previous:
        view["included_slots"] = [*view.get("included_slots", []), "previous", "previous-todos", "completed"]
    prior, prior_bodies, _ = load_meeting(previous) if previous else ({}, {}, "")
    prior_tasks = {row.get("url", row.get("id")): row for row in prior.get("task_snapshot", [])}
    completed = [row for row in view.get("completed", [])
                 if prior_tasks.get(row.get("url", row.get("id")), {}).get("state") != "closed"]
    sections = copy.deepcopy(formats.get(kind, {}).get("sections", []))
    bodies = {section["id"]: "" for section in sections}
    bodies.update({
        "previous": summary_lines(prior_bodies.get("decisions", "")),
        "previous-todos": prior_bodies.get("next") or task_lines(prior.get("next_actions", [])),
        "completed": task_lines(completed),
        "active": task_lines(view.get("active", view.get("in_progress", []))),
        "next": (action_lines(view.get("next", view.get("next_actions", [])), view.get("language", "ja"))
                 if managed else task_lines(view.get("next", view.get("next_actions", [])))),
        "question": str(view.get("research_question", view.get("central_question", ""))),
        "plan": summary_lines(view.get("plan", [])),
        "data": summary_lines(view.get("data_description", [])),
        "specification": summary_lines(view.get("specification_description", [])),
        "results": summary_lines(view.get("results_summary", [])),
    })
    section_content = view.get("section_content", {})
    if (not isinstance(section_content, dict) or
            any(not isinstance(value, str) for value in section_content.values())):
        raise ValueError("section_content must map template section IDs to adopted Markdown text")
    if not structured and set(section_content) - {section["id"] for section in sections}:
        raise ValueError("section_content contains a section outside the selected template")
    bodies.update(section_content)
    if structured:
        from genre_structures import genre_entry
        language = view.get("language", "ja")
        sections, bodies, structure = storyline_sections(view, entries, bodies, genre,
                                                        legacy_storyline=legacy_storyline)
        if not title:
            title = genre_entry(genre, structure["research_type"])["names"][language]
        if kind in {"data_verification_sheet", "research_handback"}:
            required = set(genre_entry(genre, structure["research_type"])["required_slots"])
            missing = [row["slot"] for row in sections if row["slot"] in required and
                       not (bodies[row["id"]] or row["artifacts"])]
            if missing:
                raise ValueError("Supply the required sections: " + ", ".join(missing))
        if genre == "research_meeting" and structure["research_type"] == "empirical":
            entries = copy.deepcopy(entries)
            meeting_exhibits(entries, sections, bodies, language, legacy_storyline=legacy_storyline)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".meeting-", dir=output.parent) as temporary:
        stage = Path(temporary) / "bundle"
        (stage / "assets").mkdir(parents=True)
        artifacts = {}
        for index, entry in enumerate(entries):
            artifact_public_text(entry)
            identity = str(entry["id"])
            if identity in artifacts:
                raise ValueError("Duplicate selected artifact: " + identity)
            exported = {key: copy.deepcopy(entry[key]) for key in
                        ("id", "title", "kind", "plot_type", "metadata", "provenance", "rows", "columns",
                         "interpretation", "findings", "issues", "adoption_decision", "status", "links",
                         "display", "result_ids", "source_reference", "presentation", "public_text", "row_indices") if key in entry}
            if "columns" in exported:
                exported["columns"] = [{"key": column, "label": column} if isinstance(column, str) else column
                                       for column in exported["columns"]]
            exported["files"] = {}
            for file_index, relative in enumerate(entry.get("files", [])):
                role = str(file_index + 1)
                source = (root / relative).resolve()
                if not source.is_relative_to(root) or not source.is_file():
                    raise ValueError("Selected exhibit is outside the project or absent: " + str(relative))
                if source.suffix.lower() not in {".svg", ".png", ".jpg", ".jpeg", ".pdf", ".md", ".html"}:
                    continue
                name = "assets/exhibit-" + str(index + 1) + "-" + re.sub(r"[^A-Za-z0-9_-]", "_", role) + source.suffix
                raw = source.read_bytes()
                (stage / name).write_bytes(raw)
                exported["files"][role] = name
                exported.setdefault("content_versions", {})[role] = hashlib.sha256(raw).hexdigest()
            artifacts[identity] = exported
        slots = {section["artifact_role"]: section["id"] for section in sections if "artifact_role" in section}
        default_slot = "exhibits" if any(row["id"] == "exhibits" for row in sections) else "results"
        placements = {}
        for index, entry in enumerate([] if structured else entries):
            placements.setdefault(slots.get(exhibit_role(entry), default_slot), []).append((index, entry))
        arranged = []
        for section in sections:
            selected = placements.pop(section["id"], [])
            # Retain authored summary text before its exhibits.
            if structured or bodies.get(section["id"]):
                arranged.append(section)
            for index, entry in selected:
                sid = "result-" + str(index + 1)
                arranged.append({"id": sid, "title": entry.get("title", entry["id"]),
                                 "visible": True, "layout": "stack", "artifacts": [entry["id"]],
                                 "caption": "", "speaker_notes": "", "source_section": section["id"]})
                bodies[sid] = ""
        if placements:
            raise ValueError("Template needs an exhibit section for selected saved results")
        sections = arranged
        if structured and any(key not in artifacts for section in sections for key in section["artifacts"]):
            raise ValueError("Storyline exhibit IDs must refer to the selected Gallery exhibits")
        for section in sections:
            section.setdefault("visible", bool(bodies.get(section["id"])) or bool(section.get("artifacts")))
            section.setdefault("layout", "stack")
            section.setdefault("artifacts", [])
            section.setdefault("caption", "")
            section.setdefault("speaker_notes", "")
        meeting = {"schema": "ers-meeting-v1", "title": title, "date": date, "kind": kind,
                   "abstract": str(view.get("abstract", "")),
                   "language": view.get("language", "ja"),
                   "document_type": formats.get(kind, {"document_type": "article"}).get("document_type", "slides"),
                   "issue_url": issue_url, "github_source": github_source, "cloud_export": False,
                   "cloud_formats": ["html", "pdf"],
                   "previous": {"title": prior.get("title", ""), "issue_url": prior.get("issue_url", ""),
                                **({"bundle": previous.relative_to(root).as_posix()} if previous and previous.is_relative_to(root) else {})},
                   "sections": sections, "artifacts": artifacts,
                   "decisions": copy.deepcopy(view.get("adopted_decisions", [])),
                   "next_actions": copy.deepcopy(view.get("next", view.get("next_actions", []))),
                   **{key: copy.deepcopy(view[key]) for key in CLOSURE_FIELDS if key in view},
                   **({"meeting_content": True} if managed else {}),
                   "task_snapshot": copy.deepcopy(view.get("tasks", []) or [
                       *view.get("active", []), *view.get("completed", []), *view.get("blocked", [])]),
                   "task_source": copy.deepcopy(view.get("github", {})),
                   "internal": {field: copy.deepcopy(view[field]) for field in
                                ("findings", "interpretations", "open_decisions") if field in view},
                   "editions": [], **({"project_id": project_id} if project_id else {}),
                   **({"reproduction": view["reproduction"]} if view.get("reproduction") else {})}
        if structured:
            meeting["structure"] = structure
        write_json(stage / "meeting.json", meeting)
        write_text(stage / "content.md", content_text(sections, bodies))
        os.replace(stage, output)
    return {"bundle": str(output), "sections": len(sections), "artifacts": len(entries),
            "source_revision": load_meeting(output)[2]}


def bundle_placements(root, meeting, bodies, *, trace=None, body=None):
    from genre_structures import placement_catalog
    from research_artifacts import scalar_trace_binding

    check_bundle_deck(root, meeting, bodies)
    occurrences = []
    if trace is not None:
        if body is None or not scalar_trace_binding(root, trace, body):
            raise ValueError("Meeting scalar trace differs from the manuscript")
        occurrences = trace["occurrences"]
    spans = {}
    if occurrences:
        matches = list(SECTION.finditer(body))
        spans = {match[1]: (match.end(), matches[index + 1].start() if index + 1 < len(matches) else len(body))
                 for index, match in enumerate(matches)}
    rows = []
    visible = (section for section in meeting["sections"] if section.get("visible", True))
    for number, section in enumerate(visible, 1):
        key = section["id"]
        start, end = spans.get(key, (0, 0))
        rows.append({**section, "body": bodies[key], "exhibit_ids": section.get("artifacts", []),
                     "display_position": {"section": key, "position": number},
                     "occurrences": [item for item in occurrences if start <= item["target"]["start"] < end]})
    return placement_catalog(root, rows, gallery=meeting["artifacts"], reproduction=meeting.get("reproduction"))


def content_sha256(meeting, body):
    from state import content_hash

    return content_hash({"meeting": {key: value for key, value in meeting.items() if key != "editions"},
                         "body": body})


def ledger_path(root, project_id):
    from genre_structures import ID

    if not isinstance(project_id, str) or not ID.fullmatch(project_id):
        raise ValueError("Supply the project-view project_id or --project-id")
    path = root / "project" / project_id / "ledger.json"
    if not path.resolve().is_relative_to(root):
        raise ValueError("Project ledger must be inside the project")
    return path


def read_ledger(path, project_id):
    ledger = read_json(path) if path.is_file() else {
        "schema": "ers-project-ledger-v1", "project_id": project_id, "meetings": [], "drafts": []}
    if ledger.get("schema") != "ers-project-ledger-v1" or ledger.get("project_id") != project_id:
        raise ValueError("Ledger belongs to another project or schema")
    return ledger


def project_file(root, value):
    path = (root / value).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("Ledger inputs must be inside the project")
    return path


def todo_id(row):
    return row.get("id") or row.get("url") or row.get("task_id")


def todo_snapshot(history, meeting):
    terminal = {"closed", "cancelled"}
    previous = {row["id"]: row for row in (history[-1]["todos"] if history else [])}
    completed = {row["id"] for event in history for row in event["todo_changes"] if row["to"] in terminal}
    todos = {key: dict(row) for key, row in previous.items() if row["state"] not in terminal}
    updates = {}
    for row in meeting.get("next_actions", []):
        key = todo_id(row)
        if not key:
            raise ValueError("A to-do needs a stable ID or issue URL")
        updates[key] = row
    for row in meeting.get("task_snapshot", []):
        key = todo_id(row)
        if key in previous or key in updates:
            updates[key] = {**updates.get(key, {}), **row}
    changes = []
    for key, row in updates.items():
        if key in completed:
            continue
        prior = previous.get(key, {})
        state = str(row.get("state") or ("closed" if row.get("current_completion") else
                                         prior.get("state", "open"))).lower()
        state = {"canceled": "cancelled", "done": "closed", "completed": "closed"}.get(state, state)
        owners = row.get("owner") or row.get("assignees") or prior.get("owner", "")
        if not owners and state not in terminal:
            raise ValueError("An open to-do needs an owner: " + key)
        due = row.get("due") or row.get("due_date") or prior.get("due")
        todos[key] = {**prior, "id": key, "owner": owners, "due": due, "state": state,
                      **{field: row[field] for field in ("title", "name", "url", "publication_stage", "deliverable")
                         if field in row}}
        if prior.get("state") != state:
            changes.append({"id": key, "from": prior.get("state"), "to": state})
    return list(todos.values()), changes


def set_meeting_tasks(bundle, meeting, previous, todos, changes):
    from genre_structures import frame_title, genre_entry, markdown_message, registry, title_form

    language = meeting.get("language", "ja")
    roles = registry()["roles"]
    structure = meeting.get("structure", {})
    entry = genre_entry("research_meeting", structure.get("research_type", "empirical"))
    order = entry["default_order"]
    form = title_form(entry)
    prior_ids = {row["id"] for row in previous}
    closed = {row["id"] for row in changes if row["to"] == "closed"}
    active = [row for row in todos if row["state"] not in {"closed", "cancelled"}]
    markdown = (bundle / "content.md").read_text(encoding="utf-8")
    fields = {"previous-todos": task_lines([row for row in active if row["id"] in prior_ids]),
              "completed": task_lines([row for row in todos if row["id"] in closed]),
              "next": (action_lines(active, language) if meeting.get("meeting_content") else task_lines(active))}
    for key, value in fields.items():
        section = next((row for row in meeting["sections"] if row["id"] == key), None)
        if section is None and value:
            section = {"id": key, "slot": key, "title": roles[key]["names"][language],
                       "primary_message_id": key, "message_role": roles[key]["message_role"],
                       "layer": "management", "visible": True, "artifacts": []}
            later = set(order[order.index(key) + 1:])
            index = next((i for i, row in enumerate(meeting["sections"]) if row.get("slot") in later),
                         len(meeting["sections"]))
            meeting["sections"].insert(index, section)
        if section is not None:
            message = markdown_message(value)
            if key == "next" and meeting.get("meeting_content"):
                message = (active[0].get("title") or active[0].get("name") or active[0]["id"]
                           if active else ("作業終了" if language == "ja" else "Work is complete"))
            section["title"] = frame_title(key, message, form, language)
            markdown = replace_section_body(markdown, key, value)
    meeting["next_actions"] = active
    if meeting.get("meeting_content") and all(key in meeting for key in CLOSURE_FIELDS):
        markdown = replace_section_body(markdown, "decisions", decision_lines(meeting, language))
    return markdown


def validate_closure(meeting):
    def has_text(value):
        return isinstance(value, str) and value.strip() and value.strip() not in {"—", "–", "-"}

    for field in ("decisions", *CLOSURE_LISTS, "next_actions"):
        if not isinstance(meeting.get(field), list):
            raise ValueError(f"meeting_closure: {field} needs a list")
    if not has_text(meeting.get("target_state")):
        raise ValueError("meeting_closure: target_state needs a description")
    for action in meeting["next_actions"]:
        for field in ("owner", "due", "deliverable"):
            if not isinstance(action, dict) or not has_text(action.get(field)):
                raise ValueError(f"meeting_action: {field} needs a value")
        try:
            if date.fromisoformat(action["due"]).isoformat() != action["due"]:
                raise ValueError(action["due"])
        except ValueError:
            raise ValueError("meeting_action: due needs a YYYY-MM-DD date") from None


def confirm_meeting(root, bundle, *, project_id=None):
    from project_board import RECORDS, update

    result = _confirm_meeting(root, bundle, project_id=project_id)
    if (Path(root) / RECORDS).is_file():
        update(root)
    return result


def _confirm_meeting(root, bundle, *, project_id=None):
    from genre_structures import registry
    from state import locked, now, save

    root = Path(root).resolve()
    bundle = project_file(root, bundle)
    meeting, _, _ = load_meeting(bundle)
    if meeting["kind"] != "meeting" and meeting.get("structure", {}).get("genre") != "research_meeting":
        raise ValueError("Confirmation requires a research meeting bundle")
    project_id = project_id or meeting.get("project_id")
    path = ledger_path(root, project_id)
    bundle_id = bundle.relative_to(root).as_posix()
    with locked(path):
        meeting, _, _ = load_meeting(bundle)
        if meeting.get("project_id", project_id) != project_id:
            raise ValueError("Meeting belongs to another project")
        ledger = read_ledger(path, project_id)
        records = ledger["meetings"]
        saved = next((row for row in records if row["meeting_id"] == bundle_id), None)
        if saved and meeting.get("meeting_id") == bundle_id:
            return saved
        previous = records[-1] if records else {}
        requested = meeting.get("previous", {}).get("bundle")
        if not saved and requested and requested != previous.get("meeting_id"):
            raise ValueError("--previous must name the last confirmed meeting for this project")
        if saved:
            previous = next((row for row in records if row["meeting_id"] == saved["previous_meeting_id"]), {})
        prior_todos = previous.get("todos", [])
        if saved is None:
            if not meeting.get("date"):
                raise ValueError("Set the meeting date before confirmation")
            validate_closure(meeting)
            todos, changes = todo_snapshot(records, meeting)
            validate_closure({**meeting, "next_actions": [row for row in todos
                                                        if row["state"] not in {"closed", "cancelled"}]})
            labels = {lang: pattern.format(number=len(records) + 1)
                      for lang, pattern in registry()["numbering"]["meeting"].items()}
            decisions = [item if isinstance(item, str) else item.get("decision_id") or item.get("id")
                         for item in meeting.get("decisions", [])]
            if any(not item for item in decisions):
                raise ValueError("Confirmed decisions need stable IDs")
            saved = {"project_id": project_id, "meeting_id": bundle_id, "number": len(records) + 1,
                     "titles": labels, "previous_meeting_id": previous.get("meeting_id"),
                     "date": meeting["date"], "confirmed_at": now(), "decision_ids": list(dict.fromkeys(decisions)),
                     "todos": todos, "todo_changes": changes,
                     **{key: copy.deepcopy(meeting[key]) for key in CLOSURE_FIELDS}}
        meeting.update(project_id=project_id, meeting_id=bundle_id, meeting_number=saved["number"],
                       title=saved["titles"][meeting.get("language", "ja")])
        meeting.setdefault("previous", {})["meeting_id"] = saved["previous_meeting_id"]
        markdown = set_meeting_tasks(bundle, meeting, prior_todos, saved["todos"], saved["todo_changes"])
        if previous and not requested:
            prior, prior_bodies, _ = load_meeting(root / previous["meeting_id"])
            meeting["previous"].update(title=prior["title"], issue_url=prior.get("issue_url", ""),
                                       bundle=previous["meeting_id"])
            if any(row["id"] == "previous" for row in meeting["sections"]):
                markdown = replace_section_body(markdown, "previous", prior_bodies.get("decisions", ""))
        if saved not in records:
            saved["content_sha256"] = content_sha256(meeting, markdown)
            records.append(saved)
            save(path, ledger)
        write_text(bundle / "content.md", markdown)
        write_json(bundle / "meeting.json", meeting)
        return saved


def draft_snapshot(catalog):
    snapshots = {"claims": {}, "quantities": {}, "exhibits": {}}
    for item in catalog["placements"]:
        kind = item["kind"]
        if kind == "claim":
            field, key = "claims", item["claim_id"]
            value = {name: item[name] for name in ("text", "decision_id") if name in item}
        elif kind == "quantity":
            field, key = "quantities", item["quantity_id"]
            value = {name: item.get(name) for name in ("base_value", "displayed_value", "unit",
                                                       "displayed_unit", "population", "period", "estimand")}
            value["claim_id"] = item["claim_id"]
        else:
            field, key = "exhibits", item["exhibit_id"]
            ref = item.get("gallery_reference") or {}
            value = {"kind": kind, "content_version": ref.get("content_version"), "claim_id": item["claim_id"]}
        records = snapshots[field].setdefault(key, [])
        if value not in records:
            records.append(value)
    return snapshots


def draft_diff(before, after):
    changes = {}
    for kind, current in after.items():
        prior = before.get(kind, {})
        changes[kind] = {
            "added": {key: current[key] for key in sorted(current.keys() - prior.keys())},
            "removed": {key: prior[key] for key in sorted(prior.keys() - current.keys())},
            "changed": {key: {"before": prior[key], "after": current[key]}
                        for key in sorted(prior.keys() & current.keys()) if prior[key] != current[key]},
        }
    return changes


def issue_draft(root, *, project_id, draft_id, manuscript, outputs, parent_draft=None, trace_path=None,
                reproduction=None):
    from genre_structures import ID, asset, inspect_structure, registry
    from state import digest, locked, now, save

    root = Path(root).resolve()
    source = project_file(root, manuscript)
    if not ID.fullmatch(draft_id) or not outputs:
        raise ValueError("Issue needs a simple draft ID and at least one published output")
    if source.is_dir():
        meeting, bodies, _ = load_meeting(source)
        project_id = project_id or meeting.get("project_id")
        if meeting.get("project_id", project_id) != project_id:
            raise ValueError("Manuscript belongs to another project")
        source = source / "content.md"
    else:
        meeting = None
    body = source.read_bytes().decode("utf-8")
    trace_path = project_file(root, trace_path) if trace_path else source.with_name(source.name + ".scalar-trace.json")
    trace = read_json(trace_path) if trace_path.is_file() else None
    manuscript_hash = hashlib.sha256(body.encode()).hexdigest()
    if meeting is not None:
        catalog = bundle_placements(root, meeting, bodies, trace=trace, body=body)
        source_hash = content_sha256(meeting, body)
    else:
        structure = inspect_structure(body, root=root, trace=trace, reproduction=reproduction)
        if not structure or not structure["pass"]:
            raise ValueError("Issue needs a valid marked manuscript or bound scalar trace")
        catalog = structure["placement_catalog"]
        source_hash = manuscript_hash
    published = {}
    for value in outputs:
        target = project_file(root, value)
        if not target.is_file():
            raise ValueError("Draft output must be a file: " + str(value))
        output_hash = digest(target)
        receipt_path = target.with_name("render.json")
        if meeting is not None:
            if not receipt_path.is_file():
                raise ValueError("Meeting output needs the render receipt beside it: " + str(value))
            receipt = read_json(receipt_path)
            if (receipt.get("artifact") != target.name or receipt.get("artifact_sha256") != output_hash
                    or receipt.get("source_content_sha256") != source_hash):
                raise ValueError("Render output differs from the selected manuscript: " + str(value))
        published[target.relative_to(root).as_posix()] = output_hash
    path = ledger_path(root, project_id)
    with locked(path):
        ledger = read_ledger(path, project_id)
        records = ledger["drafts"]
        saved = next((row for row in records if row["draft_id"] == draft_id), None)
        identity = {"manuscript": {"path": source.relative_to(root).as_posix(), "sha256": manuscript_hash},
                    "source_content_sha256": source_hash, "output_sha256": published,
                    "registry_version": {"schema": registry()["schema"],
                    "sha256": digest(asset("registry/genre_structures.json"))}}
        if saved:
            if any(saved[key] != value for key, value in identity.items()) or (
                    parent_draft is not None and saved["parent_draft_id"] != parent_draft):
                raise ValueError("This draft ID was issued for different content")
            return saved
        parent = next((row for row in records if row["draft_id"] == parent_draft), None) if parent_draft else (
            records[-1] if records else None)
        if parent_draft and parent is None:
            raise ValueError("Unknown parent draft: " + parent_draft)
        number = len(records) + 1
        titles = {lang: pattern.format(number=number) for lang, pattern in registry()["numbering"]["draft"].items()}
        snapshot = draft_snapshot(catalog)
        saved = {"project_id": project_id, "draft_id": draft_id, "number": number, "titles": titles,
                 "parent_draft_id": parent["draft_id"] if parent else None, "issued_at": now(),
                 **identity, "snapshot": snapshot, "diff": draft_diff(parent["snapshot"] if parent else {}, snapshot),
                 "placement_catalog": catalog}
        records.append(saved)
        save(path, ledger)
        return saved


def edit_section(bundle, section_id, changes, *, expected_revision, body=None):
    with bundle_locked(bundle):
        return _edit_section(bundle, section_id, changes, expected_revision=expected_revision, body=body)


def _edit_section(bundle, section_id, changes, *, expected_revision, body=None):
    meeting, bodies, revision = load_meeting(bundle)
    if revision != expected_revision:
        raise ValueError("Meeting sources changed; reload the current edition before saving")
    permitted = {"title", "visible", "layout", "artifacts", "caption", "speaker_notes"}
    if meeting.get("structure"):
        permitted.update({"slot", "primary_message_id", "message_role", "quantities",
                          "claim_id", "source_references", "decision_id", "meeting_evidence"})
    if set(changes) - permitted:
        raise ValueError("Section edit contains a non-display field")
    section = next((row for row in meeting["sections"] if row["id"] == section_id), None)
    if section is None:
        raise ValueError("Unknown section: " + section_id)
    section.update(changes)
    if "title" in changes:
        section["title"] = meeting_section_title(meeting, section, "", edited=True)
    if section.get("layout", "stack") not in LAYOUTS:
        raise ValueError("Unknown section layout")
    if any(identity not in meeting["artifacts"] for identity in section.get("artifacts", [])):
        raise ValueError("Section references an exhibit outside this saved bundle")
    if body is not None:
        content_path = Path(bundle) / "content.md"
        markdown = content_path.read_text(encoding="utf-8")
        write_text(content_path, replace_section_body(markdown, section_id, body))
    write_json(Path(bundle) / "meeting.json", meeting)
    return {"source_revision": load_meeting(bundle)[2], "analysis_executed": False}


def fold_into_exhibit(bundle, source_id, exhibit_id, *, layout="stack"):
    """Move a prose section onto the exhibit it explains and hide the prose-only page.

    The exhibit page takes the prose section's heading and body, so the claim and
    its table or figure share one page.
    """
    with bundle_locked(bundle):
        _fold_into_exhibit(bundle, source_id, exhibit_id, layout)


def _fold_into_exhibit(bundle, source_id, exhibit_id, layout):
    meeting, bodies, revision = load_meeting(bundle)
    source = next((row for row in meeting["sections"] if row["id"] == source_id), None)
    if source is None:
        raise ValueError("Unknown section: " + source_id)
    _edit_section(bundle, exhibit_id, {"title": source["title"], "layout": layout},
                  body=bodies.get(source_id, ""), expected_revision=revision)
    _edit_section(bundle, source_id, {"visible": False}, expected_revision=load_meeting(bundle)[2])


def change_sections(bundle, *, expected_revision, order=None, add=None, remove=None):
    with bundle_locked(bundle):
        return _change_sections(bundle, expected_revision=expected_revision, order=order, add=add, remove=remove)


def _change_sections(bundle, *, expected_revision, order=None, add=None, remove=None):
    meeting, bodies, revision = load_meeting(bundle)
    if revision != expected_revision:
        raise ValueError("Meeting sources changed; reload before saving")
    sections = meeting["sections"]
    if add:
        if not NAME.fullmatch(add["id"]) or any(row["id"] == add["id"] for row in sections):
            raise ValueError("New section needs a distinct simple ID")
        section = {"id": add["id"], "title": add.get("title", ""), "visible": True,
                   "layout": "stack", "artifacts": [], "caption": "", "speaker_notes": ""}
        if meeting.get("structure"):
            section.update({key: add[key] for key in ("slot", "primary_message_id", "message_role", "quantities",
                                                     "claim_id", "source_references", "decision_id") if key in add})
        sections.append(section)
        bodies[add["id"]] = add.get("body", bodies.get(add["id"], ""))
    if remove:
        if not any(row["id"] == remove for row in sections):
            raise ValueError("Unknown removed section: " + remove)
        sections[:] = [row for row in sections if row["id"] != remove]
        bodies.pop(remove, None)
    if order is not None:
        by_id = {row["id"]: row for row in sections}
        if len(order) != len(by_id) or set(order) != set(by_id):
            raise ValueError("Order must contain every section ID exactly once")
        sections[:] = [by_id[key] for key in order]
    # Removed sections retain their draft text; reordering changes only the
    # structure. Adding text first keeps the current structure readable.
    if add:
        existing_text = (Path(bundle) / "content.md").read_text(encoding="utf-8")
        write_text(Path(bundle) / "content.md",
                   replace_section_body(existing_text, add["id"], bodies[add["id"]]))
    write_json(Path(bundle) / "meeting.json", meeting)
    return {"source_revision": load_meeting(bundle)[2], "analysis_executed": False}


def artifact_public_text(entry):
    """Consume the Gallery's explicit public projection; retain metadata in the bundle."""
    parts = entry.get("public_text", [])
    if not isinstance(parts, list) or any(not isinstance(text, str) or not text.strip() for text in parts):
        raise ValueError("public_text must contain the selected Gallery's public propositions")
    return "\n\n".join(parts)


def is_table(entry):
    plot_type = entry.get("display", {}).get("plot_type", entry.get("plot_type"))
    return plot_type == "table" if plot_type else entry.get("kind") in TABLE_KINDS


def table_cells(entry):
    """Use the selected saved table presentation in document and native Slides exports."""
    presentation = entry.get("presentation")
    if presentation:
        headers = []
        for row in presentation["headers"]:
            headers.append([value for cell in row for value in
                            [cell["text"], *([""] * (cell.get("colspan", 1) - 1))]])
        width = len(headers[-1]) if headers else 0
        rows = []
        for row in [*presentation["body"], *presentation.get("footer", [])]:
            values = [row.get("label", ""), *row.get("cells", [])]
            if row.get("kind") == "panel":
                values.extend([""] * (width - len(values)))
            if len(values) != width:
                raise ValueError("Saved table presentation width differs from its header")
            rows.append(values)
        return headers, rows
    rows = entry.get("rows", [])
    definitions = entry.get("columns") or ([{"key": key, "label": key} for key in rows[0]] if rows else [])
    columns = [item["key"] for item in definitions]
    if not columns:
        return [], []
    display = entry.get("display", {})
    def cell(value, key=None):
        if type(value) in (int, float) and key in display.get("formats", {}):
            value = format(value, display["formats"][key])
        return str(value if value is not None else "—")
    labels = {item["key"]: display.get("column_labels", {}).get(item["key"], item.get("label", item["key"])) +
              (" (" + item["unit"] + ")" if item.get("unit") else "") for item in definitions}
    labels.update(display.get("labels", {}))
    return [[cell(labels.get(key, key)) for key in columns]], [[cell(row.get(key, ""), key) for key in columns] for row in rows]


def table_markdown(entry):
    headers, rows = table_cells(entry)
    if not headers:
        return ""
    def line(values):
        return "| " + " | ".join(str(value).replace("|", "\\|").replace("\n", " ") for value in values) + " |"
    return "\n".join([line(headers[0]), line(["---", *(["---:"] * (len(headers[0]) - 1))]),
                      *(line(row) for row in [*headers[1:], *rows])])


def exhibit_markdown(entry, output_format="html", *, slides=False, caption=""):
    files = entry.get("files", {})
    extensions = (".pdf", ".png", ".jpg", ".jpeg", ".svg") if output_format == "pdf" else (".png", ".jpg", ".jpeg", ".svg")
    image = next((value for extension in extensions for value in files.values() if Path(value).suffix.lower() == extension), None)
    notes = artifact_public_text(entry)
    if output_format == "pdf" and caption:
        notes = (notes.rstrip("。") + "。" if notes else "") + caption
    if is_table(entry) and entry.get("rows"):
        content = table_markdown(entry)
        if output_format == "pdf" and notes:
            return content + "\n\n: " + notes
    elif image:
        caption = entry.get("title", "")
        if output_format == "pdf" and notes:
            caption += ". " + notes
        size = (" height=3in" if len(caption) > 500 else " height=4.25in") if output_format == "pdf" and slides else ""
        content = "![" + caption.replace("[", "\\[").replace("]", "\\]") + "](" + image + "){fig-alt=" + json.dumps(entry.get("title", ""), ensure_ascii=False) + size + "}"
        if output_format == "pdf":
            return content
    else:
        content = table_markdown(entry)
    return content + ("\n\n" + notes if notes else "")


def meeting_section_title(meeting, section, body, *, edited=False):
    from genre_structures import frame_labels, frame_title, frame_title_message, genre_entry, markdown_message, title_form

    title = section["title"]
    structure = meeting.get("structure")
    slot = section.get("slot")
    if not structure or not slot or meeting.get("document_type") == "article":
        return title
    entry = genre_entry(structure.get("genre", "research_meeting"), structure["research_type"])
    form = title_form(entry)
    if not form or slot not in entry["default_order"]:
        return title
    language = meeting["language"]
    message = frame_title_message(title, slot, form, language)
    if not message or message == form["draft_message"][language]:
        message = title if edited and title not in frame_labels(slot, language) else markdown_message(body)
        if not message:
            for key in section.get("artifacts", []):
                message = markdown_message(artifact_public_text(meeting["artifacts"][key]))
                if message:
                    break
    return frame_title(slot, message, form, language)


def document_source(root, meeting, bodies, output_format="html"):
    template = template_path(root, "meeting_template.qmd")
    if template is None:
        raise ValueError("Missing tex/slides/meeting_template.qmd")
    slides = []
    article = meeting.get("document_type") == "article"
    structure = meeting.get("structure")
    if structure:
        from genre_structures import document_marker, slot_marker

        slides.append(document_marker(structure.get("genre", "research_meeting"), structure["research_type"],
                                      meeting["language"], "markdown" if article else "meeting", [],
                                      structure["exhibit_ids"]))
    for section in meeting["sections"]:
        if not section.get("visible", True):
            continue
        body = bodies[section["id"]]
        for text in (body, section.get("caption", ""), section.get("speaker_notes", "")):
            if "{{<" in text or re.search(r"!\s*\[", text):
                raise ValueError("Select saved figures through section.artifacts; body text cannot include files or Quarto shortcodes")
        selected = section.get("artifacts", [])
        exhibit_parts = [exhibit_markdown(meeting["artifacts"][key], output_format, slides=not article,
                         caption=section.get("caption", "") if index == len(selected) - 1 else "")
                         for index, key in enumerate(selected)]
        exhibits = "\n\n".join(exhibit_parts)
        layout = section.get("layout", "stack")
        if layout in {"figure-left", "figure-right"} and exhibits:
            first, second = (exhibits, body) if layout == "figure-left" else (body, exhibits)
            content = ":::: {.columns}\n::: {.column width=\"52%\"}\n" + first + "\n:::\n::: {.column width=\"48%\"}\n" + second + "\n:::\n::::"
        elif layout == "figures" and exhibit_parts:
            width = str(100 / len(exhibit_parts))
            columns = "\n\n".join('::: {.column width="' + width + '%"}\n' + part + "\n:::" for part in exhibit_parts)
            content = (body + "\n\n" if body else "") + ":::: {.columns}\n" + columns + "\n::::"
        else:
            content = "\n\n".join(part for part in (body, exhibits) if part)
        if section.get("caption") and not (output_format == "pdf" and exhibit_parts):
            content += "\n\n::: {.exhibit-note}\n" + section["caption"] + "\n:::"
        if section.get("speaker_notes") and not article:
            content += "\n\n::: {.notes}\n" + section["speaker_notes"] + "\n:::"
        heading = "# " if article else "## "
        if structure and "slot" in section:
            content = slot_marker({"quantities": [], "primary_message_id": None, "message_role": None,
                                   **section, "exhibit_ids": selected}) + "\n\n" + content
        title = meeting_section_title(meeting, section, body)
        section_text = heading + title.replace("\n", " ") + " {#" + section["id"] + "}\n\n" + content
        if article and output_format == "pdf" and len(selected) == 1:
            entry = meeting["artifacts"][selected[0]]
            headers, rows = table_cells(entry)
            if is_table(entry) and headers:
                # Keep a short table, its heading and definition together. Larger
                # tables retain longtable's ordinary page continuation.
                cell_width = max(12, 85 // len(headers[0]))
                lines = sum(max((len(str(cell)) + cell_width - 1) // cell_width for cell in row)
                            for row in [*headers, *rows])
                lines += (len(artifact_public_text(entry)) + len(body) + 84) // 85
                if lines <= 28:
                    section_text = "```{=latex}\n\\begin{minipage}{\\linewidth}\n```\n\n" + section_text + "\n\n```{=latex}\n\\end{minipage}\n```"
        slides.append(section_text)
    substitutions = {"title": json.dumps(meeting["title"], ensure_ascii=False),
                     "abstract": json.dumps(meeting.get("abstract", ""), ensure_ascii=False),
                     "date": json.dumps(meeting.get("date", ""), ensure_ascii=False),
                     "language": json.dumps(meeting.get("language", "ja"), ensure_ascii=False),
                     "body": "\n\n".join(slides)}
    return re.sub(r"\{\{(title|abstract|date|language|body)\}\}", lambda match: substitutions[match.group(1)], template.read_text(encoding="utf-8"))


def check_bundle_deck(root, meeting, bodies):
    if meeting.get("meeting_content"):
        from genre_structures import inspect_structure

        result = inspect_structure(document_source(root, meeting, bodies))
        if not result["pass"]:
            raise ValueError("Meeting deck: " + json.dumps(result["errors"], ensure_ascii=False))


def preview_markdown(bundle, *, asset_base_url=""):
    """Render the complete visible deck as a GitHub/browser Markdown preview."""
    meeting, bodies, revision = load_meeting(bundle)
    output = ["# " + meeting["title"], meeting.get("date", "")]
    for section in meeting["sections"]:
        if not section.get("visible", True):
            continue
        body = bodies[section["id"]]
        output.extend(["## " + meeting_section_title(meeting, section, body), body])
        for key in section.get("artifacts", []):
            entry = meeting["artifacts"][key]
            picture = next((path for path in entry.get("files", {}).values()
                            if Path(path).suffix.lower() in {".png", ".jpg", ".jpeg", ".svg"}), None)
            if is_table(entry) or not picture:
                output.append(table_markdown(entry))
            else:
                url = asset_base_url.rstrip("/") + "/" + quote(picture, safe="/") if asset_base_url else picture
                output.append("![" + entry.get("title", key).replace("]", "\\]") + "](" + url + ")")
            output.append(artifact_public_text(entry))
        output.append(section.get("caption", ""))
    if meeting.get("issue_url"):
        output.append("[関連 Issue](" + meeting["issue_url"] + ")")
    output.append("資料の版: `" + revision[:12] + "`")
    return "\n\n".join(str(part) for part in output if part) + "\n"


def render_bundle(root, bundle, output, *, quarto="quarto", output_format="html"):
    root = Path(root).resolve()
    bundle, output = (root / bundle).resolve(), (root / output).resolve()
    meeting, bodies, revision = load_meeting(bundle)
    if output.exists():
        raise ValueError("Choose a new render directory; completed editions are retained")
    source = document_source(root, meeting, bodies, output_format)
    manuscript = (bundle / "content.md").read_text(encoding="utf-8")
    trace_path = bundle / "content.md.scalar-trace.json"
    trace = read_json(trace_path) if trace_path.is_file() else None
    catalog = bundle_placements(root, meeting, bodies, trace=trace, body=manuscript)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".ers-meeting-render-", dir=output.parent) as temporary:
        stage = Path(temporary)
        if meeting.get("document_type") == "article" and output_format == "pdf":
            # econsocart defines none of the caption names Babel's language setup reads; luatexja-fontspec
            # sets the Japanese text, so the PDF article omits the Babel language.
            source = re.sub(r"^lang:.*\n", "", source, count=1, flags=re.MULTILINE)
        # Japanese documents and decks take the Japanese caption names and slide type sizes.
        if str(meeting.get("language", "ja")).startswith("ja") and source.startswith("---\n"):
            source = "---\njapanese: true\n" + source[4:]
        (stage / "index.qmd").write_text(source, encoding="utf-8")
        # An isolated document root prevents repository render hooks and engines
        # from participating in a saved-exhibit render.
        (stage / "_quarto.yml").write_text("project:\n  type: default\nengine: markdown\nexecute:\n  enabled: false\n  freeze: true\n", encoding="utf-8")
        consumed = set()
        asset_versions = {}
        for section in meeting["sections"]:
            if not section.get("visible", True):
                continue
            for key in section.get("artifacts", []):
                entry = meeting["artifacts"][key]
                for role, relative in entry.get("files", {}).items():
                    if relative in consumed or "(" + relative + ")" not in source:
                        continue
                    source_asset, asset_version = verified_asset(bundle, entry, role)
                    target = stage / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source_asset, target)
                    consumed.add(relative)
                    asset_versions[relative] = asset_version
        article = meeting.get("document_type") == "article"
        target_format = {"html": "html" if article else "revealjs", "pdf": "pdf" if article else "beamer", "markdown": "gfm"}[output_format]
        command = [quarto, "render", "index.qmd", "--to", target_format, "--no-execute"]
        templates = [template_path(root, "meeting_template.qmd")]
        if output_format == "html" and not article:
            # Quarto's legacy Reveal template registers the MathJax 2 plugin
            # while supplying its MathJax 3 loader. Keep the installed template
            # and its partials, selecting Reveal's official MathJax 3 interface.
            resource_root = Path(subprocess.run([quarto, "--paths"], check=True,
                                 capture_output=True, text=True).stdout.splitlines()[-1])
            reveal_template = resource_root / "formats/revealjs/pandoc/template.html"
            reveal_source = reveal_template.read_text(encoding="utf-8")
            if re.search(r"\bRevealMath\s*,", reveal_source):
                reveal_source = re.sub(r"\n        math: \{.*?\n        \},",
                    "\n        mathjax3: {\n          mathjax: '$mathjaxurl$',\n        },",
                    reveal_source, flags=re.DOTALL)
                reveal_source = re.sub(r"\bRevealMath\s*,", "RevealMath.MathJax3,", reveal_source)
                adapter = stage / "revealjs-mathjax3.html"
                adapter.write_text(reveal_source, encoding="utf-8")
                templates.append(reveal_template)
                for name in ("title-slide.html", "toc-slide.html"):
                    partial = reveal_template.with_name(name)
                    shutil.copyfile(partial, stage / name)
                    templates.append(partial)
                command += ["--template", str(adapter)]
        if output_format == "pdf":
            family = "paper" if article else "slides"
            adapter = template_path(root, "pandoc_template.latex", family)
            if adapter is None:
                raise ValueError("Missing existing " + family + "/pandoc_template.latex")
            command += ["--template", str(adapter), "--pdf-engine", "lualatex"]
            templates.append(adapter)
            if article:
                for name in ("econsocart.cls", "econsocart.cfg", "ecta-fullname.bst"):
                    source_style = template_path(root, name, "paper")
                    if source_style is None:
                        raise ValueError("Missing existing Econometrica style: " + name)
                    shutil.copyfile(source_style, stage / name)
                    templates.append(source_style)
        rendered = subprocess.run(command, cwd=stage, capture_output=True, text=True)
        if rendered.returncode:
            log = stage / "index.log"
            detail = "\n" + "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]) if log.is_file() else ""
            raise RuntimeError("Quarto render failed:\n" + rendered.stdout + rendered.stderr + detail)
        extension = {"html": "html", "pdf": "pdf", "markdown": "md"}[output_format]
        completed = stage / ("index." + extension)
        if not completed.is_file():
            raise ValueError("Document renderer did not return its declared output")
        published = stage / "completed"
        published.mkdir()
        shutil.copyfile(completed, published / completed.name)
        latex_files = {}
        if output_format == "pdf":
            latex_names = ["index.tex"] + (["econsocart.cls", "econsocart.cfg", "ecta-fullname.bst"] if article else [])
            for name in latex_names:
                source_file = stage / name
                latex_files[name] = hashlib.sha256(source_file.read_bytes()).hexdigest()
        if output_format == "markdown" and (stage / "assets").exists():
            shutil.copytree(stage / "assets", published / "assets")
        record = {"source_revision": revision, "source_content_sha256": content_sha256(meeting, manuscript),
                  "placement_catalog": catalog, "format": output_format, "command": command,
                  "artifact": completed.name, "artifact_sha256": hashlib.sha256(completed.read_bytes()).hexdigest(),
                  "consumed_assets": sorted(consumed), "asset_versions": asset_versions,
                  "latex_files": latex_files,
                  "template_versions": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in templates},
                  "analysis_executed": False,
                  "renderer": subprocess.run([quarto, "--version"], check=True, capture_output=True, text=True).stdout.strip()}
        write_json(published / "render.json", record)
        os.replace(published, output)
    return record


def register_edition(bundle, url, *, kind, expected_revision, source_revision=None):
    with bundle_locked(bundle):
        return _register_edition(bundle, url, kind=kind, expected_revision=expected_revision,
                                 source_revision=source_revision)


def _register_edition(bundle, url, *, kind, expected_revision, source_revision=None):
    meeting, _, revision = load_meeting(bundle)
    if revision != expected_revision:
        raise ValueError("Meeting sources changed; reload before linking an edition")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Edition needs its returned HTTPS URL")
    if any(row["url"] == url for row in meeting.get("editions", [])):
        return {"url": url, "status": "already-linked"}
    edition = {"kind": kind, "url": url, "source_revision": source_revision or revision}
    if source_revision in {None, revision}:
        edition["source_content_sha256"] = content_sha256(
            meeting, (Path(bundle) / "content.md").read_text(encoding="utf-8"))
    meeting.setdefault("editions", []).append(edition)
    write_json(Path(bundle) / "meeting.json", meeting)
    return {"url": url, "source_revision": load_meeting(bundle)[2]}


def native_slides_requests(bundle, *, asset_base_url=None):
    """Return native Google Slides operations for a newly created independent deck."""
    import math
    import unicodedata

    meeting, bodies, revision = load_meeting(bundle)
    check_bundle_deck(Path(bundle), meeting, bodies)
    requests, notes, images = [], {}, []
    prefix = "ers_" + revision[:12] + "_"
    body_size = 32 if str(meeting.get("language", "ja")).startswith("ja") else 28

    def text_height(text, width, size):
        if not text:
            return 0
        lines = 0
        for line in text.splitlines():
            units = sum(1 if unicodedata.east_asian_width(char) in {"W", "F"} else 0.55 for char in line)
            lines += max(1, math.ceil(units * size / (width - 16)))
        return lines * size * 1.25 + 10

    def box(page, name, text, x, y, width, height, size, color=None):
        if not text:
            return None
        identity = prefix + name
        requests.append({"createShape": {"objectId": identity, "shapeType": "TEXT_BOX", "elementProperties": {
            "pageObjectId": page, "size": {"width": {"magnitude": width, "unit": "PT"}, "height": {"magnitude": height, "unit": "PT"}},
            "transform": {"scaleX": 1, "scaleY": 1, "translateX": x, "translateY": y, "unit": "PT"}}}})
        requests.append({"insertText": {"objectId": identity, "text": text}})
        style = {"fontFamily": "Noto Sans JP", "fontSize": {"magnitude": size, "unit": "PT"}}
        if color:
            style["foregroundColor"] = {"opaqueColor": {"rgbColor": color}}
        requests.append({"updateTextStyle": {"objectId": identity, "textRange": {"type": "ALL"}, "style": style, "fields": ",".join(style)}})
        requests.append({"updateParagraphStyle": {"objectId": identity, "textRange": {"type": "ALL"},
            "style": {"lineSpacing": 110, "spaceAbove": {"magnitude": 0, "unit": "PT"}, "spaceBelow": {"magnitude": 5, "unit": "PT"}},
            "fields": "lineSpacing,spaceAbove,spaceBelow"}})
        return identity
    cover = prefix + "cover"
    requests.append({"createSlide": {"objectId": cover, "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
    box(cover, "cover_title", meeting["title"], 40, 120, 640, 110, 40,
        {"red": 146 / 255, "green": 46 / 255, "blue": 65 / 255})
    box(cover, "cover_date", meeting.get("date", ""), 40, 260, 640, 45, body_size)
    notes[cover] = ""
    for index, section in enumerate(row for row in meeting["sections"] if row.get("visible", True)):
        page = prefix + "slide_" + str(index)
        requests.append({"createSlide": {"objectId": page, "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
        title = meeting_section_title(meeting, section, bodies[section["id"]])
        title_size = 36 if body_size == 32 else 32
        title_height = text_height(title, 664, title_size)
        box(page, "title_" + str(index), title, 28, 18, 664, title_height, title_size,
            {"red": 146 / 255, "green": 46 / 255, "blue": 65 / 255})
        entries = [meeting["artifacts"][key] for key in section.get("artifacts", [])]
        lines, bullet_ranges, position = [], [], 0
        for line in bodies[section["id"]].splitlines():
            bullet = bool(re.match(r"^[-*] ", line))
            line = re.sub(r"^[-*] ", "", line)
            line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
            line = re.sub(r"\*\*([^*]+)\*\*", r"\1", line)
            length = len(line.encode("utf-16-le")) // 2
            if bullet and line.strip():
                bullet_ranges.append({"type": "FIXED_RANGE", "startIndex": position, "endIndex": position + length})
            lines.append(line)
            position += length + 1
        body = "\n".join(lines)
        layout = section.get("layout", "stack")
        content_y = 18 + title_height + 10
        caption = "\n\n".join(part for part in [*(artifact_public_text(entry) for entry in entries),
                                               section.get("caption", "")] if part)
        caption_height = text_height(caption, 650, body_size)
        exhibit_bottom = 390 - caption_height
        if entries and layout in {"figure-left", "figure-right"}:
            body_x, image_x = (388, 30) if layout == "figure-left" else (30, 350)
            body_width, image_width = 302, 340
            body_height = exhibit_bottom - content_y
            image_y, image_height = content_y, body_height
        else:
            body_x, image_x = 30, 30
            body_width, image_width = 650, 650
            body_height = text_height(body, body_width, body_size) if entries else exhibit_bottom - content_y
            image_y = content_y + body_height + (8 if body else 0)
            image_height = exhibit_bottom - image_y
        if entries and image_height < 80:
            raise ValueError("Section text fills its exhibit area; shorten the body or select a side layout: " + section["id"])
        if text_height(body, body_width, body_size) > body_height:
            raise ValueError(f"Section text fills its slide at {body_size} pt; split the section: " + section["id"])
        if caption_height > 390 - content_y:
            raise ValueError(f"Section caption fills its slide at {body_size} pt; split the section: " + section["id"])
        body_id = box(page, "body_" + str(index), body, body_x, content_y, body_width, body_height, body_size)
        for text_range in bullet_ranges:
            requests.append({"createParagraphBullets": {"objectId": body_id, "textRange": text_range, "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}})
        for number, entry in enumerate(entries):
            tile_width = image_width / max(1, len(entries))
            tile_x = image_x + number * tile_width
            files = entry.get("files", {})
            paths = files.values() if isinstance(files, dict) else files
            picture = next((value for value in paths if Path(value).suffix.lower() in {".png", ".jpg", ".jpeg"}), None)
            picture_role = next((role for role, value in files.items() if value == picture), None) if isinstance(files, dict) else None
            if entry.get("rows") and (is_table(entry) or not picture):
                headers, rows = table_cells(entry)
                column_count = len(headers[-1])
                values = [*headers, *rows]
                cell_width = (tile_width - 12) / column_count
                if cell_width <= 16:
                    raise ValueError(f"Section table columns are too narrow at {body_size} pt; split the table: " + section["id"])
                required_row_height = max(text_height("—" if value is None else str(value), cell_width, body_size)
                                          for values_row in values for value in values_row)
                if required_row_height * len(values) > image_height:
                    raise ValueError(f"Section table fills its slide at {body_size} pt; split the table or its section: " + section["id"])
                identity = prefix + "table_" + str(index) + "_" + str(number)
                requests.append({"createTable": {"objectId": identity, "rows": len(values), "columns": column_count, "elementProperties": {
                    "pageObjectId": page, "size": {"width": {"magnitude": tile_width - 12, "unit": "PT"}, "height": {"magnitude": image_height, "unit": "PT"}},
                    "transform": {"scaleX": 1, "scaleY": 1, "translateX": tile_x, "translateY": image_y, "unit": "PT"}}}})
                requests.append({"updateTableCellProperties": {"objectId": identity,
                    "tableRange": {"location": {"rowIndex": 0, "columnIndex": 0}, "rowSpan": len(headers), "columnSpan": column_count},
                    "tableCellProperties": {"tableCellBackgroundFill": {"solidFill": {"color": {"rgbColor": {"red": 0.91, "green": 0.94, "blue": 0.97}}}}},
                    "fields": "tableCellBackgroundFill"}})
                for row_index, values_row in enumerate(values):
                    for column_index, value in enumerate(values_row):
                        location = {"rowIndex": row_index, "columnIndex": column_index}
                        cell = "—" if value is None else str(value)
                        if not cell:
                            continue
                        requests.append({"insertText": {"objectId": identity, "cellLocation": location, "text": cell}})
                        requests.append({"updateTextStyle": {"objectId": identity, "cellLocation": location, "textRange": {"type": "ALL"},
                            "style": {"fontFamily": "Noto Sans JP", "fontSize": {"magnitude": body_size, "unit": "PT"}, "bold": row_index < len(headers)}, "fields": "fontFamily,fontSize,bold"}})
            elif picture:
                local = str(verified_asset(bundle, entry, picture_role)[0] if picture_role else bundled_path(bundle, picture))
                url = asset_base_url.rstrip("/") + "/" + quote(picture, safe="/") if asset_base_url else local
                identity = prefix + "image_" + str(index) + "_" + str(number)
                # Slides fits the image inside this frame while preserving its intrinsic aspect ratio.
                requests.append({"createImage": {"objectId": identity, "url": url, "elementProperties": {
                    "pageObjectId": page, "size": {"width": {"magnitude": tile_width - 12, "unit": "PT"}, "height": {"magnitude": image_height, "unit": "PT"}},
                    "transform": {"scaleX": 1, "scaleY": 1, "translateX": tile_x, "translateY": image_y, "unit": "PT"}}}})
                if not asset_base_url:
                    images.append({"object_id": identity, "path": local})
            else:
                raise ValueError("Native Slides requires a saved PNG/JPEG or saved table rows: " + entry["id"])
        box(page, "caption_" + str(index), caption, 30, exhibit_bottom, 650, caption_height, body_size)
        notes[page] = section.get("speaker_notes", "")
    return {"title": meeting["title"] + (" — " + meeting["date"] if meeting.get("date") else ""),
            "mime_type": "application/vnd.google-apps.presentation", "source_revision": revision,
            "source_content_sha256": content_sha256(meeting, (Path(bundle) / "content.md").read_text(encoding="utf-8")),
            "requests": requests, "speaker_notes": notes, "images": images,
            "issue_url": meeting.get("issue_url", ""), "new_independent_edition": True}


def affected_bundles(root, changed):
    root = Path(root)
    common = {"harness/research_meetings.py", "harness/genre_structures.py", "harness/research_artifacts.py",
              "registry/genre_structures.json",
              "tex/slides/meeting_template.qmd",
              "tex/slides/pandoc_template.latex", "tex/paper/pandoc_template.latex",
              "tex/paper/econsocart.cls", "tex/paper/econsocart.cfg", "tex/paper/ecta-fullname.bst",
              ".github/workflows/meetings.yml"}
    if common.intersection(changed):
        return sorted(str(path.parent.relative_to(root)) for path in (root / "meetings").glob("*/meeting.json"))
    names = {"/".join(Path(path).parts[:2]) for path in changed
             if len(Path(path).parts) >= 3 and Path(path).parts[0] == "meetings"}
    return sorted(name for name in names if (root / name / "meeting.json").is_file())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("--root", type=Path, default=Path.cwd())
    create.add_argument("--selection", type=Path, required=True, help="Explicit saved gallery selection JSON")
    create.add_argument("--output", type=Path, required=True)
    create.add_argument("--title", default="")
    create.add_argument("--kind", default="meeting", help="Meeting template or data_verification_sheet / research_handback")
    create.add_argument("--project-view", type=Path)
    create.add_argument("--previous", type=Path)
    create.add_argument("--date", default="")
    create.add_argument("--issue-url", default="")
    create.add_argument("--github-source", default="")
    create.add_argument("--project-id")
    create.add_argument("--agenda", action="append")
    create.add_argument("--hypothesis", action="append")
    confirm = commands.add_parser("confirm")
    confirm.add_argument("--root", type=Path, default=Path.cwd())
    confirm.add_argument("--bundle", type=Path, required=True)
    confirm.add_argument("--project-id")
    issue = commands.add_parser("issue-draft")
    issue.add_argument("--root", type=Path, default=Path.cwd())
    issue.add_argument("--project-id")
    issue.add_argument("--draft-id", required=True)
    issue.add_argument("--parent-draft")
    issue.add_argument("--manuscript", type=Path, required=True)
    issue.add_argument("--output", type=Path, action="append", required=True)
    issue.add_argument("--trace", type=Path)
    issue.add_argument("--reproduction", type=Path)
    render = commands.add_parser("render")
    render.add_argument("--root", type=Path, default=Path.cwd())
    render.add_argument("--bundle", type=Path, required=True)
    render.add_argument("--output", type=Path, required=True)
    render.add_argument("--quarto", default="quarto")
    render.add_argument("--format", choices=("html", "pdf", "markdown"), default="html")
    native = commands.add_parser("google-slides")
    native.add_argument("--bundle", type=Path, required=True)
    native.add_argument("--output", type=Path, required=True)
    native.add_argument("--asset-base-url")
    edit = commands.add_parser("edit")
    edit.add_argument("--bundle", type=Path, required=True)
    edit.add_argument("--section", required=True)
    edit.add_argument("--patch", type=Path, required=True)
    edit.add_argument("--expected-revision", required=True)
    edit.add_argument("--body-file", type=Path)
    link = commands.add_parser("link-edition")
    link.add_argument("--bundle", type=Path, required=True)
    link.add_argument("--url", required=True)
    link.add_argument("--kind", default="google-slides")
    link.add_argument("--expected-revision", required=True)
    link.add_argument("--source-revision")
    preview = commands.add_parser("preview")
    preview.add_argument("--bundle", type=Path, required=True)
    preview.add_argument("--output", type=Path, required=True)
    preview.add_argument("--asset-base-url", default="")
    args = parser.parse_args(argv)
    if args.command in {"google-slides", "preview"}:
        bundle, output = args.bundle.resolve(), args.output.resolve()
        sources = {(bundle / name).resolve() for name in ("meeting.json", "content.md")}
        if output in sources or output.is_relative_to((bundle / "assets").resolve()):
            raise ValueError("A meeting export cannot replace its editable sources or saved exhibits")
    if args.command == "create":
        entries = read_json(args.selection)
        entries = entries["items"] if isinstance(entries, dict) else entries
        result = create_bundle(args.root, args.output, entries, title=args.title, kind=args.kind,
                               project_view=read_json(args.project_view) if args.project_view else None,
                               previous=args.previous, date=args.date, issue_url=args.issue_url,
                               github_source=args.github_source, project_id=args.project_id,
                               agenda=args.agenda, hypotheses=args.hypothesis)
    elif args.command == "confirm":
        result = confirm_meeting(args.root, args.bundle, project_id=args.project_id)
    elif args.command == "issue-draft":
        result = issue_draft(args.root, project_id=args.project_id, draft_id=args.draft_id,
                             manuscript=args.manuscript, outputs=args.output, parent_draft=args.parent_draft,
                             trace_path=args.trace, reproduction=args.reproduction)
    elif args.command == "render":
        result = render_bundle(args.root, args.bundle, args.output, quarto=args.quarto, output_format=args.format)
    elif args.command == "google-slides":
        result = native_slides_requests(args.bundle, asset_base_url=args.asset_base_url)
        write_json(args.output, result)
        result = {"output": str(args.output), "slides": len(result["speaker_notes"]), "source_revision": result["source_revision"]}
    elif args.command == "edit":
        result = edit_section(args.bundle, args.section, read_json(args.patch), expected_revision=args.expected_revision,
                              body=args.body_file.read_text(encoding="utf-8") if args.body_file else None)
    elif args.command == "link-edition":
        result = register_edition(args.bundle, args.url, kind=args.kind, expected_revision=args.expected_revision, source_revision=args.source_revision)
    else:
        write_text(args.output, preview_markdown(args.bundle, asset_base_url=args.asset_base_url))
        result = {"output": str(args.output)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
