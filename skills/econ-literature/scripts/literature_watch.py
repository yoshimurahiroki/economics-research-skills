#!/usr/bin/env python3
"""Explicit, research-specific publication monitoring; feed entries are leads to fetch and read."""
from __future__ import annotations

import argparse
import csv
import fcntl
import hashlib
from html.parser import HTMLParser
import io
import json
import re
import sys
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin

import feedparser

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "econ-data/scripts"))
from equity_sources import parse_feed
from landscape import name_key
from research_sources import (AcquisitionError, AcquisitionRejected, atomic_write,
                              normalize_doi, retrieve, validate_url)


WATCH_FIELDS = ("source_id", "task_id", "venue_id", "author_id", "series", "field", "language",
                "official_url", "feed_url", "issue_ids", "status", "checked_at", "cursor", "discovery")
FEED_TYPES = {"application/rss+xml", "application/atom+xml"}
ERRORS = (AcquisitionError, AcquisitionRejected, ValueError, OSError)


def now():
    return datetime.now(timezone.utc).isoformat()


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(json_bytes(value)).hexdigest()


def tsv_bytes(fields, records):
    handle = io.StringIO(newline="")
    writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for row in records:
        writer.writerow({k: json.dumps(row[k], ensure_ascii=False) if isinstance(row.get(k), (dict, list))
                         else row.get(k) for k in fields})
    return handle.getvalue().encode("utf-8")


def read_watch(topic):
    path = Path(topic) / "watch.tsv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != WATCH_FIELDS:
            raise ValueError("unexpected watch.tsv columns")
        records = list(reader)
    for row in records:
        for key in ("issue_ids", "discovery"):
            row[key] = json.loads(row[key])
    if len({r["source_id"] for r in records}) != len(records):
        raise ValueError("duplicate watch source ID")
    return records


def write_watch(topic, records):
    atomic_write(Path(topic) / "watch.tsv", tsv_bytes(WATCH_FIELDS, records))


@contextmanager
def locked(topic):
    topic = Path(topic)
    topic.mkdir(parents=True, exist_ok=True)
    with (topic / ".watch.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def required(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing {key}")
    return value.strip()


def approval_row(landscape, approval):
    """Approval is an explicit local selection, not inferred from a locator/status."""
    venue_id, author_id = approval.get("venue_id", ""), approval.get("author_id", "")
    if not (venue_id or author_id):
        raise ValueError("approval requires venue_id or author_id")
    selected = []
    for ident, collection, key in ((venue_id, "venues", "venue_id"),
                                   (author_id, "researchers", "researcher_id")):
        if ident:
            match = next((r for r in landscape[collection] if r[key] == ident), None)
            if match is None:
                raise ValueError(f"unknown map ID: {ident}")
            selected.append(match)
    official = validate_url(required(approval, "official_url"))
    if venue_id and official != validate_url(required(selected[0], "url")):
        raise ValueError("official_url must match the selected venue's map URL")
    issues = sorted({i for r in selected for i in r["issue_ids"]})
    if not issues or set(issues) - set(landscape["issue_ids"]):
        raise ValueError("approval needs current issue IDs")
    row = {"task_id": required(landscape, "task_id"), "venue_id": venue_id, "author_id": author_id,
           **{k: required(approval, k) for k in ("series", "field", "language")},
           "official_url": official, "issue_ids": issues}
    row["source_id"] = "watch-" + digest({k: v for k, v in row.items() if k != "issue_ids"})[:24]
    return row


class FeedLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if (tag == "link" and "alternate" in (attrs.get("rel") or "").lower().split()
                and (attrs.get("type") or "").lower().split(";")[0].strip() in FEED_TYPES
                and attrs.get("href")):
            self.links.append(attrs["href"].strip())


def feed_payload(body, url):
    """Use the common feed parser; reject broken feeds before treating them as zero."""
    meta = feedparser.parse(body)
    if not meta.version.startswith(("rss", "atom")):
        raise ValueError("not RSS/Atom")
    if meta.bozo:
        raise ValueError("malformed RSS/Atom")
    feed = parse_feed(body, source_url=url)
    return feed, meta


