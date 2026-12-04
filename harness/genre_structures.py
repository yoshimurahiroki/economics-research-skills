"""Generate and lint research skeletons from the shared genre registry."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext
from difflib import SequenceMatcher
from functools import lru_cache
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import sys
import unicodedata


HERE = Path(__file__).resolve().parent
MARKER = re.compile(r"(?m)^[ \t]*(?:<!--|%)[ \t]+ers-(structure|slot|move) (\{[^\n]*\})[ \t]*(?:-->)?[ \t]*$")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]*\Z")
FRAME = re.compile(r"(?ms)^[ \t]*\\begin\{frame\}([^\n]*)(.*?)^[ \t]*\\end\{frame\}")
BRACES = re.compile(r"\\[{}]|[{}]")
# Latin Modern Sans Bold advances in thousandths of an em, for ASCII 32–126.
TITLE_ADVANCES = (
    367, 367, 578, 917, 550, 1029, 831, 306, 428, 428, 550, 856, 306, 367, 306, 550,
    550, 550, 550, 550, 550, 550, 550, 550, 550, 550, 306, 306, 894, 856, 894, 519,
    733, 733, 733, 703, 794, 642, 611, 733, 794, 331, 519, 764, 581, 978, 794, 794,
    703, 794, 703, 611, 733, 764, 733, 1039, 733, 733, 672, 343, 575, 343, 556, 733,
    550, 525, 561, 489, 561, 511, 336, 550, 561, 256, 286, 531, 256, 867, 561, 550,
    561, 561, 372, 422, 404, 561, 500, 744, 500, 500, 476, 575, 319, 575, 556,
)


def asset(relative, alias=None):
    for path in (HERE.parent / relative, HERE / (alias or Path(relative).name)):
        if path.is_file():
            return path
    raise ValueError("Missing genre structure asset: " + relative)


@lru_cache(maxsize=None)
def module(relative, alias=None):
    path = asset(relative, alias)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@lru_cache(maxsize=1)
def registry():
    return json.loads(asset("registry/genre_structures.json").read_text(encoding="utf-8"))


def canonical_genre(genre):
    if not isinstance(genre, str):
        raise ValueError("Genre must be a registry ID")
    return genre.replace("-", "_")


def _base_genre_entry(genre, research_type):
    try:
        genres = registry()["genres"]
        entries = genres[genre]
        if genre == "reading_deck":
            return {**genres["reading_notes"][research_type], **entries}
        if genre == "short_talk":
            if research_type not in entries["research_types"]:
                raise KeyError(research_type)
            return entries["structure"]
        return entries[research_type] if research_type in entries else entries["general"]
    except KeyError as exc:
        raise ValueError(f"Unknown genre or research type: {genre}/{research_type}") from exc


def genre_entry(genre, research_type, *, selection=None):
    genre = canonical_genre(genre)
    if selection is not None:
        return _selection_entry(selection, genre, research_type)
    return _base_genre_entry(genre, research_type)


def identify_genre(genre=None, *, request="", manuscript=""):
    """Explicit genre wins; contradictory or absent evidence leaves it unknown."""
    if genre is not None:
        genre = canonical_genre(genre)
        if genre not in registry()["genres"]:
            raise ValueError("Unknown genre: " + genre)
        return {"genre": genre, "provenance": "explicit", "reason": "explicit genre selection"}
    evidence = defaultdict(list)
    source = visible_source(manuscript)
    marked = False
    for match in MARKER.finditer(source):
        if match[1] == "structure":
            named = json.loads(match[2]).get("genre")
            if named in registry()["genres"]:
                evidence[named].append("structure marker")
                marked = True
    for name, policy in registry().get("writing_genres", {}).items():
        for label, value in (("request", request), ("manuscript", source)):
            if label == "manuscript" and marked:
                continue
            if any(re.search(pattern, value, re.I | re.M) for pattern in policy.get(label + "_patterns", [])):
                evidence[name].append(label)
    if len(evidence) == 1:
        name, reasons = next(iter(evidence.items()))
        return {"genre": name, "provenance": "inferred", "reason": ", ".join(reasons)}
    return {"genre": None, "provenance": "unknown",
            "reason": "conflicting genre evidence: " + ", ".join(sorted(evidence)) if evidence else "no genre evidence"}


def resolve_stance(stance=None, *, text="", speaker_role=None):
    """A document can contain several speech acts; a referee cannot issue the editor's decision."""
    choices = registry().get("stances", {})
    if stance is not None and stance not in choices:
        raise ValueError("Unknown stance: " + str(stance))
    role = (speaker_role or "").casefold()
    referee = role in {"referee", "reviewer", "査読者"}
    if stance == "decision" and referee:
        raise ValueError("A referee recommendation is not an editorial decision")
    reason = "explicit stance" if stance else "no unambiguous stance evidence"
    provenance = "explicit" if stance else "unknown"
    if stance is None:
        matches = [key for key, value in choices.items()
                   if isinstance(value, dict) and any(re.search(p, text, re.I | re.M)
                                                      for p in value.get("patterns", []))]
        if referee and "decision" in matches:
            matches.remove("decision")
        if len(matches) == 1:
            stance, provenance, reason = matches[0], "inferred", "paragraph speech-act evidence"
    return {"stance": stance, "provenance": provenance, "reason": reason, "speaker_role": speaker_role}


def check_applicability(genre, rule_ids, candidate_counts=None, *, selection=None):
    """One lookup for prose and structure diagnostics, with auditable exclusions."""
    genre = canonical_genre(genre) if genre is not None else None
    if genre is not None and genre not in registry()["genres"]:
        raise ValueError("Unknown genre: " + genre)
    rules = list(dict.fromkeys(rule_ids))
    counts = candidate_counts or {}
    policy = registry().get("writing_genres", {}).get(genre, {})
    exempt, applicable = {}, []
    required = list(dict.fromkeys([*registry().get("protected_checks", []), *policy.get("required_checks", [])]))
    only = defaultdict(list)
    for name, rules_for_genre in registry().get("writing_genres", {}).items():
        for rule in rules_for_genre.get("required_checks", []):
            only[rule].append(name)
    if selection is not None:
        required = list(dict.fromkeys(required + _selection_entry(selection, genre, selection["research_type"])["template_checks"]))
    for rule in rules:
        count = counts.get(rule, 0)
        if type(count) is not int or count < 0:
            raise ValueError("Candidate counts must be nonnegative integers")
        reason = policy.get("checks", {}).get(rule)
        if not reason and genre is not None and rule in only and rule not in required:
            reason = "Genre-specific check: " + ", ".join(only[rule])
        if rule not in required and reason:
            exempt[rule] = {"reason": reason, "count": count}
        else:
            applicable.append(rule)
    return {"genre": genre, "applicable": applicable, "exemptions": exempt, "required_checks": required,
            "excluded_count": sum(row["count"] for row in exempt.values())}


TEMPLATE_FIELDS = {"id", "version", "genre", "research_type", "required_slots", "optional_slots",
                   "default_order", "headings", "length", "style", "checks", "source_refs"}


def _identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", value)


def _short_text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 200 and not re.search(
        r"[\r\n<>\\\x00-\x1f]", value)


