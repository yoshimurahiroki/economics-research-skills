#!/usr/bin/env python3
"""Discover public research sources and acquire explicitly selected data.

Source responses and their hashes are saved in the requested output directory.
Scientific selection and interpretation remain with the researcher.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import errno
import gzip
import http.client
import ipaddress
import hashlib
from html import unescape
from html.parser import HTMLParser
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import socket
import ssl
import tempfile
import time
import uuid
import zlib
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_BYTES = 20 * 1024 * 1024
TIMEOUT = 45
WB = "https://api.worldbank.org/v2"
CROSSREF = "https://api.crossref.org/works"
DOLEAC_SHEET = 'https://docs.google.com/spreadsheets/d/1zyRB708QpsxG_8vNCRl7gv5FyrPE81w3mF_kMVJlHbY'
DOLEAC_RESOURCES = 'https://jenniferdoleac.com/resources/'


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


SENSITIVE_QUERY = {"key", "apikey", "accesstoken", "token", "password", "secret", "authorization", "appid"}
FETCH_EVENTS = "fetch_events.jsonl"
TEMPORARY_HTTP = {429, 500, 502, 503, 504}
MAX_RETRY_WAIT = 5
INDEX_CREDENTIALS = {"authorization": ("api.openalex.org", "/"),
                     "x-api-key": ("api.semanticscholar.org", "/graph/v1/")}


class AcquisitionError(RuntimeError):
    def __init__(self, message, attempts=()):
        super().__init__(message)
        self.attempts = list(attempts)


class AcquisitionRejected(ValueError):
    def __init__(self, message, error_class="invalid_url", attempts=()):
        super().__init__(message)
        self.error_class = error_class
        self.attempts = list(attempts)


def sensitive_parameter(key):
    return re.sub(r"[-_]", "", key).lower() in SENSITIVE_QUERY


def safe_record_url(url):
    """Retain invalid public inputs as data without retaining URL credentials."""
    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url)
        if parts.username is not None or parts.password is not None or any(
                sensitive_parameter(key) for key, _ in parse_qsl(parts.query, keep_blank_values=True)):
            return "[redacted credential URL]"
    except ValueError:
        if "@" in url or "?" in url:
            return "[invalid URL withheld]"
    return url


def public_address(address):
    ip = ipaddress.ip_address(address)
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def validate_url(url):
    """Normalize an explicitly selected HTTP(S) public URL, without a DNS lookup."""
    if not isinstance(url, str) or not url or re.search(r"[\x00-\x20\x7f\\]", url):
        raise AcquisitionRejected("URL must be HTTP(S) with a host and without control characters")
    try:
        parts = urlsplit(url)
        port = parts.port
        host = parts.hostname
        if (parts.scheme not in ("http", "https") or not host
                or parts.username is not None or parts.password is not None):
            raise AcquisitionRejected("URL must be HTTP(S) with a host and without embedded credentials")
        if parts.fragment:
            raise AcquisitionRejected('URL fragments do not identify retrieved bytes. For fetch URL or manifest documents[].source_url, supply the original HTTP(S) document URL without a #fragment.')
        if any(sensitive_parameter(k) for k, _ in parse_qsl(parts.query, keep_blank_values=True)):
            raise AcquisitionRejected('Credentials are not accepted in URLs. For fetch URL or documents[].source_url, supply a public HTTP(S) URL without credential query parameters; use only the supported provider credential input where applicable.', "disallowed_credentials")
        host = host.rstrip(".").encode("idna").decode("ascii").lower()
        try:
            ipaddress.ip_address(host)
        except ValueError:
            if (not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host)
                    or any(label.startswith("-") or label.endswith("-") or len(label) > 63
                           for label in host.split("."))):
                raise AcquisitionRejected("URL requires a public DNS hostname", "nonpublic_destination")
            if host.endswith((".localhost", ".local", ".internal", ".home", ".test", ".invalid")):
                raise AcquisitionRejected('URL destination is not public. Set the requested URL to an authorized public source hostname; private or reserved destinations are rejected.', "nonpublic_destination")
        else:
            if not public_address(host):
                raise AcquisitionRejected('URL destination is not public. Set the requested URL to an authorized publicly routable source address or hostname.', "nonpublic_destination")
        if any(re.search(r"%(?![0-9a-fA-F]{2})", part) for part in (parts.path, parts.query)):
            raise AcquisitionRejected('URL contains an invalid percent escape. Correct the requested URL path/query: every percent escape must be % followed by two hexadecimal digits.')
        netloc = f"[{host}]" if ":" in host else host
        if port is not None:
            netloc += f":{port}"
        return parts._replace(netloc=netloc, path=quote(parts.path, safe="/%:@!$&'()*+,;=-._~"),
                              query=quote(parts.query, safe="/%?:@!$&'()*+,;=-._~")).geturl()
    except (UnicodeError, ValueError) as exc:
        if isinstance(exc, AcquisitionRejected):
            raise
        raise AcquisitionRejected('URL is malformed. Supply a well-formed public HTTP(S) URL with a valid host, optional valid port, path and query.') from None


def assert_public_destination(url):
    """Check resolved public addresses before opening or following a redirect."""
    parts = urlsplit(validate_url(url))
    addresses = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80),
                                   type=socket.SOCK_STREAM)
    if not addresses or any(not public_address(row[4][0]) for row in addresses):
        raise AcquisitionRejected('URL resolves outside the public network. Use an authorized public source URL whose DNS resolution returns only public addresses.', "nonpublic_destination")


class SafeRedirect(HTTPRedirectHandler):
    def __init__(self, *, credential_request=False):
        super().__init__()
        self.credential_request = credential_request

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self.credential_request or any(k.lower() in INDEX_CREDENTIALS for k, _ in req.header_items()):
            raise AcquisitionError('Authenticated requests do not follow redirects. Use the official provider endpoint URL that returns the response directly with the supported credential; authenticated redirects are rejected.')
        newurl = validate_url(newurl)
        assert_public_destination(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def urlopen(request, timeout=TIMEOUT):
    """Shared standard-library request owner; authenticated redirects stay disabled."""
    parts = urlsplit(request.full_url)
    assert_public_destination(parts._replace(query="").geturl())
    authenticated = any(sensitive_parameter(k) for k, _ in parse_qsl(parts.query))
    return build_opener(SafeRedirect(credential_request=authenticated)).open(request, timeout=timeout)


def append_fetch_event(directory, row):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / FETCH_EVENTS).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def fetch_context(context):
    if context is None:
        return {}
    fields = {"event_id", "candidate_id", "study_id", "edition_id"}
    if (not isinstance(context, dict) or set(context) - fields
            or any(not isinstance(value, str) or not value.strip() for value in context.values())):
        raise AcquisitionRejected('Acquisition context requires search and candidate identifiers. Set event_context to a JSON object with only event_id, candidate_id, study_id and/or edition_id, each a nonempty string; the CLI accepts the corresponding --event-id, --candidate-id, --study-id and --edition-id.', "invalid_context")
    return dict(context)


def retry_delay(value, attempt):
    """Retry-After may be delta seconds or an HTTP-date. Never shorten the server delay."""
    if not value:
        return 2 ** (attempt - 1)
    value = value.strip()
    try:
        if value.isascii() and value.isdigit():
            return int(value)
        moment = parsedate_to_datetime(value)
        if moment.tzinfo is None:
            return None
        return max(0, math.ceil((moment - datetime.now(timezone.utc)).total_seconds()))
    except (TypeError, ValueError, OverflowError):
        return None


def network_failure(exc):
    reason = exc.reason if isinstance(exc, URLError) else exc
    if isinstance(reason, ssl.SSLError):
        return "tls_error", False
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return "timeout", True
    if isinstance(reason, socket.gaierror):
        return ("dns_temporary", True) if reason.errno == socket.EAI_AGAIN else ("dns_error", False)
    if isinstance(reason, (ConnectionResetError, ConnectionAbortedError, http.client.RemoteDisconnected)):
        return "connection_error", True
    if isinstance(reason, http.client.IncompleteRead):
        return "response_error", True
    if isinstance(reason, OSError):
        return "connection_error", reason.errno in {errno.ECONNRESET, errno.ECONNABORTED, errno.ETIMEDOUT, errno.EAGAIN}
    return "response_error", False


def decode_response(raw, encoding):
    encoding = (encoding or "identity").strip().lower()
    try:
        if encoding == "identity":
            body = raw
        elif encoding in ("gzip", "x-gzip"):
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                body = stream.read(MAX_BYTES + 1)
        elif encoding == "deflate":
            decoder = zlib.decompressobj()
            body = decoder.decompress(raw, MAX_BYTES + 1)
            if len(body) <= MAX_BYTES and (not decoder.eof or decoder.unused_data):
                raise AcquisitionRejected('Malformed compressed response. Retry the same authorized source URL after the provider returns a complete valid deflate response; retain the failed retrieval in the fetch ledger.', "compression_error")
        else:
            raise AcquisitionRejected('Unsupported content encoding. Use an authorized source URL that returns identity, gzip, x-gzip or deflate Content-Encoding; retry after the provider supplies a supported format.', "unsupported_encoding")
    except (OSError, EOFError, zlib.error):
        raise AcquisitionRejected('Malformed compressed response. Retry the authorized source URL after the provider returns complete valid compressed bytes.', "compression_error") from None
    if len(body) > MAX_BYTES:
        raise AcquisitionRejected(f'Expanded response exceeds size limit. Select an authorized source URL serving a complete original whose expanded response is at most {MAX_BYTES} bytes; otherwise use the authorized local corpus intake for an original that meets its size limit.', "decompression_limit")
    return body


def request_credentials(url, census_api_key, estat_app_id, headers):
    """Retain existing official statistical endpoints and index-provider header boundaries."""
    parts = urlsplit(url)
    credentials = set()
    request_url = url
    if census_api_key is not None and estat_app_id is not None:
        raise AcquisitionRejected('Choose one credential for the retrieval. Supply at most one of census_api_key and estat_app_id in the retrieval request.', "disallowed_credentials")
    if census_api_key is not None or estat_app_id is not None:
        provider, host, path, parameter, credential = (
            ('Census', 'api.census.gov', r'/data/[0-9]{4}/acs/acs5', 'key', census_api_key)
            if census_api_key is not None else
            ('e-Stat', 'api.e-stat.go.jp', r'/rest/3\.0/app/json/getStatsData', 'appId', estat_app_id))
        if (parts.scheme != 'https' or parts.hostname != host or parts.port not in (None, 443)
                or not re.fullmatch(path, parts.path)):
            raise AcquisitionRejected(f"{provider} credentials apply only to the official observation endpoint. Use the {provider} credential only with that provider's official HTTPS observation endpoint URL; remove the credential from requests to other sources.",
                                      "disallowed_credentials")
        if not isinstance(credential, str) or not credential.strip():
            raise AcquisitionRejected(f'{provider} credentials must be a nonempty string', "disallowed_credentials")
        credential = credential.strip()
        credentials.add(credential)
        request_url = parts._replace(query=urlencode([
            *parse_qsl(parts.query, keep_blank_values=True), (parameter, credential)])).geturl()
    for name, value in headers.items():
        key = name.lower()
        if key in INDEX_CREDENTIALS:
            host, prefix = INDEX_CREDENTIALS[key]
            if (parts.scheme != "https" or parts.hostname != host or parts.port not in (None, 443)
                    or not parts.path.startswith(prefix) or not isinstance(value, str) or not value.strip()):
                raise AcquisitionRejected('Index credentials apply only to the official provider. Supply Authorization only for the official OpenAlex HTTPS endpoint, or X-API-Key only for the official Semantic Scholar HTTPS endpoint; use nonempty header values.', "disallowed_credentials")
            credentials.add(value)
            if key == "authorization" and value.lower().startswith("bearer "):
                credentials.add(value[7:])
        elif key not in {"user-agent", "accept", "accept-encoding"}:
            raise AcquisitionRejected('Unapproved request header. Set retrieval headers to User-Agent, Accept or Accept-Encoding, plus only the approved credential header for its official provider.', "disallowed_credentials")
    if "" in credentials:
        raise AcquisitionRejected('Credential must be nonempty. Set census_api_key, estat_app_id or the approved provider credential header to a nonempty credential string; for an Authorization Bearer header, supply a nonempty token.', "disallowed_credentials")
    credentials |= {encoded for value in credentials for encoded in
                    (quote(value, safe=""), urlencode({"value": value}).partition("=")[2])}
    return request_url, credentials


def retain_bytes(directory, name, data):
    digest = hashlib.sha256(data).hexdigest()
    requested_name = Path(name)
    path = directory / f"{requested_name.stem}-{digest}{requested_name.suffix}"
    if not path.exists() or path.read_bytes() != data:
        atomic_write(path, data)
    return str(path.resolve()), digest


def retrieve(url, directory, name, *, census_api_key=None, estat_app_id=None, headers=None,
             retries=2, event_context=None, event_dir=None, edition_match="unconfirmed",
             open_request=None, visibility="public", purpose="source"):
    """Acquire one selected URL; append every attempt and retain successful wire bytes."""
    directory = Path(directory)
    ledger = directory if event_dir is None else Path(event_dir)
    attempts = []
    source_id = "source-" + uuid.uuid4().hex
    requested = safe_record_url(url) if visibility == "public" else "[nonpublic input withheld]"
    normalized = None
    context = {}
    credentials = set()

    def event(attempt, status, error_class=None, **extra):
        row = {**context, "fetch_id": "fetch-" + uuid.uuid4().hex, "source_id": source_id,
               "requested_url": requested, "normalized_url": normalized, "resolved_url": None,
               "status": status, "error_class": error_class, "reason": error_class, "attempt": attempt,
               "method": "GET", "validation_status": "allowed" if normalized else "rejected",
               "retrieved_at": datetime.now(timezone.utc).isoformat(), "raw_sha256": None,
               "body_sha256": None, "edition_match": edition_match, "trust": "data", "purpose": purpose,
               **({"url": normalized} if normalized else {}), **extra}
        append_fetch_event(ledger, row)
        attempts.append(row)
        return row

    try:
        context = fetch_context(event_context)
        if visibility != "public":
            raise AcquisitionRejected('Only confirmed public inputs may be sent externally. For a genuinely public source, use the public visibility setting; for private originals use local corpus --manifest intake and keep visibility private.', "nonpublic_input")
        if type(retries) is not int or not 0 <= retries <= 2:
            raise AcquisitionRejected("Retry budget must be between zero and two", "invalid_context")
        if edition_match not in {"same", "different", "unconfirmed"}:
            raise AcquisitionRejected('Unknown edition match state. Set edition_match to same, different or unconfirmed.', "invalid_context")
        normalized = validate_url(url)
        request_headers = {"User-Agent": "EconomicsResearchSources/1.0 (public research)",
                           "Accept": "*/*", "Accept-Encoding": "gzip, deflate", **(headers or {})}
        request_url, credentials = request_credentials(normalized, census_api_key, estat_app_id, request_headers)
        request = Request(request_url, headers=request_headers)
    except AcquisitionRejected as exc:
        event(0, "error", exc.error_class, http_status=0)
        raise AcquisitionRejected(str(exc), exc.error_class, attempts) from None

    for attempt in range(1, retries + 2):
        final_url = None
        http_status = 0
        raw_digest, body_digest = None, None
        retry_after = None
        temporary = False
        try:
            with (open_request or urlopen)(request, timeout=TIMEOUT) as response:
                reported = response.geturl() if hasattr(response, "geturl") else request_url
                if credentials and reported != request_url:
                    raise AcquisitionRejected('Authenticated response changed its request identity. Use the official provider URL returning the authenticated response under the original request identity; stop and record the failure if the provider changes it.', "disallowed_credentials")
                final_url = normalized if credentials else validate_url(reported)
                http_status = response.status
                response_headers = getattr(response, "headers", {})
                if not 200 <= http_status < 300:
                    raise HTTPError(final_url, http_status, "HTTP error", response_headers, None)
                declared = response_headers.get("Content-Length")
                if declared and (not declared.isdigit() or int(declared) > MAX_BYTES):
                    raise AcquisitionRejected(f'Response exceeds size limit or has invalid length. Use an authorized source URL returning a valid numeric Content-Length of at most {MAX_BYTES} bytes, or a response without Content-Length that meets the size limit.', "size_limit")
                raw = response.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise AcquisitionRejected(f'Response exceeds size limit. Select an authorized source URL whose response is at most {MAX_BYTES} bytes.', "size_limit")
                if declared and len(raw) != int(declared):
                    raise http.client.IncompleteRead(raw, int(declared) - len(raw))
                if any(value.encode() in raw for value in credentials):
                    raise AcquisitionRejected('Response echoed credentials; response was not saved. Stop retrieval from the affected URL; ask the official provider for a response that contains no credential values before retrying. Use the redacted fetch ledger to identify the failed request.', "credential_echo")
                raw_digest = hashlib.sha256(raw).hexdigest()
                encoding = response_headers.get("Content-Encoding", "identity")
                body = decode_response(raw, encoding)
                if any(value.encode() in body for value in credentials):
                    raw_digest = None
                    raise AcquisitionRejected('Response echoed credentials; response was not saved. Stop retrieval from the affected URL; obtain a response from the official provider whose decoded body contains no credential values before retrying.', "credential_echo")
                body_digest = hashlib.sha256(body).hexdigest()
                content_type = response_headers.get("Content-Type")
                last_modified = response_headers.get("Last-Modified")
                etag = response_headers.get("ETag")
            def redact(value):
                for credential in sorted(credentials, key=len, reverse=True):
                    if value:
                        value = value.replace(credential, "[redacted]")
                return value
            # A compressed wire artifact and its decoded document are distinct,
            # and identity responses use one file.
            raw_path, _ = retain_bytes(directory, name, raw)
            body_path = raw_path if raw == body else retain_bytes(directory, name, body)[0]
            row = event(attempt, "ok", resolved_url=final_url, http_status=http_status,
                        raw_sha256=raw_digest, body_sha256=body_digest, raw_path=raw_path,
                        body_path=body_path, content_encoding=redact(encoding))
            return body, {**row, "request_url": url, "retrieval_url": final_url, "attempts": attempts,
                          "bytes": len(raw), "body_bytes": len(body), "content_type": redact(content_type),
                          "last_modified": redact(last_modified), "etag": redact(etag)}
        except HTTPError as exc:
            http_status = exc.code
            error_class = ("access_denied" if exc.code in (401, 403) else "not_found" if exc.code in (404, 410)
                           else "rate_limited" if exc.code == 429 else "server_error" if 500 <= exc.code < 600
                           else "http_error")
            temporary = exc.code in TEMPORARY_HTTP
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            if final_url is None and not credentials:
                try:
                    final_url = validate_url(exc.geturl())
                except ValueError:
                    pass
            exc.close()
        except AcquisitionRejected as exc:
            error_class = exc.error_class
        except AcquisitionError:
            error_class = "disallowed_redirect"
        except (OSError, URLError, http.client.HTTPException, ValueError) as exc:
            error_class, temporary = network_failure(exc)
        delay = retry_delay(retry_after, attempt) if temporary and attempt <= retries else None
        retry = delay is not None and 0 <= delay <= MAX_RETRY_WAIT
        event(attempt, "error", error_class, resolved_url=final_url, http_status=http_status,
              raw_sha256=raw_digest, body_sha256=body_digest, retry_delay=delay if retry else None,
              retry_deferred=bool(temporary and attempt <= retries and not retry))
        if retry:
            time.sleep(delay)
            continue
        raise AcquisitionError(f"HTTP request failed: {error_class}" +
                               (f" (HTTP {http_status})" if http_status else "") +
                               '. Inspect fetch_events.jsonl in --event-dir or --output; for access_denied confirm provider authorization, for not_found verify the original URL, for rate_limited wait for the provider retry interval, and for network/response errors retry when the provider responds correctly. Resolve the recorded acquisition error and rerun the same retrieval command.', attempts) from None


class SourceResponseError(ValueError):
    def __init__(self, message, response):
        super().__init__(message)
        self.response = response


def get_json(url, directory, name, *, census_api_key=None, estat_app_id=None):
    credentials = {key: value for key, value in
                   (('census_api_key', census_api_key), ('estat_app_id', estat_app_id)) if value is not None}
    raw, meta = retrieve(url, directory, name, **credentials)
    try:
        return json.loads(raw), meta
    except (ValueError, UnicodeDecodeError):
        raise SourceResponseError('Source returned malformed JSON. Retry the source URL only when its provider returns valid JSON; inspect the saved response metadata and select the correct JSON endpoint.', meta) from None


def record_paths(record, directory, *, relative=False):
    """Resolve retained source files at their record, or encode them for publication."""
    directory = Path(directory).resolve()

    def convert(value, field=None):
        if isinstance(value, list):
            return [convert(item, field) for item in value]
        if not isinstance(value, dict):
            return value
        result = {key: convert(item, 'design_source' if field == 'design_sources' else key)
                  for key, item in value.items()}
        paths = [key for key, digest_key in (('raw_path', 'raw_sha256'),
                 ('csv_path', 'csv_sha256'), ('text_path', 'text_sha256'), ('body_path', 'body_sha256')) if digest_key in value]
        if (field in {'metadata_source', 'bibliography_source', 'ranking_input', 'design_source'}
                or value.get('kind') == 'supplied_connector_response'
                or {'path', 'format', 'pages', 'raw_sha256'} <= value.keys()):
            paths.append('path')
        for key in paths:
            location = value.get(key)
            if isinstance(location, str):
                path = Path(location)
                if relative and path.is_absolute():
                    result[key] = os.path.relpath(path, directory)
                elif not relative and not path.is_absolute():
                    result[key] = str((directory / path).resolve())
        return result

    return convert(record)


def read_record(path, raw=None):
    path = Path(path)
    return record_paths(json.loads(path.read_bytes() if raw is None else raw), path.parent)


def save_record(directory, record):
    path = directory / "source_record.json"
    saved = record_paths(record, path.parent, relative=True)
    atomic_write(path, (json.dumps(saved, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8"))
    return path


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def text_from_markup(text):
    parser = TextExtractor()
    parser.feed(text)
    return " ".join(unescape(" ".join(parser.parts)).split())


def normalize_doi(value):
    if not isinstance(value, str):
        raise ValueError("DOI must be a string")
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value.strip(), flags=re.IGNORECASE)
    if not re.fullmatch(r"10\.\d{4,9}/\S+", doi, flags=re.IGNORECASE):
        raise ValueError('Supply a valid DOI. Set --doi or the metadata.doi to a DOI in 10.<4–9 digit registrant>/<nonempty suffix without spaces> form (a doi: or HTTP(S) doi.org/ or dx.doi.org/ prefix is accepted).')
    return doi.casefold()


def work_identity(work):
    if work.get('doi'):
        return ('doi', normalize_doi(work['doi']))
    if work.get('id'):
        return ('id', str(work['id']))
    authors = work.get('authors')
    if work.get('title') and work.get('year') is not None and isinstance(authors, list) and authors:
        return ('metadata', ' '.join(work['title'].casefold().split()), work['year'],
                json.dumps(authors, ensure_ascii=False, sort_keys=True))
    return None


def crossref_message(payload):
    if not isinstance(payload, dict) or payload.get("status") != "ok" or not isinstance(payload.get("message"), dict):
        raise ValueError('Crossref returned an invalid response. For the Crossref query/DOI request, retry when the provider returns a JSON object with status "ok" and an object-valued message.')
    return payload["message"]


def csl_issued_date(entry):
    """Return the CSL issued date as an ISO string that keeps its year, month or day precision, or None when absent."""
    record = entry.get('issued')
    if record is None:
        return None
    parts = record.get('date-parts') if isinstance(record, dict) else None
    if not parts:
        return None
    if not isinstance(parts, list) or not isinstance(parts[0], list):
        raise ValueError('CSL issued date-parts must be a list of lists')
    values = parts[0]
    if not values or values == [None]:
        return None
    if not 1 <= len(values) <= 3 or any(type(value) is not int for value in values):
        raise ValueError('CSL issued date-parts must be 1 to 3 integers')
    datetime(*(values + [1] * (3 - len(values))))
    return '-'.join(str(value).zfill(4 if i == 0 else 2) for i, value in enumerate(values))


def crossref_work(item, response):
    if (not isinstance(item, dict) or not isinstance(item.get("title"), list)
            or any(not isinstance(title, str) for title in item["title"])
            or (item.get("DOI") is not None and not isinstance(item["DOI"], str))):
        raise ValueError('Crossref returned malformed work metadata. Retry the Crossref query/DOI when the provider returns work metadata as an object with title as a list of strings and DOI as a string or null.')
    date_record = item.get("published", item.get("issued", {}))
    dates = date_record.get("date-parts", [[]]) if isinstance(date_record, dict) else None
    refs, author_records = item.get("reference", []), item.get("author", [])
    if (not isinstance(dates, list) or any(not isinstance(part, list) for part in dates)
            or (dates and dates[0] and (not isinstance(dates[0][0], int) or isinstance(dates[0][0], bool)))
            or not isinstance(refs, list) or any(not isinstance(ref, dict) for ref in refs)
            or not isinstance(author_records, list) or any(not isinstance(a, dict) for a in author_records)):
        raise ValueError('Crossref returned malformed work metadata. Retry the Crossref query/DOI when the work response has date-parts as a list of lists, an integer year when present, and reference/author arrays of objects.')
    abstract = text_from_markup(item["abstract"]) if isinstance(item.get("abstract"), str) else None
    authors = [" ".join(filter(None, [a.get("given"), a.get("family")])) or a.get("name", "") for a in author_records]
    publication_dates = {}
    for name in ('published-online', 'published-print', 'published', 'issued', 'accepted', 'posted'):
        parts = item.get(name, {}).get('date-parts', []) if isinstance(item.get(name, {}), dict) else []
        if parts and parts[0]:
            values = parts[0]
            if (not isinstance(values, list) or not 1 <= len(values) <= 3
                    or any(type(value) is not int for value in values)):
                raise ValueError('Crossref returned invalid publication date parts. Retry the Crossref query/DOI when the publication date-parts contain 1–3 integers specifying a valid calendar year, month and day.')
            datetime(*(values + [1] * (3-len(values))))
            publication_dates[name.replace('-', '_')] = '-'.join(
                str(value).zfill(4 if i == 0 else 2) for i, value in enumerate(values))
    containers = item.get('container-title', [])
    if not isinstance(containers, list) or any(not isinstance(value, str) for value in containers):
        raise ValueError('Crossref returned malformed container titles. Retry the Crossref query/DOI when the returned container-title is an array of strings.')
    work = {"doi": item.get("DOI"), "title": item["title"][0] if item["title"] else None,
            "authors": authors, "year": dates[0][0] if dates and dates[0] else None,
            "author_records": author_records, "type": item.get('type'),
            "container_title": containers[0] if containers else None, "container_titles": containers,
            "publisher": item.get('publisher'), "publication_dates": publication_dates,
            "volume": item.get('volume'), "issue": item.get('issue'), "pages": item.get('page'),
            "issn": item.get('ISSN', []), "version": item.get('version'),
            "metadata_response": response,
            "url": item.get("URL"), "links": item.get("link", []), "relations": item.get("relation", {}),
            "reference_ids": [{k: ref[k] for k in ("DOI", "key", "unstructured") if k in ref}
                              for ref in refs],
            "abstract": abstract,
            "passages": ([{"location": "Crossref metadata abstract", "text": abstract,
                           "source_url": response["retrieval_url"],
                           "raw_sha256": response["raw_sha256"]}] if abstract else [])}
    import research_search
    work['publication_status'] = research_search.publication_details(work)['status']
    work['publication_status_inferred'] = True
    return work


def crossref_page(parameters, directory, filename, *, page_limit=None):
    url = CROSSREF + "?" + urlencode(parameters)
    payload, response = get_json(url, directory, filename)
    try:
        message = crossref_message(payload)
        items, total = message.get("items"), message.get("total-results")
        if not isinstance(items, list) or not isinstance(total, int):
            raise ValueError('Crossref response is missing items or total-results. For the Crossref query request, require message.items as a JSON array and message.total-results as an integer; retry the request after the provider returns these fields.' if page_limit is None
                             else 'invalid Crossref pagination. For the Crossref query request, require message.items as a JSON array and message.total-results as an integer; retry the request after the provider returns these fields.')
        if page_limit is not None and (len(items) > page_limit or total < 0):
            raise ValueError('invalid Crossref pagination. Retry the Crossref query when the response has no more than the requested page limit of items and a nonnegative total-results.')
        works = [crossref_work(item, response) for item in items]
    except ValueError as error:
        raise SourceResponseError(str(error), response) from None
    return works, total, response


def literature_query(query, directory, limit):
    works, total, response = crossref_page({"query.bibliographic": query, "rows": limit}, directory, "crossref.json")
    return {"source": "Crossref", "query": query, "total_results": total,
            "returned": len(works), "limit": limit, "response": response, "works": works}


def literature(query, directory, limit=20):
    if not query.strip() or not 1 <= limit <= 100:
        raise ValueError("Query must be nonempty and limit must be 1–100")
    record = literature_query(query, directory, limit)
    save_record(directory, record)
    return record


def literature_multi(queries, directory, limit=20):
    if not queries or any(not q.strip() for q in queries) or not 1 <= limit <= 100:
        raise ValueError("Queries must be nonempty and limit must be 1–100")
    results, works, identities = [], [], {}
    for index, query in enumerate(queries, 1):
        try:
            result = literature_query(query, directory, limit)
        except (ValueError, RuntimeError, OSError) as error:
            failure = {"query": query, "query_index": index, "status": "error", "error": str(error)}
            if isinstance(error, SourceResponseError):
                failure["response"] = error.response
            results.append(failure)
            continue
        results.append({key: value for key, value in result.items() if key != "works"} | {"query_index": index, "status": "ok"})
        for rank, work in enumerate(result["works"], 1):
            identity = work_identity(work)
            origin = {"query": query, "query_index": index, "rank": rank, "response": result["response"]}
            if identity is not None and identity in identities:
                works[identities[identity]]["origins"].append(origin)
            else:
                if identity is not None:
                    identities[identity] = len(works)
                works.append({**work, "origins": [origin]})
    record = {"source": "Crossref", "queries": results, "limit": limit,
              "status": "ok" if all(r["status"] == "ok" for r in results) else "partial",
              "returned": len(works), "works": works}
    save_record(directory, record)
    return record


def crossref_lookup(doi, directory):
    normalized = normalize_doi(doi)
    payload, response = get_json(CROSSREF + "/" + quote(normalized, safe=""), directory, "crossref-work.json")
    item = crossref_message(payload)
    if normalize_doi(item.get("DOI")) != normalized:
        raise ValueError('Crossref returned a different work. Check --doi against the original publication; rerun work or references with that DOI after Crossref returns the same DOI.')
    return item, response


def work_lookup(doi, directory, references=False):
    item, response = crossref_lookup(doi, directory)
    work = crossref_work(item, response)
    record = {"source": "Crossref", "requested_doi": doi, "response": response, "work": work}
    if references:
        refs = item.get("reference", [])
        record["references"] = [{"rank": rank, "originating_doi": item["DOI"],
                                 "reference": ref, "response": response}
                                for rank, ref in enumerate(refs, 1)]
        record["returned"] = len(refs)
    else:
        record["returned"] = 1
    save_record(directory, record)
    return record


def wb_pages(path, params, directory, prefix, stop=None):
    """Load every declared page unless stop explicitly accepts a prefix."""
    rows, responses, seen = [], [], set()
    page = 1
    expected_total = expected_pages = None
    while True:
        url = WB + path + "?" + urlencode({**params, "format": "json", "per_page": 1000, "page": page})
        payload, meta = get_json(url, directory, f"{prefix}-page-{page}.json")
        if not isinstance(payload, list) or len(payload) != 2 or not isinstance(payload[0], dict):
            raise ValueError('World Bank returned malformed or error response. For the World Bank request, retry indicators or series after the provider returns a two-element JSON array with a pagination object first.')
        head, batch = payload
        try:
            current, pages, total = int(head["page"]), int(head["pages"]), int(head["total"])
        except (KeyError, TypeError, ValueError):
            raise ValueError('World Bank response has invalid pagination. Retry the World Bank indicators/series request after the response supplies integer-convertible page, pages and total fields.') from None
        if (current != page or pages < 0 or total < 0 or (total == 0 and pages > 1)
                or (batch is not None and not isinstance(batch, list))):
            raise ValueError('World Bank response has invalid page contents. Retry the World Bank indicators/series request when each response has the requested page number, nonnegative pages/total and a list or null data batch.')
        if expected_total is None:
            expected_total, expected_pages = total, pages
        if (total, pages) != (expected_total, expected_pages):
            raise ValueError('World Bank pagination changed during retrieval. Retry the same World Bank indicators/series command when all pages report a consistent total and page count.')
        batch = batch or []
        if total and (not batch or pages < page):
            raise ValueError('World Bank returned an empty or unexpected page. Retry the World Bank indicators/series command when every declared nonempty page contains its expected observations.')
        fingerprint = hashlib.sha256(json.dumps(batch, sort_keys=True).encode()).hexdigest()
        if batch and fingerprint in seen:
            raise ValueError('World Bank returned a duplicate page. Retry the World Bank indicators/series command when each returned nonempty page is distinct; use the saved response files to report duplicated pages to the provider.')
        seen.add(fingerprint)
        responses.append(meta)
        rows.extend(batch)
        if len(rows) > total:
            raise ValueError('World Bank returned more records than declared. Retry the World Bank indicators/series command when the returned rows do not exceed the declared total.')
        if page >= pages or total == 0:
            if len(rows) != total:
                raise ValueError('World Bank returned fewer records than declared. Retry the World Bank indicators/series command when the returned rows equal the declared total.')
            return rows, responses, {"total": total, "pages": pages, "pages_retrieved": page, "complete": True}
        if stop and stop(rows):
            return rows, responses, {"total": total, "pages": pages, "pages_retrieved": page, "complete": False}
        page += 1


def indicators(query, directory, limit=None):
    tokens = query.casefold().split()
    if not tokens or (limit is not None and limit < 1):
        raise ValueError("Query must be nonempty and limit positive")
    def matches(row):
        if not isinstance(row, dict):
            raise ValueError('Malformed indicator metadata. Retry indicators --query QUERY --output DIR when the World Bank catalog supplies each indicator row as a JSON object.')
        haystack = " ".join(str(row.get(k) or "") for k in ("id", "name", "sourceNote", "sourceOrganization")).casefold()
        return all(token in haystack for token in tokens)
    rows, responses, paging = wb_pages("/indicator", {}, directory, "indicators", lambda rs: limit is not None and sum(matches(r) for r in rs) >= limit)
    found = [row for row in rows if matches(row)]
    result_complete = paging["complete"] and (limit is None or len(found) <= limit)
    result = found[:limit] if limit is not None else found
    record = {"source": "World Bank indicator catalog", "query": query, "match_fields": ["id", "name", "sourceNote", "sourceOrganization"],
              "limit": limit, "pagination": paging, "results_complete": result_complete,
              "returned": len(result), "responses": responses, "indicators": result}
    save_record(directory, record)
    return record


def series(indicator, countries, start, end, directory):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", indicator) or not countries or any(not re.fullmatch(r"[A-Za-z]{2,3}", c) for c in countries):
        raise ValueError('Supply a valid indicator ID and country codes. Set --indicator to a World Bank indicator ID containing letters, digits, _, . or -, and --countries to one or more 2- or 3-letter country codes.')
    countries = [c.upper() for c in countries]
    if len(set(countries)) != len(countries) or start < 1 or end < start or end > 9999:
        raise ValueError('Country codes must be unique and the year range valid. Set --countries to unique country codes (case-insensitive) and use 1 <= --start <= --end <= 9999.')
    definitions, definition_responses, definition_paging = wb_pages("/indicator/" + quote(indicator, safe=""), {}, directory, "definition")
    if len(definitions) != 1 or definitions[0].get("id", "").upper() != indicator.upper():
        raise ValueError('World Bank did not supplies the requested indicator definition. Run indicators --query QUERY --output DIR to obtain the exact indicator ID; pass it as --indicator when the World Bank returns its single matching definition.')
    rows, responses, paging = wb_pages("/country/" + ";".join(countries) + "/indicator/" + quote(indicator, safe=""),
                                       {"date": f"{start}:{end}"}, directory, "series")
    observations, keys, covered, null_keys = [], set(), set(), []
    requested = set(countries)
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("country"), dict) or not isinstance(row.get("indicator"), dict):
            raise ValueError('Malformed World Bank observation. Retry the series request after the provider supplies each observation as an object with country and indicator objects.')
        country = row.get("countryiso3code") or row["country"].get("id")
        source_country = row["country"].get("id")
        year = str(row.get("date", ""))
        matching = {str(country).upper(), str(source_country).upper()} & requested
        if (not country or len(matching) != 1
                or not re.fullmatch(r"\d{4}", year) or not start <= int(year) <= end
                or row["indicator"].get("id", "").upper() != indicator.upper()):
            raise ValueError('Observation does not match requested country, indicator and period. Check --countries, --indicator, --start and --end against the source and retry series only when each returned observation matches one requested country, the indicator and a four-digit year within the requested range.')
        value = row.get("value")
        if ("value" not in row or isinstance(value, bool)
                or (value is not None and not isinstance(value, (int, float)))
                or (isinstance(value, float) and not math.isfinite(value))):
            raise ValueError("World Bank value must be a finite number or null")
        key = (country, year)
        if key in keys:
            raise ValueError(f'Duplicate country-year observation: {country} {year}. For the series request, require one observation per returned country-year; report duplicate {country} {year} to the provider and retry after correction.')
        keys.add(key)
        requested_key = (next(iter(matching)), int(year))
        if requested_key in covered:
            raise ValueError(f'Duplicate requested country-year observation: {requested_key[0]} {year}. For the series request, require one observation per requested country-year; report duplicate {requested_key[0]} {year} to the provider and retry after correction.')
        covered.add(requested_key)
        if value is None:
            null_keys.append({"country": requested_key[0], "year": requested_key[1]})
        observations.append({"country_code": country, "country_source_id": row["country"].get("id"), "country_name": row["country"].get("value"),
                             "year": int(year), "value": row.get("value"), "unit": row.get("unit"),
                             "obs_status": row.get("obs_status"), "decimal": row.get("decimal")})
    observations.sort(key=lambda r: (r["country_code"], r["year"]))
    csv_path = directory / "series.csv"
    fields = ["country_code", "country_source_id", "country_name", "year", "value", "unit", "obs_status", "decimal"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerows(observations)
    csv_bytes = stream.getvalue().encode("utf-8")
    atomic_write(csv_path, csv_bytes)
    expected = {(country, year) for country in countries for year in range(start, end + 1)}
    missing_keys = [{"country": country, "year": year} for country, year in sorted(expected - covered)]
    definition = definitions[0]
    name = definition.get("name") or ""
    unit_match = re.search(r"\(([^()]*)\)\s*$", name)
    unit = unit_match.group(1) if unit_match else definition.get("unit") or None
    if unit and unit.casefold() == "current us$" and re.search(r"\bper capita\b", name, re.IGNORECASE):
        unit += " per person"
    record = {"source": "World Bank World Development Indicators API", "indicator": indicator, "countries": countries,
              "start": start, "end": end, "grain": "country-year", "indicator_definition": definition,
              "measurement_unit": {"value": unit, "basis": "indicator name and unit field"},
              "definition_pagination": definition_paging, "definition_responses": definition_responses,
              "pagination": paging, "responses": responses, "observations": observations,
              "coverage": {"expected_count": len(expected), "observed_count": len(covered),
                           "complete": not missing_keys, "missing_keys": missing_keys,
                           "null_value_keys": sorted(null_keys, key=lambda k: (k["country"], k["year"]))},
              "missing_values": len(null_keys), "csv_path": str(csv_path.resolve()),
              "csv_sha256": hashlib.sha256(csv_bytes).hexdigest()}
    save_record(directory, record)
    return record


OA_PROVIDERS = {"crossref", "openalex", "publisher", "institution", "repec", "arxiv", "hal"}
VERSION_LABELS = {"vor": "publishedversion", "version-of-record": "publishedversion",
                  "am": "acceptedversion", "accepted-manuscript": "acceptedversion",
                  "submitted-manuscript": "submittedversion"}


def version_label(value):
    if not isinstance(value, str) or not value.strip():
        return None
    label = value.strip().lower()
    if label in {"unknown", "unconfirmed", "unspecified", "none"}:
        return None
    return VERSION_LABELS.get(label, label)


def checked_identity(row):
    """The bibliographic identifier and the edition are independent evidence."""
    return {key: value for key, value in {
        "doi": normalize_doi(row["doi"]) if row.get("doi") else None,
        "edition_id": row.get("edition_id"),
        "record_id": row.get("record_id"),
        "version": version_label(row.get("version")),
        "publication_date": row.get("publication_date"),
    }.items() if value is not None}


def edition_match(target, candidate):
    expected = checked_identity(target)
    try:
        actual = checked_identity(candidate)
    except ValueError:
        return "unconfirmed"
    comparable = expected.keys() & actual.keys()
    if any(expected[key] != actual[key] for key in comparable):
        return "different"
    if "edition_id" in comparable:
        return "same"
    if "record_id" in comparable and ("version" in comparable or
                                        re.search(r"v[1-9][0-9]*$", str(expected["record_id"]))):
        return "same"
    if "doi" in comparable and "version" in comparable:
        return "same"
    return "unconfirmed"


def canonical_repository_url(candidate):
    """Select only the official document URL of an explicitly public record/version."""
    if candidate.get("is_oa") is not True:
        return None
    provider = str(candidate.get("provider", "")).lower()
    record_id = candidate.get("record_id")
    if not isinstance(record_id, str):
        return None
    version = version_label(candidate.get("version"))
    if provider == "arxiv":
        host = "arxiv.org"
        record_id = re.sub(r"^arxiv:", "", record_id, flags=re.I)
        if not re.fullmatch(r"(?:[0-9]{4}\.[0-9]{4,5}|[a-z-]+(?:\.[A-Z]{2})?/[0-9]{7})(?:v[1-9][0-9]*)?", record_id):
            return None
        paths = [f"/abs/{record_id}", f"/pdf/{record_id}", f"/pdf/{record_id}.pdf"]
        prefix, suffix = "/pdf/", ""
    elif provider == "hal":
        host = "hal.science"
        if not re.fullmatch(r"[a-z][a-z0-9-]*-[0-9]{8}(?:v[1-9][0-9]*)?", record_id):
            return None
        paths = [f"/{record_id}", f"/{record_id}/document"]
        prefix, suffix = "/", "/document"
    else:
        return None
    embedded = re.search(r"v[1-9][0-9]*$", record_id)
    explicit = version if version and re.fullmatch(r"v[1-9][0-9]*", version) else None
    if embedded and explicit and embedded.group() != explicit:
        return None
    if not embedded and not explicit:
        return None
    if not embedded:
        record_id += explicit
        paths.extend([f"/abs/{record_id}", f"/pdf/{record_id}", f"/pdf/{record_id}.pdf"] if provider == "arxiv"
                     else [f"/{record_id}", f"/{record_id}/document"])
    if candidate.get("url"):
        parts = urlsplit(validate_url(candidate["url"]))
        approved = parts.hostname == host or (provider == "hal" and parts.hostname.endswith(".hal.science"))
        if not approved or parts.path.rstrip("/") not in paths or parts.query or parts.port not in (None, 443):
            return None
        host = parts.hostname
    return f"https://{host}{prefix}{record_id}{suffix}"


def public_license(entry):
    """Crossref license metadata must explicitly identify a public reuse license."""
    url = entry.get("URL", "")
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(validate_url(url))
        licenses = ("/licenses/by/", "/licenses/by-sa/", "/licenses/by-nc/",
                    "/licenses/by-nc-sa/", "/licenses/by-nd/", "/licenses/by-nc-nd/", "/publicdomain/")
        date_parts = entry.get("start", {}).get("date-parts", [])
        if date_parts:
            year, *rest = date_parts[0]
            if datetime(year, *(rest + [1, 1])[:2], tzinfo=timezone.utc) > datetime.now(timezone.utc):
                return False
        return parts.hostname == "creativecommons.org" and parts.path.startswith(licenses)
    except (ValueError, TypeError, AttributeError, IndexError):
        return False


def discover_oa(target, directory, ledger):
    """Discover public link candidates on the official DOI metadata providers."""
    if not target.get("doi"):
        return [], []
    doi = normalize_doi(target["doi"])
    candidates, lookups = [], []
    for provider, url, headers in (
        ("crossref", CROSSREF + "/" + quote(doi, safe=""), {}),
        ("openalex", "https://api.openalex.org/works/https://doi.org/" + quote(doi, safe="/"),
         {"Authorization": "Bearer " + os.environ["OPENALEX_API_KEY"]} if os.environ.get("OPENALEX_API_KEY") else {}),
    ):
        try:
            raw, response = retrieve(url, directory, provider + "-oa.json", headers=headers,
                                     event_dir=ledger, purpose="index")
            lookups.append({"provider": provider, "response": response})
            payload = json.loads(raw)
            if provider == "crossref":
                work = crossref_message(payload)
                actual_doi = normalize_doi(work["DOI"])
                for link in work.get("link", []):
                    version = version_label(link.get("content-version"))
                    is_oa = bool(version and any(public_license(license) and
                                 version_label(license.get("content-version")) == version
                                 for license in work.get("license", [])))
                    if link.get("URL"):
                        candidates.append({"url": link["URL"], "provider": provider,
                                           "doi": actual_doi, "version": version, "is_oa": is_oa,
                                           "link_kind": "full_text",
                                           "metadata_fetch_id": response["fetch_id"]})
            else:
                actual_doi = normalize_doi(payload["doi"])
                locations = [payload.get("best_oa_location"), *payload.get("locations", [])]
                for location in locations:
                    if not isinstance(location, dict):
                        continue
                    # Prefer explicit full text over the bibliographic page.
                    url = location.get("pdf_url") or location.get("landing_page_url")
                    if url:
                        candidates.append({"url": url, "provider": provider, "doi": actual_doi,
                                           "version": location.get("version"),
                                           "link_kind": "full_text" if location.get("pdf_url") else "landing_page",
                                           "is_oa": location.get("is_oa") is True,
                                           "metadata_fetch_id": response["fetch_id"]})
        except (ValueError, RuntimeError, KeyError, TypeError, AttributeError, IndexError) as exc:
            lookups.append({"provider": provider, "status": "error",
                            "attempts": getattr(exc, "attempts", []),
                            "error_class": "metadata_unavailable",
                            "message": 'metadata_unavailable: For the target DOI in --target, inspect the recorded failed provider lookups and retry public edition discovery after the metadata provider returns verified source metadata.'})
    return candidates, lookups


def candidate_acquisition(candidate, target, directory, context, ledger, *, skip_reason=None):
    """Record alternative metadata, and retrieve only the expressly public same edition."""
    provider = str(candidate.get("provider", "")).lower()
    match = edition_match(target, candidate)
    original_url = candidate.get("url")
    normalized = None
    reason = None
    message = None
    try:
        canonical = canonical_repository_url(candidate)
        if provider in {"arxiv", "hal"} and canonical is None:
            reason = "repository_version_or_link_unconfirmed"
            message = 'repository_version_or_link_unconfirmed: For --alternatives, supply a verified public official repository record with its actual edition/version and confirmed downloadable original URL.'
        url = canonical or original_url
        normalized = validate_url(url)
    except ValueError:
        reason = "invalid_alternative_url"
        message = 'invalid_alternative_url: In --alternatives, set candidate.url to a valid authorized public HTTP(S) original URL.'
    if reason is None and (provider not in OA_PROVIDERS or candidate.get("is_oa") is not True):
        reason = "public_status_unconfirmed"
        message = 'public_status_unconfirmed: For --alternatives, supply candidate metadata from the registered public-source providers with verified public availability; record the actual provider and is_oa=true only after confirming this status.'
    if reason is None and match != "same":
        reason = "edition_" + match
        message = f'edition_{match}: For --alternatives, supply a verified public candidate whose edition matches the DOI/version/edition identity in --target; acquire a distinct edition separately.'
    if reason is None and candidate.get("link_kind") == "landing_page" and not canonical:
        reason = "full_text_link_unconfirmed"
        message = 'full_text_link_unconfirmed: In --alternatives, provide the verified direct public full-text URL for the same edition rather than an unconfirmed landing-page link.'
    reason = reason or skip_reason
    row = {"provider": provider, "url": normalized or safe_record_url(original_url),
           "edition_match": match, "status": "candidate", "trust": "data",
           **{key: candidate[key] for key in ("doi", "edition_id", "record_id", "version",
                                               "metadata_fetch_id", "link_kind") if key in candidate}}
    if reason:
        if message is not None:
            row["message"] = message
        row.update(reason=reason, fetch_id="fetch-" + uuid.uuid4().hex, source_id="source-" + uuid.uuid4().hex)
        append_fetch_event(ledger, {**context, **row, "requested_url": row["url"],
                          "normalized_url": normalized, "resolved_url": None, "status": "candidate",
                          "error_class": reason, "attempt": 0,
                          "retrieved_at": datetime.now(timezone.utc).isoformat(),
                          "raw_sha256": None, "body_sha256": None, "purpose": "source",
                          "method": "GET", "validation_status": "allowed" if normalized else "rejected",
                          **({"url": normalized} if normalized else {"url": None})})
        return row, None
    try:
        raw, response = retrieve(normalized, directory, "download.bin", event_context=context,
                                 event_dir=ledger, edition_match=match)
        row.update(status="ok", response=response)
        return row, raw
    except (ValueError, RuntimeError) as exc:
        row.update(status="error", attempts=getattr(exc, "attempts", []), reason="acquisition_failed",
                   message='acquisition_failed: Acquisition failed for the candidate URL; inspect its attempts in the fetch ledger, resolve the reported acquisition error, or supply a verified public same-edition alternative in --alternatives.')
        return row, None


def fetch(url, directory, extract=False, kind="auto", *, target=None, alternatives=None,
          event_context=None, event_dir=None, visibility="public", extraction_options=None):
    """Acquire an explicit original and, on failure, verified public same-edition alternatives."""
    directory = Path(directory)
    ledger = directory if event_dir is None else Path(event_dir)
    context = fetch_context(event_context)
    target = target or {}
    if not isinstance(target, dict):
        raise ValueError("Target edition requires a JSON object")
    if alternatives is not None and (not isinstance(alternatives, list) or
                                     any(not isinstance(candidate, dict) for candidate in alternatives)):
        raise ValueError("Alternatives require a list of public metadata objects")
    checked_identity(target)
    record = {"source": "explicitly selected URL", "target": target, "alternatives": [],
              "selected_url": safe_record_url(url) if visibility == "public" else "[nonpublic input withheld]",
              "status": "partial", "trust": "data"}
    primary_url = url
    primary_match = "unconfirmed"
    if visibility == "public" and target:
        try:
            canonical = canonical_repository_url({**target, "url": url})
        except ValueError:
            canonical = None
        if canonical:
            primary_url, primary_match = canonical, "same"
    try:
        raw, response = retrieve(primary_url, directory, "download.bin", event_context=context,
                                 event_dir=ledger, visibility=visibility, edition_match=primary_match)
    except (ValueError, RuntimeError) as primary_error:
        primary_attempts = getattr(primary_error, "attempts", [])
        record["primary_attempts"] = primary_attempts
        response = None
        # An independently public edition is an alternative to an unavailable
        # original, never a means of bypassing restrictions on the original URL.
        if (visibility == "public" and target and primary_attempts and
                primary_attempts[-1]["error_class"] not in {
                    "invalid_url", "nonpublic_destination", "disallowed_credentials",
                    "disallowed_redirect", "credential_echo", "nonpublic_input", "invalid_context"}):
            candidates = alternatives
            if candidates is None:
                candidates, record["oa_lookups"] = discover_oa(target, directory, ledger)
            seen = {validate_url(primary_url)}
            for candidate in candidates:
                try:
                    candidate_url = canonical_repository_url(candidate) or validate_url(candidate.get("url"))
                except ValueError:
                    candidate_url = None
                skip = ("not_attempted_after_success" if response is not None else
                        "already_attempted" if candidate_url in seen else None)
                row, body = candidate_acquisition(candidate, target, directory, context, ledger, skip_reason=skip)
                record["alternatives"].append(row)
                if candidate_url and row["status"] in {"ok", "error"}:
                    seen.add(candidate_url)
                if body is not None:
                    raw, response = body, row["response"]
        if response is None:
            save_record(directory, record)
            raise primary_error
    record.update(response=response, status="ok")
    save_record(directory, record)
    if extract:
        import research_search
        document = research_search.extract_source(raw, kind, source_url=response["retrieval_url"],
            content_type=response.get("content_type"), expected_doi=target.get("doi"), options=extraction_options)
        research_search.retain_pages(sys.modules[__name__], directory, document["pages"], document["raw_sha256"])
        document.update(sha256=document["raw_sha256"], source_url=response["retrieval_url"],
                        title=document["metadata"].get("title"), published=document["metadata"].get("citation_publication_date"),
                        author=document["metadata"].get("citation_author"),
                        links=[{"url": loc["url"], "title": page["text"][loc["start"]:loc["end"]],
                                "page": page["page"], "start": loc["start"], "end": loc["end"]}
                               for page in document["pages"] for loc in page["locators"] if loc["kind"] == "link"])
        record.update(document=document, acquisition_status="ok", extraction_status=document["document_validity"])
        if document["document_validity"] not in {"valid", "short"}:
            record["status"] = "partial"
        save_record(directory, record)
    return record


class DiscoveryHTML(HTMLParser):
    """Parse published links and table cells without executing page scripts."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.rows, self.row_numbers = [], [], []
        self.anchor = self.row = self.cell = None
        self.header = self.row_number = None
        self.section = None
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {'script', 'style', 'noscript'}:
            self.hidden += 1
        if tag == 'a' and attrs.get('href'):
            self.anchor = {'href': attrs['href'], 'label': '', 'section': self.section}
        if tag == 'tr':
            self.row = []
            self.row_number = None
        if tag == 'td':
            self.cell = []
        if tag == 'th':
            self.header = []

    def handle_endtag(self, tag):
        if tag in {'script', 'style', 'noscript'} and self.hidden:
            self.hidden -= 1
        if tag == 'a' and self.anchor is not None:
            self.anchor['label'] = ' '.join(self.anchor['label'].split())
            self.links.append(self.anchor)
            self.anchor = None
        if tag == 'td' and self.cell is not None:
            if self.row is not None:
                self.row.append(' '.join(''.join(self.cell).split()))
            self.cell = None
        if tag == 'th' and self.header is not None:
            value = ''.join(self.header).strip()
            if value.isdigit():
                self.row_number = int(value)
            self.header = None
        if tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row_numbers.append(self.row_number)
            self.row = None

    def handle_data(self, data):
        if self.hidden:
            return
        text = data.strip().casefold()
        if text.startswith('economics of crime research'):
            self.section = 'economics_of_crime'
        elif 'literature reviews' in text:
            self.section = 'literature_reviews'
        elif self.anchor is None and (text.endswith(':') or text == 'women in economics'):
            self.section = None
        if self.anchor is not None:
            self.anchor['label'] += data
        if self.cell is not None:
            self.cell.append(data)
        if self.header is not None:
            self.header.append(data)