def error_info(exc):
    return {"error_class": getattr(exc, "error_class", type(exc).__name__),
            "attempts": getattr(exc, "attempts", [])}


def fetch_body(fetch, url, topic, purpose):
    return fetch(url, Path(topic) / "raw", "watch-response", purpose=purpose)


def resolved_url(receipt, requested):
    return receipt.get("retrieval_url") or receipt.get("resolved_url") or requested


def discover(topic, row, requested_feed, fetch):
    proof = {"official_url": row["official_url"], "candidates": [], "attempts": []}
    try:
        body, receipt = fetch_body(fetch, row["official_url"], topic, "literature_watch_discovery")
        proof["page"] = receipt
    except ERRORS as exc:
        proof["error"] = error_info(exc)
        return "failed", "", proof
    page = resolved_url(receipt, row["official_url"])
    meta = feedparser.parse(body)
    if meta.version.startswith(("rss", "atom")):
        proof["candidates"] = [{"url": page, "discovered_at": page, "method": "direct_feed"}]
        if requested_feed and requested_feed not in (page, row["official_url"]):
            return "undiscovered", "", proof
        try:
            feed_payload(body, page)
        except ValueError as exc:
            proof["error"] = error_info(exc)
            return "failed", "", proof
        return "ready", page, proof
    content_type = (receipt.get("content_type") or "").lower()
    if not ("html" in content_type or re.search(rb"<(?:!doctype\s+html|html|head|link)\b", body, re.I)):
        return "unsupported", "", proof
    parser = FeedLinks()
    # Honor an HTTP charset if declared; feed metadata URLs are normally ASCII.
    encoding = re.search(r"charset\s*=\s*[\"']?([\w.-]+)", content_type)
    try:
        parser.feed(body.decode(encoding.group(1) if encoding else "utf-8", errors="replace"))
    except LookupError:
        parser.feed(body.decode("utf-8", errors="replace"))
    for href in parser.links:
        try:
            url = validate_url(urljoin(page, href))
        except ValueError:
            continue
        if url not in [c["url"] for c in proof["candidates"]]:
            proof["candidates"].append({"url": url, "discovered_at": page, "method": "alternate"})
    candidates = [c["url"] for c in proof["candidates"] if not requested_feed or c["url"] == requested_feed]
    if not candidates:
        return "undiscovered", "", proof
    failed = False
    for url in candidates:
        try:
            data, receipt = fetch_body(fetch, url, topic, "literature_watch_discovery")
            proof["attempts"].append({"url": url, "receipt": receipt})
            meta = feedparser.parse(data)
            if not meta.version.startswith(("rss", "atom")):
                proof["attempts"][-1]["status"] = "unsupported"
                continue
            feed_payload(data, resolved_url(receipt, url))
            proof["attempts"][-1]["status"] = "ready"
            return "ready", url, proof
        except ERRORS as exc:
            failed = True
            proof["attempts"].append({"url": url, "status": "failed", **error_info(exc)})
    return "failed" if failed else "unsupported", "", proof


def register(topic, landscape, approvals, *, fetch=retrieve):
    """Validate the entire approval set before making any requests."""
    if not isinstance(approvals, list) or not approvals:
        raise ValueError("approved input must be a nonempty JSON array")
    prepared = [(approval_row(landscape, spec),
                 validate_url(spec["feed_url"]) if spec.get("feed_url") else None) for spec in approvals]
    if len({r["source_id"] for r, _ in prepared}) != len(prepared):
        raise ValueError("duplicate source approval")
    with locked(topic):
        records = {r["source_id"]: r for r in read_watch(topic)}
        if any(r["task_id"] != landscape["task_id"] for r in records.values()):
            raise ValueError("watchlist belongs to a different research task")
        result = []
        for row, requested in prepared:
            previous = records.get(row["source_id"], {})
            status, url, proof = discover(topic, row, requested, fetch)
            # Re-registration cannot silently exchange an established feed or
            # erase its prior discovery/cursor after a transient failure.
            if previous.get("feed_url") and previous["feed_url"] != url:
                if status == "ready":
                    raise ValueError("existing source has another feed; approve a separate series")
                row = {**previous, "checked_at": now(),
                       "discovery": {**previous["discovery"], "last_attempt": proof,
                                     "last_attempt_status": status}}
            else:
                row.update(status="paused" if previous.get("status") == "paused" else status,
                           feed_url=url, checked_at=now(), cursor=previous.get("cursor", ""), discovery=proof)
            records[row["source_id"]] = row
            result.append(row)
        write_watch(topic, records.values())
        return result