def _template_root(root):
    if root is None:
        return None
    try:
        root = Path(root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError("Template root must be an existing directory") from exc
    if not root.is_dir():
        raise ValueError("Template root must be a directory")
    return root


def _template_file(root, name):
    if root is None:
        return None
    path = root / (name + ".json")
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
        raise ValueError("Template path must be a regular file under its authorized root")
    return path


def _template_entry(template, genre, research_type):
    """Overlay layout only. Built-in result roles, dependencies and argument slots are immutable."""
    entry = deepcopy(_base_genre_entry(genre, research_type))
    if not isinstance(template, dict) or set(template) - TEMPLATE_FIELDS:
        raise ValueError("Template accepts structure and metadata only, not manuscript text")
    if not _identifier(template.get("id")) or not _short_text(template.get("version")):
        raise ValueError("Template requires an ID and version")
    if canonical_genre(template.get("genre")) != genre or template.get("research_type", research_type) != research_type:
        raise ValueError("Template genre or research type conflicts with selection")
    base_required = set(entry["required_slots"])
    base_optional = set(entry["optional_slots"])
    permitted = base_required | base_optional
    result_slots = set(entry.get("result_slots", [slot for slot in entry["default_order"]
                                                 if registry()["roles"][slot].get("main_results")]))
    for key in ("required_slots", "optional_slots", "default_order"):
        value = template.get(key, entry[key])
        if not ids(value) or len(set(value)) != len(value):
            raise ValueError("Template requires distinct slot IDs: " + key)
        entry[key] = list(value)
    required, optional, order = (set(entry[key]) for key in ("required_slots", "optional_slots", "default_order"))
    # A requested summary page is an existing role, not a new source of claims.
    additional = {"summary"} if genre not in ("reading_notes", "reading_deck") else set()
    if (not base_required <= required or not result_slots <= order or required & optional or required | optional != order
            or not order <= permitted | additional):
        raise ValueError("Template must retain built-in required slots, result slots and valid section order")
    for slot in order:
        if not set(entry["dependencies"].get(slot, [])) <= order:
            raise ValueError("Template removes a required slot dependency")
    original_order = _base_genre_entry(genre, research_type)["default_order"]
    if entry.get("fixed_order") and [s for s in entry["default_order"] if s in permitted] != [
            s for s in original_order if s in order]:
        raise ValueError("Template changes fixed argument order")
    rank = {slot: i for i, slot in enumerate(entry["default_order"])}
    if any(rank[dep] > rank[slot] for slot in order for dep in entry["dependencies"].get(slot, [])):
        raise ValueError("Template changes argument dependency order")
    if "reading_groups" in entry and order != permitted:
        raise ValueError("Template must retain the reading groups")
    if "default_order" in template:
        entry["fixed_order"] = True
    headings = template.get("headings", {})
    if not isinstance(headings, dict) or not set(headings) <= order:
        raise ValueError("Template headings must map retained slots")
    for heading in headings.values():
        if isinstance(heading, dict):
            valid = bool(heading) and set(heading) <= {"en", "ja"} and all(_short_text(v) for v in heading.values())
        else:
            valid = _short_text(heading)
        if not valid:
            raise ValueError("Template heading must be short, plain, single-line text")
    for field in ("checks", "source_refs"):
        values = template.get(field, [])
        valid_value = (lambda s: bool(isinstance(s, str) and ID.fullmatch(s))) if field == "checks" else _short_text
        if (not isinstance(values, list) or not all(valid_value(s) for s in values)
                or len(values) != len(set(values))):
            raise ValueError("Template requires distinct metadata references: " + field)
    if "length" in template:
        length = template["length"]
        if (not isinstance(length, dict) or not length or set(length) - {"min", "max", "unit"}
                or set(length) != {"min", "max", "unit"} or length["unit"] not in {"characters", "words", "pages"}
                or type(length["min"]) is not int or type(length["max"]) is not int
                or not 0 <= length["min"] <= length["max"]):
            raise ValueError("Length must be a numeric min/max range with unit")
    if "style" in template and not _short_text(template["style"]):
        raise ValueError("Template style must be a short form convention")
    entry["headings"] = {**{slot: heading for slot, heading in entry.get("headings", {}).items() if slot in order},
                         **deepcopy(headings)}
    entry["template_checks"] = list(template.get("checks", []))
    return entry


def _template_digest(template, entry, source):
    payload = {"template": template, "entry": entry, "source": source,
               "policy": registry().get("writing_genres", {}).get(canonical_genre(template["genre"]), {}),
               "protected_checks": registry().get("protected_checks", [])}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _template_record(genre, research_type, template, user_root, project_root):
    name = template if template is not None else genre
    if not _identifier(name):
        raise ValueError("Template must be an ID, not a filesystem path")
    for source, root in (("user", user_root), ("project", project_root)):
        path = _template_file(_template_root(root), name)
        if path is not None:
            record = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(record, dict) or record.get("id") != name:
                raise ValueError("Template ID differs from its filename")
            return record, source
    if name != genre:
        raise ValueError("Unknown template: " + name)
    return {"id": genre, "version": str(registry()["schema"]), "genre": genre,
            "research_type": research_type}, "builtin"


def resolve_template(genre=None, research_type="general", *, request="", manuscript="", stance=None,
                     outlet=None, profile=None, reader=None, template=None, user_root=None, project_root=None,
                     speaker_role=None):
    """Return a resolved structure and fields to merge into the W1 writing brief before sealing it."""
    selected = identify_genre(genre, request=request, manuscript=manuscript)
    genre = selected["genre"]
    voice = resolve_stance(stance, speaker_role=speaker_role)
    brief_fields = {"genre": genre, "genre_provenance": selected["provenance"],
                    "selection_reason": selected["reason"], "stance": voice["stance"],
                    "stance_selection": voice, "outlet": outlet, "profile": profile, "reader_selection": reader,
                    "template_ref": None}
    if genre is None:
        if template is not None:
            raise ValueError("Select a genre to use a template")
        return {**selected, "template_ref": None, "entry": None, "brief_fields": brief_fields}
    record, source = _template_record(genre, research_type, template, user_root, project_root)
    entry = _template_entry(record, genre, research_type)
    ref = {"id": record["id"], "version": record["version"], "source": source,
           "digest": _template_digest(record, entry, source)}
    reason = selected["reason"] + "; " + source + " template " + record["id"]
    brief_fields.update(template_ref=ref, selection_reason=reason)
    result = {**selected, "reason": reason, "research_type": research_type, "template_ref": ref,
              "template": record, "entry": entry, "brief_fields": brief_fields,
              "template_path": record["id"] + ".json" if source != "builtin" else "registry/genre_structures.json"}
    result["checks"] = check_applicability(genre, [], selection=result)
    return result


def bind_template(brief, selection):
    """Merge selection into the existing W1 brief without replacing its reader or constraints."""
    if selection["genre"] is not None:
        _selection_entry(selection, selection["genre"], selection["research_type"])
        if selection["brief_fields"].get("template_ref") != selection["template_ref"]:
            raise ValueError("Brief template reference differs from resolved selection")
    result = deepcopy(brief)
    result.update(deepcopy(selection["brief_fields"]))
    # Activate W1's existing requirements path even for a legacy minimal brief.
    result.setdefault("outlet_constraints", [])
    return result


def _selection_entry(selection, genre, research_type):
    if selection.get("genre") != genre or selection.get("research_type") != research_type:
        raise ValueError("Selection genre or research type differs")
    template, ref = selection["template"], selection["template_ref"]
    entry = _template_entry(template, genre, research_type)
    if (ref.get("source") not in {"builtin", "user", "project"} or
            ref.get("id") != template["id"] or ref.get("version") != template["version"] or
            ref.get("digest") != _template_digest(template, entry, ref["source"]) or selection["entry"] != entry):
        raise ValueError("Template selection digest differs")
    return entry


def list_templates(genre, research_type="general", *, user_root=None, project_root=None):
    genre = canonical_genre(genre)
    names = {genre}
    seen = set()
    for root in (user_root, project_root):
        root = _template_root(root)
        if root:
            for path in root.glob("*.json"):
                if not _identifier(path.stem):
                    raise ValueError("Invalid template filename: " + path.name)
                if path.stem in seen:
                    continue
                seen.add(path.stem)
                candidate = _template_file(root, path.stem)
                record = json.loads(candidate.read_text(encoding="utf-8"))
                if not isinstance(record, dict) or record.get("id") != path.stem:
                    raise ValueError("Template ID differs from its filename")
                if canonical_genre(record.get("genre")) == genre and record.get("research_type", research_type) == research_type:
                    names.add(path.stem)
    return [resolve_template(genre, research_type, template=name, user_root=user_root,
                             project_root=project_root)["template_ref"] for name in sorted(names)]


def extract_template(documents, *, template_id, version, genre, research_type="general",
                     headings, checks=(), style=None, authorized=False):
    """Extract structure from admitted examples; no paragraph, quote or figure is copied."""
    if authorized is not True:
        raise ValueError("Template extraction requires authorized source documents")
    genre = canonical_genre(genre)
    base = _base_genre_entry(genre, research_type)
    if not isinstance(documents, (list, tuple)) or not documents:
        raise ValueError("Supply at least one authorized source")
    if not isinstance(headings, dict) or not all(_short_text(h) and _identifier(s) for h, s in headings.items()):
        raise ValueError("Map explicit source headings to existing slot IDs")
    order, labels, lengths, refs = [], {}, [], []
    for document in documents:
        if not isinstance(document, dict) or set(document) != {"text", "source_ref"} or not _short_text(document["source_ref"]):
            raise ValueError("Each source requires text and a source reference")
        source = visible_source(document["text"])
        source = re.sub(r"(?s)<!--.*?-->|\\begin\{(?:verbatim|lstlisting)\}.*?\\end\{(?:verbatim|lstlisting)\}", "", source)
        front = re.match(r"\A---\n(.*?)\n---(?:\n|$)", source, flags=re.S)
        native_abstract = ((front and re.search(r"(?m)^abstract\s*:", front[1]))
                           or re.search(r"(?m)^\s*\\begin\{abstract\}", source))
        if front:
            source = source[front.end():]
        extracted = [(m.start(), m[1]) for pattern in (
            r"(?m)^ {0,3}#{1,6}[ \t]+([^\n]+?)\s*#*\s*$",
            r"(?m)^[ \t]*\\(?:section|subsection|frametitle)\*?\{([^{}\n]+)\}",
            r"(?m)^[ \t]*\\begin\{frame\}(?:\[[^\n]*?\])?\{([^{}\n]+)\}",
        ) for m in re.finditer(pattern, source)]
        if native_abstract:
            native_label = next((label for label in ("Abstract", "要旨") if headings.get(label) == "abstract"), None)
            if native_label:
                extracted.append((-1, native_label))
        for _, heading in sorted(extracted):
            heading = re.sub(r"\s+\{[#.][^}]*\}$", "", heading.strip())
            if heading in headings:
                slot = headings[heading]
                if slot not in order:
                    order.append(slot)
                    labels[slot] = heading
        lengths.append(len(document["text"]))
        refs.append(document["source_ref"])
    if not set(base["required_slots"]) <= set(order):
        raise ValueError("Examples do not establish all mandatory argument slots")
    required = list(base["required_slots"])
    optional = [s for s in order if s not in required]
    # Preserve base slots absent in examples as available optional sections.
    for slot in base["default_order"]:
        if slot not in order:
            order.append(slot)
            optional.append(slot)
    record = {"id": template_id, "version": version, "genre": genre, "research_type": research_type,
              "required_slots": required, "optional_slots": optional, "default_order": order, "headings": labels,
              "length": {"min": min(lengths), "max": max(lengths), "unit": "characters"},
              "checks": list(checks), "source_refs": list(dict.fromkeys(refs))}
    if style is not None:
        record["style"] = style
    _template_entry(record, genre, research_type)
    return record


def claim_slots(genre, research_type):
    caps = registry()["claim_record"]["slot_caps"]
    return {slot: caps[slot] for slot in genre_entry(genre, research_type)["default_order"] if slot in caps}


def localized(value, language):
    if isinstance(value, dict):
        return value.get(language, "")
    return value or ""


def title_form(entry):
    return registry()["title_forms"].get(entry.get("title_form"))


def frame_labels(slot, language, heading=None):
    role = registry()["roles"][slot]
    full = role["names"][language]
    if heading:
        return heading, heading
    return full, role.get("short_names", {}).get(language, full)


def title_width(text, form, language):
    # Harano Aji Gothic uses one em for full-width characters.
    units = 0
    for char in unicodedata.normalize("NFC", text):
        if unicodedata.combining(char):
            continue
        if unicodedata.east_asian_width(char) in {"F", "W"}:
            units += 1000
        else:
            base = ord(unicodedata.normalize("NFKD", char)[0])
            units += TITLE_ADVANCES[base - 32] if 32 <= base <= 126 else 856
    return units * form["font_size_pt"][language] / (1000 * 72.27 / 72)


def title_exception(slot, message, form, language, *, title_kind=None, exhibit_ids=(), heading=None):
    """Check an author's display-only classification of a primary message."""
    if not isinstance(title_kind, str) or title_kind not in form.get("exceptions", {}):
        return False
    text = " ".join(message.split())
    labels = {label.casefold() for role in registry()["roles"]
              for label in frame_labels(role, language)}
    labels.update(label.casefold() for label in frame_labels(slot, language, heading))
    if (not text or text.casefold() in labels or text == form["draft_message"][language]
            or EXHIBIT_NUMBER.fullmatch(text)):
        return False
    if title_kind == "question":
        return (bool(text.rstrip("?？").strip()) and text.endswith(("?", "？"))
                or (language == "ja" and len(text) > 1 and text.endswith("か")))
    if title_kind == "figure_comparison":
        return isinstance(exhibit_ids, (list, tuple)) and bool(exhibit_ids) and ids(list(exhibit_ids))
    # A result is a finding, selected by the author from the slide's evidence.
    return title_kind == "result"


def frame_title(slot, message, form, language, *, measure=None, heading=None,
                title_kind=None, exhibit_ids=()):
    full, short = frame_labels(slot, language, heading)
    if not form or slot in form["exempt_roles"]:
        return full
    if title_kind is not None:
        if not title_exception(slot, message, form, language, title_kind=title_kind,
                               exhibit_ids=exhibit_ids, heading=heading):
            raise ValueError(f"Invalid slide title exception: {title_kind} ({slot})")
        return " ".join(message.split())
    message = " ".join(message.split()) or form["draft_message"][language]
    suffix = form["separator"][language] + message
    measured = measure(full + suffix) if measure else STAT.sub("00000", full + suffix)
    label = short if title_width(measured, form, language) > localized(form["title_width_bp"], language) else full
    return label + suffix


def frame_title_message(title, slot, form, language, *, heading=None,
                        title_kind=None, exhibit_ids=()):
    label, _, message = title.partition(form["separator"][language])
    if label in frame_labels(slot, language, heading):
        message = message.strip()
        if title_kind is None or title_exception(
                slot, message, form, language, title_kind=title_kind,
                exhibit_ids=exhibit_ids, heading=heading):
            return message
        return ""
    if title_exception(slot, title, form, language, title_kind=title_kind,
                       exhibit_ids=exhibit_ids, heading=heading):
        return title.strip()
    return ""


def markdown_message(body):
    for line in body.splitlines():
        line = re.sub(r"^\s*(?:[-*+]\s+|[0-9]+[.)]\s+)?", "", line).strip()
        if line and not line.startswith("|"):
            return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
    return ""


def ids(values):
    return isinstance(values, list) and all(isinstance(value, str) and ID.fullmatch(value) for value in values)


EXHIBIT_NUMBER = re.compile(
    r"(?i)(?<!\w)(?:table|figure)\s+(?:[a-z]\.?)?\d+(?:[.-]\d+)*[a-z]?\b|"
    r"(?:図|表)\s*(?:[a-z]\.?)?\d+(?:[.-]\d+)*[a-z]?")


def exhibit_number_key(value):
    label = re.sub(r"\s+", "", unicodedata.normalize("NFKC", value).casefold())
    return re.sub(r"^表", "table", re.sub(r"^図", "figure", label))


def nonempty_text(value):
    if isinstance(value, dict):
        return bool(value) and set(value) <= {"en", "ja"} and any(nonempty_text(v) for v in value.values())
    return isinstance(value, str) and bool(value.strip())


def adopted_result(record):
    """Select existing result identity and placement, not a second evidence record."""
    return {key: record[key] for key in (
        "id", "claim_id", "adoption", "result_role", "revision", "placement", "exhibit_ids", "quantity_ids")}


def storyline_contract(storyline):
    """Optional current selection in the existing v1 storyline; old drafts remain valid."""
    results = storyline["main_results"]
    if ("support_result_ids" not in storyline["answer"] and "exhibit_numbers" not in storyline
            and not any(set(record) & {"result_role", "adoption", "revision", "placement"} for record in results)):
        return None
    return {"support_result_ids": storyline["answer"]["support_result_ids"],
            "results": [adopted_result(result) for result in results],
            "exhibit_numbers": storyline.get("exhibit_numbers", {})}


def validate_result_selection(contract):
    schema = registry()["storyline_schema"]
    if not isinstance(contract, dict) or set(contract) != {"support_result_ids", "results", "exhibit_numbers"}:
        raise ValueError("Use the current adopted result selection and exhibit number map")
    records = contract["results"]
    if not isinstance(records, list) or not records:
        raise ValueError("The answer needs adopted supporting results")
    for record in records:
        if (not isinstance(record, dict) or set(record) != {
                "id", *schema["adopted_result_fields"], "exhibit_ids", "quantity_ids"}
                or not ids([record["id"], record["claim_id"], record["revision"]])
                or not ids(record["exhibit_ids"]) or not ids(record["quantity_ids"])
                or record["adoption"] != "adopted"
                or record["result_role"] not in schema["result_roles"]
                or record["placement"] not in schema["result_placements"]
                or (record["result_role"] != "interpretation" and record["placement"] != "body")):
            raise ValueError("Use current adopted results; keep candidates, rejected and record-only results in A4–A6")
    by_id = {record["id"]: record for record in records}
    supporting = contract["support_result_ids"]
    centers = {key for key, record in by_id.items() if record["result_role"] == "central"}
    essential = {key for key, record in by_id.items() if record["result_role"] == "essential"}
    if (len(by_id) != len(records) or not ids(supporting) or len(set(supporting)) != len(supporting)
            or not centers or not (centers | essential) <= set(supporting)
            or not set(supporting) <= {key for key, record in by_id.items() if record["placement"] == "body"}):
        raise ValueError("Link the central and essential adopted results to the answer")
    numbers = contract["exhibit_numbers"]
    if not isinstance(numbers, dict) or not ids(list(numbers)) or not all(
            isinstance(value, str) and EXHIBIT_NUMBER.fullmatch(unicodedata.normalize("NFKC", value))
            for value in numbers.values()):
        raise ValueError("Use exhibit IDs with explicit current display numbers")
    if len({exhibit_number_key(value) for value in numbers.values()}) != len(numbers):
        raise ValueError("Current exhibit display numbers must be distinct")
    if numbers and not {key for record in records for key in record["exhibit_ids"]} <= numbers.keys():
        raise ValueError("The current exhibit number map must cover the adopted displays")
    return by_id


def validate_storyline(storyline, research_type):
    schema = registry()["storyline_schema"]
    if storyline.get("schema") != schema["schema"]:
        raise ValueError("Expected " + schema["schema"])
    method = schema["method_field"].get(research_type)
    required = schema["required"] + ([method] if method else [])
    missing = [field for field in required if field not in storyline]
    if missing:
        raise ValueError("Missing storyline fields: " + ", ".join(missing))
    if not isinstance(storyline["main_results"], list) or not isinstance(storyline.get("slots", {}), dict):
        raise ValueError("Use an ordered main_results array and a slots object")
    fields = storyline.get("slots", {})
    moves = registry()["components"]["introduction_moves"]["default_order"]
    sequences = [value for key, value in fields.items() if isinstance(value, list)]
    if any(key not in moves for key, value in fields.items() if isinstance(value, list)):
        raise ValueError("Use ordered record arrays for introduction moves")
    for sequence in sequences:
        move_ids = [record.get("id") if isinstance(record, dict) else None for record in sequence]
        if not sequence or not ids(move_ids) or len(set(move_ids)) != len(move_ids):
            raise ValueError("Introduction moves require distinct message IDs")
    records = [storyline["answer"], *storyline["main_results"],
               *(value for value in fields.values() if isinstance(value, dict) and "text" in value),
               *(record for sequence in sequences for record in sequence)]
    for record in records:
        if (not isinstance(record, dict) or set(schema["result"]["required"]) - record.keys()
                or not all(ids(record[field]) for field in ("quantity_ids", "exhibit_ids"))):
            raise ValueError("A result requires text, quantity_ids and exhibit_ids")
    result_ids = [result.get("id") for result in storyline["main_results"]]
    if not ids(result_ids) or len(result_ids) != len(set(result_ids)):
        raise ValueError("Main results require distinct IDs")
    if not ids(storyline.get("exhibit_ids", [])):
        raise ValueError("Use exhibit IDs from the gallery selection or project")
    if storyline["main_results"] and not all(nonempty_text(value) for value in (
            storyline["research_question"], storyline["answer"]["text"])):
        raise ValueError("State the research question and central answer")
    if ("support_result_ids" in storyline["answer"] or "exhibit_numbers" in storyline
            or any(set(record) & {"result_role", "adoption", "revision", "placement"}
                   for record in storyline["main_results"])):
        if (not all(nonempty_text(value) for value in [storyline["research_question"], storyline["answer"]["text"],
                                                     *(result["text"] for result in storyline["main_results"])])):
            raise ValueError("State the research question, central answer and adopted result")
        if ("support_result_ids" not in storyline["answer"] or
                any(set(schema["adopted_result_fields"]) - record.keys() for record in storyline["main_results"])):
            raise ValueError("Bind the answer and adopted result IDs, roles, revisions and placement")
        by_id = validate_result_selection(storyline_contract(storyline))
        for record in storyline["main_results"]:
            if record["placement"] == "appendix" and not nonempty_text(record.get("placement_reason")):
                raise ValueError("Give the appendix result a reason tied to the main argument")
        supporting = [by_id[key] for key in storyline["answer"]["support_result_ids"]]
        raw_results = {result["id"]: result for result in storyline["main_results"]}
        if not set(storyline["answer"]["quantity_ids"]) <= {
                key for record in supporting for key in raw_results[record["id"]]["quantity_ids"]}:
            raise ValueError("Link each quantity in the answer to an adopted supporting result")
        if not set(storyline["answer"]["exhibit_ids"]) <= {
                key for record in supporting for key in record["exhibit_ids"]}:
            raise ValueError("Link each exhibit in the answer to an adopted supporting result")


def selected_slots(entry, optional, *, order=None):
    """Select semantic roles; adopt an explicit order when the argument supplies one."""
    required = entry["required_slots"]
    unknown = set(optional) - set(entry["optional_slots"]) - set(required)
    if unknown:
        raise ValueError("Unknown optional slots: " + ", ".join(sorted(unknown)))
    selected = set(required) | set(optional)
    pending = list(selected)
    while pending:
        for dependency in entry["dependencies"].get(pending.pop(), []):
            if dependency not in selected:
                selected.add(dependency)
                pending.append(dependency)
    default = [slot for slot in entry["default_order"] if slot in selected]
    if order is None:
        return default
    if not ids(order) or len(order) != len(selected) or set(order) != selected:
        raise ValueError("Adopted display order must contain each selected slot once")
    if entry.get("fixed_order") and order != default:
        raise ValueError("Adopted display order changes a fixed slot order")
    ranks = {slot: index for index, slot in enumerate(order)}
    if any(ranks[dep] > ranks[slot] for slot in order for dep in entry["dependencies"].get(slot, [])):
        raise ValueError("Adopted display order changes a slot dependency")
    return order


def group_slots(group):
    """Semantic membership and the accepted projection of that reading group."""
    return {*group["slots"], *(slot for unit in group.get("display_units", []) for slot in unit)}


def supporting_roles(layout, slot, group=None):
    """Roles that one displayed passage may cover, independent of its heading."""
    if layout.get("shared_display"):
        return set(layout["default_order"]) - {slot}
    allowed = set(layout.get("supporting_slots", {}).get(slot, []))
    if group is not None:
        allowed.update(group_slots(group))
    return allowed - {slot}


def shared_rows(rows, layout):
    """Project registered supporting roles onto one prose unit.

    The author supplies a passage covering several roles. A default projection
    combines identical or empty passages; distinct source passages remain
    available to compose. Independently sourced claims retain their placements.
    """
    rows = list(rows)
    hidden = set()
    for index, row in enumerate(rows):
        if index in hidden:
            continue
        slot = row["slot"]
        explicit = "supporting_slots" in row
        supporting = row.get("supporting_slots", layout.get("default_supporting_slots", {}).get(slot, []))
        if not ids(supporting) or len(supporting) != len(set(supporting)) or not set(supporting) <= supporting_roles(layout, slot):
            raise ValueError("Invalid supporting slots for " + slot)
        if not supporting:
            continue
        candidates = [i for i, other in enumerate(rows) if i != index and i not in hidden and other["slot"] in supporting]
        if set(rows[i]["slot"] for i in candidates) != set(supporting):
            if explicit:
                raise ValueError("A supporting slot must be selected and distinct")
            continue
        # Explicit outlet headings and independent evidence records retain their
        # own visible unit. An integrated semantic role is not an extra source.
        if any(rows[i]["slot"] in layout.get("headings", {}) or
               (rows[i].get("claim_id") and rows[i].get("claim_id") != row.get("claim_id"))
               or rows[i].get("result_refs") or rows[i].get("moves") or rows[i].get("supporting_slots")
               or rows[i].get("decision_id") or rows[i].get("meeting_evidence") for i in candidates):
            if explicit:
                raise ValueError("Retain independent evidence or template headings in their own display units")
            continue
        indexes = sorted([index, *candidates])
        if indexes != list(range(indexes[0], indexes[-1] + 1)):
            if explicit:
                raise ValueError("Supporting roles must be adjacent in the adopted display order")
            continue
        if not explicit:
            # Equal wording or a verbatim included passage needs no second
            # display. Two differently phrased claims require composition,
            # which the author's integrated record supplies explicitly.
            if any(rows[i]["body"].strip() not in row["body"] for i in candidates):
                continue
        row["supporting_slots"] = list(supporting)
        # Text-only roles usually have no placement metadata, but preserve any
        # shared metadata without double-registering a quantity or exhibit.
        for i in candidates:
            for key in ("exhibit_ids", "quantities", "source_references", "support_exhibit_ids"):
                if key in rows[i]:
                    values = row.get(key, [])
                    row[key] = [*values, *(value for value in rows[i][key] if value not in values)]
        hidden.update(candidates)
    return [row for index, row in enumerate(rows) if index not in hidden]


def slot_rows(genre, research_type, language, storyline, optional=(), *, long_talk=False, selection=None):
    genre = canonical_genre(genre)
    entry = genre_entry(genre, research_type, selection=selection)
    if language not in ("en", "ja"):
        raise ValueError("Choose language en or ja")
    validate_storyline(storyline, research_type)
    contract = storyline_contract(storyline)
    adopted = {record["id"]: record for record in contract["results"]} if contract else {}
    roles = registry()["roles"]
    form = title_form(entry)
    frame_messages = storyline.get("frame_messages", {}).get(genre, {})
    fields = storyline.get("slots", {})
    display_order = storyline.get("display_order", {})
    if not isinstance(display_order, dict) or set(display_order) - (registry()["genres"].keys() | {"introduction_moves"}):
        raise ValueError("Display order must name a genre or introduction_moves")
    unknown = fields.keys() - roles.keys()
    if unknown:
        raise ValueError("Unknown storyline slots: " + ", ".join(sorted(unknown)))
    optional = set(optional) | (fields.keys() & set(entry["optional_slots"]))
    if long_talk:
        optional.update(entry.get("long_talk_slots", []))
    genre_policy = registry()["genres"][genre]
    preview_slot = genre_policy.get("adopted_preview_slot") if contract else None
    answer_slot = genre_policy.get("adopted_answer_slot") if contract else None
    if preview_slot in entry["optional_slots"]:
        optional.add(preview_slot)
    result_slots = entry.get("result_slots", [
        slot for slot in entry["default_order"] if roles[slot].get("main_results")
    ])
    compressed_slot = genre_policy.get("adopted_result_slot") if contract else None
    if compressed_slot:
        result_slots = [compressed_slot]
    main_results = defaultdict(list)
    if result_slots:
        for item in storyline["main_results"]:
            if contract and item["placement"] == "appendix":
                if "appendix" in entry["default_order"]:
                    main_results["appendix"].append(item)
                continue
            slot = item.get("slot", result_slots[0])
            if slot not in result_slots:
                # An interpretation may belong beside the mechanism or specification
                # comparison rather than being a second principal estimate.
                if not (contract and item["result_role"] == "interpretation" and slot in entry["default_order"]
                        and slot in {"mechanism", "robustness", "comparative_statics", "additional"}):
                    slot = result_slots[0]
            main_results[slot].append(item)
        optional.update(main_results.keys() & set(entry["optional_slots"]))

    def text(field):
        method = registry()["storyline_schema"]["method_field"].get(research_type)
        if method and field in ("identification", "driving_assumptions") and field != method:
            return ""
        value = fields.get(field, storyline.get(field))
        if isinstance(value, dict) and "text" in value:
            value = value["text"]
        return localized(value, language)

    def joined(values, sep):
        return sep.join(dict.fromkeys(value.strip() for value in values if value and value.strip()))

    def rows(slot):
        definition = roles[slot]
        projection_id = entry.get("projection_slots", {}).get(slot, definition.get("projection"))
        projection = registry()["projections"].get(projection_id)
        if slot == answer_slot and contract:
            projection = registry()["projections"]["preview"]
        explicit = fields.get(slot)
        answer = storyline["answer"]
        result = [(slot, None)]
        # The existing ordered results supply distinct introductory findings
        # unless the author has composed a different preview.
        automatic_preview = False
        if slot == "intro_findings" and explicit is None:
            preview_records = [item for item in storyline["main_results"]
                               if not contract or item["placement"] == "body"]
            if len(preview_records) > 1:
                explicit = preview_records
                automatic_preview = True
        move_sequence = isinstance(explicit, list)
        if move_sequence:
            result = [(record["id"], record) for record in explicit]
        elif contract and slot == compressed_slot and main_results[slot]:
            records = main_results[slot]
            # A short talk keeps three frames. The comparison frame supports its
            # single answer with the adopted body results.
            combined = dict(records[0])
            combined["quantity_ids"] = list(dict.fromkeys(key for item in records for key in item["quantity_ids"]))
            combined["exhibit_ids"] = list(dict.fromkeys(key for item in records for key in item["exhibit_ids"]))
            combined["exhibit_references"] = {key: number for item in records
                                                for key, number in item.get("exhibit_references", {}).items()}
            combined["source_references"] = [ref for item in records for ref in item.get("source_references", [])]
            combined["text"] = joined([text("comparison"), text("identification"), text("driving_assumptions"),
                                       *(localized(item["text"], language) for item in records)], "\n\n")
            combined["primary_message"] = records[0].get("primary_message", records[0]["text"])
            result = [(slot, combined)]
        elif projection or slot == "question_answer":
            result = [(slot, answer)]
        elif contract and main_results.get(slot):
            result = [(item["id"], item) for item in main_results[slot]]
        elif isinstance(explicit, dict) and "text" in explicit:
            result = [(slot, explicit)]
        elif main_results.get(slot):
            result = [(item["id"], item) for item in main_results[slot]]
        for message_id, record in result:
            title = definition["names"][language]
            if record and record is not answer:
                title = localized(record.get("title"), language) or title
                if genre == "memo" and research_type == "research":
                    title = localized(record.get("primary_message"), language) or title
            custom_heading = localized(entry.get("headings", {}).get(slot), language)
            title = custom_heading or title
            quantity_role = projection["quantity_role"] if projection else (
                "appendix" if slot == "appendix" else "main")
            finding_first = contract or (genre == "memo" and research_type == "research")
            if finding_first and slot == "question_answer" and result_slots != ["question_answer"]:
                quantity_role = "summary"
            if record is not None and not automatic_preview and (not projection or move_sequence):
                quantity_role = record.get("redisplay_role", quantity_role)
            if move_sequence:
                body = localized(record["text"], language)
            elif slot == answer_slot and explicit is not None:
                body = joined((text(slot), text("answer")), "\n\n")
            elif projection:
                body = text(slot) if slot in ("recommendation", "intro_findings") and explicit is not None else joined(
                    (text(field) for field in projection["fields"]), " ")
            elif slot == "question_answer":
                fields_in_order = ("answer", "research_question") if finding_first else ("research_question", "answer")
                body = joined((text(field) for field in fields_in_order), "\n\n")
            elif contract and main_results.get(slot) and record is not None:
                body = localized(record["text"], language)
            elif explicit is not None:
                body = text(slot)
            elif record is not None:
                body = localized(record["text"], language)
            else:
                body = joined((text(field) for field in definition.get("storyline_fields", [])), " ")
            if genre == "public_column" and slot == "phenomenon" and body and storyline.get("case_kind") in ("actual", "hypothetical"):
                label = {"en": {"actual": "Actual case: ", "hypothetical": "Hypothetical example: "},
                         "ja": {"actual": "実例：", "hypothetical": "仮想例："}}[language][storyline["case_kind"]]
                if not body.startswith(label):
                    body = label + body
            title_kind = None
            if form:
                frame_message = frame_messages.get(message_id)
                title_kind = frame_message.get("title_kind") if isinstance(frame_message, dict) else None
                message = localized(frame_message, language)
                message = message or localized((record or {}).get("primary_message"), language)
                if not message:
                    if slot == "conclusion":
                        message = text("economic_consequence")
                    elif projection or slot == "question_answer":
                        message = localized(answer["text"], language)
                    elif not record and explicit is None and definition.get("storyline_fields"):
                        message = next(filter(None, map(text, definition["storyline_fields"])), "")
                    else:
                        message = markdown_message(body) if contract or genre == "research_meeting" else body
            if slot == "question_answer" and record is answer and (not finding_first or quantity_role == "main"):
                exhibits = list(answer["exhibit_ids"])
            else:
                exhibits = record["exhibit_ids"] if record and record is not answer and not projection else []
            if form:
                title = frame_title(slot, message, form, language, heading=custom_heading,
                                    title_kind=title_kind, exhibit_ids=exhibits)
            display_record = (explicit if projection and slot in ("recommendation", "intro_findings")
                              and isinstance(explicit, dict) and "text" in explicit else record)
            row = {
                "slot": slot, "title": title, "body": body, "primary_message_id": message_id,
                "message_role": definition["message_role"], "exhibit_ids": exhibits,
                **({"title_kind": title_kind} if title_kind is not None else {}),
                **({"claim_id": display_record.get("claim_id", display_record.get("id", "answer" if display_record is answer else message_id)),
                    "source_references": display_record.get("source_references", []),
                    **({"meeting_evidence": display_record["meeting_evidence"]} if "meeting_evidence" in display_record else {}),
                    **({"decision_id": display_record["decision_id"]} if display_record.get("decision_id") else {}),
                    **({"support_exhibit_ids": display_record["exhibit_ids"]} if projection and display_record["exhibit_ids"] else {}),
                    **({"supporting_slots": display_record["supporting_slots"]} if "supporting_slots" in display_record else {})}
                   if display_record else {}),
                "quantities": [{"id": key, "role": quantity_role}
                               for key in display_record["quantity_ids"]] if display_record else [],
            }
            if contract:
                refs = []
                usage = None
                if record is answer:
                    usage = "answer"
                    refs = [adopted[key] for key in contract["support_result_ids"]]
                    row["support_exhibit_ids"] = list(dict.fromkeys(
                        key for ref in refs for key in ref["exhibit_ids"]))
                elif move_sequence and slot == "intro_findings":
                    usage = "preview"
                    keys = record.get("support_result_ids", [record["id"]] if record["id"] in adopted
                                      else contract["support_result_ids"])
                    if not ids(keys) or not keys or not set(keys) <= {key for key, value in adopted.items() if value["placement"] == "body"}:
                        raise ValueError("Introduction previews require adopted supporting results")
                    refs = [adopted[key] for key in keys]
                    row["support_exhibit_ids"] = list(dict.fromkeys(key for ref in refs for key in ref["exhibit_ids"]))
                elif record and main_results.get(slot):
                    usage = "appendix" if slot == "appendix" else "evidence"
                    refs = ([adopted[item["id"]] for item in main_results[slot]]
                            if slot == compressed_slot else [adopted[record["id"]]])
                if refs:
                    row.update(result_refs=refs, result_usage=usage)
                reference_ids = set(exhibits) | {key for ref in refs for key in ref["exhibit_ids"]}
                explicit_refs = (record or {}).get("exhibit_references", {})
                if (not isinstance(explicit_refs, dict) or any(
                        contract["exhibit_numbers"].get(key) != number for key, number in explicit_refs.items())):
                    raise ValueError("Use the current exhibit ID and number in every reference")
                reference_ids.update(explicit_refs)
                if reference_ids & contract["exhibit_numbers"].keys():
                    row["exhibit_references"] = {key: number for key, number in contract["exhibit_numbers"].items()
                                                 if key in reference_ids}
            yield row

    selected = selected_slots(entry, optional, order=display_order.get(genre))
    moves = registry()["components"]["introduction_moves"]
    output = []
    for slot in selected:
        for row in rows(slot):
            if roles[slot].get("component") == "introduction_moves":
                move_slots = selected_slots(moves, fields.keys() & set(moves["optional_slots"]),
                                            order=display_order.get("introduction_moves"))
                row["moves"] = shared_rows([move for key in move_slots for move in rows(key)], moves)
            output.append(row)
    output = shared_rows(output, entry)
    if contract:
        # A second display of a result quantity is a comparison; an appendix-only
        # quantity can remain in the appendix. Main placements remain unique.
        seen = set()
        for row in output:
            for item in row["quantities"]:
                if item["role"] == "main":
                    if item["id"] in seen:
                        item["role"] = "comparison"
                    seen.add(item["id"])
    return output


def marker(kind, data, *, tex=False):
    value = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"% ers-{kind} {value}" if tex else f"<!-- ers-{kind} {value} -->"


def document_marker(genre, research_type, language, format_name, rows, exhibits=(), *, tex=False, gallery=None,
                    template_ref=None, case=None):
    attached = [key for row in rows for key in row["exhibit_ids"]]
    return marker("structure", {
        "genre": genre, "research_type": research_type, "language": language, "format": format_name,
        "exhibit_ids": list(dict.fromkeys([*exhibits, *attached])),
        **({"gallery": gallery} if gallery else {}),
        **({"template_ref": template_ref} if template_ref else {}),
        **(case or {}),
    }, tex=tex)


def slot_marker(row, *, tex=False, move=False):
    keys = ("slot", "primary_message_id", "message_role", "exhibit_ids", "quantities")
    optional = ("claim_id", "source_references", "decision_id", "support_exhibit_ids", "supporting_slots",
                "meeting_evidence", "result_refs", "result_usage", "exhibit_references", "title_kind")
    return marker("move" if move else "slot", {key: row[key] for key in (*keys, *optional) if key in row}, tex=tex)


def region(template, name, content):
    start, separator, rest = template.partition(f"%% BEGIN {name}\n")
    _, end, tail = rest.partition(f"%% END {name}\n")
    if not separator or not end:
        raise ValueError("Missing TeX template region: " + name)
    return start + separator + content.rstrip() + "\n" + end + tail


TEX_ESCAPE = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "&": r"\&", "%": r"\%",
    "#": r"\#", "_": r"\_", "$": r"\$", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
}
STAT = re.compile(r"\{\{stat:[A-Za-z][A-Za-z0-9_-]*\}\}")