def supplied_metadata(path):
    raw = path.read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError(f'metadata response exceeds size limit. Supply --sheet-metadata/--file-metadata JSON from the current connector response, with size at most {MAX_BYTES} bytes.')
    record = json.loads(raw)
    if not isinstance(record, dict) or record.get('isError'):
        raise ValueError('metadata must be a successful JSON object response')
    value = record.get('structuredContent', record)
    if not isinstance(value, dict):
        raise ValueError('metadata response has no structured object. Supply --sheet-metadata or --file-metadata containing a successful JSON object whose structuredContent, when present, is an object.')
    return value, {'path': str(path.resolve()), 'sha256': hashlib.sha256(raw).hexdigest(),
                   'kind': 'supplied_connector_response', 'imported_at': datetime.now(timezone.utc).isoformat()}


def doleac(directory, *, as_of=None, sheet_metadata=None, file_metadata=None, older_years=None, theme=None):
    import research_search
    plan = research_search.search_plan(['crime'], as_of, theme)
    responses, failures = [], []
    links = []
    try:
        raw, response = retrieve(DOLEAC_RESOURCES, directory, 'doleac-resources.html')
        responses.append(response)
        page = DiscoveryHTML()
        page.feed(raw.decode('utf-8'))
        for link in page.links:
            if link['section'] not in {'economics_of_crime', 'literature_reviews'}:
                continue
            url = urljoin(response['retrieval_url'], link['href'])
            if urlsplit(url).scheme in {'https', 'http'}:
                links.append({'label': link['label'], 'url': url, 'section': link['section'], 'response': response})
        if not any(link['section'] == 'economics_of_crime' for link in links) or not any(link['section'] == 'literature_reviews' for link in links):
            raise ValueError('Resources page has no current crime-research and literature-review links. Rerun doleac after the official Resources page provides links in both the economics-of-crime and literature-review sections; retain its saved acquisition failure in the record.')
    except (ValueError, RuntimeError, OSError) as error:
        failures.append({'source': DOLEAC_RESOURCES, 'error': str(error)})
    sheet_base = DOLEAC_SHEET
    published_sheets = {re.match(r"https://docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]+", link["url"]).group(0)
        for link in links if link["section"] == "economics_of_crime"
        and re.match(r"https://docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]+", link["url"])}
    if len(published_sheets) == 1:
        sheet_base = published_sheets.pop()
    elif len(published_sheets) > 1:
        raise ValueError('Resources identifies multiple crime spreadsheets; identify the source identity. Verify the one current crime spreadsheet identity from the official Resources page; retry doleac after the source identifies one published crime spreadsheet.')
    if sheet_metadata is not None:
        metadata, response = supplied_metadata(sheet_metadata)
        responses.append(response)
        sheets = metadata.get('sheets')
        if not isinstance(sheets, list):
            raise ValueError('sheet metadata requires sheets[].properties')
        tabs = [{'title': row['properties']['title'], 'sheetId': row['properties']['sheetId']}
                for row in sheets if isinstance(row, dict) and isinstance(row.get('properties'), dict)]
    else:
        raw, response = retrieve(sheet_base + '/htmlview', directory, 'doleac-tabs.html')
        responses.append(response)
        pattern = r'items\.push\(\{name:\s*("(?:\\.|[^"\\])*"),\s*pageUrl:\s*("(?:\\.|[^"\\])*"),\s*gid:\s*"(\d+)"'
        tabs = [{'title': json.loads(name), 'sheetId': int(gid)} for name, _, gid in re.findall(pattern, raw.decode('utf-8'))]
    if (not tabs or any(type(row['sheetId']) is not int or row['sheetId'] < 0 or
            not isinstance(row['title'], str) or not row['title'].strip() for row in tabs)
            or len({row['sheetId'] for row in tabs}) != len(tabs) or len({row['title'] for row in tabs}) != len(tabs)):
        raise ValueError('Doleac metadata must contain distinct actual sheet IDs and titles; supply current connector metadata')
    by_title = {row['title']: row for row in tabs}
    years = sorted((int(title) for title in by_title if re.fullmatch(r'\d{4}', title) and int(title) <= plan['year']), reverse=True)
    if 'Accepted' not in by_title or 'Overview' not in by_title or not years:
        raise ValueError('Doleac metadata must include Accepted, Overview and an existing annual tab')
    selected = ['Accepted', *(str(year) for year in years[:3])]
    for year in older_years or []:
        if str(year) not in by_title:
            raise ValueError(f'requested annual tab is absent: {year}. Set --older-year to a year whose four-digit tab title occurs in the current sheet metadata; absent: {year}.')
        if str(year) not in selected:
            selected.append(str(year))
    selected.append('Overview')
    modified_time = None
    modified_source = None
    if file_metadata is not None:
        metadata, response = supplied_metadata(file_metadata)
        if metadata.get('id') != sheet_base.rsplit('/', 1)[1]:
            raise ValueError(f"Drive file metadata must identify the selected Doleac spreadsheet. Supply --file-metadata from the current Google Drive file record for spreadsheet ID {sheet_base.rsplit('/',1)[1]}; its id must match that spreadsheet.")
        responses.append(response)
        modified_time = metadata.get('modifiedTime', metadata.get('modified_time'))
        if not isinstance(modified_time, str) or not modified_time.strip():
            raise ValueError('file metadata requires the returned modifiedTime/modified_time')
        datetime.fromisoformat(modified_time.replace('Z', '+00:00'))
        modified_source = response
    extracted, works, coverage = [], [], []
    for title in selected:
        tab = by_title[title]
        url = sheet_base + '/htmlview/sheet?' + urlencode({'headers': 'true', 'gid': tab['sheetId']})
        try:
            raw, response = retrieve(url, directory, 'doleac-' + title + '.html')
            responses.append(response)
            page = DiscoveryHTML()
            page.feed(raw.decode('utf-8'))
            rows = [(number, row) for number, row in zip(page.row_numbers, page.rows) if any(row)]
            if any(number is None for number, _ in rows):
                raise ValueError(f'sheet table is missing its original row labels. Retry doleac after the official sheet HTML provides original row labels for all nonempty rows of tab {title}.')
            extracted.append({**tab, 'url': url, 'response': response, 'rows': rows})
            if title == 'Overview':
                header = next((row for _, row in rows if 'Last updated' in row), None)
                if header is None:
                    raise ValueError('Overview has no Last updated coverage column. Retry doleac after the official Overview tab supplies the Last updated column.')
                column = header.index('Last updated')
                for number, row in rows:
                    if len(row) > column and row[0] and row[column] and row[column] != 'Last updated':
                        coverage.append({'venue': row[0], 'coverage_date': row[column], 'row': number,
                                         'column': column+1, 'response': response})
                continue
            header = next((row for _, row in rows if {'Title', 'Authors', 'Journal', 'Link'} <= set(row)), None)
            if header is None:
                raise ValueError(f'annual/Accepted sheet has no Title, Authors, Journal and Link columns. Retry doleac after the official {title} tab supplies the exact Title, Authors, Journal and Link columns.')
            positions = {key: header.index(key) for key in ('Title', 'Authors', 'Journal', 'Link')}
            for number, row in rows:
                if len(row) <= max(positions.values()) or row == header or not row[positions['Title']]:
                    continue
                link = row[positions['Link']]
                doi = None
                if link.startswith(('http://', 'https://')):
                    parts = urlsplit(link)
                    values = [value for key, value in parse_qsl(parts.query) if key in {'id', 'doi'}]
                    if parts.hostname in {'doi.org', 'dx.doi.org'}:
                        values.append(parts.path.lstrip('/'))
                    for value in values:
                        if re.fullmatch(r'10\.\d{4,9}/\S+', value):
                            doi = normalize_doi(value)
                            break
                works.append({'id': f'doleac:{tab["sheetId"]}:row:{number}', 'title': row[positions['Title']],
                              'authors': row[positions['Authors']], 'container_title': row[positions['Journal']],
                              'url': link, 'doi': doi, 'year': int(title) if title.isdigit() else None,
                              'type': 'journal-article', 'publication_status': 'forthcoming' if title == 'Accepted' else 'published',
                              'publication_dates': {'published': title} if title.isdigit() else {},
                              'metadata_response': response, 'metadata_location': {'sheetId': tab['sheetId'], 'row': number},
                              'publication_status_basis': 'Doleac ' + title + ' tab'})
        except (ValueError, RuntimeError, OSError) as error:
            failures.append({'tab': title, 'sheetId': tab['sheetId'], 'error': str(error)})
    if modified_time is None:
        failures.append({'metadata': 'modified_time', 'error': 'supply current Drive file metadata through --file-metadata'})
    record = {'source': 'Jennifer Doleac crime research', 'kind': 'crime_discovery', 'as_of': plan['as_of'],
              'spreadsheet_url': sheet_base + '/edit', 'tabs': tabs, 'selected_tabs': [by_title[name] for name in selected],
              'latest_existing_year': years[0], 'source_modified_time': modified_time, 'modified_time_source': modified_source,
              'coverage': coverage, 'sheet_contents': extracted, 'resources': links, 'responses': responses,
              'works': works, 'returned': len(works), 'supplemental_search_plan': plan,
              'years_after_latest_tab': list(range(years[0]+1, plan['year']+1)),
              'failures': failures, 'status': 'partial' if failures else 'ok'}
    save_record(directory, record)
    return record