def set_paused(topic, source_id, paused):
    with locked(topic):
        records = read_watch(topic)
        row = next((r for r in records if r["source_id"] == source_id), None)
        if row is None or not row.get("feed_url"):
            raise ValueError("pause/resume requires a registered feed")
        row["status"] = "paused" if paused else "ready"
        write_watch(topic, records)
        return row


def date_value(value, parsed=None):
    if not value and not parsed:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except (ValueError, AttributeError):
        try:
            return parsedate_to_datetime(value).date().isoformat()
        except (ValueError, TypeError, OverflowError):
            if parsed:
                return date(*parsed[:3]).isoformat()
    return None


def doi_value(*values):
    for value in values:
        try:
            return normalize_doi(value)
        except ValueError:
            pass
    return None


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "div", "br", "li", "blockquote", "h1", "h2", "h3"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"p", "div", "li", "blockquote", "h1", "h2", "h3"}:
            self.parts.append(" ")


def plain(value):
    parser = PlainText()
    parser.feed(value or "")
    return " ".join("".join(parser.parts).split())


def map_match(landscape, row):
    """Only exact DOI/URL (and explicit edition where given), never title similarity."""
    matches = []
    for study in landscape.get("studies", []):
        for version in study.get("versions", []):
            doi = doi_value(version.get("doi"), version.get("url"))
            same_doi = row["doi"] and row["doi"] == doi
            same_url = row["url"] and row["url"] == version.get("url")
            if same_doi or same_url:
                matches.append((study, version))
    studies = {s["study_id"] for s, _ in matches}
    if len(studies) != 1:
        return None, None
    study_id = next(iter(studies))
    editions = {v["document_id"] for _, v in matches if v.get("document_id") and
                (not row["edition"] or row["edition"] == v.get("version"))}
    return study_id, next(iter(editions)) if len(editions) == 1 else None


def feed_items(body, url, source_id, landscape):
    feed, meta = feed_payload(body, url)
    result = []
    hashes = {}
    for item, entry in zip(feed["items"], meta.entries, strict=True):
        doi = doi_value(entry.get("doi"), entry.get("prism_doi"), entry.get("dc_identifier"),
                        entry.get("identifier"), entry.get("id"), entry.get("link"))
        edition = entry.get("version") or entry.get("prism_version") or entry.get("arxiv_version")
        edition = str(edition) if edition is not None else None
        # Explicit editions are distinct even when a feed reuses a DOI or GUID.
        # Without a DOI the feed GUID is scoped to the source; no title merge.
        url = item["url"] if entry.get("link") else None
        feed_id = entry.get("id")
        # Metadata-only entries remain observable. A content-only key can
        # detect an exact repeat but cannot establish a revised edition.
        basis, ident = (("doi", doi) if doi else ("feed_id", feed_id) if feed_id else
                        ("url", url) if url else ("content_only", item["content_sha256"]))
        item_id = "item-" + digest([source_id, basis, ident, edition])[:24]
        # feedparser's compatibility aliases can report published as updated.
        # Only actual supplied metadata establishes publication or revision.
        published = entry["published"] if "published" in entry else None
        updated = entry["updated"] if "updated" in entry else None
        record = {**item, "id": feed_id or url, "url": url, "item_id": item_id, "doi": doi, "edition": edition,
                  "identity_basis": basis, "published": published, "updated": updated,
                  "publication_date": date_value(published, entry["published_parsed"]
                                                 if "published_parsed" in entry else None),
                  "revision_date": date_value(updated, entry["updated_parsed"]
                                              if "updated_parsed" in entry else None),
                  "authors": sorted({a["name"] for a in entry.get("authors", []) if a.get("name")}),
                  "terms": sorted({t["term"] for t in entry.get("tags", []) if t.get("term")}),
                  "venue": item["source"].get("title") or entry.get("prism_publicationname"),
                  "excerpt": plain(item["summary"] or (item["content"][0] if item["content"] else ""))[:240],
                  "reading_status": "candidate"}
        # Preserve the financial parser's digest and include extra bibliographic
        # metadata in the comparison hash.
        record["feed_content_sha256"] = item["content_sha256"]
        record["content_sha256"] = digest(record)
        record["registered_study_id"], record["registered_edition_id"] = map_match(landscape, record)
        versions = hashes.setdefault(item_id, set())
        record["duplicate"] = record["content_sha256"] in versions
        versions.add(record["content_sha256"])
        result.append(record)
    conflicts = {ident for ident, versions in hashes.items() if len(versions) > 1}
    if conflicts:
        for record in result:
            record["status"] = "identity_conflict" if record["item_id"] in conflicts else "unclassified"
    return result