def tex_text(body):
    parts = re.split("(" + STAT.pattern + ")", body)
    return "".join(part if i % 2 else "".join(TEX_ESCAPE.get(char, char) for char in part)
                   for i, part in enumerate(parts))


def model_deck_titles(template, storylines, measure):
    document = next(json.loads(match[2]) for match in MARKER.finditer(template) if match[1] == "structure")
    genre, language = document["genre"], document["language"]
    form = title_form(genre_entry(genre, document["research_type"]))
    messages = storylines[document["storyline_id"]]["frame_messages"][genre]
    overlong = []

    def project(match):
        row = json.loads(match[2])
        frame_message = messages[row["primary_message_id"]]
        message = frame_message[language]
        title_kind = frame_message.get("title_kind")
        title = frame_title(row["slot"], message, form, language, measure=measure,
                            title_kind=title_kind, exhibit_ids=row.get("exhibit_ids", []))
        visible_title = measure(title)
        if title_width(visible_title, form, language) > localized(form["title_width_bp"], language):
            overlong.append(visible_title)
        if document["format"] == "beamer":
            title = tex_text(title)
        marker_suffix = match[1]
        if title_kind is not None:
            row["title_kind"] = title_kind
            marker_suffix = marker_suffix.replace(match[2], json.dumps(row, ensure_ascii=False, separators=(",", ":")), 1)
        return title + marker_suffix

    result = re.sub(r"@frame-title@((?:\})?\n\s*(?:<!--|%) ers-slot (\{[^\n]*\})[^\n]*)", project, template)
    if overlong:
        raise ValueError(f"Model frame titles exceed one line ({genre}/{language}): " + " / ".join(overlong))
    return result


def placeholder(title, tex):
    return r"\slot{" + tex_text(title) + "}" if tex else "[" + title + "]"


def row_body(row, tex=False):
    visible = tex_text(row["body"]) if tex else row["body"]
    return visible or placeholder(row["title"], tex)


def render_rows(rows, *, tex=False, deck=False, level=1, meeting=False):
    """Render adopted display rows; supporting roles stay in metadata."""
    blocks = []
    for row in rows:
        title = row["title"]
        metadata = slot_marker(row, tex=tex)
        if "moves" in row:
            content = "\n\n".join(slot_marker(move, tex=tex, move=True) + "\n" + row_body(move, tex)
                                  for move in row["moves"])
        else:
            content = row_body(row, tex)
        if tex and deck:
            if meeting:
                content = re.sub(r"(?m)^(?:- [^\n]*(?:\n|$))+",
                                 lambda group: "\\begin{itemize}\n"
                                 + "\n".join("\\item " + line[2:] for line in group[0].splitlines())
                                 + "\n\\end{itemize}\n", content)
            blocks.append(r"\begin{frame}{" + tex_text(title) + "}\n" + metadata + "\n" + content + "\n" + r"\end{frame}")
        elif tex:
            if row["slot"] == "appendix":
                blocks.append(r"\appendix")
            blocks.append(r"\section{" + tex_text(title) + "}\n" + metadata + "\n\n" + content)
        else:
            blocks.append("#" * level + " " + title + "\n\n" + metadata + "\n\n" + content)
    return "\n\n".join(blocks)


def skeleton(genre, research_type, language, storyline, format_name, optional=(), *, long_talk=False, gallery=None,
             selection=None):
    genre = canonical_genre(genre)
    entry = genre_entry(genre, research_type, selection=selection)
    if format_name not in entry["formats"] or format_name == "meeting":
        raise ValueError("Choose a skeleton format from " + ", ".join(entry["formats"]))
    rows = slot_rows(genre, research_type, language, storyline, optional, long_talk=long_talk, selection=selection)
    tex = format_name in ("beamer", "ecta")
    deck = "beamer" in entry["formats"]
    heading = localized(storyline.get("title"), language) or entry["names"][language]
    case = {}
    contract = storyline_contract(storyline)
    exhibits = storyline.get("exhibit_ids", [])
    if contract:
        case["storyline_contract"] = contract
        if "appendix" not in entry["default_order"]:
            appendix_only = {key for record in contract["results"] if record["placement"] == "appendix"
                             for key in record["exhibit_ids"]} - {
                                 key for record in contract["results"] if record["placement"] == "body"
                                 for key in record["exhibit_ids"]}
            exhibits = [key for key in exhibits if key not in appendix_only]
    if genre == "public_column":
        if "case_kind" in storyline:
            if storyline["case_kind"] not in ("actual", "hypothetical"):
                raise ValueError("Column case_kind must be actual or hypothetical")
            case["case_kind"] = storyline["case_kind"]
        if "experience_source_ids" in storyline:
            if not ids(storyline["experience_source_ids"]):
                raise ValueError("Column experience sources must be source IDs")
            case["experience_source_ids"] = storyline["experience_source_ids"]
    meta = document_marker(genre, research_type, language, format_name, rows, exhibits,
                           tex=tex, gallery=gallery, template_ref=selection["template_ref"] if selection else None,
                           case=case)

    if format_name == "markdown":
        if "reading_groups" in entry:
            groups = []
            for number, group in enumerate(entry["reading_groups"], 1):
                group_rows = [row for row in rows if row["slot"] in group["slots"]]
                group_title = group["names"][language]
                if number == 1 and group_rows:
                    group_title = localized(entry.get("headings", {}).get(group_rows[0]["slot"]), language) or group_title
                level = "## " + str(number) + ". " + group_title
                blocks = render_rows(group_rows, level=3)
                if number == 1:
                    blocks = blocks.split("\n\n", 1)[1]
                groups.append(level + "\n\n" + blocks)
            content = "\n\n".join(groups)
        else:
            content = render_rows(rows, level=2)
        return "# " + heading + "\n\n" + meta + "\n\n" + content + "\n"

    abstract = next((row for row in rows if row["slot"] == "abstract"), None)
    # Keep the abstract in native front matter in both source formats.
    body = render_rows([row for row in rows if row is not abstract], tex=tex, deck=deck,
                       meeting=genre == "research_meeting")
    family = "slides" if deck else "paper"
    if tex:
        template = asset("tex/slides/main.tex" if deck else "tex/paper/ecta_template.tex").read_text(encoding="utf-8")
        title = re.sub(r"(?m)^\\title\{.*\}$", lambda _: r"\title{" + tex_text(heading) + "}", template, count=1)
        if abstract:
            title = region(title, "ABSTRACT", r"\begin{abstract}" + "\n" + slot_marker(abstract, tex=True)
                           + "\n" + row_body(abstract, True) + "\n" + r"\end{abstract}")
        return region(title, "BODY", meta + "\n\n" + body)

    template = asset(f"tex/{family}/quarto_template.qmd", family + "_quarto_template.qmd").read_text(encoding="utf-8")
    yaml = template.split("\n---\n", 1)[0]
    yaml = re.sub(r"(?m)^title: .*$", lambda _: "title: " + json.dumps(heading, ensure_ascii=False), yaml, count=1)
    yaml = re.sub(r"(?m)^lang: .*\n?", "", yaml).rstrip() + "\nlang: " + language
    if abstract:
        block = "\n".join("  " + line for line in row_body(abstract).splitlines())
        yaml = re.sub(r"(?m)^abstract: \|\n(?:^ .*\n)+", lambda _: "abstract: |\n" + block + "\n", yaml, count=1)
        meta = slot_marker(abstract) + "\n" + meta
    return yaml + "\n---\n\n" + meta + "\n\n" + body + "\n"


def visible_source(body):
    """Mask fenced Markdown so headings and metadata examples stay inert."""
    marker_pattern = re.compile(r"^ {0,3}(`{3,}|~{3,})")
    lines, fence = [], None
    for line in body.splitlines(keepends=True):
        match = marker_pattern.match(line)
        if fence:
            lines.append(" " * len(line.rstrip("\r\n")) + line[len(line.rstrip("\r\n")):])
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence) and not line[match.end():].strip():
                fence = None
        elif match:
            lines.append(" " * len(line.rstrip("\r\n")) + line[len(line.rstrip("\r\n")):])
            fence = match[1]
        else:
            lines.append(line)
    return "".join(lines)


def first_braced(text):
    start = text.find("{")
    if start < 0:
        return ""
    depth = 0
    for match in BRACES.finditer(text, start):
        if match[0] == "{":
            depth += 1
        elif match[0] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:match.start()]
    return ""


def exempt_heading(title, form, language):
    return title.casefold() in {heading.casefold() for heading in form["exempt_headings"][language]}