INGEST_FORMATS = {'pdf': {'.pdf'}, 'html': {'.html', '.htm'}, 'text': {'.txt', '.md'},
                  'xml': {'.xml'}, 'jats': {'.xml', '.jats'}, 'vtt': {'.vtt'}}
INGEST_OPTIONS = {'id', 'path', 'format', 'version', 'paper_id', 'metadata', 'extraction_options',
                  'source_type', 'acquisition', 'visibility', 'rights', 'source_url', 'expected_sha256', 'subtitle'}


def intake_path(value, root, label, *, base=None):
    """Keep the named path and all components inside the authorized root."""
    if not isinstance(value, (str, Path)) or not str(value) or re.search(r'[\x00-\x1f\x7f\\]', str(value)):
        raise ValueError(f'invalid {label} path. Set the {label} path to a nonempty path string without control characters or backslashes.')
    path = Path(value)
    path = path if path.is_absolute() else (base or Path.cwd()) / path
    if '..' in path.parts:
        raise ValueError(f'{label} path contains parent traversal. Set the {label} path to a location inside the authorized directory with no parent-traversal components.')
    if not path.is_relative_to(root):
        raise ValueError(f'{label} path is outside the authorized directory. Set the {label} path to a location inside {root}.')
    relative = path.relative_to(root)
    for i in range(len(relative.parts) + 1):
        if root.joinpath(*relative.parts[:i]).is_symlink():
            raise ValueError(f'{label} path crosses a symbolic link. Set the {label} path to a real location inside the authorized directory; all path components must be free of symbolic links.')
    return path