def classify(items, previous, as_of, days, fresh):
    cutoff = (date.fromisoformat(as_of) - timedelta(days=days - 1)).isoformat()
    ledger = dict(previous.get("seen", {}))
    first = not previous.get("cursor")
    for item in items:
        dates = [item[k] for k in ("publication_date", "revision_date") if item[k]]
        effective = max(dates, default=None)
        old = ledger.get(item["item_id"])
        if effective and effective > as_of:
            item["status"] = "future"
            continue
        if item["duplicate"]:
            status = "seen"
        elif fresh or first:
            status = ("undated" if not effective else "outside_window" if effective < cutoff else
                      "updated" if old and old != item["content_sha256"] else "new")
        elif old:
            status = "seen" if old == item["content_sha256"] else "updated"
        else:
            status = "new" if effective else "undated"
        item["status"] = status
        ledger[item["item_id"]] = item["content_sha256"]
    return ledger


def latest_publication(items, previous):
    candidates = [i for i in items if i["status"] != "future" and
                  (i["publication_date"] or i["revision_date"])]
    if previous.get("latest_item"):
        candidates.append(previous["latest_item"])
    publications = [i["publication_date"] for i in candidates if i["publication_date"]]
    if previous.get("last_publication"):
        publications.append(previous["last_publication"])
    # Do not substitute a revision date for a missing publication date.
    # Favor a current observation on equal dates.
    latest = max(candidates, key=lambda i: max(i["publication_date"] or "", i["revision_date"] or ""),
                 default=None)
    return max(publications, default=None), latest


def observe_source(topic, source, landscape, previous, run_id, as_of, days, fresh, fetch):
    cursor = previous.get("cursor")
    result = {**source, "previous_cursor": cursor, "cursor": cursor, "checked_at": now(),
              "new_count": 0, "updated_count": 0, "items": [], "latest_item": previous.get("latest_item"),
              "last_publication": previous.get("last_publication"), "seen": previous.get("seen", {}),
              "last_success_as_of": previous.get("last_success_as_of"),
              "last_success_checked_at": previous.get("last_success_checked_at"),
              "returned_count": None}
    if source["status"] != "ready":
        return result
    try:
        body, receipt = fetch_body(fetch, source["feed_url"], topic, "literature_watch_check")
        result["receipt"] = receipt
        items = feed_items(body, resolved_url(receipt, source["feed_url"]), source["source_id"], landscape)
        if any(i.get("status") == "identity_conflict" for i in items):
            result.update(status="failed", error={"error_class": "identity_conflict"},
                          items=items, returned_count=len(items))
            return result
        result["seen"] = classify(items, previous, as_of, days, fresh)
    except ERRORS as exc:
        result.update(status="failed", error=error_info(exc))
        return result
    new = sum(i["status"] == "new" for i in items)
    updated = sum(i["status"] == "updated" for i in items)
    last_publication, latest = latest_publication(items, previous)
    result.update(status="new_and_updated" if new and updated else "new" if new else
                  "updated" if updated else "zero", new_count=new, updated_count=updated,
                  items=items, returned_count=len(items), latest_item=latest,
                  last_publication=last_publication,
                  cursor=run_id, last_success_as_of=as_of, last_success_checked_at=result["checked_at"])
    return result