def tex_sections(body, deck, form=None, language="en"):
    if deck:
        appendix = re.search(r"(?m)^\s*\\appendix\b", body)
        for match in FRAME.finditer(body):
            options = re.sub(r"^\s*(?:\[[^\]]*\]|<[^>]*>)*\s*", "", match[1])
            content = match[2]
            title = first_braced(options) if options.startswith("{") else ""
            if not title:
                explicit = re.search(r"\\frametitle\s*\{", content)
                title = first_braced(content[explicit.end() - 1:]) if explicit else ""
            if not MARKER.search(content) and (
                re.search(r"\\(?:titlepage\b|maketitle\b|bibliography\s*\{|printbibliography\b)", content)
                or (form and (exempt_heading(title, form, language) or (appendix and match.start() > appendix.start())))
            ):
                continue
            yield title, match.start(), match.end(), content
    else:
        matches = list(re.finditer(r"(?m)^\s*\\(section\*?\{|begin\{abstract\})", body))
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
            if match[1].endswith("{abstract}"):
                close = body.find(r"\end{abstract}", match.end(), end)
                if close != -1:
                    end = close
                title = "Abstract"
                content = body[match.end():end]
            else:
                line_end = body.find("\n", match.end())
                title = first_braced(body[match.end() - 1:line_end])
                content = body[line_end + 1:end]
            yield title, match.start(), end, content


def markdown_blocks(body, metadata, deck, form=None):
    reader = module("scripts/route_registry.py")
    front = re.match(r"\A---\n(.*?)\n---(?:\n|$)", body, re.S)
    if front:
        body = re.sub(r"[^\r\n]", " ", front[0]) + body[front.end():]
    lines, headings = reader.markdown_sections(body)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    level = 2 if metadata["format"] == "meeting" else 1
    if deck:
        # Quarto's slide-level is part of the format and can be edited.
        configured = re.search(r"(?m)^\s*slide-level:\s*([1-6])\s*$", front[1]) if front else None
        level = int(configured[1]) if configured else level
    backup = False
    for heading in headings:
        start, end = heading["start"], heading["end"]
        title = re.sub(r"\s+\{[#.][^}]*\}$", "", heading["title"])
        if deck:
            content = "".join(lines[start + 1:end])
            attributes = heading["title"][len(title):]
            classes = set(re.findall(r"\.([\w-]+)", attributes))
            excluded = set(form["exempt_classes"]) if form else {"title-slide", "references"}
            if form and (classes & {"appendix", "backup"} or title.casefold() in {"appendix", "付録"}):
                backup = True
            if heading["level"] != level or classes & excluded:
                continue
            if form and (backup or exempt_heading(title, form, metadata["language"])) and not MARKER.search(content):
                continue
            yield title, offsets[start], offsets[end], content
        else:
            yield title, offsets[start], offsets[end], ""


def prose_paragraphs(body, tex):
    if tex:
        abstract = re.search(r"(?s)\\begin\{abstract\}(.*?)\\end\{abstract\}", body)
        main = body.partition("%% BEGIN BODY\n")
        if main[1]:
            body = main[2].partition("%% END BODY")[0]
        else:
            body = re.sub(r"(?s)^.*?\\(?:end\{frontmatter\}|begin\{document\})", "", body, count=1)
        if abstract:
            body = abstract[1] + "\n\n" + body
        body = re.sub(r"(?m)^[ \t]*%.*$", "", body)
        body = re.sub(r"(?m)^\s*\\(?:section|subsection|label|title|runtitle|author|address|support|kwd|bibliography\w*|IfFileExists)\b.*$", "\n", body)
        body = re.sub(r"(?s)\\begin\{(table\*?|figure\*?|tabular|longtable|equation\*?|align\*?|keyword)\}.*?\\end\{\1\}", "", body)
        body = re.sub(r"(?m)^\s*\\(?:begin|end)\{[^}]+\}\s*$", "\n", body)
        body = re.sub(r"\\slot\{([^{}]*)\}", r"\1", body)
    else:
        front = re.match(r"\A---\n(.*?)\n---\n", body, re.S)
        if front:
            abstract = re.search(r"(?m)^abstract: \|\n((?:^ .*\n)+)", front[1] + "\n")
            body = body[front.end():]
            if abstract:
                body = "\n".join(line.strip() for line in abstract[1].splitlines()) + "\n\n" + body
        body = re.sub(r"(?s)<!--.*?-->", "\n", body)
        body = re.sub(r"(?m)^#{1,6}\s+.*$", "\n", body)
        body = re.sub(r"(?m)^\s*(?:\||[-*+]\s|\d+[.)]\s|!\[|:{3,}).*$", "\n", body)
    for paragraph in re.split(r"\n[ \t]*\n", body):
        paragraph = " ".join(paragraph.split())
        if paragraph:
            yield paragraph


def layout_findings(layout, actual, name, errors, information):
    # One display row can carry several semantic roles at the same position.
    units = [[item] if isinstance(item, str) else item for item in actual]
    actual = [slot for unit in units for slot in unit]
    positions = {}
    for i, unit in enumerate(units):
        for slot in unit:
            positions.setdefault(slot, i)
    present = set(positions)
    missing = [slot for slot in layout["required_slots"] if slot not in present]
    if missing:
        errors.append({"code": "missing_slots", "component": name, "slots": missing})
    for slot, dependencies in layout["dependencies"].items():
        if slot not in positions:
            continue
        for needed in dependencies:
            if needed not in positions or positions[needed] > positions[slot]:
                errors.append({"code": "slot_dependency", "component": name, "slot": slot, "requires": needed})
    default_order = [slot for slot in layout["default_order"] if slot in present]
    first_order = list(dict.fromkeys(actual))
    if first_order != default_order:
        findings = errors if layout.get("fixed_order") else information
        findings.append({"code": "slot_order" if layout.get("fixed_order") else "default_order",
                         "component": name, "actual": first_order, "default": default_order})
    if layout.get("fixed_order"):
        ranks = {slot: i for i, slot in enumerate(layout["default_order"])}
        if first_order == default_order and any(ranks[first] > ranks[second] for first, second in zip(actual, actual[1:])):
            errors.append({"code": "slot_order", "component": name, "actual": actual, "default": default_order})


def slide_density(row, content, language):
    role = registry()["roles"].get(row.get("slot"), {})
    function = role.get("function", "unclassified")
    bounds = registry()["density"]
    content = MARKER.sub("", content)
    content = re.sub(r"(?s)<!--.*?-->|\\begin\{frame\}[^\n]*|\\frametitle\{[^}]*\}", "", content)
    bullets = len(re.findall(r"(?m)^\s*(?:[-*+]\s|\d+[.)]\s|\\item\b)", content))
    text = re.sub(r"\\[A-Za-z]+\b|!?\[[^\]]*\]\([^)]*\)|\{[#.][^}]*\}", "", content)
    words = len(re.findall(r"[A-Za-z0-9]+(?:[’'.-][A-Za-z0-9]+)*", text))
    japanese = len(re.findall(r"[\u3040-\u30ff\u3400-\u9fff]", text))
    result = {"code": "density", "function": function, "bullets": bullets, "english_words": words,
              "advisory": bounds["use"],
              "pooled_p10_p90": {"bullets": bounds["bullets"], "words": bounds["words"]},
              "function_quartiles": bounds["function_quartiles"].get(function)}
    if language == "ja":
        result["japanese_characters"] = japanese
    result["outside_pooled_range"] = (not bounds["bullets"][0] <= bullets <= bounds["bullets"][1]
                                      or language == "en" and not bounds["words"][0] <= words <= bounds["words"][1])
    return result


def meeting_main_content(content, tex):
    content = re.sub(r"(?s)<!--.*?-->", "", visible_source(content))
    if not tex:
        return re.sub(r"(?ms)^(:{3,})[ \t]+\{\.(?:notes|exhibit-note|footnotes)\b[^\n]*\n.*?^\1[ \t]*$", "", content)
    content = re.sub(r"(?ms)^[ \t]*\\begin\{(?:notes|footnotesize)\}.*?^[ \t]*\\end\{(?:notes|footnotesize)\}", "", content)
    return re.sub(r"(?m)(?<!\\)%.*$|^[ \t]*\\(?:begin|end)\{itemize\}[ \t]*$|"
                  r"^[ \t]*\\(?:note|footnote|caption)\b.*$|"
                  r"\\(?:note|footnote|caption)\{[^{}]*\}", "", content)


def meeting_label_values(content, labels):
    found = []
    for line in content.splitlines():
        line = re.sub(r"^\s*(?:[-*+] +|\\item\b\s*)?", "", line)
        line = re.sub(r"\*\*([^*]+)\*\*|\\textbf\{([^{}]+)\}", lambda m: m[1] or m[2], line)
        label, separator, value = re.sub("：", ":", line, count=1).partition(":")
        if separator and label.strip() in labels:
            value = value.strip()
            found.append((label.strip(), value if value not in {"—", "–", "-"} else ""))
    return found


def meeting_content_findings(row, content, language, *, tex=False, content_slot=False):
    config = registry()["meeting_content"]
    labels = config["labels"]
    slot = row["slot"]
    main = meeting_main_content(content, tex)
    errors = []

    def fields(name, *, repeat=False):
        required = labels[name][language]
        found = meeting_label_values(main, required)
        if not found or len(found) % len(required) or (not repeat and len(found) != len(required)):
            errors.append({"code": "meeting_" + name, "fields": required})
            return False
        invalid = [expected for index, (label, value) in enumerate(found)
                   if label != (expected := required[index % len(required)]) or not value]
        if invalid:
            errors.append({"code": "meeting_" + name, "fields": invalid})
        return not invalid

    if slot in ("agenda", "hypotheses", "decisions", "next"):
        empty_next = slot == "next" and re.sub(r"^(?:- |\\item\s+)", "", main.strip()) == (
            "なし" if language == "ja" else "None")
        complete = not empty_next and fields(slot, repeat=slot in ("hypotheses", "next"))
        if slot == "next" and complete:
            due = labels["next"][language][2]
            for _, value in meeting_label_values(main, [due]):
                try:
                    if date.fromisoformat(value).isoformat() != value:
                        raise ValueError(value)
                except ValueError:
                    errors.append({"code": "meeting_next_due", "field": due})
    if slot == "discussion" and not main.strip():
        errors.append({"code": "meeting_discussion"})
    if content_slot:
        evidence = row.get("meeting_evidence")
        if not isinstance(evidence, dict):
            evidence = {}
        premise_required = evidence.get("premise_required")
        if type(premise_required) is not bool:
            errors.append({"code": "meeting_premise_classification"})
        if premise_required is True or evidence.get("panel") == "exhibit_premise":
            fields("premise")
        exhibits = row.get("exhibit_ids", [])
        if exhibits:
            reading = evidence.get("reading")
            panel = evidence.get("panel")
            if reading not in ("direct", "interpretation"):
                errors.append({"code": "meeting_reading_classification"})
            if not isinstance(panel, str) or config["panels"].get(panel) != len(exhibits):
                errors.append({"code": "meeting_panel"})
            if reading == "interpretation" or panel == "exhibit_interpretation":
                fields("reading")
            if panel == "exhibit_method":
                fields("method")
    return errors


class PlacementSources:
    """Resolve saved result references once per manuscript."""

    def __init__(self, root, reproduction=None):
        self.root = Path(root).resolve()
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        self.read = lru_cache(maxsize=None)(self.read)
        self.producer = lru_cache(maxsize=None)(self.producer)
        self.packaged = {}
        if reproduction:
            metadata, _ = self.read(str(reproduction), True)
            for stage in (metadata or {}).get("provenance", {}).values():
                for key, path in stage.get("outputs", {}).items():
                    digest = stage.get("output_sha256", {}).get(key)
                    self.packaged[path, digest] = (stage.get("producer") or {}, stage.get("task"))
        store = self.root / ".agents/state/team.json"
        state, _ = self.read(str(store), True) if store.is_file() else (None, None)
        self.tasks = (state or {}).get("tasks", {})

    def read(self, name, parse):
        from research_evidence import read_json
        from state import digest

        path = (self.root / name).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            return None, None
        try:
            return (read_json(path.read_bytes(), str(path)) if parse else None), digest(path)
        except (OSError, ValueError):
            return None, None

    def resolve(self, ref):
        from research_evidence import lookup
        from state import content_hash

        if not isinstance(ref, dict) or not ref.get("path"):
            return None, None
        keys = ref.get("keys", [])
        value, digest = self.read(ref["path"], bool(keys) or str(ref["path"]).endswith((".json", ".json.gz")))
        if digest is None or ref.get("sha256", digest) != digest:
            return None, None
        try:
            if keys:
                value = lookup(value, keys, "placement")
                if value is None:
                    return None, None
            if "content_version" in ref and ref["content_version"] != content_hash(value):
                return None, None
        except (ValueError, KeyError, TypeError):
            return None, None
        return {**ref, "path": (self.root / ref["path"]).resolve().relative_to(self.root).as_posix(),
                "sha256": digest}, value

    def producer(self, name, sha256):
        if (name, sha256) in self.packaged:
            run, task_id = self.packaged[name, sha256]
            return {**run, "run_id": task_id}
        parts = Path(name).parts
        if parts[:2] == (".agents", "research") and len(parts) >= 5:
            task_id = parts[3]
            outputs = self.tasks.get(task_id, {}).get("outputs", {})
            execution = outputs.get("research:execution", {}).get("value", {})
            prepared = execution.get("prepared", {})
            if any(path == name and prepared.get("hashes", {}).get(key) == sha256
                   for key, path in prepared.get("outputs", {}).items()):
                return {**execution.get("producer", {}), "run_id": task_id}
        return {}

    def lineage(self, reference, *, producer=None, definition=None):
        source, value = self.resolve(reference)
        if source is None:
            return None
        producer = producer or {}
        definition = definition or {}
        result, _ = self.read(source["path"], source["path"].endswith((".json", ".json.gz")))
        result = result if isinstance(result, dict) else {}
        provenance = {**(result.get("provenance") or {}), **(producer.get("provenance") or {}), **{
            key: result[key] for key in ("script_sha256", "commit", "git_commit", "code_commit") if key in result}}
        refs = producer.get("references", {})
        run = self.producer(source["path"], source["sha256"])
        scripts = list(run.get("scripts", []))
        code = refs.get("code") or reference.get("code")
        if code and code not in scripts:
            scripts.append(code)
        construction = definition.get("data_construction") or result.get("data_construction") or {}
        data_records = list(run.get("data_records", []))
        record = construction.get("record") or result.get("data_record") or reference.get("data_record")
        if not record and Path((refs.get("data") or {}).get("path", "")).name == "data-record.json":
            record = refs["data"]
        if isinstance(record, dict) and record not in data_records:
            data_records.append(record)
        return {"result": source, "data_records": data_records, "scripts": scripts,
                "script_sha256": provenance.get("script_sha256") or provenance.get("code_sha256")
                or reference.get("script_sha256") or (code or {}).get("sha256")
                or (scripts[0]["sha256"] if len(scripts) == 1 else None),
                "commit": provenance.get("code_commit") or provenance.get("git_commit")
                or provenance.get("commit") or run.get("commit") or reference.get("commit"),
                "run_id": run.get("run_id") or producer.get("run_id"),
                **({"source_value": value} if source.get("keys") and not isinstance(value, (dict, list)) else {})}

    def scalar(self, occurrence):
        sources = []
        for ref in occurrence.get("sources", []):
            locator = {key: ref[key] for key in ("document_id", "locator") if key in ref}
            resolved, _ = self.resolve(ref)
            if resolved is None:
                if locator and not ref.get("path") and all(locator.get(key) for key in ("document_id", "locator")):
                    sources.append({"document": locator})
                continue
            keys = ref.get("keys", [])
            data, _ = self.read(resolved["path"], True)
            if len(keys) >= 2 and keys[0] == "statistics" and isinstance(data, dict):
                rid, _, quantity = keys[1].partition(".")
                record = data.get("records", {}).get(rid, {})
                origin = record.get("quantity_origins", {}).get(quantity)
                source = record.get("references", {}).get("result")
                if source and origin:
                    lineage = self.lineage({**source, "keys": origin}, producer=record)
                    if lineage:
                        sources.append({**lineage, "registry_reference": resolved})
                        continue
            sources.append({**self.lineage(ref), **({"document": locator} if locator else {})})
        return sources