def intake_overlap(a, b):
    return a.is_relative_to(b) or b.is_relative_to(a)


def read_intake(path):
    if not path.is_file():
        raise ValueError('input must be a regular file')
    with path.open('rb') as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f'input exceeds source size limit. Supply a regular source file at {path} of at most {MAX_BYTES} bytes.')
    return data


def check_intake_output(directory):
    if directory.exists() and not directory.is_dir():
        raise ValueError('output must be a directory')
    # The existing corpus writer owns source_record.json and content-addressed pages.
    # Do not permit their existing children to redirect reads or writes.
    for item in directory.rglob('*'):
        if item.is_symlink():
            raise ValueError('output contains a symbolic link. Set --output or --archive to an authorized directory containing no symbolic links, including descendants.')
        if not item.is_dir() and not item.is_file():
            raise ValueError('output contains a nonregular file. Set --output or --archive to an authorized directory containing only regular files and directories.')
    for name in ('pages', 'originals'):
        if (directory / name).exists() and not (directory / name).is_dir():
            raise ValueError('output storage location must be a directory. In --output/--archive, use directories for pages and originals; choose a fresh authorized directory if these names are already files.')


def intake_string(row, key):
    value = row.get(key)
    if (not isinstance(value, str) or not value.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ValueError(f'{key} must be a nonempty string without control characters')
    return value


def subtitle_language(value):
    if (not isinstance(value, str) or not re.fullmatch(r'[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*', value)
            or value.lower() in {'all', 'und'}):
        raise ValueError('subtitle language must be a specific language tag. Set subtitle original_language, requested_language or language to a specific language tag, e.g. en or ja-JP (not all or und).')
    return value


def select_subtitle(subtitle, path=None):
    """Choose a supplied track; do not request captions or media from the web."""
    if not isinstance(subtitle, dict):
        raise ValueError('VTT requires subtitle metadata. For manifest documents[].format="vtt", supply subtitle as a JSON object containing original_language and video_url, plus language, track_type and subtitle_version with documents[].path, or a tracks array.')
    original = subtitle_language(subtitle.get('original_language'))
    requested = subtitle_language(subtitle['requested_language']) if 'requested_language' in subtitle else None
    common = {'original_language': original, 'video_url': validate_url(subtitle.get('video_url'))}
    if requested:
        common['requested_language'] = requested
    if 'tracks' in subtitle:
        if path is not None or set(subtitle) - {'original_language', 'requested_language', 'video_url', 'tracks'}:
            raise ValueError('specify either one subtitle path or a track list. Use either documents[].path with single-track subtitle metadata, or subtitle.tracks with no documents[].path and only original_language, requested_language, video_url and tracks in subtitle.')
        tracks = subtitle['tracks']
        if not isinstance(tracks, list) or not tracks:
            raise ValueError('no subtitle tracks supplied. Set subtitle.tracks to a nonempty JSON array of track objects.')
    else:
        if set(subtitle) - {'original_language', 'requested_language', 'video_url', 'language',
                            'track_type', 'subtitle_version', 'selection_reason'}:
            raise ValueError('unknown subtitle metadata. For single-track subtitle, use only original_language, requested_language, video_url, language, track_type, subtitle_version and selection_reason.')
        tracks = [{'path': path, **{key: subtitle.get(key) for key in ('language', 'track_type', 'subtitle_version')}}]
    ranked = []
    for i, track in enumerate(tracks):
        if not isinstance(track, dict) or set(track) != {'path', 'language', 'track_type', 'subtitle_version'}:
            raise ValueError('subtitle track requires path, language, track_type and subtitle_version')
        lang = subtitle_language(track['language'])
        kind = track['track_type']
        if kind not in ('manual', 'auto', 'translated'):
            raise ValueError('unknown subtitle track type. Set subtitle.track_type (or subtitle.tracks[].track_type) to manual, auto or translated.')
        path = intake_string(track, 'path')
        version = intake_string(track, 'subtitle_version')
        same_language = lang.lower().split('-')[0] == original.lower().split('-')[0]
        if kind != 'translated' and not same_language:
            raise ValueError('non-original subtitle must be identified as translated')
        if requested and lang.lower() != requested.lower():
            continue
        priority = (0 if lang.lower() == original.lower() else 1 if same_language else 2,
                    {'manual': 0, 'auto': 1, 'translated': 2}[kind], i)
        ranked.append((priority, path, {'language': lang, 'track_type': kind, 'subtitle_version': version}))
    if not ranked:
        raise ValueError('requested subtitle language is unavailable. Set subtitle.requested_language to the language tag (case-insensitive) of an available supplied track or provide a matching authorized local subtitle track.')
    _, selected, fields = min(ranked)
    reason = ('requested_language' if requested else 'original_manual' if fields['track_type'] == 'manual'
              else 'original_auto' if fields['track_type'] == 'auto' else 'translated_fallback')
    if 'tracks' not in subtitle and 'selection_reason' in subtitle:
        reason = intake_string(subtitle, 'selection_reason')
    return selected, {**common, **fields, 'selection_reason': reason}


def intake_document(row, inbox, search, as_of=None):
    if not isinstance(row, dict) or set(row) - INGEST_OPTIONS:
        raise ValueError('invalid manifest document fields. In --manifest documents[], supply a JSON object using only id, path, format, version, paper_id, metadata, extraction_options, source_type, acquisition, visibility, rights, source_url, expected_sha256 and subtitle.')
    fields = {name: intake_string(row, name) for name in
              ('id', 'format', 'version', 'source_type', 'acquisition', 'visibility', 'rights')}
    if fields['id'] in ('.', '..') or re.search(r'[/\\]', fields['id']):
        raise ValueError('document ID cannot be a path. Set manifest documents[].id to a nonempty identifier without / or backslash, distinct from "." and "..".')
    kind = fields['format']
    if kind not in INGEST_FORMATS:
        raise ValueError('unknown local source format. Set manifest documents[].format to pdf, html, text, xml, jats or vtt.')
    if fields['acquisition'] not in ('owned', 'browser', 'provider') or fields['visibility'] not in ('public', 'private'):
        raise ValueError('invalid acquisition or visibility. Set manifest documents[].acquisition to owned, browser or provider and visibility to public or private according to the actual source.')
    source_url = validate_url(row.get('source_url'))
    metadata = row.get('metadata', {})
    if (not isinstance(metadata, dict) or {'ingest', 'subtitle'} & metadata.keys()
            or ('url' in metadata and validate_url(metadata['url']) != source_url)):
        raise ValueError('conflicting or invalid source metadata. Set documents[].metadata to a JSON object without ingest or subtitle; if metadata.url is present, it must equal source_url after URL normalization.')
    json.dumps(metadata, allow_nan=False)
    if 'doi' in metadata:
        normalize_doi(intake_string(metadata, 'doi'))
    if ('version' in metadata and metadata['version'] != fields['version']
            or metadata.get('content_type') is not None and not isinstance(metadata['content_type'], str)):
        raise ValueError('conflicting version or invalid content type. Set documents[].metadata.version to the same value as documents[].version when present; metadata.content_type must be a string or null.')
    search.publication_details(metadata, as_of)
    path_value = row.get('path')
    subtitle = None
    if kind == 'vtt':
        path_value, subtitle = select_subtitle(row.get('subtitle'), path_value)
    elif 'subtitle' in row:
        raise ValueError('subtitle metadata requires the VTT format')
    path = intake_path(path_value, inbox, 'document', base=inbox)
    if path.suffix.lower() not in INGEST_FORMATS[kind]:
        raise ValueError('source extension does not match the declared format. Match documents[].path extension to documents[].format: pdf=.pdf; html=.html/.htm; text=.txt/.md; xml=.xml; jats=.xml/.jats; vtt=.vtt.')
    raw = read_intake(path)
    digest = hashlib.sha256(raw).hexdigest()
    if 'expected_sha256' in row and row['expected_sha256'] != digest:
        raise ValueError('original hash differs from expected_sha256. Supply the original file at documents[].path whose SHA-256 matches expected_sha256; if recording a different actual edition, identify it as a new document and record its verified hash.')
    fields['source_url'] = source_url
    ingest = {k: fields[k] for k in ('source_type', 'acquisition', 'visibility', 'rights', 'source_url')}
    ingest['input_name'] = path.name
    if 'paper_id' in row:
        ingest['paper_identity_explicit'] = True
    doc = {k: fields[k] for k in ('id', 'format', 'version')}
    doc.update(path=str(path), metadata={**metadata, 'url': source_url, 'ingest': ingest})
    if 'paper_id' in row:
        doc['paper_id'] = intake_string(row, 'paper_id')
    elif 'doi' in metadata:
        doc['paper_id'] = normalize_doi(intake_string(metadata, 'doi'))
        ingest['paper_identity_explicit'] = True
    if subtitle:
        doc['metadata']['subtitle'] = subtitle
    if 'extraction_options' in row:
        search.extraction_options(row['extraction_options'])
        doc['extraction_options'] = row['extraction_options']
    return doc, raw, digest


def check_intake_copy(path, raw, label):
    if path.is_symlink() or (path.exists() and (not path.is_file() or read_intake(path) != raw)):
        raise ValueError(f'{label} name or content hash collision. For {label}, choose an authorized --output/--archive with no conflicting file at {path}; an existing destination is accepted only when it is a regular file with identical bytes.')


def reuse_source_path(value, record_path, root):
    if not isinstance(value, str) or re.search(r'[\x00-\x1f\x7f\\]', value):
        raise ValueError("invalid reuse source path. Use a valid string path in the --reuse record's document path or page text_path field, without control characters or backslashes.")
    path = record_path.parent / value
    if not path.is_relative_to(root):
        raise ValueError('reuse source path is outside the authorized directory. Use source paths in the --reuse record that resolve inside --research-root.')
    current = root
    for part in path.relative_to(root).parts:
        if part == '..':
            current = current.parent
        else:
            current = current / part
        if not current.is_relative_to(root) or current.is_symlink():
            raise ValueError('reuse source path crosses the root or a symbolic link. Use source paths in the --reuse record that remain inside --research-root and whose components are not symbolic links.')
    return current


def reusable_intake_documents(search, record_path, root, *, output, archive):
    """Check every original and extracted-page path before the corpus may open it."""
    if not record_path.is_file():
        raise ValueError('reuse record must be a regular file')
    # A corpus record contains many derived bodies; the per-original limit does
    # not limit their aggregate.
    raw = record_path.read_bytes()
    stored = json.loads(raw)
    if not isinstance(stored, dict) or stored.get('kind') != 'local_corpus' or not isinstance(stored.get('documents'), list):
        raise ValueError('reuse requires an existing corpus source record. Set --reuse to the existing source_record.json with kind="local_corpus" and a documents array.')
    if any(not isinstance(row, dict) or not {'id', 'format', 'path', 'raw_sha256', 'pages'} <= row.keys()
           or not isinstance(row['pages'], list) for row in stored['documents']):
        raise ValueError('invalid reuse document record. Supply a --reuse source_record.json whose documents[] objects contain id, format, path, raw_sha256 and a pages array.')
    def check_paths(value):
        if isinstance(value, list):
            for item in value:
                check_paths(item)
        elif isinstance(value, dict):
            for key, item in value.items():
                if (key == 'path' and {'id', 'format', 'raw_sha256'} <= value.keys()
                        or key == 'text_path' and 'text_sha256' in value) and item is not None:
                    # Stored paths may contain relative parent components. Inspect each
                    # component before stepping through it, never after resolving links.
                    resolved = reuse_source_path(item, record_path, root)
                    if (resolved in (output / 'source_record.json', output / 'ingest_receipts.json')
                            or archive is not None and resolved.is_relative_to(archive)):
                        raise ValueError('reuse source overlaps writable intake storage. Choose --output and --archive so no reused source path overlaps source_record.json, ingest_receipts.json or the archive directory.')
                    if resolved.exists() and not resolved.is_file():
                        raise ValueError('reuse source must be a regular file')
                elif isinstance(item, (dict, list)):
                    check_paths(item)
    check_paths(stored['documents'])
    record, _ = search.verified_corpus_record(record_path, hashlib.sha256(raw).hexdigest())
    for document in record['documents']:
        if document.get('path') is not None:
            original = intake_path(document['path'], root, 'reuse original')
            if hashlib.sha256(read_intake(original)).hexdigest() != document['raw_sha256']:
                raise ValueError("reuse original source hash changed. Restore the unchanged original at the --reuse record's document.path with the recorded raw_sha256; for a new edition, ingest a new document with its own identity.")
    return record


def intake_identity_compatible(new, old):
    a, b = new['metadata'], old.get('metadata', {})
    left, right = a['ingest'], b.get('ingest', {})
    if (new['format'] != old['format'] or a.get('subtitle') and any(
            a['subtitle'].get(k) != b.get('subtitle', {}).get(k)
            for k in ('original_language', 'language', 'track_type', 'video_url', 'subtitle_version'))
            or any(k in right and left[k] != right[k] for k in ('source_type', 'visibility'))):
        return False
    if a.get('doi') and b.get('doi') and normalize_doi(a['doi']) != normalize_doi(b['doi']):
        return False
    if 'paper_id' in new and (right.get('paper_identity_explicit') or b.get('doi')
                              or old.get('paper_id') not in (None, old['id'])):
        return new['paper_id'] == old.get('paper_id')
    return True


def ingest_corpus(owner, search, *, manifest, research_root, inbox, output, reuse=None, archive=None,
                  query=None, limit=None, as_of=None):
    """Convert a bounded local manifest into the existing corpus, never moving inputs."""
    root = Path(research_root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError('research root must be a directory')
    inbox = intake_path(inbox, root, 'inbox')
    output = intake_path(output, root, 'output')
    manifest = intake_path(manifest, root, 'manifest')
    archive = intake_path(archive, root, 'archive') if archive is not None else None
    reuse = intake_path(reuse, root, 'reuse record') if reuse is not None else None
    if not inbox.is_dir() or intake_overlap(inbox, output) or manifest.is_relative_to(output):
        raise ValueError('inbox and output must be distinct non-overlapping directories')
    if archive is not None and (intake_overlap(archive, inbox) or intake_overlap(archive, output)
                                or manifest.is_relative_to(archive) or reuse and reuse.is_relative_to(archive)):
        raise ValueError('archive must not overlap the input, output or reuse record. Set --archive to a separate authorized directory disjoint from --inbox and --output and containing neither --manifest nor --reuse.')
    check_intake_output(output)
    for name in ('source_record.json', 'ingest_receipts.json'):
        if (output / name).exists() and not (output / name).is_file():
            raise ValueError('corpus record and intake receipt destinations must be regular files')
    if archive:
        check_intake_output(archive)
    if (output / 'source_record.json').exists() and reuse != output / 'source_record.json':
        raise ValueError('existing output corpus requires explicit --reuse of its record')
    manifest_raw = read_intake(manifest)
    spec = json.loads(manifest_raw)
    if not isinstance(spec, dict) or set(spec) - {'query', 'limit', 'documents'} or 'documents' not in spec:
        raise ValueError('manifest requires documents, query and optional limit')
    rows = spec['documents']
    if isinstance(rows, dict):
        rows = [rows]
    query = spec.get('query') if query is None else query
    limit = spec.get('limit', 20) if limit is None else limit
    if (not isinstance(rows, list) or not 1 <= len(rows) <= 500 or not isinstance(query, str)
            or not query.strip() or type(limit) is not int or not 1 <= limit <= 1000):
        raise ValueError('manifest requires query, 1..500 documents and limit 1..1000')
    prior = (reusable_intake_documents(search, reuse, root, output=output, archive=archive)
             if reuse is not None else {'documents': []})
    docs = [{k: old[k] for k in ('id', 'path', 'format')} for old in prior['documents']]
    known = {doc['id']: doc for doc in prior['documents']}
    receipts = []
    aliases = {}
    for row in rows:
        ident = row.get('id') if isinstance(row, dict) else None
        receipt = {'document_id': ident if isinstance(ident, str) else None}
        try:
            doc, raw, digest = intake_document(row, inbox, search, as_of)
            receipt.update(raw_sha256=digest, **doc['metadata']['ingest'], version=doc['version'])
            old_id = known.get(doc['id']) or aliases.get(doc['id'])
            if old_id and (old_id['raw_sha256'] != digest or old_id.get('version') != doc['version']):
                raise ValueError('document ID collision: different original or edition. Set --manifest documents[].id to a new unique ID for a different original or version; a reused ID must match both recorded hash and version.')
            matching = [old for old in known.values() if old.get('raw_sha256') == digest]
            for old in matching:
                if read_intake(Path(old['path'])) != raw:
                    raise ValueError('original hash collision: different bytes. Use an unchanged verified original from the --reuse corpus and a separate unique document record for new bytes; investigate the conflicting bytes before any intake.')
                if not intake_identity_compatible(doc, old):
                    raise ValueError('original hash has conflicting source identity. For identical original bytes, reconcile documents[].format, metadata.subtitle, source_type, visibility, DOI and explicit paper_id with the existing corpus edition using verified metadata.')
            duplicate = old_id or next((old for old in matching if old.get('version') == doc['version']), None)
            if old_id and not duplicate:
                raise ValueError('document ID collides with a different source. Set documents[].id to the existing ID for the same source and edition or assign a fresh ID to a different source.')
            source = Path(doc['path'])
            target = output / 'originals' / (digest + source.suffix.lower())
            dest = archive / source.name if archive else None
            if dest is not None:
                check_intake_copy(dest, raw, 'archive')
            if duplicate is None:
                if len(docs) >= 500:
                    raise ValueError('corpus document limit exceeded. Use a separate authorized corpus --output or reduce the submitted manifest batch so the resulting corpus has at most 500 documents.')
                check_intake_copy(target, raw, 'original')
                if not target.exists():
                    atomic_write(target, raw)
            if dest is not None:
                if not dest.exists():
                    atomic_write(dest, raw)
                receipt['archive_path'] = str(dest)
            if duplicate is None:
                doc['path'] = str(target)
                docs.append(doc)
                known[doc['id']] = {**doc, 'raw_sha256': digest}
                receipt.update(status='imported', raw_path=str(target))
            else:
                aliases[doc['id']] = duplicate
                receipt.update(status='duplicate', existing_document_id=duplicate['id'], raw_path=duplicate['path'])
        except (ValueError, OSError, RuntimeError, TypeError) as exc:
            receipt.update(status='rejected', reason=str(exc))
        receipts.append(receipt)
    intake = {'manifest_sha256': hashlib.sha256(manifest_raw).hexdigest(), 'receipts': receipts,
              'status': 'partial' if any(r['status'] == 'rejected' for r in receipts) else 'ok'}
    if docs and any(r['status'] != 'rejected' for r in receipts):
        try:
            result = search.corpus(owner, {'documents': docs, 'query': query, 'limit': limit},
                                   output, reuse, as_of=as_of)
        except (ValueError, OSError, RuntimeError, TypeError, KeyError) as exc:
            # The existing corpus validates annotations and extraction identity as a
            # whole. Do not claim a committed document when that operation failed.
            for receipt in receipts:
                if receipt['status'] != 'rejected':
                    receipt.update(status='rejected', reason=f'corpus import failed: {exc}. Inspect the specific rejected documents in ingest_receipts.json, correct the listed --manifest input fields or --reuse record, and rerun the corpus command.')
            intake['status'] = 'partial'
            result = {'status': 'partial', 'returned': 0}
        else:
            indexed = {doc['id']: doc for doc in result['documents']}
            for receipt in receipts:
                if receipt['status'] != 'rejected':
                    doc = indexed[receipt.get('existing_document_id', receipt['document_id'])]
                    receipt.update(body_status=doc['body_status'], document_validity=doc['document_validity'])
            result['ingest'] = intake
            result['status'] = intake['status']
            save_record(output, result)
    else:
        result = {'status': 'partial', 'returned': 0}
    saved_intake = record_paths(intake, output, relative=True)
    atomic_write(output / 'ingest_receipts.json',
                 (json.dumps(saved_intake, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8'))
    return result


def project_literature_search(record, events, fetches):
    """One ledger projection for appendix, ranked candidates and handoff.

    Hits count response rows; subsequent counts use distinct candidate editions
    within each medium/language. A failed attempt can precede a successful one.
    """
    import landscape
    import research_search as search
    docs = {doc['id']: doc for doc in record['documents']}

    def label(*values, default='unspecified'):
        return next((v for v in values if isinstance(v, str) and v.strip()), default)

    doc_rows = {}
    for ident, doc in docs.items():
        metadata = doc.get('metadata', {})
        if doc.get('raw_sha256'):
            search._verify_original(doc)
        readings = search.verified_readings(doc)
        selection = doc.get('research_selection') or {}
        doc_rows[ident] = {'document_id': ident, 'study_id': doc.get('paper_id', ident),
                           'edition_id': metadata.get('edition_id') or ident, 'version': doc.get('version'),
                           'doi': normalize_doi(metadata['doi']) if metadata.get('doi') else None,
                           'edition_explicit': bool(metadata.get('edition_id')),
                           'raw_sha256': doc.get('raw_sha256'), 'title': metadata.get('title') or ident,
                           'url': metadata.get('retrieval_url') or metadata.get('url'),
                           'medium': label(metadata.get('venue_id'), metadata.get('journal'), metadata.get('container_title')),
                           'language': label(metadata.get('language'), default='und'), 'body_status': doc['body_status'],
                           'fetched': bool(doc.get('raw_sha256')), 'read': bool(readings),
                           'reading_observations': readings, 'selection': selection.get('status', 'pending'),
                           'selection_reason': selection.get('reason'), 'adopted': bool(readings) and selection.get('status') == 'adopted'}
    events = landscape.validate_search_events(events, lineage=True)
    fetches = list(search._report_index(fetches, 'fetch_id').values())
    for fetch in fetches:
        search._report_text(fetch, 'status')
        for key in ('event_id', 'edition_id', 'study_id', 'candidate_id', 'source_id'):
            if fetch.get(key) is not None:
                search._report_text(fetch, key)
        for key in ('raw_sha256', 'body_sha256'):
            if fetch.get(key) is not None and (not isinstance(fetch[key], str) or not re.fullmatch(r'[0-9a-f]{64}', fetch[key])):
                raise ValueError(f'fetch {key} must be a SHA-256 digest')
    event_ids = {e['event_id'] for e in events}
    linked = [f for f in fetches if f.get('event_id') in event_ids]
    unlinked = [f for f in fetches if f.get('event_id') not in event_ids]
    projection = landscape.project_search_events(events, fetches=linked)
    aliases = {(r['task_id'], r['study_id'], r['edition_id']): (r['resolved_study_id'], r['resolved_edition_id'])
               for r in projection['identity_aliases']}
    histories = {(r['event_id'], r['hit_index']): r for r in projection['histories']}

    def failed(attempt):
        return attempt['status'] in ('error', 'failed', 'failure', 'unavailable', 'unreachable', 'network_error') or (
            type(attempt.get('http_status')) is int and (attempt['http_status'] == 0 or attempt['http_status'] >= 400))

    def source_attempts(attempts):
        return [a for a in attempts if a.get('purpose', 'source') == 'source' and a.get('edition_match') != 'different']

    def doc_match(study, edition, attempts):
        matches = [row for row in doc_rows.values() if edition and edition in (row['edition_id'], row['document_id'])
                   and (not study or row['study_id'] == study)]
        if not matches and edition and edition.startswith('doi:'):
            # L2's default provisional DOI identity and L3/L5's default paper_id
            # refer to the same identifier, but a DOI shared by two stored
            # versions cannot select an edition merely by study membership.
            doi = edition.removeprefix('doi:')
            matching_doi = [row for row in doc_rows.values() if row['doi'] == doi and (not study or row['study_id'] == study)]
            if len(matching_doi) == 1 and not matching_doi[0]['edition_explicit']:
                matches = matching_doi
        # A byte match may resolve a candidate without an edition ID, but must
        # not replace a known edition by another edition of the same study.
        if not matches:
            hashes = {a.get('body_sha256') or a.get('raw_sha256') for a in source_attempts(attempts)
                      if a['status'] == 'ok'} - {None}
            matches = [row for row in doc_rows.values() if row['raw_sha256'] in hashes
                       and (not study or row['study_id'] == study) and (not edition or row['edition_id'] == edition)]
        if len(matches) > 1:
            raise ValueError("ambiguous corpus edition in report. In the report's --record and search/fetch ledgers, use distinct verified document/edition IDs with matching study IDs and hashes so each candidate resolves to at most one corpus edition.")
        return matches[0] if matches else None

    def candidate(study, edition, candidate_id, attempts, *, medium, language, hit, identity, **fields):
        doc = doc_match(study, edition, attempts)
        original = source_attempts(attempts)
        fetched = any(a['status'] == 'ok' for a in original) or bool(doc and doc['fetched'])
        read = bool(doc and doc['read'])
        adopted = bool(doc and doc['adopted'])
        failed_fetch = any(failed(a) for a in original)
        excluded = fields.pop('excluded_reason', None) or (doc['selection_reason'] if doc and doc['selection'] == 'excluded' else None)
        if doc:
            identity = ['edition', doc['study_id'], doc['edition_id']]
        return {'identity': identity, 'study_id': study or (doc['study_id'] if doc else None),
                'edition_id': edition or (doc['edition_id'] if doc else None), 'candidate_id': candidate_id,
                'document_id': doc['document_id'] if doc else None, 'version': doc['version'] if doc else None,
                'raw_sha256': doc['raw_sha256'] if doc else None, 'medium': medium, 'language': language,
                'body_status': doc['body_status'] if doc else 'unknown',
                'hit': hit, 'fetched': fetched, 'read': read, 'adopted': adopted, 'failed': failed_fetch,
                'index_fetched': any(a['status'] == 'ok' and a.get('purpose') == 'index' for a in attempts),
                'selection': doc['selection'] if doc else 'pending', 'selection_reason': doc['selection_reason'] if doc else None,
                'excluded_reason': excluded, 'state': 'adopted' if adopted else 'read' if read else 'fetched' if fetched else
                    'failed' if failed_fetch else 'not_fetched', 'attempts': attempts, **fields}

    candidates = []
    for event in events:
        for i, hit in enumerate(event['hits']):
            study, edition = hit.get('study_id'), hit.get('edition_id')
            study, edition = aliases.get((event['task_id'], study, edition), (study, edition))
            history = histories[event['event_id'], i]
            ident = ['edition', study, edition] if edition else ['candidate', hit['candidate_id']] if hit.get('candidate_id') else ['hit', event['event_id'], i]
            candidates.append(candidate(study, edition, hit.get('candidate_id'), history['attempts'],
                medium=label(hit.get('venue_id'), hit.get('medium'), hit.get('journal'), hit.get('container_title'), event.get('provider'), event['route_id']),
                language=label(hit.get('language'), event['language'], default='und'), hit=True, identity=ident,
                event_id=event['event_id'], hit_index=i, issue_id=event['issue_id'], title=hit.get('title'), url=hit.get('url'),
                excluded_reason=hit.get('excluded_reason'), search_hit=hit))
    # Retain every unmatched fetch, including search-external intake. Index
    # lookups are reported as attempts but do not imply full-text acquisition.
    outstanding = [*projection['unmatched_fetches'], *unlinked]
    groups = {}
    for row in outstanding:
        study, edition = row.get('study_id'), row.get('edition_id')
        ident = ('edition', study, edition) if edition else ('candidate', row['candidate_id']) if row.get('candidate_id') else ('fetch', row.get('source_id') or row['fetch_id'])
        groups.setdefault(ident, []).append(row)
    for ident, attempts in groups.items():
        last = attempts[-1]
        doc = doc_match(last.get('study_id'), last.get('edition_id'), attempts)
        candidates.append(candidate(last.get('study_id'), last.get('edition_id'), last.get('candidate_id'), attempts,
            medium=label(last.get('venue_id'), doc['medium'] if doc else last.get('provider'), default='search-external'),
            language=label(last.get('language'), doc['language'] if doc else None, default='und'), hit=False, identity=list(ident),
            event_id=last.get('event_id'), hit_index=None, issue_id=last.get('issue_id'), title=doc['title'] if doc else None,
            url=last.get('resolved_url') or last.get('url')))
    matched = {row['document_id'] for row in candidates}
    for doc in doc_rows.values():
        if doc['document_id'] not in matched:
            candidates.append(candidate(doc['study_id'], doc['edition_id'], None, [], medium=doc['medium'],
                language=doc['language'], hit=False, identity=['edition', doc['study_id'], doc['edition_id']],
                event_id=None, hit_index=None, issue_id=None, title=doc['title'], url=doc['url']))
    # A later successful attempt affects the same edition in every matching
    # hit. Preserve per-hit history and indicate the edition-wide state.
    overall = {}
    for row in candidates:
        key = tuple(row['identity'])
        flags = overall.setdefault(key, set())
        flags.update(flag for flag in ('fetched', 'read', 'adopted', 'failed', 'index_fetched') if row[flag])
    groups = {}
    for row in candidates:
        key = tuple(row['identity'])
        row['edition_status'] = sorted(overall[key])
        groups.setdefault((row['medium'], row['language']), []).append(row)
    counts = []
    for (medium, language), rows in sorted(groups.items()):
        group_flags = {}
        for row in rows:
            group_flags.setdefault(tuple(row['identity']), set()).update(
                flag for flag in ('fetched', 'read', 'adopted', 'failed', 'index_fetched') if row[flag])
        identities = set(group_flags)
        counts.append({'medium': medium, 'language': language, 'hit': sum(r['hit'] for r in rows),
                       'unique_studies': len({r['study_id'] for r in rows if r['study_id']}),
                       'unknown_study_candidates': len({tuple(r['identity']) for r in rows if not r['study_id']}),
                       'candidates': len(identities),
                       **{flag: sum(flag in group_flags[key] for key in identities) for flag in ('fetched', 'read', 'adopted', 'failed', 'index_fetched')},
                       'not_fetched': sum('fetched' not in group_flags[key] for key in identities)})
    ranking = []
    for i, row in enumerate((record.get('search_priority') or {}).get('ranked_studies', record.get('ranked_documents', [])), 1):
        doc = doc_rows.get(row.get('document_id'), {})
        ranking.append({'rank': i, 'paper_id': doc.get('study_id'), 'title': doc.get('title'),
                        'version': doc.get('version'), **row})
    return {'queries': [{**{k: e.get(k) for k in ('event_id', 'task_id', 'issue_id', 'hypothesis_id', 'route_id', 'provider',
                                                 'round', 'query', 'actor', 'time', 'language', 'status', 'error', 'response_hash',
                                                 'response_path', 'responses', 'derived_from')},
                         'hit_count': len(e['hits']), 'candidate_ids': [r.get('candidate_id') or r.get('edition_id') or f"{e['event_id']}:{i}"
                                                                         for i, r in enumerate(e['hits'])]}
                        for e in events],
            'candidates': candidates, 'fetches': fetches, 'unmatched_fetches': outstanding, 'medium_language_counts': counts,
            'documents': list(doc_rows.values()), 'identity_conflicts': projection['identity_conflicts'],
            'ranking': ranking}


def _md_cell(value):
    """Treat sources and user annotations as data rather than Markdown syntax."""
    value = str(value if value is not None else '').replace('\n', ' ').replace('\r', ' ')
    return ''.join('\\' + char if char in r'\`*_{}[]<>#+!|~' else char for char in value)


def _md_table(fields, rows):
    return '\n'.join(['| ' + ' | '.join(fields) + ' |', '| ' + ' | '.join('---' for _ in fields) + ' |',
                      *('| ' + ' | '.join(_md_cell(row.get(k)) for k in fields) + ' |' for row in rows)])


def _verbatim(text):
    fence = '`' * max(3, 1 + max((len(m[0]) for m in re.finditer(r'`+', text)), default=0))
    return f'{fence}text\n{text}\n{fence}'


def _localized_verbatim(text, language, direction):
    # Pandoc/Quarto fenced divs carry language and bidi direction; the fenced
    # body keeps literal source characters and does not interpret their markup.
    return f'::: {{lang="{language}" dir="{direction}"}}\n\n{_verbatim(text)}\n\n:::'


def _locator_text(p):
    base = f"{p['document_id']} ({p.get('version')}) p. {p['page']} [{p['start']},{p['end']})"
    return base + ''.join(f"; {k}: {p[k]}" for k in ('section', 'table', 'equation', 'figure') if k in p)


def render_extracts(extracts, output):
    lines = ['# Evidence extracts', 'Original, translation and researcher annotation are separate.']
    for row in extracts['extracts']:
        lines.extend(['## ' + _md_cell(row['issue_id'] + ' / ' + row['claim_id']),
                      'Study: ' + _md_cell(row['study_id']) + '; edition: ' + _md_cell(row['version']),
                      'Selection: ' + _md_cell((row['selection'] or {}).get('status', 'pending')),
                      'Bibliography: ' + _md_cell(row['bibliography']),
                      'Original file: ' + _md_cell(os.path.relpath(row['original_path'], output)),
                      'Original SHA-256: ' + row['raw_sha256']])
        for fragment in row['fragments']:
            lines.extend(['### ' + _md_cell(fragment['passage_id']), _md_cell(_locator_text(fragment)),
                          'Original (' + _md_cell(fragment['language'] + ', ' + fragment['direction']) + ')',
                          _localized_verbatim(fragment['quote'], fragment['language'], fragment['direction']), 'Quote SHA-256: ' + fragment['quote_sha256'],
                          'Page SHA-256: ' + fragment['text_sha256'],
                          'Page text: ' + _md_cell(os.path.relpath(fragment['page_path'], output))])
            for context in fragment['context']:
                lines.extend(['Context (not quoted): ' + _md_cell(_locator_text(context)), _verbatim(context['quote'])])
            for t in row['translations']:
                if t['original_passage_id'] == fragment['passage_id']:
                    lines.extend(['Translation (not authenticated; ' + _md_cell(t['language'] + ', ' + t['direction'] + ', ' + t['translator']) + ')',
                                  _localized_verbatim(t['text'], t['language'], t['direction'])])
        lines.extend(['Combined original (omissions marked):', _verbatim(row['quote'])])
        for omission in row['omissions']:
            lines.append('Omission: ' + _md_cell(str(omission)))
        if row['omissions']:
            lines.append('Researcher omission judgment: ' + _md_cell(row['omission_judgment']))
        lines.append('Researcher annotation: ' + _md_cell(row['annotation']))
    return '\n\n'.join(lines) + '\n'


def render_digest(digest):
    lines = ['# Literature digest', 'Study IDs: ' + _md_cell(', '.join(digest['study_ids'])), _md_cell(digest['status'])]

    def show(rows):
        for row in rows:
            lines.append(_md_cell(row['text']) + ' — ' + _md_cell(f"{row['sentence_id']}; {row['inference_kind']}; {row['claim_id']}; " +
                '; '.join(p['passage_id'] + ': ' + _locator_text(p) for p in row['locators'])))

    for level, value in digest['levels'].items():
        lines.append('## ' + level)
        for title, rows in value['sections'].items():
            lines.append('### ' + title)
            show(rows)
        lines.append('### Exercises')
        for exercise in value['exercises']:
            lines.append('Question (' + exercise['kind'] + '): ' + _md_cell(exercise['question']))
            show(exercise['answer'])
    return '\n\n'.join(lines) + '\n'


def render_search_appendix(projection):
    query_fields = ('event_id', 'issue_id', 'route_id', 'provider', 'query', 'actor', 'time', 'status', 'hit_count', 'candidate_ids', 'error')
    candidate_fields = ('event_id', 'hit_index', 'study_id', 'edition_id', 'candidate_id', 'document_id', 'medium', 'language',
                        'title', 'url', 'state', 'body_status', 'edition_status', 'selection', 'excluded_reason', 'selection_reason')
    fetch_fields = ('fetch_id', 'event_id', 'candidate_id', 'edition_id', 'purpose', 'retrieved_at', 'url', 'status', 'edition_match', 'reason', 'http_status')
    count_fields = ('medium', 'language', 'hit', 'unique_studies', 'unknown_study_candidates', 'candidates', 'fetched', 'read', 'adopted', 'failed', 'not_fetched', 'index_fetched')
    parts = ['# Search appendix', 'Hit = one returned row; other counts = distinct editions or unresolved candidates per medium × language. '
             'Unique studies exclude unidentified candidates. Failed and fetched can overlap after retries; index acquisition is separate. '
             'Counts use attempts and corpus evidence in each group; edition_status combines all groups.',
             '## Queries (including zero and error)', _md_table(query_fields, projection['queries']),
             '## All candidates (including search-external)', _md_table(candidate_fields, projection['candidates']),
             '## Fetch attempts (including index and failures)', _md_table(fetch_fields, projection['fetches']),
             '## Medium × language', _md_table(count_fields, projection['medium_language_counts'])]
    return '\n\n'.join(parts) + '\n'


def render_handoff(projection, extracts, spec):
    priorities = spec.get('priority_document_ids')
    docs = {doc['document_id']: doc for doc in projection['documents']}
    if priorities is None:
        priorities = list(dict.fromkeys(r['document_id'] for r in extracts['extracts']
                                         if docs[r['document_id']]['adopted']))[:4]
    if (not isinstance(priorities, list) or len(priorities) > 4 or
            any(not isinstance(ident, str) or ident not in docs or not docs[ident]['fetched'] for ident in priorities)
            or len(set(priorities)) != len(priorities)):
        raise ValueError('priority_document_ids must identify up to four distinct acquired originals')
    lines = ['# Literature handoff', 'Stop reason: ' + _md_cell(spec.get('stop_reason', 'not recorded')),
             '## Priority original reading (in requested order)']
    for number, ident in enumerate(priorities, 1):
        doc = docs[ident]
        locators = [_locator_text(p) for row in extracts['extracts'] if row['document_id'] == ident for p in row['fragments']]
        lines.append(f'{number}. ' + _md_cell(f"{doc['title']} — {ident} ({doc['version']}); {doc['url']}; " + '; '.join(locators)))
    lines.append('## Issue evidence and decisions')
    for row in extracts['extracts']:
        selection = row['selection'] or {}
        lines.extend(['### ' + _md_cell(row['issue_id'] + ' / ' + row['claim_id']),
                      _md_cell(row['study_id']) + ' — ' + _md_cell(row['claim']),
                      'Selection: ' + _md_cell(selection.get('status')) + '; reason: ' + _md_cell(selection.get('reason')),
                      'Decision note: ' + _md_cell(row['annotation']),
                      'Source: ' + _md_cell(row['bibliography'].get('retrieval_url') or row['bibliography'].get('url')),
                      *(_md_cell(_locator_text(p)) + ' — ' + _md_cell(p['passage_id']) for p in row['fragments'])])
    lines.append('## Unretrieved candidates and alternative leads')
    for row in projection['candidates']:
        if 'fetched' in row['edition_status']:
            continue
        alternatives = [a for a in row['attempts'] if a.get('status') != 'ok']
        lines.append(_md_cell(f"{row.get('issue_id')}: {row.get('edition_id') or row.get('candidate_id') or row['identity']}; "
                             f"{row.get('url')}; {row.get('excluded_reason') or row['state']}; " +
                             '; '.join(f"{a.get('url') or a.get('requested_url')}: {a.get('reason') or a.get('status')}" for a in alternatives)))
    lines.append('## Search failures / empty results')
    for row in projection['queries']:
        if row['status'] != 'found':
            lines.append(_md_cell(f"{row['event_id']}: {row['query']} / {row['status']} / {row.get('error') or ''}"))
    for attempt in projection['fetches']:
        if attempt['status'] == 'error':
            lines.append(_md_cell(f"{attempt['fetch_id']}: {attempt.get('url') or attempt.get('requested_url')}; {attempt.get('reason')}"))
    return '\n\n'.join(lines) + '\n'


def literature_report(path, expected_sha256, spec, events, fetches, output):
    """Validate the complete projection before writing any static report artifact."""
    import research_search as search
    record, digest = search.verified_corpus_record(path, expected_sha256)
    if not isinstance(spec, dict) or set(spec) - {'extracts', 'digest', 'stop_reason', 'priority_document_ids'}:
        raise ValueError('report spec requires extracts, optional digest, stop_reason and priority_document_ids')
    if 'stop_reason' in spec:
        search._report_text(spec, 'stop_reason')
    extracts = search.evidence_extracts(path, digest, spec.get('extracts', []))
    explanation = search.literature_digest(record, extracts, spec['digest']) if 'digest' in spec else None
    projection = project_literature_search(record, events, fetches)
    projection.update(record_sha256=digest, corpus_sha256=record['corpus_sha256'])
    output = Path(output).resolve()
    artifacts = {'evidence-extracts.json': extracts, 'search-appendix.json': projection,
                 'evidence-extracts.md': render_extracts(extracts, output), 'search-appendix.md': render_search_appendix(projection),
                 'literature-handoff.md': render_handoff(projection, extracts, spec),
                 'ranked.md': '# Ranked literature\n\n' + _md_table(('rank', 'document_id', 'paper_id', 'title', 'version', 'body_status'), projection['ranking']) +
                              '\n\n' + _md_table(('study_id', 'edition_id', 'candidate_id', 'title', 'state', 'excluded_reason'), projection['candidates']) + '\n'}
    if explanation is not None:
        artifacts.update({'literature-digest.json': explanation, 'literature-digest.md': render_digest(explanation)})
    for filename, rows, fields in (
        ('search-queries.csv', projection['queries'], ('event_id', 'task_id', 'issue_id', 'route_id', 'provider', 'query', 'actor', 'time', 'language', 'status', 'hit_count', 'candidate_ids', 'error')),
        ('search-candidates.csv', projection['candidates'], ('event_id', 'hit_index', 'study_id', 'edition_id', 'candidate_id', 'document_id', 'medium', 'language', 'hit', 'title', 'url', 'state', 'edition_status', 'selection', 'selection_reason', 'excluded_reason', 'body_status', 'fetched', 'read', 'adopted', 'failed')),
        ('search-counts.csv', projection['medium_language_counts'], ('medium', 'language', 'hit', 'unique_studies', 'unknown_study_candidates', 'candidates', 'fetched', 'read', 'adopted', 'failed', 'not_fetched', 'index_fetched')),
        ('search-fetches.csv', projection['fetches'], ('fetch_id', 'event_id', 'candidate_id', 'edition_id', 'purpose', 'retrieved_at', 'url', 'status', 'edition_match', 'reason', 'http_status')),
        ('evidence-extracts.csv', [{**{k: row[k] for k in ('issue_id', 'claim_id', 'study_id', 'extract_id', 'annotation')}, **p,
                                  'translations': [t for t in row['translations'] if t['original_passage_id'] == p['passage_id']]}
                                 for row in extracts['extracts'] for p in row['fragments']],
         ('issue_id', 'claim_id', 'study_id', 'extract_id', 'passage_id', 'document_id', 'version', 'raw_sha256', 'page', 'start', 'end', 'quote', 'quote_sha256', 'language', 'direction', 'translations', 'annotation'))):
        buffer = io.StringIO(newline='')
        writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction='ignore', lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (list, dict)) else v for k, v in row.items()})
        artifacts[filename] = buffer.getvalue()
    if explanation is not None:
        buffer = io.StringIO(newline='')
        writer = csv.writer(buffer, lineterminator='\n')
        writer.writerow(('level', 'section', 'sentence_id', 'claim_id', 'inference_kind', 'passage_ids', 'text', 'locators'))
        for level, row in explanation['levels'].items():
            for name, sentences in [*row['sections'].items(), *((f"exercise:{e['kind']}", e['answer']) for e in row['exercises'])]:
                for s in sentences:
                    writer.writerow((level, name, s['sentence_id'], s['claim_id'], s['inference_kind'], json.dumps(s['passage_ids']), s['text'], json.dumps(s['locators'], ensure_ascii=False)))
        artifacts['literature-digest.csv'] = buffer.getvalue()
    protected = {Path(path).resolve()}
    for doc in record['documents']:
        if doc.get('path'):
            protected.add(Path(doc['path']).resolve())
        protected.update(Path(p['text_path']).resolve() for p in doc['pages'])
    for f in fetches:
        protected.update(Path(f[k]).resolve() for k in ('raw_path', 'body_path') if f.get(k))
    if output == Path(path).resolve().parent or any((output / name).is_symlink() or (output / name).resolve() in protected for name in artifacts):
        raise ValueError('report must not replace corpus originals, pages or ledger files. Set report --output to a separate directory outside the --record parent; generated filenames must not overwrite source originals, extracted pages or fetch ledgers or refer to symlinks.')
    # Serialize all before the first write. Repeated runs are byte stable.
    encoded = {name: (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')
               for name, value in artifacts.items()}
    for name, value in encoded.items():
        atomic_write(output / name, value)
    return {'status': 'ok', 'record_sha256': digest, 'files': sorted(artifacts),
            'returned': len(extracts['extracts']), 'query_count': len(events), 'candidate_count': len(projection['candidates'])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    lit = sub.add_parser("literature")
    lit.add_argument("--query", required=True)
    lit.add_argument("--limit", type=int, default=20)
    multi = sub.add_parser("literature-multi")
    multi.add_argument("--query", action="append", required=True)
    multi.add_argument("--limit", type=int, default=20)
    work = sub.add_parser("work")
    work.add_argument("--doi", required=True)
    refs = sub.add_parser("references")
    refs.add_argument("--doi", required=True)
    ind = sub.add_parser("indicators")
    ind.add_argument("--query", required=True)
    ind.add_argument("--limit", type=int)
    ser = sub.add_parser("series")
    ser.add_argument("--indicator", required=True)
    ser.add_argument("--countries", nargs="+", required=True)
    ser.add_argument("--start", type=int, required=True)
    ser.add_argument("--end", type=int, required=True)
    doc = sub.add_parser("fetch")
    doc.add_argument("url")
    doc.add_argument("--extract", action="store_true")
    doc.add_argument("--target", type=Path, help="JSON target DOI, edition, version or official repository record")
    doc.add_argument("--alternatives", type=Path, help="JSON array of verified public link metadata")
    doc.add_argument("--event-dir", type=Path, help="Shared project fetch-events ledger")
    for field in ("event-id", "candidate-id", "study-id", "edition-id"):
        doc.add_argument("--" + field)
    doc.add_argument("--kind", choices=("auto", "html", "pdf", "text", "xml", "jats"), default="auto")
    doc.add_argument("--extraction-options", type=Path, help="JSON charset, OCR and original-image review settings")
    paged = sub.add_parser("search-paged")
    paged.add_argument("--query", action="append", required=True)
    paged.add_argument("--per-page", type=int, default=20)
    paged.add_argument("--pages", type=int, default=2)
    cites = sub.add_parser("citations")
    cites.add_argument("--doi", required=True)
    cites.add_argument("--per-page", type=int, default=20)
    cites.add_argument("--pages", type=int, default=2)
    corp = sub.add_parser("corpus")
    corpus_input = corp.add_mutually_exclusive_group(required=True)
    corpus_input.add_argument("--spec", type=Path)
    corpus_input.add_argument("--record", type=Path)
    corpus_input.add_argument("--manifest", type=Path, help="Explicit local source intake manifest")
    corp.add_argument("--research-root", type=Path)
    corp.add_argument("--inbox", type=Path)
    corp.add_argument("--archive", type=Path, help="Optional directory for copies of accepted originals")
    corp.add_argument("--reuse", type=Path)
    corp.add_argument("--query")
    corp.add_argument("--limit", type=int)
    corp.add_argument("--select", help="Proposition selection filters as a JSON object")
    corp.add_argument("--metadata", action="append", type=Path, default=[], help="Existing work/works source record to refresh bibliography")
    corp.add_argument("--bibliography", action="append", type=Path, default=[], help="Local CSL-JSON bibliography export")
    corp.add_argument("--priority", type=Path, help="Shared literature selection specification")
    plan = sub.add_parser('search-plan')
    plan.add_argument('--field', action='append', default=[])
    plan.add_argument('--theme')
    ranking = sub.add_parser('rank')
    ranking.add_argument('--record', type=Path, required=True)
    ranking.add_argument('--spec', type=Path, required=True)
    ranking.add_argument('--limit', type=int, default=20)
    crime = sub.add_parser('doleac')
    crime.add_argument('--sheet-metadata', type=Path, help='Current Sheets metadata JSON, including native connector responses')
    crime.add_argument('--file-metadata', type=Path, help='Current Drive file metadata JSON with modifiedTime/modified_time')
    crime.add_argument('--older-year', action='append', type=int, default=[])
    crime.add_argument('--theme')
    for command in (plan, ranking, corp, paged, crime):
        command.add_argument('--as-of', help='Execution date YYYY-MM-DD; default is the runtime calendar date')
    paged.add_argument('--window', choices=('R0', 'R1', 'R2', 'R3'))
    paged.add_argument('--venue', help='Crossref query.container-title value')
    view = sub.add_parser('view')
    view.add_argument('--limit', type=int, default=20)
    view.add_argument('--document', action='append')
    view.add_argument('--as-of')
    passage = sub.add_parser('passage')
    passage.add_argument('--document', required=True)
    passage.add_argument('--page', required=True, type=int)
    passage.add_argument('--start', type=int)
    passage.add_argument('--end', type=int)
    passage.add_argument('--max-chars', type=int, default=12000)
    candidates = sub.add_parser('quote-candidates')
    candidates.add_argument('--document', required=True)
    candidates.add_argument('--page', required=True, type=int)
    candidates.add_argument('--text', required=True)
    report = sub.add_parser('report')
    report.add_argument('--spec', type=Path, required=True)
    report.add_argument('--event-dir', type=Path, help='L2 search ledger and, by default, L3 fetch ledger directory')
    report.add_argument('--fetch-events', type=Path, action='append', default=[], help='Additional L3 fetch ledgers')
    report.add_argument('--output', type=Path, required=True)
    for command in (view, passage, candidates, report):
        command.add_argument('--record', type=Path, required=True)
        command.add_argument('--sha256', required=True)
    for command in (lit, multi, work, refs, ind, ser, doc, paged, cites, corp, plan, ranking, crime):
        command.add_argument("--output", type=Path, required=True)
    for command in (lit, multi, work, refs, ind, ser, doc, paged, cites, crime):
        command.add_argument("--visibility", choices=("public", "private"), default="public",
                             help="Only public queries and source URLs can be sent externally")
    args = parser.parse_args(argv)
    if getattr(args, "visibility", "public") != "public" and args.command != "fetch":
        parser.exit(2, 'error: nonpublic search input cannot be sent externally. For private queries or source URLs, use a local authorized corpus workflow without transmitting them; use external search only with genuinely public input and --visibility public.\n')
    try:
        if args.command == 'corpus':
            if args.manifest is None and any((args.research_root, args.inbox, args.archive)):
                raise ValueError('intake options require --manifest')
            if args.manifest is not None:
                if args.research_root is None or args.inbox is None:
                    raise ValueError('--manifest requires --research-root and --inbox')
                if any((args.select, args.priority, args.metadata, args.bibliography)):
                    raise ValueError('select and bibliography refresh run against the resulting corpus record. Run corpus --manifest with --research-root, --inbox and --output first; then run corpus --record OUTPUT/source_record.json --query QUERY --output DIR with --select, --priority, --metadata or --bibliography.')
                import research_search
                result = ingest_corpus(sys.modules[__name__], research_search, manifest=args.manifest,
                                       research_root=args.research_root, inbox=args.inbox, output=args.output,
                                       reuse=args.reuse, archive=args.archive, query=args.query,
                                       limit=args.limit, as_of=args.as_of)
                print(json.dumps({'record': str((args.output / 'source_record.json').resolve()) if 'documents' in result else None,
                                  'receipts': str((args.output / 'ingest_receipts.json').resolve()),
                                  'returned': result['returned'], 'status': result['status']}, ensure_ascii=False))
                return 1 if result['status'] == 'partial' else 0
        if args.command == 'report':
            import landscape
            if args.event_dir is not None and not args.event_dir.is_dir():
                raise ValueError('event directory does not exist. Set report --event-dir to an existing directory containing the intended search/fetch ledgers.')
            events = landscape.read_search_events(args.event_dir) if args.event_dir else []
            paths = list(args.fetch_events)
            if args.event_dir and (args.event_dir / FETCH_EVENTS).is_file():
                paths.insert(0, args.event_dir / FETCH_EVENTS)
            paths = list(dict.fromkeys(p.resolve() for p in paths))
            if args.output.resolve() in {p.resolve().parent for p in [args.spec, *paths]} or (
                    args.event_dir and args.output.resolve() == args.event_dir.resolve()):
                raise ValueError('report output must be separate from its input ledgers and specification. Set report --output to a directory different from --event-dir and the parents of --spec and each --fetch-events input.')
            fetches = [row for p in paths for row in landscape.load_search_rows(p)]
            specification = json.loads(args.spec.read_text(encoding='utf-8'))
            result = literature_report(args.record, args.sha256, specification, events, fetches, args.output)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.command in {'view', 'passage', 'quote-candidates'}:
            import research_search
            if args.command == 'view':
                result = research_search.corpus_view(args.record, args.sha256, limit=args.limit,
                    document_ids=args.document, as_of=args.as_of)
            elif args.command == 'quote-candidates':
                record, digest = research_search.verified_corpus_record(args.record, args.sha256)
                selected = [row for row in record['documents'] if row['id'] == args.document]
                if len(selected) != 1:
                    raise ValueError('selected document ID does not exist. Run view --record RECORD --sha256 SHA256 to list corpus document IDs (increase --limit as needed); set --document to an ID appearing exactly once.')
                result = {'record_sha256': digest, **research_search.quote_candidates(selected[0], args.page, args.text)}
            else:
                result = research_search.corpus_passage(args.record, args.sha256, args.document, args.page,
                    args.start, args.end, max_chars=args.max_chars)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.command == 'doleac':
            result = doleac(args.output, as_of=args.as_of, sheet_metadata=args.sheet_metadata,
                            file_metadata=args.file_metadata, older_years=args.older_year, theme=args.theme)
        elif args.command in ("search-paged", "citations", "corpus", 'search-plan', 'rank'):
            import research_search
            owner = sys.modules[__name__]
            if args.command == 'search-plan':
                result = {'kind': 'literature_search_plan', **research_search.search_plan(args.field, args.as_of, args.theme)}
                save_record(args.output, result)
            elif args.command == 'rank':
                raw = args.record.read_bytes()
                result = read_record(args.record, raw)
                spec = json.loads(args.spec.read_text(encoding='utf-8'))
                result['search_priority'] = research_search.rank_studies(result, spec, args.as_of, args.limit)
                result['ranking_input'] = {'path': str(args.record.resolve()), 'sha256': hashlib.sha256(raw).hexdigest()}
                save_record(args.output, result)
            elif args.command == "search-paged":
                result = research_search.search_paged(owner, args.query, args.output, args.per_page, args.pages,
                                                      as_of=args.as_of, window=args.window, venue=args.venue)
            elif args.command == "citations":
                result = research_search.citations(owner, args.doi, args.output, args.per_page, args.pages)
            else:
                reuse = args.reuse
                if args.record is not None:
                    prior = read_record(args.record)
                    if prior.get('kind') != 'local_corpus':
                        raise ValueError('record must be an existing local corpus. Set corpus --record to an existing source_record.json whose kind is "local_corpus".')
                    if args.reuse is not None:
                        raise ValueError('record already identifies the source to reuse. When corpus --record is supplied, omit --reuse; --record already supplies the reused corpus.')
                    if not args.query:
                        raise ValueError('a new query is required when selecting from a record. When using corpus --record, supply a nonempty --query describing the new selection.')
                    specification = {'query': args.query, 'limit': 20 if args.limit is None else args.limit,
                        'documents': [{key: row[key] for key in ('id', 'path', 'format')}
                                      for row in prior['documents']]}
                    reuse = args.record
                else:
                    specification = json.loads(args.spec.read_text(encoding="utf-8"))
                    if args.query is not None:
                        specification['query'] = args.query
                    if args.limit is not None:
                        specification['limit'] = args.limit
                if args.select is not None:
                    specification['selection'] = json.loads(args.select)
                if args.priority is not None:
                    specification['search_priority'] = json.loads(args.priority.read_text(encoding='utf-8'))
                elif args.record is not None and prior.get('search_priority'):
                    specification['search_priority'] = prior['search_priority']['specification']
                metadata = {}
                for path in args.metadata:
                    raw_metadata = path.read_bytes()
                    record = read_record(path, raw_metadata)
                    works = [record['work']] if 'work' in record else record.get('works', [])
                    if not works:
                        raise ValueError('metadata source record must contain work or works')
                    for work in works:
                        doi = normalize_doi(work.get('doi'))
                        work = {**work, 'metadata_source': {'path': str(path.resolve()),
                                'sha256': hashlib.sha256(raw_metadata).hexdigest()}}
                        if doi in metadata and metadata[doi] != work:
                            raise ValueError('conflicting bibliography updates for the same DOI. For --metadata files, retain one consistent work record per normalized DOI; reconcile conflicting records against the verified original before rerunning.')
                        metadata[doi] = work
                if metadata or args.bibliography:
                    if args.record is not None:
                        previous = prior
                    elif reuse is not None:
                        previous = read_record(reuse)
                    else:
                        previous = {'documents': []}
                    previous_docs = {row['id']: row for row in previous['documents']}
                if metadata:
                    matched = set()
                    for document in specification['documents']:
                        bibliography = {**previous_docs.get(document['id'], {}).get('metadata', {}), **document.get('metadata', {})}
                        doi = normalize_doi(bibliography['doi']) if bibliography.get('doi') else None
                        if doi in metadata:
                            document['metadata'] = {**bibliography, **{key: value for key, value in metadata[doi].items()
                                if key != 'passages' and value is not None}}
                            matched.add(doi)
                    if matched != set(metadata):
                        raise ValueError('metadata DOI has no matching corpus document. Set --metadata to work/works records whose normalized DOIs each match a metadata.doi in the target corpus documents.')
                if args.bibliography:
                    for path in args.bibliography:
                        raw_bibliography = path.read_bytes()
                        if len(raw_bibliography) > MAX_BYTES:
                            raise ValueError(f'bibliography exceeds size limit. Set --bibliography to a CSL-JSON export of at most {MAX_BYTES} bytes.')
                        entries = json.loads(raw_bibliography)
                        if not isinstance(entries, list) or not entries:
                            raise ValueError('CSL bibliography must be a nonempty JSON array')
                        for entry in entries:
                            if not isinstance(entry, dict):
                                raise ValueError('CSL bibliography entries must be objects')
                            doi = normalize_doi(entry.get('DOI') or entry.get('doi')) if entry.get('DOI') or entry.get('doi') else None
                            citation_key = str(entry['id']) if entry.get('id') is not None else None
                            if not doi and not citation_key:
                                raise ValueError('CSL bibliography entry requires a stable id or DOI')
                            edition = entry.get('version') or entry.get('edition')
                            if edition is not None:
                                edition = str(edition)
                            matches = []
                            for document in specification['documents']:
                                bibliography = {**previous_docs.get(document['id'], {}).get('metadata', {}), **document.get('metadata', {})}
                                old_doi = normalize_doi(bibliography['doi']) if bibliography.get('doi') else None
                                old_edition = document.get('version', previous_docs.get(document['id'], {}).get('version'))
                                same_identity = (doi == old_doi if doi and old_doi else
                                    citation_key and citation_key in (document['id'], bibliography.get('citation_key')))
                                if old_edition == edition and same_identity:
                                    matches.append(document)
                            if len(matches) > 1:
                                raise ValueError('bibliography entry matches multiple corpus documents. In --bibliography and the corpus record, use verified DOI or citation id plus version/edition so each CSL entry matches at most one document.')
                            if matches:
                                document = matches[0]
                            else:
                                identity = doi or citation_key
                                if edition:
                                    identity += '@' + edition
                                document = {'id': 'csl:' + identity, 'path': None, 'format': 'metadata'}
                                if edition: document['version'] = edition
                                specification['documents'].append(document)
                            provenance = {'path': str(path.resolve()), 'sha256': hashlib.sha256(raw_bibliography).hexdigest()}
                            fields = {'csl': entry, 'bibliography_source': provenance}
                            if doi: fields['doi'] = doi
                            if citation_key: fields['citation_key'] = citation_key
                            if entry.get('title'): fields['title'] = entry['title']
                            if entry.get('author'): fields['authors'] = entry['author']
                            for source_key, key in (('container-title', 'container_title'), ('publisher', 'publisher'),
                                                    ('volume', 'volume'), ('issue', 'issue'), ('type', 'type'), ('URL', 'url')):
                                if entry.get(source_key): fields[key] = entry[source_key]
                            if isinstance(entry.get('abstract'), str): fields['abstract'] = text_from_markup(entry['abstract'])
                            issued = csl_issued_date(entry)
                            if issued:
                                fields['year'] = int(issued[:4])
                                fields['publication_dates'] = {**document.get('metadata', {}).get('publication_dates', {}),
                                                               'issued': issued}
                            document['metadata'] = {**document.get('metadata', {}), **fields}
                result = research_search.corpus(owner, specification, args.output, reuse, as_of=args.as_of)
        elif args.command == "literature":
            result = literature(args.query, args.output, args.limit)
        elif args.command == "literature-multi":
            result = literature_multi(args.query, args.output, args.limit)
        elif args.command in ("work", "references"):
            result = work_lookup(args.doi, args.output, args.command == "references")
        elif args.command == "indicators":
            result = indicators(args.query, args.output, args.limit)
        elif args.command == "series":
            result = series(args.indicator, args.countries, args.start, args.end, args.output)
        else:
            target = json.loads(args.target.read_text(encoding="utf-8")) if args.target else None
            alternatives = json.loads(args.alternatives.read_text(encoding="utf-8")) if args.alternatives else None
            context = {field: value for field in ("event_id", "candidate_id", "study_id", "edition_id")
                       if (value := getattr(args, field)) is not None}
            result = fetch(args.url, args.output, args.extract, args.kind, target=target, alternatives=alternatives,
                           event_context=context, event_dir=args.event_dir, visibility=args.visibility,
                           extraction_options=json.loads(args.extraction_options.read_text(encoding="utf-8"))
                           if args.extraction_options else None)
    except (ValueError, RuntimeError, OSError) as error:
        parser.exit(1, f"error: {error}\n")
    summary = {"record": str((args.output / 'source_record.json').resolve()),
                      "returned": result.get("returned", len(result.get("observations", []))),
                      "status": result.get("status", "ok")}
    if args.command == 'search-plan':
        summary.update(result)
    if result.get("extraction_status"):
        summary["extraction_status"] = result["extraction_status"]
    if result.get('search_priority'):
        summary['search_priority'] = research_search.compact_priority(result['search_priority'])
    print(json.dumps(summary, ensure_ascii=False))
    if result.get("status") == "partial":
        return 1


if __name__ == "__main__":
    sys.exit(main())