def leads_for(sources, landscape):
    known_terms = {name_key(value) for t in landscape.get("terms", []) for value in
                   [t["original"], t.get("translation", ""), *[a["text"] for a in t.get("aliases", [])]]}
    known_authors = {name_key(r["name"]) for r in landscape.get("researchers", [])}
    known_venues = {name_key(r["name"]) for r in landscape.get("venues", [])}
    known_studies = {r["study_id"]: r for r in landscape.get("studies", [])}
    leads = {}
    for source in sources:
        for item in source["items"]:
            if item["status"] not in ("new", "updated"):
                continue
            study = known_studies.get(item["registered_study_id"])
            candidates = [("study", item["title"] or item["id"] or item["item_id"], item["registered_study_id"])]
            candidates += [("term", v, None) for v in item["terms"] if name_key(v) not in known_terms]
            candidates += [("author", v, None) for v in item["authors"] if name_key(v) not in known_authors]
            if item["venue"] and name_key(item["venue"]) not in known_venues:
                candidates.append(("venue", item["venue"], None))
            for kind, candidate, study_id in candidates:
                # Reconnect an observed edition to its existing study's questions
                # in addition to the subscribed medium's questions.
                issues = set(source["issue_ids"]) | (set(study["issue_ids"]) if study else set())
                for issue in sorted(issues):
                    identity = (study_id or (item["doi"], item["edition"]) if item["doi"] else
                                study_id or item["item_id"]) if kind == "study" else name_key(candidate)
                    key = kind, identity, issue
                    lead = leads.setdefault(key, {"kind": kind, "candidate": candidate, "issue_id": issue,
                                                  "study_id": study_id, "item_ids": [], "status": "candidate"})
                    if item["item_id"] not in lead["item_ids"]:
                        lead["item_ids"].append(item["item_id"])
    return [{**lead, "evidence_count": len(lead["item_ids"])} for lead in leads.values()]


def md(value):
    return re.sub(r"([\\`*_{}\[\]<>|#])", r"\\\1", " ".join(str(value or "").split()))


def render_report(run, limit):
    lines = [f"# Literature watch — {run['as_of']}", "",
             f"Run: {run['run_id']} | Previous: {run['previous_run'] or 'none'}",
             f"Checked at: {run['checked_at']}", f"Full records: {run['run_id']}.json",
             f"Search leads: {run['run_id']}.leads.tsv", "",
             "Feed excerpts are quotations and unread leads, not adopted research evidence.", ""]
    count = sum(s["new_count"] + s["updated_count"] for s in run["sources"])
    lines.append(f"New/revised: {count}; displayed: {min(count, limit)} (all entries in JSON).")
    remaining = limit
    for source in sorted(run["sources"], key=lambda s: (s["field"], s["series"], s["source_id"])):
        lines += ["", f"## {md(source['field'])} — {md(source['series'])}",
                  f"- Status: {source['status']}; new: {source['new_count']}; updated: {source['updated_count']}; "
                  f"returned: {source['returned_count'] if source['returned_count'] is not None else 'not retrieved'}",
                  f"- Checked at: {source['checked_at']}; successful cursor: {source['cursor'] or 'none'}"]
        latest = source["latest_item"]
        lines.append(f"- Last publication: {source['last_publication'] or 'unknown'}")
        if latest:
            lines.append(f"- Latest dated item: {md(latest['title'])} ({md(latest['url'])})"
                         f"; publication {latest['publication_date'] or 'unknown'}"
                         f"; revision {latest['revision_date'] or 'unknown'}")
        if source.get("error"):
            lines.append(f"- Error: {md(source['error']['error_class'])}")
        for item in source["items"]:
            if remaining <= 0 or item["status"] not in ("new", "updated"):
                continue
            remaining -= 1
            lines += ["", f"- {item['status']} | {item['publication_date'] or 'unknown date'}"
                      f" | revision {item['revision_date'] or 'unknown'} | edition {md(item['edition']) or 'unknown'}"
                      f" | {md(item['title'])} ({md(item['url'])})"]
            if item["excerpt"]:
                lines.append(f"  > Feed quotation: {md(item['excerpt'])}"
                             + ("…" if len(item["excerpt"]) == 240 else ""))
    return "\n".join(lines) + "\n"