def placement_catalog(root, rows, *, gallery=None, reproduction=None):
    """Associate displayed claims, scalar occurrences and Gallery rows to producing records."""
    sources = PlacementSources(root, reproduction)
    placements = []
    gallery = gallery or {}

    def place(kind, claim, position, provenance, **fields):
        placements.append({"kind": kind, "claim_id": claim, "display_position": position,
                           "provenance": provenance, **fields})

    for row in rows:
        position = row["display_position"]
        claim = row.get("claim_id") or row.get("primary_message_id") or row.get("slot") or "body"
        first = len(placements)
        registered = {item["id"] for item in row.get("quantities", [])}
        for stat in row.get("occurrences", []):
            key = stat["quantity_id"]
            registered.discard(key)
            place("quantity", claim, {**position, "span": stat["target"]}, sources.scalar(stat),
                  quantity_id=key, base_value=stat["value"], displayed_value=stat["rendered_value"],
                  displayed_unit=stat.get("rendered_unit"), **{field: stat.get(field)
                  for field in ("unit", "population", "period", "estimand")})
        for key in sorted(registered):
            place("quantity", claim, position, [], quantity_id=key)
        for index, key in enumerate(row.get("exhibit_ids", []), 1):
            exhibit_position = {**position, "exhibit": index}
            entry = gallery.get(key, {})
            gallery_ref = entry.get("source_reference", {})
            reference, _ = sources.resolve(gallery_ref)
            if not entry:
                place("exhibit", claim, exhibit_position, [], exhibit_id=key)
                continue
            from research_artifacts import gallery_cell
            display = entry.get("display", {})
            metadata = entry.get("metadata", {})
            producers = metadata.get("producers", {})
            definitions = metadata.get("result_definitions", {})
            plot_type = display.get("plot_type", entry.get("plot_type"))
            kind = "table" if plot_type == "table" or (not plot_type and entry.get("kind") in {
                "table", "table1", "descriptive", "sample_composition", "group_comparison",
                "regression", "regression_table"}) else "figure"
            content = []
            for result_id in entry.get("result_ids", []):
                producer = producers.get(result_id, {})
                definition = definitions.get(result_id, metadata)
                result = (producer.get("references") or {}).get("result")
                lineage = sources.lineage(result, producer=producer, definition=definition)
                if lineage:
                    content.append(lineage)
            place(kind, claim, exhibit_position, content or ([{"gallery": reference}] if reference else []),
                  exhibit_id=key, gallery_reference=reference)
            rows_ = entry.get("rows", [])
            indices = entry.get("row_indices", range(len(rows_)))
            columns = {column if isinstance(column, str) else column["key"]:
                       {} if isinstance(column, str) else column for column in entry.get("columns", [])}
            plotted = {display.get(field) for field in ("x", "y", "lower", "upper", "series", "value", "cohort", "time")}
            selected = columns if kind == "table" or not plotted - {None} else [field for field in columns if field in plotted]
            row_by_index = dict(zip(indices, rows_))
            regression = entry.get("presentation", {}).get("source_cells")
            cells = regression if regression is not None else [
                {"result_id": cell_row.get("result_id"), "source_row": original,
                 "field": field, "row": number, "column": field, "base_value": cell_row[field],
                 "displayed_value": gallery_cell(cell_row[field], field, display)}
                for number, (original, cell_row) in enumerate(row_by_index.items(), 1)
                for field in selected if type(cell_row.get(field)) in (int, float)]
            for cell in cells:
                rid, original, field = cell["result_id"], cell.get("source_row"), cell["field"]
                cell_row = row_by_index.get(original, {})
                producer = producers.get(rid, {})
                definition = {**metadata, **definitions.get(rid, {})}
                result = (producer.get("references") or {}).get("result")
                native = metadata.get("display_source", {})
                value = cell["base_value"]
                cell_ref = reference
                if reference and original is not None:
                    ref = {**reference, "keys": [*reference.get("keys", []), "rows", original, field]}
                    ref.pop("content_version", None)
                    cell_ref, _ = sources.resolve(ref)
                result_cell = None
                if result:
                    quantity = {"estimate": "coefficient", "se": "standard_error",
                                "std.error": "standard_error"}.get(field, field)
                    suffix = cell_row.get("term")
                    origin = producer.get("quantity_origins", {}).get(
                        quantity + "." + str(suffix) if suffix is not None else cell_row.get("statistic", ""))
                    candidates = []
                    if native.get("result_id") == rid and original is not None:
                        candidates.append([*native["key"], "rows", original, field])
                    if origin:
                        candidates.append(origin)
                    if original is None:
                        candidates.extend(([field], ["adopted", field], ["inference", field]))
                        if field == "n":
                            candidates.append(["observations"])
                    for keys in candidates:
                        candidate = {**result, "keys": keys}
                        bound, saved = sources.resolve(candidate)
                        if bound and (saved == value or isinstance(saved, dict) and saved.get("value") == value):
                            result_cell = candidate
                            break
                lineage = sources.lineage(result_cell or result, producer=producer, definition=definition)
                cell_id = f"{key}:{original if original is not None else cell['model']}:{field}"
                place("quantity", claim, {**exhibit_position, "row": cell["row"], "column": cell["column"],
                      **({"series": cell_row.get(display.get("series"))} if kind == "figure" else {})},
                      [lineage] if lineage else ([{"gallery": cell_ref}] if cell_ref else []),
                      exhibit_id=key, quantity_id=cell_id, gallery_reference=cell_ref,
                      base_value=value, displayed_value=cell["displayed_value"],
                      unit=("observations" if field in {"n", "observations"} else
                            columns.get(field, {}).get("unit") or cell_row.get("unit") or definition.get("unit")),
                      **{name: cell_row.get(name, definition.get(name)) for name in ("population", "period", "estimand")})
        if row.get("claim_id") and row.get("body"):
            linked = [source for placement in placements[first:]
                      if placement["kind"] != "quantity" or "exhibit_id" not in placement
                      for source in placement["provenance"]]
            for ref in row.get("source_references", []):
                lineage = sources.lineage(ref)
                if lineage:
                    linked.append(lineage)
            for key in row.get("support_exhibit_ids", []):
                supported = gallery.get(key, {})
                for producer in supported.get("metadata", {}).get("producers", {}).values():
                    lineage = sources.lineage(producer.get("references", {}).get("result"), producer=producer)
                    if lineage:
                        linked.append(lineage)
            place("claim", claim, position, list({json.dumps(source, sort_keys=True): source
                  for source in linked}.values()), text=row["body"],
                  **({"decision_id": row["decision_id"]} if row.get("decision_id") else {}))
    missing = [{"kind": p["kind"], "claim_id": p["claim_id"], "display_position": p["display_position"],
                **{key: p[key] for key in ("quantity_id", "exhibit_id") if key in p}}
               for p in placements if not p["provenance"]]
    return {"schema": "ers-placements-v1", "placements": placements, "unresolved": missing}


RESULT_JSON = (".json", ".json.gz")
DATA_SUFFIXES = {".csv", ".tsv", ".parquet", ".arrow", ".feather", ".dta", ".sas7bdat", ".sqlite", ".db"}
TITLE_NUMBER = re.compile(r"(?<![\d.])[-+−]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?")


def file_mentions(content, tex):
    """Literal exhibit paths, excluding comments and fenced code."""
    if tex:
        content = re.sub(r"(?m)(?<!\\)%.*$", "", content)
    else:
        content = re.sub(r"(?s)<!--.*?-->", "", content)
    paths = re.findall(r"\\(?:includegraphics\*?|input|include)(?:\s*\[[^\]]*\])?\s*\{([^{}]+)\}", content)
    if not tex:
        paths += re.findall(r"\]\(\s*<?([^\s)>]+)>?(?:\s+[^)]*)?\)", content)
        paths += re.findall(r"\{\{<\s*include\s+([^\s>]+)\s*>\}\}", content)
    return paths


