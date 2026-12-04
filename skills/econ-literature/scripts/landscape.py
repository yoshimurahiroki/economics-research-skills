"""Project a research-specific map over existing issue and corpus identifiers.

Input annotations remain discovery leads unless linked to an original edition.
The projection performs no retrieval, corpus registrations or source mutations.
"""
import argparse
import copy
import csv
import fcntl
import hashlib
import io
import json
import os
import re
import sys
import unicodedata
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


COLLECTIONS = {'terms': 'term_id', 'researchers': 'researcher_id',
               'venues': 'venue_id', 'studies': 'study_id'}
def text(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{key} requires nonempty text')
    return value


def rows(value, name):
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ValueError(f'{name} requires a list of objects')
    return value


def index(items, key):
    result = {}
    for row in rows(items, key):
        ident = text(row, key)
        if ident in result:
            raise ValueError(f'duplicate {key}: {ident}')
        result[ident] = row
    return result


def ids(value, name, allowed=None):
    if not isinstance(value, (list, tuple, set, frozenset)) or not value or any(
            not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f'{name} requires nonempty identifiers')
    result = set(value)
    if len(result) != len(value) or allowed is not None and result - allowed:
        raise ValueError(f'{name} contains duplicate or unknown identifiers')
    return result


def original_url(row, key='url'):
    value = text(row, key)
    parsed = urlparse(value)
    if (parsed.scheme not in ('https', 'http') or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        raise ValueError(f'{key} requires an original web URL')
    return value


def checked_date(row, key):
    value = text(row, key)
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError(f'{key} requires ISO calendar date')
    date.fromisoformat(value)


def source_document(reference, documents):
    ident = text(reference, 'document_id')
    doc = documents.get(ident)
    if doc is None or 'raw_sha256' not in reference or reference['raw_sha256'] != doc.get('raw_sha256'):
        raise ValueError(f'unknown corpus document or changed edition: {ident}')
    digest = reference['raw_sha256']
    if digest is not None and (not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)):
        raise ValueError('raw_sha256 requires a SHA-256 digest')
    if 'version' in reference and reference['version'] != doc.get('version'):
        raise ValueError(f'changed version: {ident}')
    return doc


def locator(row, documents):
    reference = row.get('source_locator')
    if not isinstance(reference, dict):
        raise ValueError('source_locator requires an edition locator or a candidate URL')
    if 'document_id' not in reference:
        original_url(reference)
        return 'candidate'
    doc = source_document(reference, documents)
    if doc.get('body_status') != 'available' or not doc.get('raw_sha256'):
        raise ValueError('an original locator requires an available edition')
    page = reference.get('page')
    if page is not None:
        if type(page) is not int or page < 1 or not any(p.get('page') == page for p in doc.get('pages', [])):
            raise ValueError('source locator page is absent from the edition')
        if 'start' in reference or 'end' in reference:
            page_row = next(p for p in doc['pages'] if p['page'] == page)
            start, end = reference.get('start'), reference.get('end')
            if (type(start) is not int or type(end) is not int
                    or not 0 <= start < end <= len(page_row.get('text', ''))):
                raise ValueError('source locator offsets are outside the page')
    else:
        text(reference, 'locator')  # e.g. law article or statistical table number
    return 'edition_linked'


def document_status(doc):
    """Use the corpus owner's observations; a body or an abstract is not a reading."""
    digest = doc.get('raw_sha256')
    if not digest or doc.get('body_status') != 'available':
        return 'candidate'
    read = any(obs.get('current') is True and obs.get('raw_sha256') == digest
               and obs.get('version') == doc.get('version') and obs.get('evidence')
               for obs in doc.get('reading_observations', []))
    if not read:
        return 'acquired'
    selection = doc.get('research_selection', {}) or {}
    return 'adopted' if selection.get('status') == 'adopted' else 'read'


def author_identifier(row, key):
    value = row.get(key)
    if value is None:
        return None
    value = text(row, key)
    if key == 'orcid':
        value = value.removeprefix('https://orcid.org/').upper()
        valid = re.fullmatch(r'\d{4}-\d{4}-\d{4}-\d{3}[\dX]', value)
    else:
        value = value.removeprefix('https://openalex.org/').upper()
        valid = re.fullmatch(r'A\d+', value)
    if not valid:
        raise ValueError(f'invalid {key}: {value}')
    return value


def name_key(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def next_queries(terms):
    """Use exact discovered words, retaining jurisdiction, time and origin."""
    result = []
    for term in terms:
        choices = [{'text': term['original'], 'language': term['language'], 'kind': 'original'}]
        if term.get('translation') and term.get('translation_language'):
            choices.append({'text': term['translation'], 'language': term['translation_language'], 'kind': 'translation'})
        choices += term.get('aliases', [])
        seen = set()
        for alias in choices:
            query, language, kind = (text(alias, key) for key in ('text', 'language', 'kind'))
            period = alias.get('period', term['period'])
            if not isinstance(period, str) or not period.strip():
                raise ValueError('query period requires nonempty text')
            identity = query, language, period
            if identity in seen:
                continue
            seen.add(identity)
            result.append({'query': query, 'language': language, 'kind': kind, 'period': period,
                           'jurisdiction': term['jurisdiction'], 'issue_ids': list(term['issue_ids']),
                           'derived_from': term['term_id'],
                           'source_locator': copy.deepcopy(alias.get('source_locator', term['source_locator']))})
    return result


def venue_distribution(studies):
    counts = defaultdict(lambda: {'candidate': 0, 'acquired': 0, 'verified': 0, 'adopted': 0, 'unreachable': 0})
    for study in studies:
        for version in study['versions']:
            key = tuple(version[k] for k in ('venue_id', 'language', 'source_type'))
            state = version['status']
            counts[key]['candidate'] += 1
            counts[key]['acquired'] += state in ('acquired', 'read', 'adopted')
            counts[key]['verified'] += state in ('read', 'adopted')
            counts[key]['adopted'] += state == 'adopted'
            counts[key]['unreachable'] += state == 'unreachable'
    return [dict(zip(('venue_id', 'language', 'source_type'), key), **values)
            for key, values in sorted(counts.items())]


def language_plan(scope, terms, researchers, venues, studies, evidence_ids):
    reasons = defaultdict(list)
    for row in rows(scope, 'scope_languages'):
        language, reason, evidence = (text(row, key) for key in ('language', 'reason', 'evidence_id'))
        if evidence not in evidence_ids:
            raise ValueError(f'unknown language-plan evidence: {evidence}')
        reasons[language].append({'reason': reason, 'evidence_id': evidence, 'basis': 'scope'})
    for collection, ident in ((terms, 'term_id'), (venues, 'venue_id'), (researchers, 'researcher_id')):
        for row in collection:
            language = row.get('language' if ident != 'researcher_id' else 'affiliation_language')
            if language:
                reason = {'term_id': 'local terminology', 'venue_id': 'discovered venue',
                          'researcher_id': 'reported affiliation language'}[ident]
                reasons[language].append({'reason': reason, 'evidence_id': row[ident], 'basis': row['locator_status']})
    hits = defaultdict(lambda: {'candidate': 0, 'acquired': 0, 'verified': 0})
    for study in studies:
        for version in study['versions']:
            language = version['language']
            state = version['status']
            hit = hits[language]
            hit['candidate'] += 1
            hit['acquired'] += state in ('acquired', 'read', 'adopted')
            hit['verified'] += state in ('read', 'adopted')
            reasons[language].append({'reason': 'discovered original language',
                                      'evidence_id': version.get('document_id', version.get('candidate_id')), 'basis': state})
    return [{'language': lang, 'reasons': reasons[lang], **hits[lang]} for lang in sorted(reasons, key=lambda lang: (
        not any(row['basis'] == 'scope' for row in reasons[lang]), -hits[lang]['verified'], -hits[lang]['candidate'], lang))]


def project_landscape(landscape, source_record, *, issue_ids):
    """Validate and return a detached map plus derived search and coverage views.

    issue_ids comes from the existing exploration's leaf IDs (or its questions.tsv).
    The source_record is the existing local_corpus record, not a new edition store.
    """
    if not isinstance(landscape, dict) or not isinstance(source_record, dict):
        raise ValueError('landscape and source_record must be objects')
    result = copy.deepcopy(landscape)
    text(result, 'task_id')
    issues = ids(result.get('issue_ids'), 'issue_ids', ids(issue_ids, 'existing issue_ids'))
    documents = index(source_record.get('documents'), 'id')
    collections = {name: index(result.get(name), ident) for name, ident in COLLECTIONS.items()}
    terms, researchers, venues, studies = (collections[key] for key in COLLECTIONS)
    node_ids = set()
    for collection in collections.values():
        if node_ids & collection.keys() or issues & collection.keys():
            raise ValueError('map IDs must be distinct from each other and existing issue IDs')
        node_ids.update(collection)
        for row in collection.values():
            ids(row.get('issue_ids'), 'node issue_ids', issues)
            if 'checked_at' in row:
                checked_date(row, 'checked_at')
    for term in terms.values():
        for key in ('original', 'language', 'jurisdiction', 'period'):
            text(term, key)
        if 'translation' in term:
            text(term, 'translation')
        if 'translation_language' in term:
            text(term, 'translation_language')
        if 'jel' in term and (not isinstance(term['jel'], list) or any(
                not isinstance(code, str) or not re.fullmatch('[A-Z][0-9]{0,2}', code) for code in term['jel'])):
            raise ValueError('jel requires a list of JEL codes')
        term['locator_status'] = locator(term, documents)
        for alias in rows(term.get('aliases', []), 'aliases'):
            if 'source_locator' in alias:
                alias['locator_status'] = locator(alias, documents)
    identifiers = {}
    for researcher in researchers.values():
        text(researcher, 'name')
        researcher['locator_status'] = locator(researcher, documents)
        if 'affiliation_language' in researcher:
            text(researcher, 'affiliation_language')
            text(researcher, 'affiliation')
        representative = researcher.get('representative_studies', [])
        if representative:
            ids(representative, 'representative_studies', studies.keys())
        reported = []
        for key in ('orcid', 'openalex_id'):
            value = author_identifier(researcher, key)
            if value is not None:
                if (key, value) in identifiers:
                    raise ValueError(f'repeated researcher identifier: {value}')
                identifiers[key, value] = researcher['researcher_id']
                reported.append(value)
        researcher['identity_status'] = ('identified' if researcher['locator_status'] == 'edition_linked' else 'identifier_reported') if reported else 'unresolved'
        researcher['homonyms'] = [r['researcher_id'] for r in researchers.values()
                                  if r is not researcher and name_key(text(r, 'name')) == name_key(researcher['name'])]
    for venue in venues.values():
        for key in ('name', 'kind', 'jurisdiction', 'language', 'retrieval_status'):
            text(venue, key)
        original_url(venue)
        if venue['retrieval_status'] != 'not_checked' or 'checked_at' in venue:
            checked_date(venue, 'checked_at')
        venue['locator_status'] = locator(venue, documents)
    observed = set()
    evidence_ids = node_ids | issues
    for study in studies.values():
        text(study, 'title')
        versions = rows(study.get('versions'), 'versions')
        if not versions:
            raise ValueError('study requires a document or a discovery candidate')
        for version in versions:
            for key in ('venue_id', 'language', 'source_type'):
                text(version, key)
            if version['venue_id'] not in venues:
                raise ValueError('unknown version venue_id')
            if 'document_id' in version:
                if 'candidate_id' in version:
                    raise ValueError('version requires either a document_id or a candidate_id')
                doc = source_document(version, documents)
                if doc['paper_id'] != study['study_id']:
                    raise ValueError('study_id does not match registered paper_id')
                ident = doc['id']
                version.update(version=doc.get('version'), status=document_status(doc), paper_id=doc['paper_id'])
                if 'url' not in version and doc.get('metadata', {}).get('url'):
                    version['url'] = doc['metadata']['url']
                version['selection_status'] = (doc.get('research_selection') or {}).get('status')
                version['registered'] = True
            else:
                ident = text(version, 'candidate_id')
                original_url(version)
                if version.get('raw_sha256') is not None or version.get('registered') is True:
                    raise ValueError('unregistered candidate cannot claim a registered edition hash')
                state = version.get('status', 'candidate')
                if state not in ('candidate', 'unreachable'):
                    raise ValueError('unregistered version cannot claim acquisition or original verification')
                if state == 'unreachable':
                    text(version, 'unresolved_reason')
                version.update(status=state, registered=False)
            if ident in observed:
                raise ValueError(f'duplicate document or candidate: {ident}')
            observed.add(ident)
            evidence_ids.add(ident)
    for edge in rows(result.get('edges'), 'edges'):
        for key in ('from', 'to'):
            if text(edge, key) not in evidence_ids:
                raise ValueError('edge endpoint is not a map node or an existing issue')
        text(edge, 'relation')
    result['next_queries'] = next_queries(result['terms'])
    result['distribution'] = venue_distribution(result['studies'])
    result['language_plan'] = language_plan(result.get('scope_languages', []), result['terms'], result['researchers'],
                                             result['venues'], result['studies'], evidence_ids)
    return result


def render_markdown(projection):
    """Render the navigational map; no claims or summaries are promoted to evidence."""
    lines = [f"# {projection['task_id']}", '', 'Issues: ' + ', '.join(projection['issue_ids'])]
    for name, ident in COLLECTIONS.items():
        lines += ['', '## ' + name]
        for row in projection[name]:
            label = row.get('original', row.get('name', row.get('title')))
            lines.append(f"- {row[ident]}: {label} ({', '.join(row['issue_ids'])})")
            if name != 'studies':
                reference = json.dumps(row['source_locator'], ensure_ascii=False)
                lines.append(f"  - {row['locator_status']}: {reference}")
            if name == 'terms':
                lines.append(f"  - {row['language']} / {row['jurisdiction']} / {row['period']} / {row.get('translation', '')}")
            if name == 'researchers':
                lines.append(f"  - {row['identity_status']} / {row.get('affiliation', '')}")
                for field in ('orcid', 'openalex_id'):
                    if row.get(field):
                        lines.append(f"  - {field}: {row[field]}")
            if name == 'venues':
                lines.append(f"  - {row['kind']} / {row['language']} / {row['retrieval_status']} ({row.get('checked_at', 'not checked')})")
            if name == 'studies':
                for version in row['versions']:
                    key = version.get('document_id', version.get('candidate_id'))
                    lines.append(f"  - {key}: {version['status']} / {version['source_type']} / {version['language']}")
                    for field in ('version', 'raw_sha256', 'url', 'unresolved_reason'):
                        if version.get(field):
                            lines.append(f"    - {field}: {version[field]}")
    lines += ['', '## edges']
    for row in projection['edges']:
        lines.append(f"- {row['from']} — {row['relation']} → {row['to']}")
    lines += ['', '## language_plan']
    for row in projection['language_plan']:
        basis = ', '.join(f"{r['evidence_id']}: {r['reason']}" for r in row['reasons'])
        lines.append(f"- {row['language']}: {basis}")
    lines += ['', '## next_queries']
    for row in projection['next_queries']:
        lines.append(f"- {row['query']} ({row['language']}; {row['jurisdiction']}; {row['period']}; {row['derived_from']})")
    lines += ['', '## distribution']
    for row in projection['distribution']:
        lines.append(f"- {row['venue_id']} / {row['language']} / {row['source_type']}: "
                     f"{row['candidate']} candidates, {row['acquired']} acquired, {row['verified']} verified")
    return '\n'.join(lines) + '\n'


# Search history is a projection over discoveries, not a second corpus or an
# authority for study/edition identity. The exact response and its hash survive
# even when several discoveries later resolve to the same study.
SEARCH_EVENTS = 'search_events.jsonl'
SEARCH_STATES = ('found', 'zero', 'error', 'not_searched')
L1_SEARCH_STATES = {'found': 'searched', 'zero': 'zero', 'error': 'failed',
                    'not_searched': 'unsearched'}
KNOWN_FIELDS = ('study_ids', 'author_ids', 'term_ids')
SCOPE_FIELDS = ('task_id', 'issue_id', 'hypothesis_id', 'language', 'round')


def search_digest(value, key, *, nullable=False):
    if value is None and nullable:
        return
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{64}', value):
        raise ValueError(f'{key} requires a SHA-256 digest')


def string_list(value, key):
    if not isinstance(value, (list, tuple, set, frozenset)) or any(
            not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f'{key} requires identifiers')
    if len(set(value)) != len(value):
        raise ValueError(f'{key} includes duplicate identifiers')
    return sorted(value)


def search_known(value):
    if value is None:  # unknown start-set, not a recorded empty set
        return None
    if not isinstance(value, dict) or set(value) != set(KNOWN_FIELDS):
        raise ValueError('known requires study_ids, author_ids and term_ids')
    return {field: string_list(value[field], field) for field in KNOWN_FIELDS}


def search_scope(row):
    for key in ('task_id', 'issue_id', 'route_id', 'hypothesis_id', 'language'):
        text(row, key)
    if type(row.get('round')) is not int or row['round'] < 0:
        raise ValueError('round requires a nonnegative integer')
    return tuple(row[field] for field in SCOPE_FIELDS)


def optional_id(row, key):
    if row.get(key) is not None:
        text(row, key)


def normalized_search_url(url):
    original_url({'url': url})
    parsed = urlparse(url.strip())
    host = parsed.hostname.lower().removeprefix('www.')
    port = parsed.port
    if port is not None and (parsed.scheme, port) not in (('http', 80), ('https', 443)):
        host += f':{port}'
    return host, parsed.path.rstrip('/'), parsed.params, parsed.query


def validate_response_references(row, *, required=False):
    if required or 'response_path' in row:
        text(row, 'response_path')
        search_digest(row.get('response_hash'), 'response_hash')
    optional_id(row, 'name')
    for key in ('responses', 'attempts'):
        for child in rows(row.get(key, []), key):
            validate_response_references(child, required=True)


def validate_search_event(event):
    if not isinstance(event, dict):
        raise ValueError('search event requires an object')
    row = copy.deepcopy(event)
    search_scope(row)
    for key in ('event_id', 'query', 'actor', 'time', 'status'):
        text(row, key)
    optional_id(row, 'attempt_key')
    optional_id(row, 'provider')
    try:
        timestamp = datetime.fromisoformat(row['time'].replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError('time requires ISO timestamp with timezone') from exc
    if timestamp.tzinfo is None or 'T' not in row['time']:
        raise ValueError('time requires ISO timestamp with timezone')
    status = row['status']
    if status not in SEARCH_STATES:
        raise ValueError(f'unknown search status: {status}')
    hits = rows(row.get('hits'), 'hits')
    if status == 'found' and not hits or status in ('zero', 'not_searched') and hits:
        raise ValueError('hits incompatible with search status')
    search_digest(row.get('response_hash'), 'response_hash', nullable=status == 'not_searched')
    if status == 'not_searched' and row.get('response_hash') is not None:
        raise ValueError('not_searched must not claim a response hash')
    validate_response_references(row)
    row['known'] = search_known(row.get('known'))
    row['derived_from'] = string_list(row.get('derived_from'), 'derived_from')
    if row['event_id'] in row['derived_from']:
        raise ValueError('event cannot derive from itself')
    for hit in hits:
        for field in ('study_id', 'edition_id', 'candidate_id', 'source_id'):
            optional_id(hit, field)
        if hit.get('url') is not None:
            normalized_search_url(hit['url'])
        for field in ('author_ids', 'term_ids'):
            if field in hit:
                hit[field] = string_list(hit[field], field)
    edges = index(row.get('edges', []), 'edge_id')
    for edge in edges.values():
        for field in ('parent_study_id', 'child_id', 'relation'):
            text(edge, field)
        if edge.get('event_id') != row['event_id']:
            raise ValueError('edge event_id must identify its search event')
        location = edge.get('source_locator')
        if not isinstance(location, dict) or not location:
            raise ValueError('edge requires source_locator')
        if 'page' in location and (type(location['page']) is not int or location['page'] < 1):
            raise ValueError('source_locator page requires a positive integer')
        if 'row' in location and (type(location['row']) is not int or location['row'] < 0):
            raise ValueError('source_locator row requires a nonnegative integer')
        if 'url' in location:
            normalized_search_url(location['url'])
        if 'raw_sha256' in location:
            search_digest(location['raw_sha256'], 'source_locator raw_sha256')
        search_digest(edge.get('raw_hash'), 'edge raw_hash')
    return row


def make_search_event(*, task_id, issue_id, route_id, round, query, actor, status,
                      hits, response_hash, derived_from=(), hypothesis_id='unspecified',
                      language='und', known=None, **extra):
    event_id = extra.pop('event_id', 'search-' + uuid.uuid4().hex)
    timestamp = extra.pop('time', datetime.now(timezone.utc).isoformat())
    edges = copy.deepcopy(extra.pop('edges', []))
    for edge in rows(edges, 'edges'):
        edge.setdefault('edge_id', 'edge-' + uuid.uuid4().hex)
        edge.setdefault('event_id', event_id)
        edge.setdefault('raw_hash', response_hash)
    return validate_search_event({'event_id': event_id, 'task_id': task_id, 'issue_id': issue_id,
        'route_id': route_id, 'round': round, 'query': query, 'actor': actor, 'time': timestamp,
        'status': status, 'hits': hits, 'response_hash': response_hash, 'derived_from': derived_from,
        'hypothesis_id': hypothesis_id, 'language': language, 'known': known, 'edges': edges, **extra})


def validate_search_events(events, *, lineage=False):
    validated = [validate_search_event(row) for row in rows(events, 'events')]
    index(validated, 'event_id')
    index([edge for row in validated for edge in row.get('edges', [])], 'edge_id')
    if lineage:
        prior = set()
        for row in validated:
            for reference in row['derived_from']:
                if reference.startswith('search-') and reference not in prior:
                    raise ValueError(f'unknown prior search event: {reference}')
            prior.add(row['event_id'])
    return validated


def search_event_lines(handle):
    result = []
    for number, line in enumerate(handle, 1):
        try:
            result.append(validate_search_event(json.loads(line)))
        except (ValueError, TypeError) as exc:
            raise ValueError(f'{SEARCH_EVENTS}:{number}: {exc}') from exc
    return validate_search_events(result, lineage=True)


def verify_response_paths(output, events):
    output = Path(output).resolve()

    def verify(row, *, required=False):
        if 'response_path' in row or required:
            path = (output / text(row, 'response_path')).resolve()
            if not path.is_relative_to(output):
                raise ValueError('response_path must be inside the event output')
            search_digest(row.get('response_hash'), 'response_hash')
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row['response_hash']:
                raise ValueError(f'raw response hash differs: {path}')
        for key in ('responses', 'attempts'):
            if key in row:
                for child in rows(row[key], key):
                    verify(child, required=True)

    for event in events:
        verify(event)
        for edge in event.get('edges', []):
            if 'response_path' in edge['source_locator']:
                verify(dict(edge['source_locator'], response_hash=edge['raw_hash']), required=True)


def read_search_events(output):
    path = Path(output) / SEARCH_EVENTS
    if not path.exists():
        return []
    with path.open(encoding='utf-8') as handle:
        fcntl.flock(handle, fcntl.LOCK_SH)
        events = search_event_lines(handle)
        verify_response_paths(output, events)
        return events


_VERIFIED_LEDGERS = {}  # ledger path -> (sha256 of the verified bytes, event ids, edge ids)


def _verified_history(output, raw):
    """History and response hashes are verified once per ledger content (first load or resume); an append
    that finds the ledger exactly as this process last left it chains onto that verified state."""
    key = str((output / SEARCH_EVENTS).resolve())
    digest = hashlib.sha256(raw).hexdigest()
    state = _VERIFIED_LEDGERS.get(key)
    if state is not None and state[0] == digest:
        return state[1], state[2]
    previous = search_event_lines(io.StringIO(raw.decode('utf-8'), newline=None))
    verify_response_paths(output, previous)
    return ({row['event_id'] for row in previous},
            {edge['edge_id'] for row in previous for edge in row.get('edges', [])})


def append_search_events(output, events):
    """Validate the batch before appending; malformed history is never overwritten."""
    incoming = validate_search_events(events)
    payload = ''.join(json.dumps(event, ensure_ascii=False, allow_nan=False) + '\n' for event in incoming)
    output = Path(output)
    verify_response_paths(output, incoming)
    output.mkdir(parents=True, exist_ok=True)
    ledger = output / SEARCH_EVENTS
    with ledger.open('a+', encoding='utf-8') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        raw = ledger.read_bytes()
        event_ids, edge_ids = _verified_history(output, raw)
        for row in incoming:
            if row['event_id'] in event_ids:
                raise ValueError(f'duplicate event_id: {row["event_id"]}')
        for row in incoming:
            for edge in row.get('edges', []):
                if edge['edge_id'] in edge_ids:
                    raise ValueError(f'duplicate edge_id: {edge["edge_id"]}')
        prior = set(event_ids)
        for row in incoming:
            for reference in row['derived_from']:
                if reference.startswith('search-') and reference not in prior:
                    raise ValueError(f'unknown prior search event: {reference}')
            prior.add(row['event_id'])
        if event_ids and not raw.endswith(b'\n'):
            # A complete JSON object without its line delimiter is not a
            # safely appendable ledger, even if its contents validate.
            raise ValueError('search ledger is missing its final newline')
        handle.seek(0, os.SEEK_END)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
        _VERIFIED_LEDGERS[str(ledger.resolve())] = (
            hashlib.sha256(raw + payload.encode('utf-8')).hexdigest(), prior,
            edge_ids | {edge['edge_id'] for row in incoming for edge in row.get('edges', [])})
    return incoming


def append_search_event(output, event):
    return append_search_events(output, [event])[0]


def search_hit_id(hit):
    # Never imply edition identity from a URL or title alone.
    return hit.get('edition_id') or hit.get('candidate_id')


def search_attempt(row):
    """One query may contain independent provider/venue requests and their retries."""
    attempt = row.get('attempt_key')
    responses = row.get('responses', [])
    if attempt is None and len(responses) == 1:
        attempt = responses[0].get('name')
    return row['query'], row.get('provider'), attempt


def search_query_states(events):
    return {search_attempt(event): event['status'] for event in events}


def search_identity_keys(hit):
    """Only explicit bibliographic identifiers can relate provisional records."""
    keys = set()
    doi = hit.get('doi')
    if isinstance(doi, str):
        doi = re.sub(r'^https?://(?:dx\.)?doi\.org/', '', doi.strip().lower())
        if re.fullmatch(r'10\.\d+/.+', doi):
            keys.add('doi:' + doi)
    provider_ids = hit.get('ids')
    value = provider_ids.get('openalex') if isinstance(provider_ids, dict) else None
    if isinstance(value, str):
        work = value.rsplit('/', 1)[-1].upper()
        if re.fullmatch(r'W\d+', work):
            keys.add('openalex:' + work)
    edition = hit.get('edition_id')
    if hit.get('identity_status') == 'identifier_candidate' and isinstance(edition, str):
        if re.fullmatch(r'openalex:W\d+|doi:10\.\d+/.+', edition):
            keys.add(edition)
    return keys


def search_identity_pair(hit):
    return hit.get('study_id'), hit.get('edition_id')


def search_identity_aliases(events):
    """Conservatively reconcile co-reported identifiers, not titles or URLs.

    Explicitly registered/reported pairs remain fixed. A provider identifier
    associated with two DOIs or two explicit pairs cannot bridge them.
    """
    groups = defaultdict(list)
    explicit_studies = set()
    proposals = defaultdict(set)
    ambiguous = set()
    for event in events:
        for hit in event['hits']:
            pair = search_identity_pair(hit)
            if not all(pair):
                continue
            provisional = hit.get('identity_status') == 'identifier_candidate'
            if not provisional:
                explicit_studies.add(pair[0])
            keys = search_identity_keys(hit)
            for key in keys:
                groups[key].append((pair, provisional, keys))
    for key, members in groups.items():
        registered = {pair for pair, provisional, _ in members if not provisional}
        doi_keys = {ident for _, _, keys in members for ident in keys if ident.startswith('doi:')}
        doi_pairs = {pair for pair, provisional, keys in members if provisional
                     and pair[1].startswith('doi:') and pair[1] in keys}
        if len(registered) > 1 or len(doi_keys) > 1 or len(doi_pairs) > 1:
            ambiguous.update(pair for pair, provisional, keys in members if provisional
                             and (len(registered) > 1 or not any(k.startswith('doi:') for k in keys)))
            continue
        target = next(iter(registered or doi_pairs), None)
        if target:
            for pair, provisional, _ in members:
                if provisional and pair != target:
                    proposals[pair].add(target)
    ambiguous.update(pair for pair, targets in proposals.items() if len(targets) != 1)
    direct = {pair: next(iter(targets)) for pair, targets in proposals.items() if pair not in ambiguous}
    aliases = {}
    for pair, target in direct.items():
        visited = {pair}
        while target in direct and target not in visited:
            visited.add(target)
            target = direct[target]
        if target in visited or target in ambiguous:
            ambiguous.add(pair)
        else:
            aliases[pair] = target
    aliases = {pair: target for pair, target in aliases.items() if pair not in ambiguous}
    study_targets = defaultdict(set)
    for (study, _), (target, _) in aliases.items():
        if study not in explicit_studies:
            study_targets[study].add(target)
    known_aliases = {study: next(iter(targets)) for study, targets in study_targets.items() if len(targets) == 1}
    return aliases, known_aliases, ambiguous


def search_route_counts(events, known, threshold, *, identities=None):
    completed = [event for event in events if event['status'] in ('found', 'zero')]
    # Hits of failed searches stay in the event history and hit_count; only completed searches count.
    hits = [hit for event in completed for hit in event['hits']]
    aliases, known_aliases, ambiguous = identities or ({}, {}, set())

    def study(hit):
        pair = search_identity_pair(hit)
        if hit.get('identity_status') == 'identifier_candidate':
            if pair in ambiguous:
                return None
            pair = aliases.get(pair, pair)
        return pair[0]

    discovered = {'study_ids': {study(h) for h in hits if study(h)},
                  **{key: {value for hit in hits for value in hit.get(key, [])}
                     for key in ('author_ids', 'term_ids')}}
    latest = search_query_states(events)
    comparable = (known is not None and events[0]['issue_id'] != 'unspecified'
                  and events[0]['hypothesis_id'] != 'unspecified'
                  and events[0]['language'] != 'und'
                  and bool(completed) and all(s in ('found', 'zero') for s in latest.values()))
    if comparable:
        known = dict(known, study_ids={known_aliases.get(ident, ident) for ident in known['study_ids']})
        counts = {key: {'known': len(values & set(known[key])), 'total': len(values),
                        'new_ids': sorted(values - set(known[key]))} for key, values in discovered.items()}
    else:
        counts = {key: {'known': None, 'total': len(values), 'new_ids': None}
                  for key, values in discovered.items()}
    total = sum(counts[key]['total'] for key in ('study_ids', 'author_ids'))
    numerator = sum(counts[key]['known'] for key in ('study_ids', 'author_ids')) if comparable else None
    rate = numerator / total if comparable and total else None
    unresolved = {search_hit_id(hit) or ('hit', number)
                  for number, hit in enumerate(hits) if not study(hit)}
    status = combined_search_status(latest.values())
    source_ids = sorted({h['source_id'] for event in events for h in event['hits'] if h.get('source_id')})
    return {'event_ids': [event['event_id'] for event in events],
            'status': status, 'l1_status': L1_SEARCH_STATES[status], 'source_ids': source_ids,
            'statuses': {status: sum(event['status'] == status for event in events) for status in SEARCH_STATES},
            'comparable': comparable, 'discovered': {key: sorted(values) for key, values in discovered.items()},
            'counts': counts, 'unresolved_study_candidates': len(unresolved),
            'hit_count': sum(len(event['hits']) for event in events),
            'saturation': {'known': numerator, 'total': total, 'rate': rate, 'threshold': threshold,
                           'at_reference_threshold': rate >= threshold if rate is not None and not unresolved else None}}


def combined_search_status(states):
    """Incomplete routes cannot be described as successful merely because another query hit."""
    return next((state for state in ('error', 'not_searched', 'found', 'zero') if state in states),
                'not_searched')


def join_search_fetches(events, fetches):
    """Join by event plus edition/candidate identity; URL-only joins must be unambiguous."""
    by_event = index(events, 'event_id')
    attempts = {}
    unmatched = []
    for fetch in index(fetches, 'fetch_id').values():
        event_id = text(fetch, 'event_id')
        if event_id not in by_event:
            raise ValueError(f'unknown fetch event_id: {event_id}')
        text(fetch, 'status')
        for key in ('edition_id', 'study_id', 'candidate_id'):
            optional_id(fetch, key)
        for key in ('raw_hash', 'raw_sha256'):
            if key in fetch:
                search_digest(fetch[key], key, nullable=True)
        url = normalized_search_url(fetch['url']) if fetch.get('url') is not None else None
        hits = by_event[event_id]['hits']
        key = search_hit_id(fetch)
        if key:
            matched = [i for i, hit in enumerate(hits)
                       if (not fetch.get('edition_id') or fetch['edition_id'] == hit.get('edition_id')
                           or not hit.get('edition_id') and fetch.get('candidate_id'))
                       and (not fetch.get('candidate_id') or fetch['candidate_id'] == hit.get('candidate_id'))
                       and (not fetch.get('study_id') or hit.get('study_id') in (None, fetch['study_id']))]
        else:
            matched = [i for i, hit in enumerate(hits) if url and hit.get('url')
                       and normalized_search_url(hit['url']) == url
                       and (not fetch.get('study_id') or fetch['study_id'] == hit.get('study_id'))]
            identities = {search_hit_id(hits[i]) or ('hit', i) for i in matched}
            if len(identities) > 1:
                matched = []
        if not matched:
            unmatched.append(copy.deepcopy(fetch))
        for i in matched:
            attempts.setdefault((event_id, i), []).append(copy.deepcopy(fetch))
    histories = []
    for event in events:
        for i, hit in enumerate(event['hits']):
            history = attempts.get((event['event_id'], i), [])
            first_failure = next((f for f in history if
                f['status'] in ('error', 'failure', 'failed', 'unreachable', 'unavailable', 'network_error')
                or type(f.get('http_status')) is int and (f['http_status'] == 0 or f['http_status'] >= 400)), None)
            histories.append({'event_id': event['event_id'], 'hit_index': i,
                              'study_id': hit.get('study_id'), 'edition_id': hit.get('edition_id'),
                              'candidate_id': hit.get('candidate_id'), 'attempts': history,
                              'first_failure': first_failure, 'last_attempt': history[-1] if history else None})
    return {'histories': histories, 'unmatched_fetches': unmatched}


def project_search_events(events, *, planned=None, fetches=None, threshold=.7):
    """Produce repeatable route summaries without treating a threshold as a stop rule."""
    if type(threshold) not in (int, float) or not 0 <= threshold <= 1:
        raise ValueError('threshold requires a number in [0, 1]')
    events = validate_search_events(events, lineage=True)
    planned = copy.deepcopy(rows([] if planned is None else planned, 'planned'))
    groups = defaultdict(lambda: defaultdict(list))
    task_events = defaultdict(list)
    for event in events:
        key = search_scope(event), json.dumps(event['known'], sort_keys=True)
        groups[key][event['route_id']].append(event)
        task_events[event['task_id']].append(event)
    identities = {task: search_identity_aliases(items) for task, items in task_events.items()}
    routes, comparisons, states, next_candidates = [], [], [], []
    for (scope, frozen), grouped_routes in groups.items():
        known = json.loads(frozen)
        context = dict(zip(SCOPE_FIELDS, scope), known=known)
        summarized = {}
        for route_id, items in grouped_routes.items():
            summary = search_route_counts(items, known, threshold, identities=identities[scope[0]])
            summarized[route_id] = summary
            routes.append(dict(context, route_id=route_id, **summary))
        for i, (left, a) in enumerate(summarized.items()):
            for right, b in list(summarized.items())[i + 1:]:
                if not a['comparable'] or not b['comparable']:
                    continue
                overlap = {}
                for field in KNOWN_FIELDS:
                    x, y = set(a['discovered'][field]), set(b['discovered'][field])
                    overlap[field] = {'shared_ids': sorted(x & y), 'union_count': len(x | y),
                                      'rate': len(x & y) / len(x | y) if x | y else None}
                comparisons.append(dict(context, routes=[left, right], overlap=overlap))
    for plan in planned:
        plan.setdefault('hypothesis_id', 'unspecified')
        plan.setdefault('language', 'und')
        scope = search_scope(plan)
        if 'known' in plan:
            plan['known'] = search_known(plan['known'])
        if 'query' in plan:
            text(plan, 'query')
        matched = [row for row in events if search_scope(row) == scope and row['route_id'] == plan['route_id']
                   and ('query' not in plan or row['query'] == plan['query'])
                   and ('known' not in plan or row['known'] == plan['known'])]
        latest = search_query_states(matched)
        status = combined_search_status(latest.values())
        state = dict(plan, status=status, l1_status=L1_SEARCH_STATES[status],
                     event_ids=[row['event_id'] for row in matched],
                     query_states={query if provider is None and attempt is None else
                                   f"{query} [{':'.join(v for v in (provider, attempt) if v)}]": value
                                   for (query, provider, attempt), value in latest.items()})
        states.append(state)
        if not matched or 'not_searched' in latest.values():
            next_candidates.append(state)
    for event in events:
        if event['status'] == 'not_searched' and not any(
                event['event_id'] in row['event_ids'] for row in states):
            if not any(other['status'] != 'not_searched' and search_scope(other) == search_scope(event)
                       and other['route_id'] == event['route_id'] and search_attempt(other) == search_attempt(event)
                       and other['known'] == event['known'] for other in events):
                next_candidates.append(event)
    return {'events': events, 'routes': routes, 'comparisons': comparisons,
            'identity_aliases': [dict(task_id=task, study_id=pair[0], edition_id=pair[1],
                                      resolved_study_id=target[0], resolved_edition_id=target[1])
                                 for task, (aliases, _, _) in identities.items()
                                 for pair, target in sorted(aliases.items())],
            'identity_conflicts': [dict(task_id=task, study_id=pair[0], edition_id=pair[1])
                                   for task, (_, _, ambiguous) in identities.items() for pair in sorted(ambiguous)],
            'planned_states': states, 'next_candidates': next_candidates,
            'edges': [edge for row in events for edge in row.get('edges', [])],
            **join_search_fetches(events, [] if fetches is None else fetches)}


def load_search_rows(path):
    if path is None:
        return None
    content = Path(path).read_text(encoding='utf-8')
    try:
        value = json.loads(content)
    except json.JSONDecodeError:
        value = [json.loads(line) for line in content.splitlines() if line.strip()]
    return [value] if isinstance(value, dict) else value


def events_main(argv):
    parser = argparse.ArgumentParser(description='Append search returns or project the search history.')
    sub = parser.add_subparsers(dest='action', required=True)
    add = sub.add_parser('events-add')
    add.add_argument('output', type=Path)
    add.add_argument('input', type=Path)
    project = sub.add_parser('events-project')
    project.add_argument('output', type=Path)
    project.add_argument('--planned', type=Path)
    project.add_argument('--fetches', type=Path)
    project.add_argument('--threshold', type=float, default=.7)
    args = parser.parse_args(argv)
    if args.action == 'events-add':
        payload = args.input.read_bytes()
        incoming = json.loads(payload)
        if isinstance(incoming, dict):
            incoming = [incoming]
        digest = hashlib.sha256(payload).hexdigest()
        snapshot = Path('raw') / ('external-' + digest + '.json')
        events = []
        for row in rows(incoming, 'incoming search records'):
            if row.get('status') != 'not_searched' and 'response_hash' not in row:
                row = dict(row, response_hash=digest, response_path=str(snapshot))
            elif row.get('status') == 'not_searched':
                row = dict(response_hash=None, **row) if 'response_hash' not in row else row
            events.append(make_search_event(**row))
        # Preserve the returned bytes, before writing the ledger. Existing
        # content-addressed raw objects are never replaced.
        if any(event.get('response_path') == str(snapshot) for event in events):
            target = args.output / snapshot
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_bytes(payload)
            elif target.read_bytes() != payload:
                raise ValueError('external raw response hash collision')
        result = append_search_events(args.output, events)
    else:
        result = project_search_events(read_search_events(args.output), planned=load_search_rows(args.planned),
                                       fetches=load_search_rows(args.fetches), threshold=args.threshold)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ('events-add', 'events-project'):
        events_main(sys.argv[1:])
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('landscape', type=Path)
    parser.add_argument('--questions', type=Path, required=True, help='existing questions.tsv with issue_id column')
    parser.add_argument('--source-record', type=Path)
    parser.add_argument('--record-sha256')
    parser.add_argument('--format', choices=('json', 'markdown'), default='json')
    args = parser.parse_args()
    if bool(args.source_record) != bool(args.record_sha256):
        parser.error('--source-record and --record-sha256 must be supplied together')
    record = {'documents': []}
    if args.source_record:
        from research_search import verified_corpus_record
        record, _ = verified_corpus_record(args.source_record, args.record_sha256)
    with args.questions.open(encoding='utf-8', newline='') as handle:
        issue_ids = [row['issue_id'] for row in csv.DictReader(handle, delimiter='\t')]
    projection = project_landscape(json.loads(args.landscape.read_text(encoding='utf-8')), record, issue_ids=issue_ids)
    print(render_markdown(projection) if args.format == 'markdown' else json.dumps(projection, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