def read_last_run(topic):
    paths = sorted((Path(topic) / "watch").glob("*.json"))
    if not paths:
        return None
    run = json.loads(paths[-1].read_text(encoding="utf-8"))
    if run["result_hash"] != digest({k: v for k, v in run.items() if k != "result_hash"}):
        raise ValueError("watch run hash mismatch")
    return run


def check(topic, landscape, *, as_of, days=14, fresh=False, limit=20, fetch=retrieve):
    """Commit the run JSON only after preparing both views; it owns seen/cursors."""
    if not isinstance(as_of, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", as_of):
        raise ValueError("as_of requires YYYY-MM-DD")
    date.fromisoformat(as_of)
    if type(days) is not int or days < 1 or type(limit) is not int or limit < 0:
        raise ValueError("days must be positive and limit nonnegative")
    topic = Path(topic)
    with locked(topic):
        records = read_watch(topic)
        if not records:
            raise ValueError("no approved watch registrations")
        if any(r["task_id"] != landscape["task_id"] or set(r["issue_ids"]) - set(landscape["issue_ids"])
               for r in records):
            raise ValueError("watchlist must refer to the current research task and issues")
        previous = read_last_run(topic)
        if previous and as_of < previous["as_of"]:
            raise ValueError("as_of cannot precede the last run; use fresh with a wider window")
        history = {s["source_id"]: s for s in previous["sources"]} if previous else {}
        checked_at = now()
        run_id = datetime.fromisoformat(checked_at).strftime("%Y%m%d-%H%M%S-%f") + "-" + uuid.uuid4().hex[:8]
        run = {"run_id": run_id, "previous_run": previous["run_id"] if previous else None,
               "task_id": landscape["task_id"], "as_of": as_of, "days": days, "fresh": fresh,
               "checked_at": checked_at,
               "sources": [observe_source(topic, source, landscape, history.get(source["source_id"], {}),
                                          run_id, as_of, days, fresh, fetch) for source in records]}
        run["leads"] = leads_for(run["sources"], landscape)
        run["result_hash"] = digest(run)
        base = topic / "watch" / run_id
        atomic_write(base.with_suffix(".md"), render_report(run, limit).encode("utf-8"))
        atomic_write(base.with_suffix(".leads.tsv"),
                     tsv_bytes(("kind", "candidate", "study_id", "issue_id", "evidence_count", "item_ids", "status"),
                               run["leads"]))
        atomic_write(base.with_suffix(".json"), json_bytes(run))
        for row, source in zip(records, run["sources"], strict=True):
            row.update(cursor=source["cursor"] or "", checked_at=source["checked_at"])
        write_watch(topic, records)
        return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("register", "check", "pause", "resume"):
        p = sub.add_parser(command)
        p.add_argument("topic", type=Path)
        if command in ("register", "check"):
            p.add_argument("--map", required=True, type=Path)
        if command == "register":
            p.add_argument("--approved", required=True, type=Path)
        elif command == "check":
            p.add_argument("--as-of", required=True)
            p.add_argument("--days", type=int, default=14)
            p.add_argument("--fresh", action="store_true")
            p.add_argument("--limit", type=int, default=20)
        else:
            p.add_argument("source_id")
    args = parser.parse_args()
    try:
        if args.command in ("pause", "resume"):
            result = set_paused(args.topic, args.source_id, args.command == "pause")
        else:
            landscape = json.loads(args.map.read_text(encoding="utf-8"))
            if args.command == "register":
                result = register(args.topic, landscape, json.loads(args.approved.read_text(encoding="utf-8")))
            else:
                result = check(args.topic, landscape, as_of=args.as_of, days=args.days,
                               fresh=args.fresh, limit=args.limit)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