def result_numbers(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from result_numbers(item)
    elif isinstance(value, list):
        for item in value:
            yield from result_numbers(item)
    elif type(value) in (int, float) or isinstance(value, str) and TITLE_NUMBER.fullmatch(value):
        try:
            number = Decimal(str(value).replace(",", "").replace("−", "-"))
            if number.is_finite():
                yield number
        except InvalidOperation:
            pass


def data_hashes(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "data_sha256" and isinstance(item, str) and item:
                yield item
            elif isinstance(item, (dict, list)):
                yield from data_hashes(item)
    elif isinstance(value, list):
        for item in value:
            yield from data_hashes(item)


def title_value_matches(number, saved):
    # Match the printed precision using the scalar projection's default
    # Decimal half-even rounding.
    if number == saved:
        return True
    with localcontext() as context:
        context.prec = max(50, len(number.as_tuple().digits) + 16, len(saved.as_tuple().digits) + 16)
        try:
            return saved.quantize(Decimal(1).scaleb(number.as_tuple().exponent)) == number
        except InvalidOperation:
            return False


def result_frame_findings(frame, title, content, row, sources, gallery, *, tex, draft):
    """Follow a frame's exhibits and scalar bindings to saved results."""
    result_paths, data_paths, mentioned, hashes, numbers = set(), set(), set(), set(), set()

    def path_key(path):
        if not isinstance(path, str) or not path or "://" in path:
            return None
        absolute = (sources.root / path).resolve()
        return absolute.relative_to(sources.root).as_posix() if absolute.is_relative_to(sources.root) else None

    def result_ref(ref, producer=None):
        if isinstance(ref, str):
            ref = {"path": ref}
        if not isinstance(ref, dict):
            return
        hashes.update(data_hashes(ref))
        path = path_key(ref.get("path"))
        if not path:
            return
        if Path(path).suffix.lower() in DATA_SUFFIXES:
            data_paths.add(path)
            _, digest = sources.read(path, False)
            hashes.add(digest or path)
        elif path.lower().endswith(RESULT_JSON):
            full, _ = sources.read(path, True)
            keys = ref.get("keys", [])
            resolved, _ = sources.resolve(ref)
            # A registry collects results; follow its selected source.
            if isinstance(full, dict) and full.get("schema") == "research-artifact-registry-v1":
                if resolved is None:
                    return
                if len(keys) >= 2 and keys[0] in ("statistics", "records"):
                    rid = keys[1].split(".", 1)[0] if keys[0] == "statistics" else keys[1]
                    record = full.get("records", {}).get(rid, {})
                    result_ref(record.get("references", {}).get("result"), record)
                elif len(keys) >= 2 and keys[0] == "items":
                    exhibit(full.get("items", {}).get(keys[1], {}))
                return
            result_paths.add(path)
            if resolved is not None:
                numbers.update(result_numbers(full))
                hashes.update(data_hashes(full))
        elif Path(path).suffix.lower() in {".tex", ".pdf", ".png", ".svg", ".jpg", ".jpeg", ".webp"}:
            mentioned.add(path)
        if producer:
            hashes.update(data_hashes(producer.get("provenance", {})))
            data = producer.get("references", {}).get("data") or {}
            if data.get("sha256"):
                hashes.add(data["sha256"])
                if data_path := path_key(data.get("path")):
                    data_paths.add(data_path)

    def exhibit(item):
        producers = item.get("metadata", {}).get("producers", {})
        for rid in item.get("result_ids", []):
            producer = producers.get(rid, {})
            result_ref(producer.get("references", {}).get("result"), producer)

    selected = set(row.get("exhibit_ids", [])) | set(row.get("support_exhibit_ids", []))
    for ref in row.get("source_references", []):
        if isinstance(ref, str) and ref in gallery:
            selected.add(ref)
        else:
            result_ref(ref)
    direct = mentioned | {path for name in file_mentions(content, tex) if (path := path_key(name))}
    for key, item in gallery.items():
        files = {path for name in item.get("files", []) if (path := path_key(name))}
        if key in selected or any(p in files or p + ".tex" in files or
                                  p + ".pdf" in files or p + ".png" in files for p in direct):
            exhibit(item)
    for path in direct:
        mentioned.add(path)
        if path.lower().endswith(RESULT_JSON) or Path(path).suffix.lower() in DATA_SUFFIXES:
            result_ref(path)
    for occurrence in row.get("occurrences", []):
        for lineage in sources.scalar(occurrence):
            ref = lineage.get("result")
            if ref:
                result_ref(ref)
                # A replayed trace supplies the rendered number, including
                # its registered scale and rounding rule.
                numbers.update(result_numbers(occurrence.get("rendered_value")))

    detail = {"frame": frame, "title": title, "files": sorted(result_paths | data_paths | mentioned),
              "data_sha256": sorted(hashes),
              "message": "Give the slide a title stating the result of its own data; split the slide if the other result needs its own display."}
    if len(result_paths) > 1 or len(hashes) > 1:
        return [{"code": "frame_multiple_results", **detail,
                 "message": "Split the slide by result file and give each slide a title stating its own result."}]

    plain = EXHIBIT_NUMBER.sub("", STAT.sub("", unicodedata.normalize("NFKC", title)))
    # An unfinished skeleton may have its evidence assigned later.
    if draft and not result_paths:
        return []
    missing = []
    for match in TITLE_NUMBER.finditer(plain):
        literal = match[0]
        number = Decimal(literal.replace(",", "").replace("−", "-"))
        if not any(title_value_matches(number, value) for value in numbers):
            missing.append(literal)
    return [{"code": "frame_title_result_number", **detail, "numbers": missing}] if missing else []


def result_layout(title, layout, exhibit_ids):
    """Check saved result-frame geometry against its primary exhibit and comparison population."""
    try:
        width, height = layout["page"]
        header, box = layout["heading"], layout["exhibit"]
        generic = {label.casefold() for lang in ("ja", "en") for label in frame_labels("results", lang)}
        inside = lambda rect: 0 <= rect[0] < rect[2] <= width and 0 <= rect[1] < rect[3] <= height
        gap = max(0, box[1] - header[3])
        return (title.strip().casefold() not in generic and bool(title.strip())
                and layout["exhibit_id"] in exhibit_ids and bool(layout["population"].strip())
                and inside(header) and inside(box) and header[1] <= box[1]
                and gap <= height * registry()["result_layout"]["max_exhibit_gap_fraction"])
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False


def inspect_replication_readme(body, *, config=None, stages=(), records=None, metadata=None):
    """Inspect the existing reproduction.write_readme output, optionally against its adopted inputs."""
    entry = _base_genre_entry("replication_readme", "general")
    labels = {registry()["roles"][slot]["names"]["en"]: slot for slot in entry["default_order"]}
    headings = list(re.finditer(r"(?m)^## (.+?)\s*$", visible_source(body)))
    actual = [labels[match[1]] for match in headings if match[1] in labels]
    errors, information = [], []
    layout_findings(entry, actual, "replication_readme", errors, information)
    if config is not None:
        declared = config.get("documentation", {})
        conditional = {"data_availability": "data_availability", "rights": "data_access_rights",
                       "code_license": "code_license", "data_sources": "data_sources",
                       "exhibits": "exhibit_correspondence"}
        for field, slot in conditional.items():
            if declared.get(field) and slot not in actual:
                errors.append({"code": "readme_documentation_missing", "slot": slot})
    def section(slot):
        return next((body[m.end(): headings[i + 1].start() if i + 1 < len(headings) else len(body)]
                     for i, m in enumerate(headings) if labels.get(m[1]) == slot), "")
    if metadata is not None and config is not None:
        included = set(config["allow_inputs"]) & set(metadata["source_map"])
        found = set(re.findall(r"(?m)^- `([^`\n]+)`\s*$", section("included_inputs")))
        if found != included:
            errors.append({"code": "readme_included_inputs"})
    if records is not None and metadata is not None:
        program_body = section("programs_saved_results")
        stage_headings = list(re.finditer(r"(?m)^### ([^\n]+)\s*$", visible_source(program_body)))
        program_sections = {m[1]: program_body[m.end():stage_headings[i + 1].start()
                                              if i + 1 < len(stage_headings) else len(program_body)]
                            for i, m in enumerate(stage_headings)}
        for stage in stages:
            sid = stage["id"]
            if sid not in records:
                continue
            argv = records[sid]["execution"].get("argv")
            command = shlex.join(argv) if isinstance(argv, list) else "Saved template rendering stage"
            stage_body = program_sections.get(sid, "")
            if command not in re.findall(r"(?ms)^```sh\n(.*?)\n```\s*$", stage_body):
                errors.append({"code": "readme_execution", "stage": sid})
            for name, result in metadata["expected"].get(sid, {}).items():
                comparison = json.dumps(result["comparison"], ensure_ascii=False).replace("|", r"\|")
                if f"- [{name}]({result['path']}): `{comparison}`." not in stage_body.splitlines():
                    errors.append({"code": "readme_expected_result", "stage": sid})
    return {"genre": "replication_readme", "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
            "pass": not errors, "errors": errors, "information": information, "slots": actual}


def review_guidance(genre):
    return registry()["storyline_schema"]["research_review"].get(genre)


def unmarked_review(body, source, selection, output_format):
    """Review an explicitly selected document without imposing generated markers."""
    genre, research_type = selection["genre"], selection["research_type"]
    entry = genre_entry(genre, research_type, selection=selection)
    tex = bool(re.search(r"\\documentclass\b|\\begin\{(?:frame|document)\}", source))
    deck = "beamer" in entry["formats"]
    language = "ja" if re.search(r"[\u3040-\u30ff]", source) else "en"
    format_name = output_format or ("beamer" if tex and deck else "ecta" if tex else
                                    "quarto" if deck or re.match(r"\A---\n", source) else "markdown")
    form = title_form(entry)
    metadata = {"format": format_name, "language": language}
    blocks = list(tex_sections(source, deck, form, language)) if tex else list(
        markdown_blocks(source, metadata, deck, form))
    outline = []
    information = [{"code": "unmarked_structure_review", "reason": review_guidance(genre) or
                    "Review the selected genre and reader's purpose from the supplied manuscript.",
                    "binding": "No generated slot bindings; compare the visible content with the adopted worksheet."}]
    if deck:
        for index, (title, start, end, content) in enumerate(blocks, 1):
            outline.append({"title": title, "primary_message_id": None,
                            "start": start, "end": end})
            information.append({"frame": index, **slide_density({}, content, language)})
    else:
        first_sentence = module("skills/econ-writing/scripts/exemplars.py").first_sentence
        outline = [first_sentence(paragraph, language) for paragraph in prose_paragraphs(source, tex)]
        information.append({"code": "section_outline", "sections": [
            {"title": title, "start": start, "end": end} for title, start, end, _ in blocks]})
    body_hash = hashlib.sha256(body.encode()).hexdigest()
    outline_bytes = json.dumps(outline, ensure_ascii=False, separators=(",", ":")).encode()
    errors = inspect_output(body, output_format) if output_format is not None else []
    return {"genre": genre, "research_type": research_type, "language": language,
            "body_sha256": body_hash, "pass": not errors, "errors": errors,
            "information": information, "outline": outline,
            "outline_sha256": hashlib.sha256(body_hash.encode() + b"\0" + outline_bytes).hexdigest()}


def inspect_structure(body, *, trace=None, root=None, gallery=None, reproduction=None, draft=False, selection=None,
                      output_format=None, storyline=None):
    """Return findings for a marked source and the outline bound to that body."""
    source = visible_source(body.rstrip("\r\n"))
    source_markers = list(MARKER.finditer(source))
    documents = [json.loads(match[2]) for match in source_markers if match[1] == "structure"]
    if not documents:
        selected_review = None
        if selection is not None and selection.get("genre") is not None:
            if selection["genre"] == "replication_readme":
                return inspect_replication_readme(body)
            selected_review = unmarked_review(body, source, selection, output_format)
            if storyline is not None:
                validate_storyline(storyline, selection["research_type"])
                contract = storyline_contract(storyline)
                if contract:
                    selected_review["information"].append({"code": "adopted_storyline_review",
                        "support_result_ids": contract["support_result_ids"],
                        "results": contract["results"], "exhibit_numbers": contract["exhibit_numbers"]})
        if trace is not None and root is not None:
            if str(HERE) not in sys.path:
                sys.path.insert(0, str(HERE))
            from research_artifacts import scalar_trace_binding
            valid = scalar_trace_binding(root, trace, body)
            rows = [{"claim_id": stat.get("claim_id"), "display_position": {"section": "body"},
                     "occurrences": [stat]} for stat in trace["occurrences"]] if valid else []
            result = selected_review or {"body_sha256": hashlib.sha256(body.encode()).hexdigest(),
                                         "pass": True, "errors": []}
            if not valid:
                result["errors"].append({"code": "scalar_trace_binding"})
                result["pass"] = False
            result["placement_catalog"] = placement_catalog(root, rows, reproduction=reproduction)
            return result
        if selected_review is not None:
            return selected_review
        if output_format is not None:
            findings = inspect_output(body, output_format)
            return {"body_sha256": hashlib.sha256(body.encode()).hexdigest(), "pass": not findings,
                    "errors": findings}
        return None
    if len(documents) != 1:
        raise ValueError("Use one genre marker per manuscript")
    metadata = documents[0]
    genre, research_type, language, format_name = (
        metadata[key] for key in ("genre", "research_type", "language", "format"))
    template_error = None
    recorded_ref = metadata.get("template_ref")
    if selection is None and recorded_ref is not None:
        if recorded_ref.get("source") == "builtin":
            selection = resolve_template(genre, research_type)
        else:
            template_error = "template_selection_required"
    if selection is not None and recorded_ref is not None and selection.get("template_ref") != recorded_ref:
        template_error = "template_selection_mismatch"
    entry = genre_entry(genre, research_type, selection=selection)
    if language not in ("en", "ja") or format_name not in entry["formats"]:
        raise ValueError("Invalid structure language or format")
    deck = "beamer" in entry["formats"]
    tex = format_name in ("beamer", "ecta")
    form = title_form(entry)
    blocks = list(tex_sections(source, deck, form, language)) if tex else list(markdown_blocks(source, metadata, deck, form))
    markers = [(match.start(), match[1], json.loads(match[2])) for match in source_markers if match[1] != "structure"]
    slots = [(pos, data) for pos, kind, data in markers if kind == "slot"]
    raw_moves = [(pos, data) for pos, kind, data in markers if kind == "move"]
    errors, information, outline, unassigned = [], [], [], []
    contract = metadata.get("storyline_contract")
    adopted = validate_result_selection(contract) if contract is not None else {}
    if storyline is not None:
        validate_storyline(storyline, research_type)
        expected = storyline_contract(storyline)
        if expected is not None and expected != contract:
            errors.append({"code": "stale_storyline_contract"})
    used_results = set()
    if review_guidance(genre):
        information.append({"code": "research_argument_review", "reason": review_guidance(genre)})
    if output_format is not None or format_name in OUTPUT_FORMATS:
        errors.extend(inspect_output(body, output_format or format_name))
    if template_error:
        errors.append({"code": template_error})
    if genre == "replication_readme" and not draft:
        errors.append({"code": "readme_use_reproduction_producer"})
    if genre == "public_column" and (recorded_ref is not None or "case_kind" in metadata) and not draft:
        kind = metadata.get("case_kind")
        sources = metadata.get("experience_source_ids", [])
        cases = [json.loads(match[2]) for match in source_markers if match[1] == "slot"
                 and json.loads(match[2]).get("slot") == "phenomenon"]
        has_reference = any(row.get("source_references") for row in cases)
        if (kind not in ("actual", "hypothetical") or not ids(sources)
                or (kind == "actual" and not (sources or has_reference))):
            errors.append({"code": "case_provenance"})
    quantities = defaultdict(list)
    locations, displayed_rows, result_frames = [], [], []
    used_exhibits = set()
    known_exhibits = metadata.get("exhibit_ids", [])
    if not ids(known_exhibits):
        raise ValueError("Document exhibit_ids must list gallery IDs")
    by_slot = set(entry["default_order"])
    by_move = registry()["components"]["introduction_moves"]
    groups = entry.get("reading_groups", [])

    def record_slots(row, location, group=None, *, layout=entry, order=None):
        slot = row["slot"]
        supporting = row.get("supporting_slots", [])
        if supporting and group is None and layout is entry and ids(supporting):
            group = next((item for item in groups if {slot, *supporting} <= group_slots(item)), None)
        if (not ids(supporting) or len(supporting) != len(set(supporting)) or
                not set(supporting) <= supporting_roles(layout, slot, group)):
            errors.append({"code": "invalid_supporting_slots", "location": location})
            supporting = []
        covered = {slot, *supporting}
        (actual if order is None else order).append([key for key in layout["default_order"] if key in covered])
        if any(key in layout.get("headings", {}) for key in supporting):
            errors.append({"code": "template_heading", "slot": slot})

    def placements(row, location, start, end, heading=""):
        if contract is not None:
            refs = row.get("result_refs", [])
            usage = row.get("result_usage")
            slot = row.get("slot")
            definition = registry()["roles"].get(slot, {})
            is_answer = (slot == "question_answer" or slot == registry()["genres"][genre].get("adopted_answer_slot")
                         or bool(entry.get("projection_slots", {}).get(
                slot, definition.get("projection"))))
            valid_refs = isinstance(refs, list) and all(
                isinstance(ref, dict) and isinstance(ref.get("id"), str) and adopted.get(ref["id"]) == ref
                for ref in refs)
            if not valid_refs or (refs and usage not in ("answer", "preview", "evidence", "appendix")):
                errors.append({"code": "invalid_adopted_result_reference", "location": location})
                refs = []
            preview = (slot == "intro_findings" and usage == "preview" and refs
                       and all(ref["placement"] == "body" for ref in refs)
                       and {item.get("id") for item in row.get("quantities", [])} <= {
                           key for ref in refs for key in ref["quantity_ids"]}
                       and all(item.get("role") != "main" for item in row.get("quantities", [])))
            if usage == "preview" and not preview:
                errors.append({"code": "invalid_adopted_result_reference", "location": location})
            if is_answer and not preview and (usage != "answer" or [ref["id"] for ref in refs] != contract["support_result_ids"]):
                errors.append({"code": "answer_support_reference", "location": location})
            if usage in ("evidence", "appendix"):
                placement = "appendix" if slot == "appendix" else "body"
                if ((usage == "appendix") != (placement == "appendix") or not refs
                        or any(ref["placement"] != placement for ref in refs)):
                    errors.append({"code": "result_placement", "location": location})
                if len(refs) == 1 and row.get("claim_id") != refs[0]["claim_id"]:
                    errors.append({"code": "result_claim_reference", "location": location})
                for ref in refs:
                    if ref["id"] in used_results:
                        errors.append({"code": "duplicate_result_placement", "location": location, "id": ref["id"]})
                    used_results.add(ref["id"])
                known_quantities = {key for ref in refs for key in ref["quantity_ids"]}
                known_displays = {key for ref in refs for key in ref["exhibit_ids"]}
                if (not known_quantities <= {item.get("id") for item in row.get("quantities", [])}
                        or not known_displays <= set(row.get("exhibit_ids", []))):
                    errors.append({"code": "missing_result_evidence", "location": location})
            number_map = row.get("exhibit_references", {})
            required_refs = ({key for ref in refs for key in ref["exhibit_ids"]}
                             | set(row.get("exhibit_ids", []))) & contract["exhibit_numbers"].keys()
            if (not isinstance(number_map, dict) or not required_refs <= set(number_map)
                    or any(contract["exhibit_numbers"].get(key) != number for key, number in number_map.items())):
                errors.append({"code": "exhibit_number_binding", "location": location})
            elif refs or number_map or contract["exhibit_numbers"]:
                # For literal labels in the bound passage/caption/notes, use the
                # declared references. Native labels are checked by inspect_output.
                visible = heading + "\n" + MARKER.sub("", source[start:end])
                visible = re.sub(r"(?s)<!--.*?-->", "", visible)
                allowed = {exhibit_number_key(number) for number in number_map.values()}
                visible = unicodedata.normalize("NFKC", visible)
                found = {match.group() for match in EXHIBIT_NUMBER.finditer(visible)
                         # An explicitly attributed outside table is not a local
                         # exhibit. Native citations and author-year attribution
                         # remain in the source and undergo the existing citation checks.
                         if not re.match(r"\s+(?:in|of)\s+(?:\[?@[-\w:.]+|\\cite\w*\{|"
                                         r"[A-Z][\w-]+(?: et al\.)?\s*\(\d{4}[a-z]?\))",
                                         visible[match.end():])}
                for number in sorted(found):
                    if exhibit_number_key(number) not in allowed:
                        findings = errors if refs else information
                        findings.append({"code": "exhibit_number_reference", "location": location, "number": number})
        exhibits = row.get("exhibit_ids", [])
        if not ids(exhibits):
            errors.append({"code": "invalid_exhibit_ids", "location": location})
        else:
            used_exhibits.update(exhibits)
        entries = row.get("quantities", [])
        valid_roles = registry()["storyline_schema"]["result"]["quantity_roles"]
        counts = Counter()
        for item in entries:
            key, role = item.get("id"), item.get("role")
            if not ids([key]) or role not in valid_roles:
                errors.append({"code": "quantity_placement_role", "location": location, "id": key, "role": role})
                continue
            quantities[key].append(role)
            counts[key] += 1
        locations.append((start, end, location, counts))
        prose = MARKER.sub("", body[start:end]).strip()
        displayed_rows.append({**row, "body": prose,
                               "display_position": {"frame" if deck else "section": location,
                                                    "start": start, "end": end}})

    roles = registry()["roles"]
    result_slots = set(entry.get("result_slots", [
        slot for slot in entry["default_order"]
        if roles[slot].get("main_results") or roles[slot].get("function") in ("results", "robustness")
    ]))
    compressed = registry()["genres"][genre].get("adopted_result_slot")
    if compressed:
        result_slots.add(compressed)
    actual = []
    for index, (title, start, end, content) in enumerate(blocks, 1):
        if not deck:
            break
        frame_slots = [data for pos, data in slots if start <= pos < end]
        row = frame_slots[0] if len(frame_slots) == 1 else {}
        message = row.get("primary_message_id")
        if not ids([message]):
            unassigned.append(index)
            message = None
        outline.append({"title": title, "primary_message_id": message})
        if row:
            slot = row.get("slot")
            if slot in by_slot:
                record_slots(row, index)
                meeting = genre == "research_meeting" and not draft
                content_slot = slot in entry.get("layers", {}).get("content", [])
                if form and slot not in form["exempt_roles"]:
                    custom_heading = localized(entry.get("headings", {}).get(slot), language)
                    plain = re.sub(r"(?<!\\)\$", "", title) if tex else title
                    if tex:
                        plain = re.sub(r"\\([%&#_$}{])", r"\1", plain)
                    message_text = frame_title_message(
                        plain, slot, form, language, heading=custom_heading,
                        title_kind=row.get("title_kind"), exhibit_ids=row.get("exhibit_ids", []))
                    if (not message_text or message_text in frame_labels(slot, language, custom_heading)
                            or (contract is not None and not draft and message_text == form["draft_message"][language])
                            or (meeting and content_slot and message_text == form["draft_message"][language])):
                        errors.append({"code": "frame_title_form", "frame": index, "slot": slot})
                    elif title_width(STAT.sub("00000", plain), form, language) > localized(form["title_width_bp"], language):
                        information.append({"code": "frame_title_width", "frame": index, "slot": slot,
                                            "advisory": "Read the title at presentation size and shorten the role label or message."})
                if meeting:
                    errors.extend({"frame": index, "slot": slot, **finding}
                                  for finding in meeting_content_findings(row, content, language,
                                                                          tex=tex, content_slot=content_slot))
            else:
                errors.append({"code": "unknown_slot", "frame": index, "slot": slot})
            if row.get("message_role") and row["message_role"] not in {role["message_role"] for role in registry()["roles"].values()}:
                errors.append({"code": "unknown_message_role", "frame": index})
            if "result_layout" in row and not result_layout(title, row["result_layout"], row.get("exhibit_ids", [])):
                errors.append({"code": "result_layout", "frame": index})
            placements(row, index, start, end)
            if (format_name in ("beamer", "quarto") and
                    (slot in result_slots or row.get("result_usage") in ("evidence", "appendix")
                     or roles.get(slot, {}).get("message_role") == "estimate")):
                result_frames.append((index, title, content, displayed_rows[-1]))
        information.append({"frame": index, **slide_density(row, content, language)})
    if not deck:
        occupied = set()
        numbered = list(re.finditer(r"(?m)^## (\d+)\.\s+", source)) if "reading_groups" in entry else []
        expected = [str(n) for n in range(1, len(groups) + 1)]
        if groups and [heading[1] for heading in numbered] != expected:
            errors.append({"code": "reading_group_order", "required": expected})
            numbered = []
        for index, (start, row) in enumerate(slots):
            end = slots[index + 1][0] if index + 1 < len(slots) else len(source)
            slot = row.get("slot")
            if slot == "abstract" and format_name == "quarto":
                abstract = re.search(r"(?m)^abstract: \|\s*\n((?:^ +[^\n]*\n?)+)", source)
                block = -1 if abstract else None
            else:
                block = next((number for number, (_, first, last, _) in reversed(list(enumerate(blocks)))
                              if first <= start < last), None)
            if block is None or block in occupied:
                errors.append({"code": "unbound_slot", "slot": slot})
                continue
            occupied.add(block)
            if slot not in by_slot:
                errors.append({"code": "unknown_slot", "slot": slot})
                continue
            reading_group = None
            if numbered:
                group = sum(heading.start() < start for heading in numbered) - 1
                if group < 0 or slot not in group_slots(groups[group]):
                    errors.append({"code": "reading_group_slot", "slot": slot})
                else:
                    reading_group = groups[group]
            record_slots(row, block, reading_group)
            expected_heading = localized(entry.get("headings", {}).get(slot), language)
            if expected_heading and block != -1 and slot != "abstract":
                actual_heading = blocks[block][0]
                if numbered:
                    actual_heading = re.sub(r"^\d+\.\s+", "", actual_heading)
                if tex:
                    actual_heading = re.sub(r"\\([%&#_$}{])", r"\1", actual_heading)
                if actual_heading != expected_heading:
                    errors.append({"code": "template_heading", "slot": slot})
            if block == -1:
                placements(row, slot, *abstract.span(1))
            else:
                placements(row, slot, start, min(end, blocks[block][2]), blocks[block][0])
            if registry()["roles"][slot].get("component") == "introduction_moves":
                moves = [(pos, data) for pos, data in raw_moves if start < pos < end]
                move_order = []
                for move_index, (pos, move) in enumerate(moves):
                    name = move.get("slot")
                    if name not in by_move["default_order"]:
                        errors.append({"code": "unknown_move", "slot": name})
                        continue
                    record_slots(move, name, layout=by_move, order=move_order)
                    move_end = moves[move_index + 1][0] if move_index + 1 < len(moves) else end
                    placements(move, name, pos, move_end)
                layout_findings(by_move, move_order, "introduction", errors, information)
        if genre in ("paper", "memo", "consulting_report"):
            sentence = module("skills/econ-writing/scripts/exemplars.py").first_sentence
            outline = [sentence(paragraph, language) for paragraph in prose_paragraphs(source, tex)]
    layout_findings(entry, actual, genre, errors, information)
    if genre == "public_column" and metadata.get("case_kind") in ("actual", "hypothetical") and not draft:
        label = {"en": {"actual": "Actual case: ", "hypothetical": "Hypothetical example: "},
                 "ja": {"actual": "実例：", "hypothetical": "仮想例："}}[language][metadata["case_kind"]]
        if not any(row.get("slot") == "phenomenon" and row["body"].startswith(label) for row in displayed_rows):
            errors.append({"code": "case_label_missing"})

    if trace is not None:
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        from research_artifacts import scalar_trace_binding
        if root is None or not scalar_trace_binding(root, trace, body):
            errors.append({"code": "scalar_trace_binding"})
        else:
            counts = defaultdict(Counter)
            for item in trace["occurrences"]:
                offset = item["target"]["start"]
                key = item["quantity_id"]
                location = next((i for i in reversed(range(len(locations)))
                                 if locations[i][0] <= offset < locations[i][1]), None)
                counts[location][key] += 1
                if location is None:
                    displayed_rows.append({"claim_id": item.get("claim_id"),
                                           "display_position": {"section": "front_matter"},
                                           "occurrences": [item]})
                else:
                    displayed_rows[location].setdefault("occurrences", []).append(item)
            for location, displayed in counts.items():
                label, recorded = (locations[location][2:]) if location is not None else ("front_matter", Counter())
                if label == "front_matter" and not deck and format_name == "quarto":
                    label = "abstract"
                    recorded = next((entry[3] for entry in locations if entry[2] == label), Counter())
                for key in displayed - recorded:
                    errors.append({"code": "unrecorded_quantity_display", "location": label, "id": key})
    for key, roles in quantities.items():
        main = roles.count("main")
        if main != 1 and not (contract is not None and not main and set(roles) == {"appendix"}):
            errors.append({"code": "quantity_main_placement", "id": key, "main_placements": main})
    if contract is not None:
        required_results = {key for key, result in adopted.items()
                            if result["placement"] == "body" or "appendix" in entry["default_order"]}
        missing_results = sorted(required_results - used_results)
        if missing_results:
            errors.append({"code": "missing_adopted_result", "ids": missing_results})
    orphans = sorted(set(known_exhibits) - used_exhibits)
    unknown = sorted(used_exhibits - set(known_exhibits))
    if unknown:
        errors.append({"code": "unknown_exhibits", "exhibit_ids": unknown})
    if root is not None:
        if gallery is None and metadata.get("gallery"):
            from research_artifacts import gallery_items
            try:
                gallery = {item["id"]: item for item in gallery_items(root, metadata["gallery"])}
            except (KeyError, OSError, TypeError, ValueError):
                gallery = {}
        if result_frames:
            sources = PlacementSources(root, reproduction or metadata.get("reproduction"))
            for frame, title, content, row in result_frames:
                errors.extend(result_frame_findings(frame, title, content, row, sources, gallery or {},
                                                    tex=tex, draft=draft))
    body_hash = hashlib.sha256(body.encode()).hexdigest()
    result = {"genre": genre, "research_type": research_type, "language": language, "body_sha256": body_hash,
              "errors": errors, "information": information, "orphan_exhibits": orphans, "unassigned_frames": unassigned,
              "pass": not (errors or orphans or unassigned)}
    if recorded_ref is not None:
        result["template_ref"] = recorded_ref
    if deck or genre in ("paper", "memo", "consulting_report"):
        outline_bytes = json.dumps(outline, ensure_ascii=False, separators=(",", ":")).encode()
        result.update(outline=outline, outline_sha256=hashlib.sha256(body_hash.encode() + b"\0" + outline_bytes).hexdigest())
    if root is not None:
        result["placement_catalog"] = placement_catalog(
            root, displayed_rows, gallery=gallery, reproduction=reproduction or metadata.get("reproduction"))
    return result



CHECK_DEPENDENCIES = {"body", "sources", "design", "metadata", "rules"}
CHECK_SELECTORS = {"all", "heading", "table", "reference", "footnote", "display-math",
                   "estimate", "appendix", "structure", "metadata"}


def compose_checklist(genre, research_type, language, *, outlet=None, task=None, selection=None):
    """Compose source-qualified, non-overridable publication checks.

    A named outlet or task can supply checks in the form
    {id, checks: [{id, description, required?, dependencies?, selector?}]}.
    A string selects an identity, and a list supplies textual constraints.
    Extra local checks are human assessments; machine predicates are owned here.
    """
    genre = canonical_genre(genre)
    if genre not in registry()["genres"] or language not in {"en", "ja"}:
        raise ValueError("Unknown submission genre or language")
    if not isinstance(research_type, str) or not research_type:
        raise ValueError("Submission research type is missing")
    policy = registry()["submission_checks"]
    result = []

    def append(prefix, name, description, mode, selector, dependencies, required):
        if (not isinstance(name, str) or not ID.fullmatch(name) or
                not isinstance(description, str) or not description.strip() or "\x00" in description or
                mode not in {"human", "machine"} or selector not in CHECK_SELECTORS or
                not isinstance(dependencies, list) or not dependencies or
                not all(isinstance(d, str) and d in CHECK_DEPENDENCIES for d in dependencies) or
                len(set(dependencies)) != len(dependencies) or type(required) is not bool):
            raise ValueError("Invalid submission check definition: " + str(name))
        ident = prefix + ":" + name
        if any(row["check_id"] == ident for row in result):
            raise ValueError("Duplicate submission check ID: " + ident)
        result.append({"check_id": ident, "description": description, "source": prefix,
                       "required": required, "mode": mode, "dependencies": list(dependencies),
                       "selector": selector})

    def registered(prefix, rows):
        for name, description, mode, selector, dependencies, required in rows:
            append(prefix, name, description, mode, selector, dependencies, required)

    registered("common", policy["common"])
    registered("genre:" + genre, policy["genre"].get(genre, []))
    registered("research:" + research_type, policy["research"].get(research_type, []))
    registered("language:" + language, policy["language"][language])
    # Existing template/genre-required rules remain in the list. Semantic
    # rules are checked against their adopted evidence; structural rules also
    # remain subject to the original inspect_structure publication gate.
    for rule in registry().get("writing_genres", {}).get(genre, {}).get("required_checks", []):
        append("genre:" + genre, rule, "Verify the registered genre rule " + rule + ".",
               "human", "all", ["body", "design", "sources"], True)
    if selection is not None:
        entry = _selection_entry(selection, genre, research_type)
        prefix = "template:" + selection["template_ref"]["id"]
        for slot in entry["required_slots"]:
            append(prefix, "slot-" + slot, "Check the required argument slot " + slot + ".",
                   "human", "all", ["body", "design"], True)
        for check in entry["template_checks"]:
            append(prefix, "rule-" + check, "Verify the selected template rule " + check + ".",
                   "human", "all", ["body", "design"], True)

    def external(kind, contract):
        if contract is None or contract == []:
            return
        if isinstance(contract, str) and contract.strip():
            label, extra = contract, []
        elif isinstance(contract, list):
            label, extra = "constraints", [{"id": "item-" + str(i), "description": text}
                                            for i, text in enumerate(contract, 1)]
        elif isinstance(contract, dict) and set(contract) <= {"id", "checks"}:
            label, extra = contract.get("id"), contract.get("checks", [])
        else:
            raise ValueError("Invalid " + kind + " submission contract")
        if not isinstance(label, str) or not label.strip() or not isinstance(extra, list):
            raise ValueError("Invalid " + kind + " submission contract identity")
        # Human-readable names may be free text; their ID is deterministic and
        # cannot collide with a different named source.
        name = label if ID.fullmatch(label) else hashlib.sha256(label.encode()).hexdigest()[:16]
        prefix = kind + ":" + name
        if kind == "outlet":
            registered(prefix, policy["outlet"])
        for row in extra:
            if not isinstance(row, dict) or set(row) - {"id", "description", "required", "dependencies", "selector"}:
                raise ValueError("Custom submission checks cannot replace machine checks")
            append(prefix, row.get("id"), row.get("description"), "human", row.get("selector", "all"),
                   row.get("dependencies", ["body", "design"] if kind == "task" else ["body", "metadata"]),
                   row.get("required", True))

    external("outlet", outlet)
    external("task", task)
    return result


OUTPUT_FORMATS = {"md": "markdown", "markdown": "markdown", "qmd": "quarto", "quarto": "quarto",
                  "tex": "latex", "latex": "latex", "ecta": "latex", "beamer": "latex"}
CROSS_REF = r"(?:fig|tbl|eq|sec|thm|lem|prop|cor|def|exm|cnj|alg|lst)-[\w:.-]+"
MD_LABEL = re.compile(r"\{#([\w:.-]+)(?:\s+[^{}]*)?\}")
FOOTNOTE_REF = re.compile(r"(?<!\\)\[\^([^\]\n]+)\](?!:)")
FOOTNOTE_DEF = re.compile(r"(?m)^ {0,3}\[\^([^\]\n]+)\]:")
CITATION_KEY = re.compile(r"(?<![\w@])@([\w][\w:./+-]*)")
TEX_CITATION = re.compile(r"\\(?:cite\w*|parencite|textcite|autocite)\*?(?:\[[^\]]*\])*\{([^{}]+)\}")


def _format(value):
    if value not in OUTPUT_FORMATS:
        raise ValueError("Unknown writing output format: " + str(value))
    return OUTPUT_FORMATS[value]


def _mask(raw, start, end):
    raw[start:end] = [char if char in "\r\n" else " " for char in raw[start:end]]


def inspect_output(body, format_name):
    """Check source syntax before rendering or replacing an artifact.

    Offsets are Unicode character positions in the exact input. Code and
    comments are masked before scanning structure; their own closing markers
    are validated, and Quarto cell labels are admitted as defined labels.
    """
    format_name = _format(format_name)
    if not isinstance(body, str):
        raise ValueError("Writing output is not text")
    findings, masked, labels, refs = [], list(body), defaultdict(list), []

    def found(code, category, start, end, **extra):
        findings.append({"code": code, "category": category, "start": start, "end": end, **extra})

    # Front matter belongs to the metadata contract. TeX preambles contain
    # macro definitions and placeholder labels, not document labels.
    if format_name != "latex":
        metadata = re.match(r"\A---[ \t]*\r?\n[\s\S]*?\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", body)
        if metadata:
            _mask(masked, *metadata.span())
    else:
        start_doc = re.search(r"\\begin\{document\}", body)
        if start_doc:
            _mask(masked, 0, start_doc.start())

    fence = None
    line_start = 0
    for line in body.splitlines(keepends=True):
        match = re.match(r" {0,3}(`{3,}|~{3,})(.*?)(?:\r?\n|\Z)", line)
        if format_name != "latex" and fence:
            # Cell-option labels are declarations, not values printed by code.
            cell_label = re.match(r"\s*#\|\s*label:\s*([^\s]+)", line)
            if cell_label and format_name == "quarto":
                labels[cell_label[1]].append(line_start + cell_label.start(1))
            _mask(masked, line_start, line_start + len(line))
            if match and match[1][0] == fence[0][0] and len(match[1]) >= len(fence[0]) and not match[2].strip():
                fence = None
        elif format_name != "latex" and match:
            fence = (match[1], line_start)
            _mask(masked, line_start, line_start + len(line))
        line_start += len(line)
    if fence:
        found("code-boundary", "structure", fence[1], len(body))

    # Verbatim is opaque even when its content resembles TeX, including
    # math, labels, braces and percent signs.
    verbatim = re.compile(r"(?<!\\)\\begin\{(verbatim\*?|Verbatim|lstlisting|minted)\}")
    cursor = 0
    while match := verbatim.search("".join(masked), cursor):
        close = re.search(r"(?m)^[ \t]*\\end\{" + re.escape(match[1]) + r"\}[ \t]*(?=\r?$)",
                          "".join(masked)[match.end():])
        if not close:
            found("code-boundary", "structure", match.start(), len(body), environment=match[1])
            _mask(masked, match.start(), len(body))
            break
        end = match.end() + close.end()
        _mask(masked, match.start(), end)
        cursor = end

    # Code spans mask examples in Markdown; inline TeX verb is also opaque.
    code = r"(?<!`)(`+)(?=`|[^`])[^\n]*?\1(?!`)" if format_name != "latex" else r"\\verb\*?([^\sA-Za-z{}]).*?\1"
    for match in re.finditer(code, "".join(masked)):
        _mask(masked, *match.span())
    # Comments may include examples of unbalanced syntax.
    source = "".join(masked)
    cursor = 0
    while (start := source.find("<!--", cursor)) != -1:
        end = source.find("-->", start + 4)
        nested = source.find("<!--", start + 4)
        if end == -1 or 0 <= nested < end:
            found("unclosed-comment", "structure", start, len(body) if end == -1 else end + 3)
        end = len(body) if end == -1 else end + 3
        _mask(masked, start, end)
        cursor = end
    for match in re.finditer("-->", "".join(masked)):
        found("comment-boundary", "structure", *match.span())
    if format_name == "latex":
        for match in re.finditer(r"(?<!\\)(?:\\\\)*%[^\n]*", "".join(masked)):
            percent = body.index("%", match.start(), match.end())
            # In numeric prose an unescaped percent silently discards the
            # rest of the result sentence. TeX comments themselves are valid.
            if percent > 0 and body[percent - 1].isdigit():
                found("unescaped-percent", "structure", percent, match.end())
            _mask(masked, percent, match.end())

    source = "".join(masked)
    stack = []
    for match in re.finditer(r"(?<!\\)\\(begin|end)\{([^{}]+)\}", source):
        if match[1] == "begin":
            stack.append(match)
        elif not stack or stack[-1][2] != match[2]:
            found("environment-boundary", "structure", *match.span(), environment=match[2])
        else:
            stack.pop()
    for match in stack:
        found("environment-boundary", "structure", *match.span(), environment=match[2])

    math_stack = []
    for match in re.finditer(r"(?<!\\)(?:\\\[|\\\]|\\\(|\\\)|\$\$)", source):
        token = match.group()
        if token in (r"\[", r"\("):
            if math_stack:
                found("math-boundary", "display-math", *match.span())
            math_stack.append(match)
        elif token in (r"\]", r"\)"):
            if not math_stack or math_stack[-1].group() != {r"\]": r"\[", r"\)": r"\("}[token]:
                found("math-boundary", "display-math", *match.span())
            else:
                math_stack.pop()
        elif math_stack and math_stack[-1].group() == token:
            math_stack.pop()
        else:
            if math_stack:
                found("math-boundary", "display-math", *match.span())
            math_stack.append(match)
    for match in math_stack:
        found("math-boundary", "display-math", *match.span())
    if format_name == "latex":
        # An unescaped single dollar opens or closes inline math; an odd count leaves one open.
        inline = [m for m in re.finditer(r"(?<![\\$])\$(?!\$)", source)]
        if len(inline) % 2:
            found("math-boundary", "inline-math", *inline[-1].span())

    for match in re.finditer(r"(?<!\\)\\(?:label|hiddenlabel|hiddenfiglabel|hiddentablabel)\{([^{}]+)\}", source):
        labels[match[1]].append(match.start())
    if format_name != "latex":
        for match in MD_LABEL.finditer(source):
            labels[match[1]].append(match.start())
        # Links to an implicit Markdown heading anchor also resolve.
        implicit = set()
        for match in re.finditer(r"(?m)^ {0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$", source):
            if not MD_LABEL.search(match[1]):
                implicit.add(re.sub(r"[^\w-]+", "-", match[1].lower()).strip("-"))
        for match in re.finditer(r"(?<!\w)@(" + CROSS_REF + r")", source):
            refs.append((match[1].rstrip("."), *match.span()))
        for match in re.finditer(r"\]\(#([^\s)]+)\)", source):
            if match[1] not in implicit:
                refs.append((match[1], *match.span()))
    for match in re.finditer(r"(?<!\\)\\(?:eqref|ref|autoref|pageref|cref|Cref)\*?\{([^{}]+)\}", source):
        refs.extend((label.strip(), *match.span()) for label in match[1].split(","))
    for label, starts in labels.items():
        for start in starts[1:]:
            found("duplicate-label", "reference", start, start + len(label), label=label)
    for label, start, end in refs:
        if label not in labels:
            found("missing-label", "reference", start, end, label=label)

    definitions, note_refs = defaultdict(list), defaultdict(list)
    if format_name != "latex":
        for match in FOOTNOTE_DEF.finditer(source):
            definitions[match[1]].append(match)
        for match in FOOTNOTE_REF.finditer(source):
            note_refs[match[1]].append(match)
    # Separate TeX marks and definitions can be numbered, or paired by order.
    unnumbered = {"footnotemark": 0, "footnotetext": 0}
    for match in re.finditer(r"(?<!\\)\\(footnotemark|footnotetext)(?:\[([^\]]+)\])?", source):
        command, label = match.groups()
        if label is None:
            unnumbered[command] += 1
            label = "unnumbered:" + str(unnumbered[command])
        (note_refs if command == "footnotemark" else definitions)[label].append(match)
    for label, matches in definitions.items():
        for match in matches[1:]:
            found("duplicate-footnote", "footnote", *match.span(), label=label)
    for label, matches in note_refs.items():
        if label not in definitions:
            found("missing-footnote", "footnote", *matches[0].span(), label=label)
    for label, matches in definitions.items():
        if label not in note_refs:
            found("unreferenced-footnote", "footnote", *matches[0].span(), label=label)
    for match in re.finditer(r"(?<!\\)\\footnote(?:text)?(?:\[[^\]]*\])?\{", source):
        depth, end = 1, None
        for brace in re.finditer(r"\\[{}]|[{}]", source[match.end():]):
            if brace.group() == "{":
                depth += 1
            elif brace.group() == "}":
                depth -= 1
                if depth == 0:
                    end = match.end() + brace.start()
                    break
        if end is None:
            found("footnote-boundary", "footnote", match.start(), len(body))
        elif re.search(r"(?<!\\)\\footnote(?:text|mark)?\b", source[match.end():end]):
            found("nested-footnote", "footnote", match.start(), end + 1)
    return sorted(findings, key=lambda row: (row["start"], row["code"], row["end"]))



def _source_render(rows, source_format):
    """Assemble exactly the owned text and trailing separators in tree order."""
    children, roots, by_id = defaultdict(list), defaultdict(list), {}
    for row in rows:
        uid, pid = row["unit_id"], row["paragraph_id"]
        if uid in by_id or not isinstance(row["text"], str) or not isinstance(row.get("separator", ""), str):
            raise ValueError("Duplicate or malformed output unit: " + uid)
        parent = row.get("parent_id")
        if parent is not None and parent != pid:
            if parent not in by_id or by_id[parent]["paragraph_id"] != pid:
                raise ValueError("Output unit parent is absent or belongs to another paragraph: " + uid)
            children[parent].append(uid)
        else:
            roots[pid].append(uid)
        by_id[uid] = row
    parts, spans = [], []
    position = 0

    def write(text):
        nonlocal position
        parts.append(text)
        position += len(text)

    def render(uid):
        row = by_id[uid]
        text, attributes = row["text"], row.get("attributes", {})
        # Generated mathematical units may hold a bare expression instead
        # of a complete authored block. Imported fragments are never wrapped.
        if row["kind"] == "display-math" and not row.get("source_span") and not re.match(
                r"\s*(?:\$\$|\\\[|\\begin\{)", text):
            label = attributes.get("label")
            text = text or attributes.get("body", "")
            if source_format == "latex":
                if label:
                    text = "\\begin{equation}\n" + text + "\n" + _label_tex(label) + "\n\\end{equation}"
                else:
                    text = "\\[\n" + text + "\n\\]"
            else:
                text = "$$\n" + text + "\n$$" + (" {#" + label + "}" if label else "")
        span = {"unit_id": uid, "paragraph_id": row["paragraph_id"], "generation": row["generation"],
                "start": position, "source_span": deepcopy(row.get("source_span"))}
        spans.append(span)
        write(text)
        for child in children[uid]:
            render(child)
        span["end"] = position
        write(row.get("separator", ""))

    for i, uids in enumerate(roots.values()):
        if i:
            write("\n\n")
        for uid in uids:
            render(uid)
    return "".join(parts), spans


def _label_tex(value):
    return r"\label{" + value + "}"


def _tex_inline(text, note_numbers):
    """Escape prose rather than protected math, citations or native commands."""
    tokens = re.compile(
        r"(?P<math>(?<!\\)\$(?!\$)(?:\\.|[^$\n])*?(?<!\\)\$|\\\([^\n]*?\\\))"
        r"|(?P<note>(?<!\\)\[\^[^\]\n]+\])"
        r"|(?P<citation>\[(?:-?@[\w][\w:./+-]*(?:[^\]\n]*))\])"
        r"|(?P<ref>(?<![\w@])@[\w][\w:./+-]*)"
        r"|(?P<label>\{#[\w:.-]+(?:\s+[^{}]*)?\})"
        r"|(?P<code>(?<!`)(?P<ticks>`+)[^\n]*?(?P=ticks)(?!`))"
        r"|(?P<bold>\*\*[^*\n]+\*\*)"
        r"|(?P<em>\*[^*\n]+\*)"
        r"|(?P<link>\[[^\]\n]+\]\([^\n()]+\))"
        r"|(?P<tex>\\[A-Za-z]+\*?(?:\[[^\]\n]*\])*(?:\{(?:[^{}\n]|\{[^{}\n]*\})*\})*|\\[^A-Za-z\n])"
        r"|(?P<stat>\{\{stat:[A-Za-z][A-Za-z0-9_-]*\}\})"
    )
    parts, cursor = [], 0

    def citation(keys):
        return r"\cite{" + ",".join(keys) + "}"

    for match in tokens.finditer(text):
        parts.append(tex_text(text[cursor:match.start()]))
        token, kind = match.group(), match.lastgroup
        if kind == "note":
            result = r"\footnotemark[" + str(note_numbers[token[2:-1]]) + "]"
        elif kind in {"citation", "ref"}:
            refs = [m.group(1).rstrip(".") for m in CITATION_KEY.finditer(token)]
            if kind == "ref" and refs and re.fullmatch(CROSS_REF, refs[0]):
                result = r"\ref{" + refs[0] + "}" + ("." if token.endswith(".") else "")
            elif kind == "ref":
                result = citation(refs) + ("." if token.endswith(".") else "")
            elif refs and len(refs) == 1 and re.fullmatch(r"\[-?@[^\],; ]+\s*,\s*[^\]]+\]", token):
                note = token.split(",", 1)[1].strip()[:-1]
                result = r"\cite[" + tex_text(note) + "]{" + refs[0] + "}"
            elif refs and re.fullmatch(r"\[\s*-?@[\w:./+-]+(?:\s*;\s*-?@[\w:./+-]+)*\s*\]", token):
                result = citation(refs)
            else:
                # Preserve citation locators and prefixes rather than silently
                # throwing away scholarly qualifiers that are not parsed.
                result = tex_text(token)
                for key in refs:
                    result = result.replace("@" + tex_text(key), citation([key]))
        elif kind == "label":
            result = _label_tex(MD_LABEL.search(token)[1])
        elif kind == "code":
            n = len(token) - len(token.lstrip("`"))
            result = r"\texttt{" + tex_text(token[n:-n]) + "}"
        elif kind in {"bold", "em"}:
            n = 2 if kind == "bold" else 1
            result = (r"\textbf{" if kind == "bold" else r"\emph{") + tex_text(token[n:-n]) + "}"
        elif kind == "link":
            title, link = token[1:-1].split("](", 1)
            result = r"\href{" + tex_text(link) + "}{" + tex_text(title) + "}"
        else:
            result = token
        parts.append(result)
        cursor = match.end()
    parts.append(tex_text(text[cursor:]))
    return "".join(parts)


def _markdown_tex_edits(body):
    """Source-coordinate edits for common academic Markdown/Quarto blocks."""
    edits = []
    note_numbers = {label: i for i, label in enumerate(dict.fromkeys(
        [m[1] for m in FOOTNOTE_REF.finditer(body)] + [m[1] for m in FOOTNOTE_DEF.finditer(body)]), 1)}

    def add(match, value):
        if any(match.start() < end and start < match.end() for start, end, _ in edits):
            return
        edits.append((*match.span(), value))

    def inline(value):
        return _tex_inline(value, note_numbers)

    # Recognize complete source blocks before inline replacement. Cross-format
    # conversion never interprets a code sample as document structure.
    fence_pattern = re.compile(r"(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n(.*?)^ {0,3}\1[ \t]*(?=\r?$)")
    for m in fence_pattern.finditer(body):
        add(m, "\\begin{verbatim}\n" + m[2] + "\\end{verbatim}")
    for m in re.finditer(r"<!--(.*?)-->", body, re.S):
        comment = "\n".join("%" + line for line in m[1].splitlines() or [""])
        add(m, comment)
    for m in re.finditer(r"(?s)(?<!\\)\\begin\{([^{}]+)\}.*?\\end\{\1\}", body):
        add(m, m.group())
    math = re.compile(r"(?s)(?<!\\)(?:\$\$(.*?)\$\$|\\\[(.*?)\\\])"
                      r"(?:[ \t\r\n]*\{#([\w:.-]+)\})?")
    for m in math.finditer(body):
        expression, label = m[1] if m[1] is not None else m[2], m[3]
        if not label:
            label_match = re.search(r"\\label\{([^{}]+)\}", expression)
            label = label_match[1] if label_match else None
        if label:
            if not re.search(r"\\label\{[^{}]+\}", expression):
                expression += _label_tex(label)
            value = r"\begin{equation}" + expression + r"\end{equation}"
        else:
            value = r"\[" + expression + r"\]"
        add(m, value)
    for m in re.finditer(r"(?m)^ {0,3}(#{1,6})[ \t]+([^\n]+?)[ \t]*#*[ \t]*(?=\r?$)", body):
        heading = m[2]
        label = MD_LABEL.search(heading)
        if label:
            heading = heading[:label.start()].rstrip() + heading[label.end():]
        command = ["section", "subsection", "subsubsection", "paragraph", "subparagraph", "subparagraph"][len(m[1]) - 1]
        add(m, "\\" + command + "{" + inline(heading) + "}" + (_label_tex(label[1]) if label else ""))
    for m in re.finditer(r"(?m)^ {0,3}!\[([^\]\n]*)\]\(([^\n()]+)\)(?:[ \t]*\{#([\w:.-]+)(?:\s+[^{}]*)?\})?", body):
        label = _label_tex(m[3]) if m[3] else ""
        add(m, "\\begin{figure}\n\\centering\n\\includegraphics{" + m[2] + "}\n\\caption{" +
            inline(m[1]) + "}" + label + "\n\\end{figure}")
    tables = re.compile(r"(?m)^(?:[ \t]*\|[^\n]*\|[ \t]*(?:\n|$)){2,}(?:\n?[ \t]*:[ \t]+[^\n]*)?")
    for m in tables.finditer(body):
        raw = m.group()
        lines = [line for line in raw.splitlines() if line.lstrip().startswith("|")]
        if len(lines) < 2:
            continue
        columns = [[value.strip() for value in re.split(r"(?<!\\)\|", line.strip()[1:-1])] for line in lines]
        n = len(columns[0])
        if n == 0 or any(len(row) != n for row in columns) or not all(re.fullmatch(r":?-{3,}:?", x) for x in columns[1]):
            continue
        caption = next((line.lstrip()[1:].strip() for line in raw.splitlines() if line.lstrip().startswith(":")), "")
        label = MD_LABEL.search(caption)
        if label:
            caption = caption[:label.start()].rstrip() + caption[label.end():]
        values = [" & ".join(map(inline, row)) + r" \\" for row in [columns[0], *columns[2:]]]
        value = ("\\begin{table}\n\\centering\n" +
                 (r"\caption{" + inline(caption) + "}\n" if caption else "") +
                 (_label_tex(label[1]) + "\n" if label else "") +
                 r"\begin{tabular}{" + "l" * n + "}\n" + values[0] + "\n\\hline\n" +
                 "\n".join(values[1:]) + "\n\\end{tabular}\n\\end{table}")
        add(m, value + ("\n" if raw.endswith("\n") else ""))
    for m in re.finditer(r"(?m)^ {0,3}\[\^([^\]\n]+)\]:[ \t]*([^\n]*(?:\n[ \t]{4,}[^\n]*)*)", body):
        add(m, r"\footnotetext[" + str(note_numbers[m[1]]) + "]{" + inline(m[2]) + "}")
    for m in re.finditer(r"(?m)^(?:[ \t]*(?:[-+*]|\d+[.)])[ \t]+[^\n]+(?:\n|$))+", body):
        items = list(re.finditer(r"(?m)^([ \t]*)([-+*]|\d+[.)])[ \t]+([^\n]*)", m.group()))
        value, stack = [], []
        for item in items:
            indent = len(item[1].expandtabs(4))
            env = "enumerate" if item[2][0].isdigit() else "itemize"
            while stack and indent < stack[-1][0]:
                value.append(r"\end{" + stack.pop()[1] + "}")
            if stack and indent == stack[-1][0] and env != stack[-1][1]:
                value.append(r"\end{" + stack.pop()[1] + "}")
            if not stack or indent > stack[-1][0]:
                stack.append((indent, env))
                value.append(r"\begin{" + env + "}")
            value.append(r"\item " + inline(item[3]))
        while stack:
            value.append(r"\end{" + stack.pop()[1] + "}")
        add(m, "\n".join(value) + ("\n" if m.group().endswith("\n") else ""))
    for m in re.finditer(r"(?m)^(?: {0,3}>[ \t]?[^\n]+(?:\n|$))+", body):
        value = inline(re.sub(r"(?m)^ {0,3}>[ \t]?", "", m.group()))
        add(m, "\\begin{quote}\n" + value.rstrip("\n") + "\n\\end{quote}" +
            ("\n" if m.group().endswith("\n") else ""))
    # Each unprotected source gap is transformed only once.
    cursor = 0
    additional = []
    for start, end, _ in sorted(edits):
        if start > cursor:
            additional.append((cursor, start, inline(body[cursor:start])))
        cursor = end
    if cursor < len(body):
        additional.append((cursor, len(body), inline(body[cursor:])))
    return sorted(edits + additional)


def _latex_markdown_edits(body):
    """Convert unambiguous TeX constructs; keep native equations and raw TeX."""
    edits, notes = [], []

    def replace(start, end, value):
        if any(start < right and left < end for left, right, _ in edits):
            return False
        edits.append((start, end, value))
        return True

    def add(m, value):
        return replace(*m.span(), value)

    for m in re.finditer(r"(?ms)\\begin\{(verbatim\*?|Verbatim|lstlisting|minted)\}(?:\[[^\]]*\])?[^\n]*\n(.*?)^[ \t]*\\end\{\1\}", body):
        n = 1 + max([2, *map(len, re.findall(r"`+", m[2]))])
        add(m, "`" * n + "\n" + m[2] + "`" * n)
    for m in re.finditer(r"(?m)^(\s*)%(.*)", body):
        # Keep the native comment text without admitting a closing delimiter.
        add(m, m[1] + "<!--" + m[2].replace("-->", "-- >") + "-->")
    for m in re.finditer(r"(?s)\\\[(.*?)\\\]", body):
        add(m, "$$" + m[1] + "$$")
    for m in re.finditer(r"(?m)^([ \t]*)\\(section|subsection|subsubsection|paragraph|subparagraph)\*?\{([^{}]*)\}(?:[ \t]*\\label\{([^{}]+)\})?", body):
        level = ["section", "subsection", "subsubsection", "paragraph", "subparagraph"].index(m[2]) + 1
        add(m, m[1] + "#" * level + " " + m[3] + (" {#" + m[4] + "}" if m[4] else ""))
    for m in re.finditer(r"(?s)\\begin\{(itemize|enumerate|quote)\}(.*?)\\end\{\1\}", body):
        value = m[2].strip("\n")
        if re.search(r"\\begin\{(?:itemize|enumerate|quote)\}", value):
            continue  # A nested list ends at its inner \end; keep the whole range as raw TeX.
        if m[1] == "quote":
            value = "\n".join("> " + line for line in value.splitlines())
        else:
            item = "1. " if m[1] == "enumerate" else "- "
            value = re.sub(r"(?m)^([ \t]*)\\item[ \t]*", lambda match: match[1] + item, value)
        add(m, value)
    # An existing math environment, including all its equation lines, is
    # already a complete native formula. It must not be interpreted as prose.
    for m in re.finditer(r"(?s)\\begin\{((?:equation|align|alignat|gather|multline|split|eqnarray)\*?)\}.*?\\end\{\1\}", body):
        add(m, m.group())
    # Preserve ordinary table captions, labels and displayed cells. Complex
    # tabular arrangements remain native raw TeX instead of guessing a layout.
    for m in re.finditer(r"(?s)\\begin\{table\*?\}(?:\[[^\]]*\])?(.*?)\\end\{table\*?\}", body):
        contents = m[1]
        tabular = re.search(r"(?s)\\begin\{tabular\}\{[^{}]*\}(.*?)\\end\{tabular\}", contents)
        if not tabular or re.search(r"\\(?:multirow|multicolumn)\b", tabular[1]):
            add(m, m.group())
            continue
        cells = re.sub(r"\\(?:hline|toprule|midrule|bottomrule)\b", "", tabular[1])
        row_values = [[cell.strip() for cell in re.split(r"(?<!\\)&", row.strip())]
                      for row in re.split(r"\\\\(?:\[[^\]]*\])?", cells) if row.strip()]
        if not row_values or not all(len(row) == len(row_values[0]) for row in row_values) or any(
                "|" in cell for row in row_values for cell in row):
            add(m, m.group())
            continue
        markdown = ["| " + " | ".join(row_values[0]) + " |",
                    "| " + " | ".join(["---"] * len(row_values[0])) + " |"]
        markdown.extend("| " + " | ".join(row) + " |" for row in row_values[1:])
        caption = re.search(r"\\caption\{([^{}]*)\}", contents)
        label = re.search(r"\\label\{([^{}]*)\}", contents)
        if caption or label:
            markdown.extend(("", ": " + (caption[1] if caption else "") +
                             (" {#" + label[1] + "}" if label else "")))
        add(m, "\n".join(markdown))
    for m in re.finditer(r"(?s)\\begin\{figure\*?\}(?:\[[^\]]*\])?(.*?)\\end\{figure\*?\}", body):
        image = re.search(r"\\includegraphics(?:\[[^\]]*\])?\{([^{}]*)\}", m[1])
        caption = re.search(r"\\caption\{([^{}]*)\}", m[1])
        label = re.search(r"\\label\{([^{}]*)\}", m[1])
        # Graphics options carry layout intent; keep the native form if present.
        if image and caption and "[" not in image.group():
            add(m, "![" + caption[1] + "](" + image[1] + ")" + (" {#" + label[1] + "}" if label else ""))
        else:
            add(m, m.group())
    # Move native inline footnotes into Markdown's end-of-document definitions,
    # retaining an additional output span linked to the same original note.
    numbering = {"footnotemark": 0, "footnotetext": 0}
    inline_number = 0
    for m in re.finditer(r"(?<!\\)\\(footnotemark|footnotetext|footnote)(?![A-Za-z])(?:\[([^\]]+)\])?", body):
        command, number = m.groups()
        if command == "footnote":
            inline_number += 1
            label = "tex-inline-" + str(inline_number)
        else:
            if number is None:
                numbering[command] += 1
                number = str(numbering[command])
            label = "tex-note-" + number
        if command == "footnotemark":
            add(m, "[^" + label + "]")
            continue
        if body[m.end():m.end() + 1] != "{":
            continue
        depth, end = 1, None
        for brace in re.finditer(r"\\[{}]|[{}]", body[m.end() + 1:]):
            if brace.group() == "{":
                depth += 1
            elif brace.group() == "}":
                depth -= 1
                if depth == 0:
                    end = m.end() + 1 + brace.start()
                    break
        if end is not None and replace(m.start(), end + 1, "[^" + label + "]" if command == "footnote" else ""):
            lines = body[m.end() + 1:end].splitlines() or [""]
            text = "[^" + label + "]: " + "\n    ".join(lines)
            notes.append((m.start(), end + 1, text))
    for m in TEX_CITATION.finditer(body):
        if "[" in m.group():
            # Optional citation locators remain in valid native TeX
            # rather than being lost on conversion.
            continue
        add(m, "[" + "; ".join("@" + key.strip() for key in m[1].split(",")) + "]")
    for m in re.finditer(r"\\(?:eqref|ref|autoref)\{(" + CROSS_REF + r")\}", body):
        add(m, "@" + m[1])
    for m in re.finditer(r"\\\((.*?)\\\)", body):
        add(m, "$" + m[1] + "$")
    return sorted(edits), notes


def _apply_output_edits(body, spans, edits):
    """Keep original offsets and map transformed constructs to their output ranges."""
    parts, changes, cursor, position = [], [], 0, 0
    for start, end, text in edits:
        if not cursor <= start < end <= len(body):
            raise ValueError("Overlapping output edits")
        parts.extend([body[cursor:start], text])
        position += start - cursor
        if text != body[start:end]:
            # Align the preserved text and markup within this replacement.
            # A replacement around a label, equation or table may span several
            # authored units; the aligned ranges retain their distinct positions.
            original = body[start:end]
            alignment = SequenceMatcher(None, original, text, autojunk=False).get_opcodes() if (
                len(original) + len(text) <= 12000) else [("replace", 0, len(original), 0, len(text))]
            changes.append((start, end, position, position + len(text), alignment))
        position += len(text)
        cursor = end
    parts.append(body[cursor:])
    output = "".join(parts)

    def offset(value, *, right):
        delta = 0
        for start, end, left, finish, alignment in changes:
            if value <= start:
                break
            if start < value < end:
                local = value - start
                options = []
                for tag, a, b, c, d in alignment:
                    if a <= local <= b:
                        if tag == "equal":
                            options.append(c + local - a)
                        elif local == a and local == b:
                            options.extend((c, d))
                        elif local == a:
                            options.append(c)
                        elif local == b:
                            options.append(d)
                        else:
                            options.extend((c, d))
                return left + (max(options) if right else min(options))
            delta = finish - end
        return value + delta

    # A single replacement can cross original unit boundaries (e.g. the
    # equation and its attached label). In this case both units point into
    # the converted construct, in addition to their separate original spans.
    for span in spans:
        start, end = span["start"], span["end"]
        span["original_start"], span["original_end"] = start, end
        span["start"], span["end"] = offset(start, right=False), offset(end, right=True)
        if any(start < e and s < end for s, e, _, _, _ in changes):
            span["conversion"] = "converted-block"
        span["byte_start"] = len(output[:span["start"]].encode("utf-8"))
        span["byte_end"] = len(output[:span["end"]].encode("utf-8"))
    return output, spans


def render_units(rows, format_name, *, source_format=None):
    """Render the selected ordered unit tree. All reference IDs are preserved."""
    format_name = _format(format_name)
    if source_format is None:
        source_format = "latex" if any(re.search(r"(?m)^\s*\\(?:documentclass|section|subsection)\b", row["text"])
                                        for row in rows) else "markdown"
    source_format = _format(source_format)
    body, spans = _source_render(rows, source_format)
    edits, notes = [], []
    if format_name == "latex" and source_format != "latex":
        edits = _markdown_tex_edits(body)
    elif format_name != "latex" and source_format == "latex":
        edits, notes = _latex_markdown_edits(body)
    output, spans = _apply_output_edits(body, spans, edits)
    for original_start, original_end, note in notes:
        output += "\n\n"
        start, byte_start = len(output), len(output.encode("utf-8"))
        output += note
        end, byte_end = len(output), len(output.encode("utf-8"))
        for span in spans:
            if span["original_start"] < original_end and original_start < span["original_end"]:
                span.setdefault("attached_spans", []).append({"start": start, "end": end,
                    "byte_start": byte_start, "byte_end": byte_end,
                    "original_start": original_start, "original_end": original_end})
    references = []
    for row in rows:
        attrs = row.get("attributes", {})
        text = row["text"]
        citation_keys = [m[1].rstrip(".") for m in CITATION_KEY.finditer(text)
                         if not re.fullmatch(CROSS_REF, m[1].rstrip("."))]
        citation_keys.extend(key.strip() for m in TEX_CITATION.finditer(text) for key in m[1].split(","))
        values = {"unit_id": row["unit_id"], "generation": row["generation"],
                  "source_refs": deepcopy(row.get("source_refs", [])),
                  "citation_keys": list(dict.fromkeys(citation_keys)),
                  "exhibit_id": attrs.get("exhibit_id"), "saved_result_id": attrs.get("saved_result_id")}
        if any(values[k] for k in ("source_refs", "citation_keys", "exhibit_id", "saved_result_id")):
            references.append(values)
    return {"text": output, "spans": spans, "references": references, "format": format_name}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    generate = commands.add_parser("skeleton")
    generate.add_argument("--genre", required=True, choices=registry()["genres"])
    generate.add_argument("--research-type", required=True, choices=("empirical", "theory", "econometrics", "general"))
    generate.add_argument("--language", required=True, choices=("en", "ja"))
    generate.add_argument("--storyline", type=Path, required=True)
    generate.add_argument("--format", required=True, choices=("beamer", "ecta", "quarto", "markdown"))
    generate.add_argument("--include", action="append", default=[])
    generate.add_argument("--long-talk", action="store_true")
    generate.add_argument("--gallery", help="Project-relative saved Gallery registry")
    lint = commands.add_parser("lint")
    lint.add_argument("source", type=Path)
    lint.add_argument("--trace", type=Path)
    lint.add_argument("--reproduction", help="Project-relative reproduction metadata.json")
    lint.add_argument("--root", type=Path, default=Path.cwd())
    lint.add_argument("--draft", action="store_true", help="Check the structure of an unfinished skeleton")
    args = parser.parse_args(argv)
    try:
        if args.action == "skeleton":
            storyline = json.loads(args.storyline.read_text(encoding="utf-8"))
            sys.stdout.write(skeleton(args.genre, args.research_type, args.language, storyline, args.format,
                                      args.include, long_talk=args.long_talk, gallery=args.gallery))
            return 0
        trace = json.loads(args.trace.read_text(encoding="utf-8")) if args.trace else None
        result = inspect_structure(args.source.read_bytes().decode("utf-8"), trace=trace, root=args.root,
                                   reproduction=args.reproduction, draft=args.draft)
        if result is None:
            raise ValueError("Add a genre structure marker or generate a marked skeleton")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["pass"] else 1
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print("genre structure: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
