"""Project a research-specific map over existing issue and corpus identifiers.

Input annotations remain discovery leads unless linked to an original edition.
The projection performs no retrieval, corpus registrations or source mutations.
"""
import argparse
import copy
import csv
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date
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


def main():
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
