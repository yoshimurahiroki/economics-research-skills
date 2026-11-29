"""Bounded citation discovery and local source-corpus analysis.

The caller supplies existing source I/O owners; the derived cross-research index uses the exemplar FTS owner.
"""
import bisect
import hashlib
import codecs
import copy
import json
import math
import os
import re
import subprocess
import tempfile
import time
import sys
import unicodedata
from collections import Counter
from datetime import date
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlencode, urljoin, urldefrag
from xml.parsers import expat
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from research_sources import read_record, validate_url, MAX_BYTES

DIMENSIONS = ('mechanism','estimand','identification','measurement','population')
OPENALEX = 'https://api.openalex.org/works'
EXTRACTOR_VERSION = 'canonical-page-text-v2'
MAX_PDF_PAGES = 200
MAX_EXTRACTION_SECONDS = 120
PUBLICATION_FIELDS = ('doi', 'journal', 'container_title', 'container_titles', 'series', 'publisher', 'type',
                      'year', 'publication_status', 'publication_dates', 'volume', 'issue', 'version')
JOURNAL_POLICY = Path(__file__).resolve().parents[1] / 'references' / 'journal-priority.json'
if not JOURNAL_POLICY.is_file():
    JOURNAL_POLICY = Path(__file__).resolve().with_name('journal-priority.json')


def name_key(value):
    value = unicodedata.normalize('NFKC', value).casefold().replace('&', ' and ')
    return re.sub(r'[^\w]+', '', re.sub(r'^the\s+', '', value))


def doi_key(value):
    return re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', str(value).strip(), flags=re.I).casefold()


def execution_date(as_of=None):
    if as_of is None:
        return date.today()
    if not isinstance(as_of, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', as_of):
        raise ValueError('as_of must be an ISO calendar date YYYY-MM-DD')
    return date.fromisoformat(as_of)


def search_windows(as_of=None):
    current = execution_date(as_of)
    if current.year < 11:
        raise ValueError('search execution year must be at least 11')
    year = current.year
    return {'as_of': current.isoformat(), 'year': year, 'windows': [
        {'id': 'R0', 'start_year': year-2, 'end_year': year},
        {'id': 'R1', 'start_year': year-5, 'end_year': year-3},
        {'id': 'R2', 'start_year': year-9, 'end_year': year-6},
        {'id': 'R3', 'start_year': None, 'end_year': year-10}]}


def journal_policy(fields=None, theme=None):
    """Return the requested field slice from the single stable policy owner."""
    raw = JOURNAL_POLICY.read_bytes()
    policy = json.loads(raw)
    if fields is None:
        fields = []
    if not isinstance(fields, list) or any(not isinstance(x, str) or not x.strip() for x in fields):
        raise ValueError('fields must be a list of field names or aliases')
    lookup = {name_key(alias): key for key, value in policy['fields'].items()
              for alias in [key, value['name'], *value['aliases']]}
    selected = []
    for field in fields:
        if name_key(field) not in lookup:
            raise ValueError('unknown literature field: ' + field)
        key = lookup[name_key(field)]
        if key not in selected:
            selected.append(key)
    selected_theme = None
    if theme is not None:
        matches = [key for key, row in policy['themes'].items() if name_key(theme) in
                   {name_key(key), name_key(row['name'])}]
        if len(matches) != 1:
            raise ValueError('unknown crime research theme: ' + str(theme))
        selected_theme = {'id': matches[0], **policy['themes'][matches[0]]}
        if 'crime' not in selected:
            selected.append('crime')
        for field in selected_theme.get('fields', []):
            if field not in selected:
                selected.append(field)
    groups = ['C0', 'C1', 'C2'] if 'crime' in selected else ['E0']
    ids = {key for group in groups for key in policy['groups'][group]}
    ids.update(key for field in selected for key in policy['fields'][field].get('journals', []))
    if selected_theme:
        ids.update(selected_theme['journals'])
    return {'policy_id': policy['policy_id'], 'policy_sha256': hashlib.sha256(raw).hexdigest(),
            'ordering_authority': policy['ordering_authority'], 'ranking_sources': policy['ranking_sources'],
            'fields': {key: policy['fields'][key] for key in selected},
            'field_catalog': {key: row['name'] for key, row in policy['fields'].items()} if not selected else {},
            'groups': {key: policy['groups'][key] for key in groups}, 'theme': selected_theme,
            'venues': {key: row for key, row in policy['venues'].items() if key in ids},
            'working_papers': policy['working_papers'], 'other_official_wp': policy['other_official_wp'],
            'discovery_platforms': policy['discovery_platforms'], 'recent_wp_windows': policy['recent_wp_windows']}


def search_plan(fields=None, as_of=None, theme=None):
    plan = {**search_windows(as_of), **journal_policy(fields, theme)}
    plan['search_order'] = ['R0: E0/C0 and field leaders, W1 and relevant W2',
                            'R1', 'R2', 'R3: foundations and backward/forward citations']
    for window in plan['windows']:
        until = plan['as_of'] if window['id'] == 'R0' else str(window['end_year']) + '-12-31'
        filters = {'until-pub-date': until}
        if window['start_year'] is not None:
            filters['from-pub-date'] = str(window['start_year']) + '-01-01'
        window['crossref_filters'] = filters
    return plan


def publication_details(metadata, as_of=None):
    """Keep reported dates separate; deposited/indexed dates never date a manuscript."""
    current = execution_date(as_of)
    dates = metadata.get('publication_dates', {})
    if not isinstance(dates, dict):
        raise ValueError('publication_dates must be an object')
    dated = {}
    for key, value in dates.items():
        if value is None:
            continue
        if not isinstance(value, str) or not re.fullmatch(r'\d{4}(?:-\d{2}){0,2}', value):
            raise ValueError('publication dates must retain ISO year, month or day precision')
        pieces = list(map(int, value.split('-')))
        dated[key] = date(*(pieces + [1] * (3-len(pieces))))
    status = None if metadata.get('publication_status_inferred') else metadata.get('publication_status')
    if status not in {None, 'published', 'forthcoming', 'working_paper', 'unreported'}:
        raise ValueError('publication_status must be published, forthcoming, working_paper or unreported')
    kind = metadata.get('type')
    if status in (None, 'unreported'):
        if kind in {'posted-content', 'working-paper', 'working_paper', 'preprint'}:
            status = 'working_paper'
        elif kind in {'journal-article', 'article-journal', 'article'}:
            released = [dated[k] for k in ('published_online', 'published_print', 'published', 'issued') if k in dated]
            status = ('published' if any(d <= current for d in released) else
                      'forthcoming' if released or 'accepted' in dated else 'unreported')
        else:
            status = 'forthcoming' if 'accepted' in dated else 'unreported'
    keys = (('published_online', 'published_print', 'published', 'issued')
            if status in {'published', 'forthcoming'} else ('latest_revision', 'revised', 'posted', 'wp_first_release', 'first_release', 'issued'))
    available = [(key, dated[key]) for key in keys if key in dated and dated[key] <= current]
    if not available and status == 'forthcoming' and 'accepted' in dated and dated['accepted'] <= current:
        available = [('accepted', dated['accepted'])]
    # Formal publication uses its first public date; WP selection uses the latest reported revision.
    chosen = (min(available, key=lambda x: x[1]) if status == 'published' else
              max(available, key=lambda x: x[1])) if available else None
    year = chosen[1].year if chosen else metadata.get('year')
    if year is not None and (type(year) is not int or not 1 <= year <= 9999):
        raise ValueError('publication year must be an integer calendar year')
    window = None
    if year is not None and year <= current.year:
        window = next(w['id'] for w in search_windows(current.isoformat())['windows']
                      if (w['start_year'] is None or year >= w['start_year']) and year <= w['end_year'])
    formal = next((dates[k] for k in ('published_print', 'published', 'issued', 'published_online') if k in dates), None)
    first = next((dates[k] for k in ('wp_first_release', 'first_release', 'posted') if k in dates), None)
    manuscript = next((dates[k] for k in ('latest_revision', 'revised', 'posted', 'published_online', 'published', 'issued')
                       if k in dated and dated[k] <= current), None)
    return {'status': status, 'dates': dates, 'selection_date': dates[chosen[0]] if chosen else None,
            'selection_date_field': chosen[0] if chosen else 'year' if year is not None else None,
            'selection_year': year, 'window': window, 'first_release_date': first,
            'latest_manuscript_date': manuscript,
            'formal_publication_year': int(formal[:4]) if formal and status in {'published', 'forthcoming'} else None,
            'volume': metadata.get('volume'), 'issue': metadata.get('issue')}


def venue_priority(metadata, plan, publication):
    aliases = {name_key(alias): key for key, row in plan['venues'].items()
               for alias in [row['name'], *row['aliases']]}
    names = [metadata[k] for k in ('journal', 'container_title', 'series') if isinstance(metadata.get(k), str)]
    titles = metadata.get('container_titles', [])
    if not isinstance(titles, list) or any(not isinstance(value, str) for value in titles):
        raise ValueError('container_titles must be a list of names')
    names.extend(titles)
    venue_ids = {aliases[name_key(name)] for name in names if name_key(name) in aliases}
    memberships = []
    for field, row in plan['fields'].items():
        for rank, key in enumerate(row.get('journals', []), 1):
            if key in venue_ids:
                memberships.append({'field': field, 'rank': rank, 'venue_id': key,
                                    'leading': key in row.get('leading_journals', [])})
    groups = [{'group': group, 'rank': order.index(key)+1, 'venue_id': key}
              for group, order in plan['groups'].items() for key in venue_ids if key in order]
    leading = any(row['leading'] for row in memberships) or any(
        key in field.get('leading_journals', []) for field in plan['fields'].values() for key in venue_ids)
    series_names = names + ([metadata.get('publisher', '')] if publication['status'] == 'working_paper' else [])
    series = next((row for row in plan['working_papers'] if any(name_key(name) in
                  {name_key(row['name']), *(name_key(x) for x in row['aliases'])} for name in series_names)), None)
    official = metadata.get('official_wp')
    if series is None and official is not None:
        if (not isinstance(official, dict) or not set(plan['other_official_wp']['requires']) <= set(official)
                or official.get('institution_kind') not in plan['other_official_wp']['institution_kinds']
                or any(not isinstance(official[k], str) or not official[k].strip() for k in plan['other_official_wp']['requires'])
                or not official['official_url'].startswith('https://')):
            raise ValueError('official_wp requires institution_kind, series, official_url and source basis')
        series = {'name': official['series'], 'tier': 'W2', 'rank': 5, 'url': official['official_url']}
    formal = publication['status'] in {'published', 'forthcoming'}
    top = [row for row in groups if row['group'] in {'E0', 'C0'}]
    tier = 4
    if formal and top:
        tier = 0
    elif formal and leading:
        tier = 1
    elif publication['status'] == 'working_paper' and series:
        tier = 2 if series['tier'] == 'W1' and publication['window'] in plan['recent_wp_windows'] else 3
    elif formal and (memberships or groups):
        tier = 3
    theme = plan.get('theme')
    theme_ranks = [theme['journals'].index(key)+1 for key in venue_ids if theme and key in theme['journals']]
    ranks = [row['rank'] for row in (top or memberships or groups)]
    group_order = min((list(plan['groups']).index(row['group']) for row in groups), default=0)
    if series and not formal:
        ranks = [series['rank']]
    return {'tier': tier, 'venue_ids': sorted(venue_ids), 'field_ranks': memberships, 'groups': groups,
            'venue_rank': min(ranks) if ranks else None,
            'group_order': group_order, 'theme_rank': min(theme_ranks) if theme_ranks else None,
            'working_paper': series, 'reported_venue': names[0] if names else None}


def rank_studies(record, specification, as_of=None, limit=20):
    """Rank the existing record; direct-match judgments require inspected original ranges."""
    if (not isinstance(specification, dict) or set(specification) - {'fields', 'theme', 'direct_only', 'matches', 'question'}
            or type(limit) is not int or not 1 <= limit <= 1000
            or type(specification.get('direct_only', False)) is not bool):
        raise ValueError('ranking requires fields, optional theme/question/direct_only/matches and limit 1..1000')
    plan = search_plan(specification.get('fields', []), as_of, specification.get('theme'))
    if not plan['fields']:
        raise ValueError('select at least one literature field for ranking')
    docs = record.get('documents', [])
    documents = {row['id']: row for row in docs}
    works = record.get('works', [record['work']] if 'work' in record else [])
    candidates = [(row['id'], row.get('metadata', {}), row) for row in docs]
    if not docs:
        candidates = [(str(row.get('doi') or row.get('id') or 'work:' + str(i+1)), row, {}) for i, row in enumerate(works)]
    if not candidates:
        raise ValueError('ranking requires documents or bibliographic works in the source record')
    matches = specification.get('matches', {})
    if not isinstance(matches, dict) or set(matches) - {row[0] for row in candidates}:
        raise ValueError('matches must be keyed by an existing document ID or work DOI/ID')
    ranked = []
    for ident, metadata, doc in candidates:
        match = copy.deepcopy(matches.get(ident, {'status': 'unassessed'}))
        if (not isinstance(match, dict) or match.get('status') not in {'direct', 'related', 'excluded', 'unassessed'}
                or set(match) - {'status', 'basis', 'actor', 'evidence', 'priority', 'dimensions'}
                or type(match.get('priority', 1)) is not int or match.get('priority', 1) < 1):
            raise ValueError('invalid relevance judgment for ' + ident)
        if match['status'] != 'unassessed' and any(not isinstance(match.get(k), str) or not match[k].strip() for k in ('basis', 'actor')):
            raise ValueError('a relevance judgment requires its basis and actor')
        if match['status'] == 'direct':
            if not match.get('evidence') or not isinstance(match['evidence'], list):
                raise ValueError('direct relevance requires inspected original evidence')
            for evidence in match['evidence']:
                if not isinstance(evidence, dict):
                    raise ValueError('direct relevance requires original page locators')
                source = documents.get(evidence.get('document_id', ident))
                if source is None or source['id'] != ident:
                    raise ValueError('direct relevance requires the candidate body in the current corpus')
                selected = verified_passage(source, evidence.get('page'), evidence.get('start'), evidence.get('end'))
                if not any(observation.get('current') and observation.get('raw_sha256') == source['raw_sha256']
                    and observation.get('version') == source.get('version') and any(
                        e['page'] == selected['page'] and e['start'] <= selected['start'] and e['end'] >= selected['end']
                        for e in observation.get('evidence', [])) for observation in source.get('reading_observations', [])):
                    raise ValueError('direct relevance evidence requires an explicit current reading observation')
                evidence.update(selected)
        publication = publication_details(metadata, plan['as_of'])
        venue = venue_priority(metadata, plan, publication)
        if venue['working_paper'] and not venue['venue_ids'] and publication['status'] != 'working_paper':
            publication = publication_details({**metadata, 'publication_status': 'working_paper',
                                              'publication_status_inferred': False}, plan['as_of'])
            publication['status_basis'] = 'reported institutional working-paper series'
            venue = venue_priority(metadata, plan, publication)
        ranked.append({'document_id': ident, 'paper_id': doc.get('paper_id', metadata.get('doi') or ident),
                       'version': doc.get('version', metadata.get('version')), 'raw_sha256': doc.get('raw_sha256'),
                       'title': metadata.get('title'), 'authors': metadata.get('authors', []),
                       'doi': metadata.get('doi'), 'url': metadata.get('url'), 'publication': publication,
                       'priority': venue, 'match': match, 'body_status': doc.get('body_status', 'missing'),
                       'research_selection': doc.get('research_selection'), 'metadata': metadata})
    # Only shared stable identifiers and explicitly evidenced version relations join editions.
    parents = list(range(len(ranked)))
    def root(index):
        while parents[index] != index:
            index = parents[index]
        return index
    known, by_doi, by_doc, identity_links = {}, {}, {}, []
    for i, row in enumerate(ranked):
        by_doc[row['document_id']] = i
        if row['doi']:
            by_doi[doi_key(row['doi'])] = i
        for identity in [('paper', row['paper_id']), *([('doi', doi_key(row['doi']))] if row['doi'] else [])]:
            if identity in known:
                parents[root(i)] = root(known[identity])
                identity_links.append({'documents': [row['document_id'], ranked[known[identity]]['document_id']],
                                       'basis': identity[0], 'identifier': identity[1]})
            else:
                known[identity] = i
    for i, row in enumerate(ranked):
        relations = row['metadata'].get('relations', {})
        if isinstance(relations, dict):
            for kind in ('is-preprint-of', 'has-preprint', 'is-version-of', 'has-version', 'is-identical-to'):
                for relation in relations.get(kind, []):
                    target = by_doi.get(doi_key(relation.get('id', '')))
                    if relation.get('id-type') == 'doi' and target is not None:
                        parents[root(i)] = root(target)
                        identity_links.append({'documents': [row['document_id'], ranked[target]['document_id']],
                            'basis': 'publisher_relation', 'relation': kind, 'metadata': relation,
                            'source': row['metadata'].get('metadata_response', row['metadata'].get('metadata_source'))})
        for relation in documents.get(row['document_id'], {}).get('relations', []):
            target = by_doc.get(relation.get('target', {}).get('document_id'))
            if relation['kind'] == 'version_of' and target is not None:
                parents[root(i)] = root(target)
                identity_links.append({'documents': [row['document_id'], ranked[target]['document_id']],
                                       'basis': 'source_bound_version_of', 'relation': relation})
    families = {}
    for i, row in enumerate(ranked):
        families.setdefault(root(i), []).append(row)
    studies = []
    status_order = {'published': 0, 'forthcoming': 1, 'working_paper': 2, 'unreported': 3}
    relevance_order = {'direct': 0, 'related': 1, 'unassessed': 2, 'excluded': 3}
    for versions in families.values():
        versions.sort(key=lambda row: (status_order[row['publication']['status']],
            -(row['publication']['formal_publication_year'] or row['publication']['selection_year'] or 0), row['document_id']))
        preferred = copy.deepcopy(versions[0])
        relevant = min(versions, key=lambda row: (relevance_order[row['match']['status']], row['match'].get('priority', 1)))
        preferred['match'] = relevant['match']
        preferred['match_document_id'] = relevant['document_id']
        first_dates = [row['publication']['first_release_date'] for row in versions if row['publication']['first_release_date']]
        preferred['first_release_date'] = min(first_dates) if first_dates else None
        bodies = [row for row in versions if row['body_status'] == 'available']
        preferred['latest_manuscript_document_id'] = max(bodies, key=lambda row:
            row['publication']['latest_manuscript_date'] or '')['document_id'] if bodies else None
        preferred['versions'] = [{key: row[key] for key in ('document_id', 'version', 'raw_sha256', 'doi', 'title', 'authors', 'url', 'publication', 'body_status')}
                                 for row in versions]
        version_ids = {row['document_id'] for row in versions}
        preferred['edition_reconciliation'] = {'publication_document_id': preferred['document_id'],
            'inspected_match_document_id': relevant['document_id'] if relevant['match']['status'] == 'direct' else None,
            'manuscript_document_id': preferred['latest_manuscript_document_id'],
            'identity_links': [link for link in identity_links if set(link['documents']) <= version_ids],
            'source_claims_remain_bound_to_document_id': True}
        p, m = preferred['priority'], preferred['match']
        preferred['sort_key'] = [relevance_order[m['status']], p['tier'], m.get('priority', 1),
            int(preferred['publication']['window'][1]) if preferred['publication']['window'] else 4,
            -(preferred['publication']['selection_year'] or 0), p['group_order'],
            p['theme_rank'] or 10000, p['venue_rank'] or 10000, preferred['document_id']]
        if m['status'] != 'excluded' and (not specification.get('direct_only') or m['status'] == 'direct'):
            studies.append(preferred)
    studies.sort(key=lambda row: row['sort_key'])
    for rank, row in enumerate(studies, 1):
        row['rank'] = rank
    return {'as_of': plan['as_of'], 'year': plan['year'], 'windows': plan['windows'],
            'policy_id': plan['policy_id'], 'policy_sha256': plan['policy_sha256'],
            'specification': copy.deepcopy(specification), 'candidate_count': len(candidates),
            'study_count': len(families), 'eligible_count': len(studies), 'ranked_studies': studies[:limit]}


def _priority_document_order(priority):
    order = {}
    for row in priority['ranked_studies']:
        ident = (row['match_document_id'] if row['match']['status'] == 'direct' else
                 row['latest_manuscript_document_id'] or row['document_id'])
        order[ident] = row['rank']
    return order


def _verify_original(document):
    if document.get('body_status') == 'missing' or not document.get('path'):
        raise ValueError('selected document has no original body')
    if hashlib.sha256(Path(document['path']).read_bytes()).hexdigest() != document['raw_sha256']:
        raise ValueError('selected original source hash changed: ' + document['id'])


def _verified_page_span(document, page, start, end, *, default_bounds=False, require_evidence=True):
    if type(page) is not int or not 1 <= page <= len(document['pages']):
        raise ValueError('selected page is outside the document')
    row = document['pages'][page-1]
    if require_evidence and not page_evidence_allowed(document.get('extraction', {}), row):
        if document.get('format') == 'vtt':
            raise ValueError('subtitle cue requires original-recording review before adoption')
        raise ValueError('source page requires extraction or original-image review before adoption')
    path = Path(row['text_path'])
    if not path.is_absolute():
        raise ValueError('stored extracted page path must be absolute')
    raw = path.read_bytes()
    text = raw.decode('utf-8')
    if default_bounds:
        start = 0 if start is None else start
        end = len(text) if end is None else end
    source_id = hashlib.sha256((document['id'] + '\0' + str(page)).encode()).hexdigest()
    if (hashlib.sha256(raw).hexdigest() != row['text_sha256'] or text != row['text'] or row['page'] != page
            or row['source_id'] != source_id or type(start) is not int or type(end) is not int
            or not 0 <= start < end <= len(text)):
        raise ValueError('selected extracted page or locator changed')
    quote_text = text[start:end]
    return path, {'page': page, 'start': start, 'end': end, 'source_id': source_id, 'text_sha256': row['text_sha256'],
                  'quote': quote_text, 'quote_sha256': hashlib.sha256(quote_text.encode()).hexdigest()}


def _check_saved_quote(evidence, span, kind):
    if any(evidence.get(key) != span[key] for key in ('source_id', 'text_sha256', 'quote', 'quote_sha256')):
        raise ValueError(f'stored {kind} quote or hash differs from the selected source')


def verified_passage(document, page, start=None, end=None, *, require_evidence=True):
    _verify_original(document)
    _, span = _verified_page_span(document, page, start, end, default_bounds=True, require_evidence=require_evidence)
    result = {'document_id': document['id'], 'version': document.get('version'), 'raw_sha256': document['raw_sha256'], **span}
    if (not require_evidence or document.get('format') == 'vtt') and 'extraction' in document:
        row = document['pages'][page-1]
        result.update(extractor_version=document['extractor_version'], document_validity=document['document_validity'],
                      quality=row.get('quality'), evidence_allowed=page_evidence_allowed(document['extraction'], row),
                      locators=[loc for loc in row.get('locators', []) if loc['start'] < span['end'] and loc['end'] > span['start']])
    if document.get('format') == 'vtt':
        result['subtitle'] = document['extraction']['metadata']['subtitle']
    return result


def search_paged(owner, queries, directory, per_page=20, pages=2, *, as_of=None, window=None, venue=None):
    if not isinstance(queries,list) or not queries or len(queries)>20 or any(not isinstance(q,str) or not q.strip() for q in queries) or not 1<=per_page<=100 or not 1<=pages<=10:
        raise ValueError('provide 1..20 nonempty queries, 1..100 results per page, and 1..10 pages')
    timing = search_plan([], as_of)
    filters = {}
    if window is not None:
        if window not in {'R0', 'R1', 'R2', 'R3'}:
            raise ValueError('window must be R0, R1, R2 or R3')
        filters.update(next(row['crossref_filters'] for row in timing['windows'] if row['id'] == window))
    if venue is not None and (not isinstance(venue, str) or not venue.strip()):
        raise ValueError('venue must be a nonempty Crossref container title')
    results=[]; works=[]; identities={}
    for qi,query in enumerate(queries):
        for page in range(1,pages+1):
            parameters = {'query.bibliographic':query,'rows':per_page,'offset':(page-1)*per_page}
            if filters:
                parameters['filter'] = ','.join(key + ':' + value for key, value in filters.items())
            if venue:
                parameters['query.container-title'] = venue
            try:
                batch, total, response = owner.crossref_page(parameters, directory,
                                                            f'search-{qi+1}-{page}.json', page_limit=per_page)
            except (ValueError,RuntimeError,OSError) as exc:
                fail={'query':query,'query_index':qi+1,'page':page,'status':'error','error':str(exc)}
                if isinstance(exc,owner.SourceResponseError): fail['response']=exc.response
                results.append(fail); break
            results.append({'query':query,'query_index':qi+1,'page':page,'status':'ok','response':response,'returned':len(batch),'total':total})
            for index,work in enumerate(batch):
                identity = owner.work_identity(work) or ('unresolved', qi, page, index)
                origin={'query':query,'query_index':qi+1,'page':page,'rank':(page-1)*per_page+index+1,'response':response}
                if identity in identities: works[identities[identity]]['origins'].append(origin)
                else:
                    identities[identity]=len(works); works.append({**work,'origins':[origin]})
            if len(batch)<per_page or page*per_page>=total: break
    coverage = []
    for qi, query in enumerate(queries):
        matched = [x for x in results if x['query_index'] == qi+1]
        successful = [x for x in matched if x['status'] == 'ok']
        totals = [x['total'] for x in successful]
        stable = len(set(totals)) <= 1
        coverage.append({'query':query, 'query_index':qi+1, 'pages_retrieved':len(successful),
                         'reported_totals':totals, 'stable_total':stable,
                         'complete':bool(successful and stable and not any(x['status'] == 'error' for x in matched) and (successful[-1]['page']*per_page >= successful[-1]['total'] or successful[-1]['returned'] < per_page))})
    record={'source':'Crossref','queries':queries,'per_page':per_page,'maximum_pages':pages,'pages':results,'coverage':coverage,
            'as_of':timing['as_of'], 'window':window, 'filters':filters, 'venue_query':venue,
            'works':works,'returned':len(works),'status':'partial' if any(x['status']=='error' for x in results) else 'ok'}
    owner.save_record(directory,record); return record


def citations(owner, doi, directory, per_page=20, pages=2):
    if not 1<=per_page<=100 or not 1<=pages<=10: raise ValueError('per-page must be 1..100 and pages 1..10')
    doi=owner.normalize_doi(doi)
    url=OPENALEX+'/https://doi.org/'+quote(doi,safe='/')+'?'+urlencode({'select':'id,doi,title,referenced_works,cited_by_count'})
    work,work_response=owner.get_json(url,directory,'citation-root.json')
    if not isinstance(work,dict) or not re.fullmatch(r'https://openalex\.org/W\d+',work.get('id','')) or owner.normalize_doi(work.get('doi'))!=doi or not isinstance(work.get('referenced_works'),list):
        raise owner.SourceResponseError('OpenAlex returned an invalid root work',work_response)
    wid=work['id'].rsplit('/',1)[1]; backward=work['referenced_works']
    resolved = {}; backward_responses=[]; failures=[]
    if any(not isinstance(x,str) or not re.fullmatch(r'https://openalex\.org/W\d+',x) for x in backward):
        raise owner.SourceResponseError('invalid referenced work identifier',work_response)
    chunk_size=min(per_page,25)
    for offset in range(0,min(len(backward),chunk_size*pages),chunk_size):
        chosen=backward[offset:offset+chunk_size]
        selector='|'.join(x.rsplit('/',1)[1] for x in chosen)
        target=OPENALEX+'?'+urlencode({'filter':'openalex:'+selector,'per-page':chunk_size,'page':1,'select':'id,doi,title,publication_year'})
        response=None
        try:
            payload,response=owner.get_json(target,directory,f'citations-backward-{offset//chunk_size+1}.json')
            if not isinstance(payload,dict) or not isinstance(payload.get('results'),list): raise ValueError('invalid OpenAlex referenced-work page')
            for item in payload['results']:
                if not isinstance(item,dict) or item.get('id') not in chosen or item['id'] in resolved: raise ValueError('unexpected or duplicate referenced work')
                resolved[item['id']]={'work':item,'response':response}
            backward_responses.append({'requested':chosen,'returned':len(payload['results']),'response':response})
        except (ValueError,RuntimeError,OSError) as exc:
            failure={'direction':'backward','offset':offset,'error':str(exc)}
            if isinstance(exc,owner.SourceResponseError): failure['response']=exc.response
            elif response is not None: failure['response']=response
            failures.append(failure); break
    forward=[]; responses=[]
    for page in range(1,pages+1):
        url=OPENALEX+'?'+urlencode({'filter':'cites:'+wid,'per-page':per_page,'page':page,'select':'id,doi,title,publication_year,referenced_works'})
        response=None
        try:
            payload,response=owner.get_json(url,directory,f'citations-forward-{page}.json')
            if not isinstance(payload,dict) or not isinstance(payload.get('results'),list) or not isinstance(payload.get('meta'),dict): raise ValueError('invalid OpenAlex citing-work page')
            batch=payload['results']; meta=payload['meta']
            if meta.get('page')!=page or meta.get('per_page')!=per_page or not isinstance(meta.get('count'),int): raise ValueError('invalid OpenAlex citation pagination')
            for item in batch:
                if not isinstance(item,dict) or not isinstance(item.get('id'),str) or work['id'] not in item.get('referenced_works',[]): raise ValueError('citing work does not link to root')
            ids={x['id'] for x in forward}
            if any(item['id'] in ids for item in batch) or len({x['id'] for x in batch})!=len(batch): raise ValueError('duplicate citing work across pages')
            forward.extend(batch);responses.append({'page':page,'response':response,'returned':len(batch),'total':meta['count']})
        except (ValueError,RuntimeError,OSError) as exc:
            failure={'direction':'forward','page':page,'error':str(exc)}
            if isinstance(exc,owner.SourceResponseError): failure['response']=exc.response
            elif response is not None: failure['response']=response
            failures.append(failure); break
        if len(batch)<per_page or page*per_page>=meta['count']:break
    requested_backward=sum(len(x['requested']) for x in backward_responses)
    backward_complete = len(resolved) == len(backward) and not any(x['direction'] == 'backward' for x in failures)
    forward_totals = [x['total'] for x in responses]
    forward_complete = bool(responses and len(set(forward_totals)) == 1 and len(forward) >= forward_totals[-1]
                            and not any(x['direction'] == 'forward' for x in failures))
    coverage={'backward':{'total_ids':len(backward), 'requested':requested_backward, 'resolved':len(resolved),
                          'complete':backward_complete, 'bounded_prefix':chunk_size*pages},
              'forward':{'returned':len(forward),'reported_totals':forward_totals,'complete':forward_complete,
                         'maximum_pages':pages, 'per_page':per_page}}
    record={'source':'OpenAlex','requested_doi':doi,'root':work,'root_response':work_response,'coverage':coverage,
            'backward':[{'referenced_work_id':x,'source_response':work_response, 'resolved':resolved.get(x)} for x in backward],
            'backward_responses':backward_responses,
            'forward':forward,'forward_responses':responses,'failures':failures,'per_page':per_page,'maximum_pages':pages,
            'returned':len(forward),'status':'partial' if failures else 'ok'}
    owner.save_record(directory,record);return record


def lf(text):
    return text.replace('\r\n', '\n').replace('\r', '\n')


def decode_source(raw, kind, content_type=None, charset=None):
    """Prefer explicit declarations; a guessed or lossy decoding is reviewable, not evidence."""
    declarations = []
    for mark, codec in ((codecs.BOM_UTF32_LE, 'utf-32'), (codecs.BOM_UTF32_BE, 'utf-32'),
                        (codecs.BOM_UTF8, 'utf-8-sig'), (codecs.BOM_UTF16_LE, 'utf-16'),
                        (codecs.BOM_UTF16_BE, 'utf-16')):
        if raw.startswith(mark):
            declarations.append(('bom', codec))
            break
    if not declarations and kind in {'xml', 'jats'}:
        for prefix, codec in ((b'\x00\x00\x00<', 'utf-32-be'), (b'<\x00\x00\x00', 'utf-32-le'),
                              (b'\x00<\x00?', 'utf-16-be'), (b'<\x00?\x00', 'utf-16-le')):
            if raw.startswith(prefix):
                declarations.append(('xml_signature', codec))
                break
    if charset:
        declarations.append(('specified', charset))
    match = re.search(r'charset\s*=\s*["\']?([\w.-]+)', content_type or '', re.I)
    if match:
        declarations.append(('http', match[1]))
    # A BOM permits reading declarations even in UTF-16/32 documents.
    prefix = raw[:8192].decode(declarations[0][1] if declarations and declarations[0][0] in {'bom', 'xml_signature'}
                               else 'ascii', errors='ignore')
    if kind == 'html':
        for tag in re.findall(r'<meta\b[^>]*>', prefix, re.I):
            match = re.search(r'charset\s*=\s*["\']?([\w.-]+)', tag, re.I)
            if match:
                declarations.append(('html', match[1]))
    elif kind in {'jats', 'xml'}:
        match = re.match(r'\s*<\?xml[^>]*encoding\s*=\s*["\']([\w.-]+)', prefix, re.I)
        if match:
            declarations.append(('xml', match[1]))
    issues, known = [], []
    aliases = {'windows-31j': 'cp932', 'x-sjis': 'shift_jis', 'x-euc-jp': 'euc_jp'}
    for origin, value in declarations:
        value = aliases.get(value.lower(), value)
        try:
            codec = codecs.lookup(value).name
            # Only text codecs are eligible (not compression/escape transforms).
            if (not getattr(codecs.lookup(value), '_is_text_encoding', False)
                    or codec in {'unicode-escape', 'raw-unicode-escape', 'idna', 'punycode'}):
                raise LookupError(value)
            known.append((origin, codec))
        except LookupError:
            issues.append('unknown_charset:' + origin)
    equivalent = lambda c: c.replace('-sig', '').removesuffix('-le').removesuffix('-be')
    if len({equivalent(c) for _, c in known}) > 1:
        issues.append('conflicting_charset')
    origin, codec = known[0] if known else ('default', 'utf-8')
    errors = 0
    try:
        text = raw.decode(codec)
    except (UnicodeError, LookupError):
        if not known:
            errors = raw.decode('utf-8', errors='replace').count('\ufffd')
            # Single-byte fallback preserves every byte but does not assert its language.
            origin, codec, text = 'fallback', 'latin-1', raw.decode('latin-1')
            issues.append('ambiguous_charset')
        else:
            try:
                text = raw.decode(codec, errors='replace')
                errors = text.count('\ufffd')
            except (UnicodeError, LookupError):
                origin, codec, text = 'fallback', 'latin-1', raw.decode('latin-1')
            issues.append('decode_error')
    if '\x00' in text:
        issues.append('embedded_nul')
    return lf(text), {'codec': codec, 'origin': origin, 'declarations': declarations,
                      'error_count': errors, 'issues': issues, 'encoding': 'utf-8', 'newline': 'LF'}


class TextLocations:
    """Build exact Unicode half-open locators in the derived, LF-normalized page."""
    def __init__(self):
        self.parts, self.locators = [], []
        self.length = 0

    def add(self, text):
        text = lf(text)
        self.parts.append(text)
        self.length += len(text)

    def locate(self, kind, start, **fields):
        if self.length > start:
            self.locators.append({'kind': kind, 'start': start, 'end': self.length, **fields})

    @property
    def text(self):
        return ''.join(self.parts)


class VisibleHTML(HTMLParser):
    hidden_tags = {'script', 'style', 'noscript', 'template', 'head', 'nav', 'iframe'}
    blocks = {'p', 'div', 'section', 'article', 'main', 'li', 'br', 'tr', 'table', 'caption',
              'blockquote', 'pre', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
    void = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}

    def __init__(self, source_url=None):
        super().__init__(convert_charrefs=True)
        self.body = TextLocations()
        self.parts = self.body.parts
        self.source_url = source_url
        self.stack, self.hidden = [], 0
        self.metadata = {}
        self.title_parts = []
        self.section = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta' and not any(t in {'script', 'style', 'template'} for t, *_ in self.stack):
            key = (attrs.get('name') or attrs.get('property') or '').lower()
            aliases = {'og:title': 'citation_title', 'dc.title': 'citation_title', 'author': 'citation_author',
                       'dc.creator': 'citation_author', 'article:published_time': 'citation_publication_date',
                       'date': 'citation_publication_date', 'dc.date': 'citation_publication_date', 'dc.identifier.doi': 'citation_doi'}
            field = aliases.get(key, key)
            if field in {'citation_title', 'citation_doi', 'citation_author', 'citation_publication_date'}:
                value = attrs.get('content')
                if key.startswith('citation_') or field not in self.metadata:
                    self.metadata[field] = value or ''
        hides = (tag in self.hidden_tags or 'hidden' in attrs or attrs.get('aria-hidden') == 'true'
                 or tag in {'footer', 'aside'} and not any(t in {'article', 'main'} for t, *_ in self.stack)
                 or bool(re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)', attrs.get('style') or '', re.I)))
        if not self.hidden and not hides:
            if tag in self.blocks:
                self.body.add('\n\n')
            elif tag in {'td', 'th'}:
                self.body.add('\t')
        if tag not in self.void:
            self.stack.append((tag, hides, self.body.length, attrs))
            self.hidden += hides

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.void:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        match = next((i for i in range(len(self.stack)-1, -1, -1) if self.stack[i][0] == tag), None)
        if match is None:
            return
        for name, hides, start, attrs in reversed(self.stack[match:]):
            if not self.hidden:
                fields = {'element_id': attrs['id']} if attrs.get('id') else {}
                if re.fullmatch(r'h[1-6]', name):
                    self.section = 'section-' + str(len(self.body.locators)+1)
                    self.body.locate('heading', start, level=int(name[1]), section_id=self.section, **fields)
                elif name in {'section', 'table', 'caption', 'p', 'tr'}:
                    self.body.locate({'p': 'paragraph', 'tr': 'table_row'}.get(name, name), start,
                                     section_id=self.section, **fields)
                elif name == 'a' and attrs.get('href'):
                    href = attrs['href']
                    try:
                        target, fragment = urldefrag(urljoin(self.source_url or '', href))
                        url = validate_url(target)
                    except ValueError:
                        pass
                    else:
                        self.body.locate('link', start, url=url, href=href, fragment=fragment, **fields)
                if name in self.blocks:
                    self.body.add('\n\n')
            self.hidden -= hides
        del self.stack[match:]

    def handle_data(self, data):
        if not self.hidden:
            self.body.add(data)
        elif self.stack and self.stack[-1][0] == 'title' and not any(
                t in {'script', 'style', 'template'} for t, *_ in self.stack):
            self.title_parts.append(data)

    def close(self):
        super().close()
        while self.stack:
            self.handle_endtag(self.stack[-1][0])
        headings = sorted((loc for loc in self.body.locators if loc['kind'] == 'heading'), key=lambda loc: loc['start'])
        for index, heading in enumerate(headings):
            end = next((loc['start'] for loc in headings[index+1:] if loc['level'] <= heading['level']), self.body.length)
            self.body.locators.append({**heading, 'kind': 'section', 'end': end})


def structured_xml(text):
    """Parse bounded JATS with no entity expansion or external reads."""
    parser = expat.ParserCreate()
    depth = count = 0

    def reject(*_):
        raise ValueError('XML entity declaration or external reference')

    def start(*_):
        nonlocal depth, count
        depth += 1
        count += 1
        if depth > 100 or count > 150000:
            raise ValueError('XML structure exceeds limit')

    def end(*_):
        nonlocal depth
        depth -= 1

    parser.EntityDeclHandler = parser.ExternalEntityRefHandler = reject
    parser.StartElementHandler, parser.EndElementHandler = start, end
    # Decode once under the recorded charset; an XML encoding declaration no
    # longer describes the derived Unicode input.
    text = re.sub(r'^\s*<\?xml[^?]*\?>', '', text, count=1)
    parser.Parse(text, True)
    root = ET.fromstring(text)
    for node in root.iter():
        node.tag = node.tag.rsplit('}', 1)[-1]
    locations = TextLocations()
    metadata = root.find('.//article-meta')
    dois = [] if metadata is None else [doi_key(''.join(n.itertext())) for n in metadata.findall('article-id')
                                        if n.get('pub-id-type') == 'doi']
    title = None if metadata is None else metadata.find('title-group/article-title')
    title = ''.join(title.itertext()) if title is not None else None
    containers = {'body', 'back', 'sec', 'abstract', 'ref-list', 'table-wrap', 'table', 'thead', 'tbody', 'tr', 'fn-group'}
    names = {'sec': 'section', 'title': 'heading', 'p': 'paragraph', 'ref-list': 'references', 'ref': 'reference',
             'table-wrap': 'table', 'tr': 'table_row', 'fn': 'footnote', 'disp-formula': 'equation',
             'inline-formula': 'equation', 'td': 'cell', 'th': 'cell'}

    def visit(node):
        tag = node.tag
        offset = locations.length
        if node.text:
            locations.add(node.text)
        for child in node:
            visit(child)
            if child.tail:
                locations.add(child.tail)
            elif tag in {'element-citation', 'person-group', 'name'}:
                locations.add(' ')
        if tag in names or tag in containers:
            locations.locate(names.get(tag, tag), offset, **({'element_id': node.get('id')} if node.get('id') else {}))
            if tag in {'td', 'th'}:
                locations.add('\t')
            elif tag != 'inline-formula':
                locations.add('\n\n')

    if title:
        locations.add(title + '\n\n')
    if metadata is not None:
        for abstract in metadata.findall('abstract'):
            visit(abstract)
    body = root.find('.//body')
    back = root.find('.//back')
    if body is not None:
        visit(body)
    if back is not None:
        visit(back)
    if metadata is None and body is None and back is None:
        visit(root)
    return locations, {'title': title, 'dois': dois, 'body_present': body is not None and bool(''.join(body.itertext()).strip()),
                       'article': root.tag == 'article' or metadata is not None}


def extraction_options(options=None):
    result = {'charset': None, 'ocr_language': 'eng', 'max_pages': MAX_PDF_PAGES,
              'timeout': 60, 'short_verification': None, 'image_checks': []}
    if options is not None:
        if not isinstance(options, dict) or set(options) - result.keys() - {'video_checks'}:
            raise ValueError('unknown extraction option')
        result.update(options)
    if (result['charset'] is not None and not isinstance(result['charset'], str)
            or result['ocr_language'] is not None and (not isinstance(result['ocr_language'], str)
                or not re.fullmatch(r'[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*', result['ocr_language']))
            or type(result['max_pages']) is not int or not 1 <= result['max_pages'] <= MAX_PDF_PAGES
            or type(result['timeout']) is not int or not 1 <= result['timeout'] <= MAX_EXTRACTION_SECONDS):
        raise ValueError('invalid charset, OCR language, page limit or extraction timeout')
    short = result['short_verification']
    if short is not None and (not isinstance(short, dict) or set(short) != {'actor', 'reason', 'locator', 'raw_sha256', 'text_sha256'}
            or any(not isinstance(short[k], str) or not short[k].strip() for k in ('actor', 'reason', 'raw_sha256', 'text_sha256'))
            or not isinstance(short['locator'], dict) or set(short['locator']) != {'page', 'start', 'end'}
            or any(type(v) is not int for v in short['locator'].values())):
        raise ValueError('short verification requires actor, reason, locator and original/page hashes')
    for key in ('image_checks', 'video_checks'):
        checks = result.get(key, [])
        if not isinstance(checks, list) or any(not isinstance(c, dict) or set(c) != {
                'page', 'raw_sha256', 'text_sha256', 'actor', 'basis'} or type(c['page']) is not int or c['page'] < 1
                or any(not isinstance(c[k], str) or not c[k].strip() for k in ('raw_sha256', 'text_sha256', 'actor', 'basis'))
                for c in checks) or len({c['page'] for c in checks}) != len(checks):
            raise ValueError(f'{key.replace("_", " ")} require distinct pages, original and page hashes, actor and basis')
    return result


def page_text(number, text, method, *, locators=None, complete=True, needs_review=False, confidence='unknown', receipt=None):
    text = lf(text)
    return {'page': number, 'text': text, 'text_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
            'locators': locators or [], 'quality': {'method': method, 'confidence': confidence,
            'complete': complete, 'needs_review': needs_review, 'receipt': receipt}}


def processing_receipt(processor, call, deadline, *, version_output=False, **kwargs):
    receipt = {'processor': processor, 'status': 'error'}
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return None, {**receipt, 'reason': 'time_limit'}
    try:
        result = subprocess.run(call, capture_output=True, check=True, timeout=remaining, **kwargs)
    except FileNotFoundError:
        return None, {**receipt, 'reason': 'missing_dependency'}
    except subprocess.TimeoutExpired:
        return None, {**receipt, 'reason': 'time_limit'}
    except subprocess.CalledProcessError as error:
        return None, {**receipt, 'reason': 'processor_failed', 'exit_code': error.returncode}
    except OSError:
        return None, {**receipt, 'reason': 'processor_unavailable'}
    return (result.stderr or result.stdout if version_output else result.stdout), {**receipt, 'status': 'ok', 'exit_code': 0}


# Run the existing exemplar extractor only on the missing page. Its in-process
# MuPDF/Tesseract call can block; a fixed subprocess gives it the shared deadline.
OCR_WORKER = r"""
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import exemplars
try:
    pdf = exemplars.pymupdf_module()
except RuntimeError:
    print(json.dumps({'error': 'missing_pymupdf'})); sys.exit(0)
try:
    with pdf.open(sys.argv[2]) as original, pdf.open() as single:
        n = int(sys.argv[3])-1
        single.insert_pdf(original, from_page=n, to_page=n)
        single.save(sys.argv[4])
    page = exemplars.extract_pdf(Path(sys.argv[4]), sys.argv[5])[0]
    print(json.dumps({'page': page, 'tool_version': getattr(pdf, '__version__', 'unknown')}))
except RuntimeError:
    print(json.dumps({'error': 'ocr_or_language_data_unavailable'}))
"""


def pdf_pages(raw, options):
    if not raw.lstrip().startswith(b'%PDF-'):
        return [], [{'processor': 'pdftotext', 'status': 'error', 'reason': 'format_mismatch'}], {}
    deadline = time.monotonic() + options['timeout']
    output, receipt = processing_receipt('pdftotext', ['pdftotext', '-layout', '-enc', 'UTF-8', '-f', '1',
        '-l', str(options['max_pages'] + 1), '-', '-'], deadline, input=raw)
    receipts = [receipt]
    if output is None:
        return [], receipts, {}
    version, _ = processing_receipt('pdftotext-version', ['pdftotext', '-v'], min(deadline, time.monotonic()+2),
                                    version_output=True)
    receipt['tool_version'] = (version.decode('utf-8', errors='replace').splitlines() or ['unknown'])[0] if version else 'unknown'
    # Preserve the title/author previously provided by the fetch extractor.
    # pdfinfo belongs to the same Poppler installation and is optional metadata.
    info, info_receipt = processing_receipt('pdfinfo', ['pdfinfo', '-'], min(deadline, time.monotonic()+2), input=raw)
    meta = {'metadata_receipt': info_receipt}
    if info is not None:
        fields = dict(line.split(':', 1) for line in info.decode('utf-8', errors='replace').splitlines() if ':' in line)
        for field, key in (('Title', 'title'), ('Author', 'citation_author')):
            if fields.get(field, '').strip():
                meta[key] = fields[field].strip()
        if fields.get('Pages', '').strip().isdigit():
            meta['physical_page_count'] = int(fields['Pages'].strip())
    try:
        texts = output.decode('utf-8').split('\f')
    except UnicodeDecodeError:
        receipt.update(status='error', reason='invalid_processor_output')
        return [], receipts, meta
    if texts and texts[-1] == '':
        texts.pop()
    observed = meta.get('physical_page_count')
    if observed is not None and len(texts) != min(observed, options['max_pages'] + 1):
        receipts.append({'processor': 'pdftotext', 'status': 'error', 'reason': 'page_count_mismatch',
                         'physical_page_count': observed, 'extracted_page_count': len(texts)})
    if len(texts) > options['max_pages']:
        receipts.append({'processor': 'pdftotext', 'status': 'error', 'reason': 'page_limit'})
        texts = texts[:options['max_pages']]
    pages = []
    exemplar_dir = Path(__file__).resolve().parents[2] / 'econ-writing' / 'scripts'
    with tempfile.TemporaryDirectory() as temporary:
        original = Path(temporary) / 'source.pdf'
        for number, text in enumerate(texts, 1):
            if text.strip():
                pages.append(page_text(number, text, 'pdftotext', receipt=receipt, needs_review='\ufffd' in text))
                continue
            if options['ocr_language'] is None:
                failure = {'processor': 'exemplars.extract_pdf', 'status': 'error', 'reason': 'ocr_disabled'}
                pages.append(page_text(number, '', 'ocr', complete=False, needs_review=True, receipt=failure))
                receipts.append(failure)
                continue
            if not original.exists():
                original.write_bytes(raw)
            single = Path(temporary) / f'page-{number}.pdf'
            result, ocr_receipt = processing_receipt('exemplars.extract_pdf', [sys.executable, '-I', '-c', OCR_WORKER,
                str(exemplar_dir), str(original), str(number), str(single), options['ocr_language']], deadline)
            receipts.append(ocr_receipt)
            locations = TextLocations()
            try:
                data = json.loads(result) if result is not None else {}
                if data.get('error'):
                    ocr_receipt.update(status='error', reason=data['error'])
                elif result is not None:
                    ocr_receipt['tool_version'] = data.get('tool_version', 'unknown')
                    ocr_receipt['ocr_used'] = data['page'].get('ocr', 'unknown')
                    for block in data['page']['blocks']:
                        if not block['text'].strip():
                            continue
                        start = locations.length
                        locations.add(block['text'])
                        locations.locate(block['kind'], start, bbox=block['bbox'], coordinate_unit='pt')
                        locations.add('\n\n')
            except (ValueError, KeyError, TypeError):
                ocr_receipt.update(status='error', reason='invalid_processor_output')
            complete = ocr_receipt['status'] == 'ok' and bool(locations.text.strip())
            if not complete and ocr_receipt['status'] == 'ok':
                ocr_receipt.update(status='error', reason='empty_ocr')
            pages.append(page_text(number, locations.text, 'ocr', locators=locations.locators,
                                   complete=complete, needs_review=True, receipt=ocr_receipt))
    return pages, receipts, meta


def subtitle_metadata(value):
    """Validate the declared track and recording identity without accessing the network."""
    required = {'original_language', 'language', 'track_type', 'selection_reason', 'video_url', 'subtitle_version'}
    if (not isinstance(value, dict) or not required <= value.keys()
            or value.keys() - required - {'requested_language'}
            or any(not isinstance(value[k], str) or not value[k].strip() for k in required)
            or value['track_type'] not in {'manual', 'auto', 'translated'}):
        raise ValueError('subtitle requires original language, track language/type, selection reason, recording URL and version')
    for key in ('original_language', 'language', 'requested_language'):
        lang = value.get(key)
        if key == 'requested_language' and lang is None:
            continue
        if not isinstance(lang, str) or not re.fullmatch(r'[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*', lang):
            raise ValueError('subtitle language must be an explicit language tag')
    return {**value, 'video_url': validate_url(value['video_url'])}


def subtitle_identity(value):
    return tuple(value.get(k) for k in ('original_language', 'language', 'track_type', 'video_url', 'subtitle_version'))


def vtt_timestamp(value):
    match = re.fullmatch(r'(?:(\d{2,}):)?([0-5]\d):([0-5]\d)\.(\d{3})', value, re.ASCII)
    if not match:
        raise ValueError('invalid WebVTT timestamp')
    hours, minutes, seconds, milliseconds = (int(x or '0') for x in match.groups())
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + milliseconds


def vtt_pages(text, subtitle, raw_hash, options):
    """Keep each cue's half-open time range and text offsets, including overlapping cues."""
    lines = text.split('\n')
    if (not re.fullmatch(r'WEBVTT(?:[ \t]+[^\n]*)?', lines[0]) or '-->' in lines[0]
            or not any(not line.strip() for line in lines) or '\x00' in text):
        raise ValueError('invalid WebVTT header')
    header_end = next(i for i, line in enumerate(lines) if not line.strip())
    if any('-->' in line for line in lines[:header_end]):
        raise ValueError('WebVTT header requires a blank line before cues')
    # HLS segment timestamps need a separate recording timeline mapping.
    if any('X-TIMESTAMP-MAP' in line.upper() for line in lines[:header_end]):
        raise ValueError('WebVTT timestamp map requires a recording timeline')
    cue_blocks = re.split(r'\n[ \t]*\n(?:[ \t]*\n)*', '\n'.join(lines[header_end + 1:]).strip('\n'))
    requires_review = (subtitle['track_type'] != 'manual'
                       or subtitle['language'].casefold() != subtitle['original_language'].casefold())
    checks = {c['page']: c for c in options.get('video_checks', [])}
    pages, last_start = [], -1
    for block in cue_blocks:
        cue = block.split('\n')
        if not block.strip() or re.match(r'^NOTE(?:[ \t]|$)', cue[0]):
            continue
        if cue[0] in {'STYLE', 'REGION'} and not pages and '-->' not in block:
            continue
        timing_index = 0 if '-->' in cue[0] else 1
        if len(cue) <= timing_index + 1:
            raise ValueError('WebVTT cue requires a time range and text')
        timing = re.fullmatch(r'([^ \t]+)[ \t]+-->[ \t]+([^ \t]+)(?:[ \t]+[^\n]*)?', cue[timing_index])
        if not timing or '-->' in cue[timing_index].partition('-->')[2]:
            raise ValueError('invalid WebVTT cue time range')
        start_ms, end_ms = map(vtt_timestamp, timing.groups())
        if start_ms < last_start or end_ms <= start_ms:
            raise ValueError('WebVTT cue times must be ordered with positive duration')
        last_start = start_ms
        payload = '\n'.join(cue[timing_index + 1:])
        if '-->' in payload:
            raise ValueError('invalid WebVTT cue text')
        # Strip the defined cue markup rather than arbitrary angle-bracketed
        # strings, which may be economic equations; decode escaped characters.
        payload = unescape(re.sub(
            r'</?(?:b|i|u|ruby|rt|c(?:\.[^>\s]+)*|v(?:[ \t]+[^>]+)?|lang(?:[ \t]+[^>]+)?)>'
            r'|<(?:\d{2,}:)?[0-5]\d:[0-5]\d\.\d{3}>', '', payload))
        if not payload.strip():
            raise ValueError('WebVTT cue has no text')
        locator = {'kind': 'timestamp', 'start': 0, 'end': len(payload), 'start_ms': start_ms, 'end_ms': end_ms}
        if timing_index:
            locator['cue_id'] = cue[0]
        page = page_text(len(pages) + 1, payload, 'vtt', locators=[locator], needs_review=requires_review)
        check = checks.get(page['page'])
        if (requires_review and check and check['raw_sha256'] == raw_hash
                and check['text_sha256'] == page['text_sha256']):
            page['quality'].update(needs_review=False, video_check=check)
        page['quality'].update(language=subtitle['language'], track_type=subtitle['track_type'])
        pages.append(page)
    if not pages:
        raise ValueError('WebVTT contains no cues')
    return pages


def extract_vtt(raw, subtitle, options):
    subtitle = subtitle_metadata(subtitle)
    raw_hash = hashlib.sha256(raw).hexdigest()
    pages, receipts, issues = [], [], []
    decoding = {'codec': 'utf-8-sig' if raw.startswith(codecs.BOM_UTF8) else 'utf-8',
                'origin': 'webvtt', 'declarations': [], 'error_count': 0, 'issues': [],
                'encoding': 'utf-8', 'newline': 'LF'}
    try:
        text = lf(raw.decode('utf-8-sig'))
    except UnicodeDecodeError:
        issues.append('invalid_vtt_encoding')
        decoding['issues'] = issues.copy()
        decoding['error_count'] = raw.decode('utf-8-sig', errors='replace').count('\ufffd')
    else:
        try:
            pages = vtt_pages(text, subtitle, raw_hash, options)
        except ValueError as exc:
            issues.append('invalid_vtt')
            receipts.append({'processor': 'vtt', 'status': 'error', 'reason': str(exc)})
    if issues and not receipts:
        receipts.append({'processor': 'vtt', 'status': 'error', 'reason': issues[0]})
    validity = 'error' if not pages else 'needs_review' if any(p['quality']['needs_review'] for p in pages) else 'valid'
    return {'kind': 'vtt', 'raw_sha256': raw_hash, 'extractor_version': EXTRACTOR_VERSION,
            'document_validity': validity, 'issues': issues, 'decoding': decoding, 'metadata': {'subtitle': subtitle},
            'verified_short': False, 'short_verification': None, 'receipts': receipts, 'options': options,
            'pages': pages, 'evidence_allowed': any(not p['quality']['needs_review'] for p in pages), 'complete': bool(pages),
            'text': '\n\n'.join(p['text'] for p in pages)}


def source_kind(raw, kind, content_type):
    if kind != 'auto':
        if kind not in {'text', 'html', 'pdf', 'xml', 'jats', 'vtt'}:
            raise ValueError('format must be text, html, pdf, xml, jats or vtt')
        return kind
    media = (content_type or '').split(';')[0].lower().strip()
    prefix = raw.removeprefix(codecs.BOM_UTF8).lstrip()[:200].lower()
    if prefix.startswith(b'%pdf-') or media == 'application/pdf':
        return 'pdf'
    if media in {'text/html', 'application/xhtml+xml'}:
        return 'html'
    if media in {'application/xml', 'text/xml', 'application/jats+xml'} or prefix.startswith((b'<?xml', b'<article')):
        return 'xml'
    if media == 'text/plain':
        return 'text'
    return 'html'


def extract_source(raw, kind, *, source_url=None, content_type=None, expected_doi=None, options=None, subtitle=None):
    """Extract a versioned derived body without altering the original bytes."""
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError('original must be bytes within the source size limit')
    opts = extraction_options(options)
    kind = source_kind(raw, kind, content_type)
    if kind == 'vtt':
        return extract_vtt(raw, subtitle, opts)
    raw_hash = hashlib.sha256(raw).hexdigest()
    pages, receipts, decoding, metadata, issues = [], [], None, {}, []
    diagnostic_text = ''
    if kind == 'pdf':
        pages, receipts, metadata = pdf_pages(raw, opts)
        if any(r.get('reason') == 'page_count_mismatch' for r in receipts):
            issues.append('page_count_mismatch')
        if receipts and receipts[0].get('reason') == 'format_mismatch':
            issues.append('format_mismatch')
            if b'<' in raw[:1024] or 'html' in (content_type or '').lower():
                content, decoding = decode_source(raw, 'html', content_type, opts['charset'])
                parser = VisibleHTML(source_url)
                parser.feed(content)
                parser.close()
                diagnostic_text = parser.body.text
                metadata['detected_format'] = 'html'
                metadata['title'] = ''.join(parser.title_parts).strip() or None
    else:
        content, decoding = decode_source(raw, kind, content_type, opts['charset'])
        issues.extend(decoding['issues'])
        try:
            if kind == 'html':
                parser = VisibleHTML(source_url)
                parser.feed(content)
                parser.close()
                locations = parser.body
                metadata = parser.metadata
                metadata['title'] = metadata.get('citation_title') or ''.join(parser.title_parts).strip() or None
            elif kind in {'xml', 'jats'}:
                locations, metadata = structured_xml(content)
            else:
                locations = TextLocations()
                locations.add(content)
            pages = [page_text(1, locations.text, kind, locators=locations.locators)]
        except (ValueError, expat.ExpatError, ET.ParseError) as exc:
            receipts.append({'processor': kind, 'status': 'error', 'reason': 'invalid_xml' if kind in {'xml', 'jats'} else 'invalid_markup'})
    text = '\n\n'.join(page['text'] for page in pages)
    if expected_doi and (kind in {'jats', 'xml'} or metadata.get('citation_doi')):
        observed = metadata.get('dois', [doi_key(metadata.get('citation_doi', ''))])
        if doi_key(expected_doi) not in observed:
            issues.append('doi_unconfirmed_or_mismatch')
    if metadata.get('article') and not metadata.get('body_present'):
        issues.append('abstract_or_metadata_only')
    headings = [page['text'][loc['start']:loc['end']].strip().lower() for page in pages
                for loc in page['locators'] if loc['kind'] == 'heading']
    if kind == 'html' and headings and any(h in {'abstract', '要旨', '抄録'} for h in headings) and not any(
            re.search(r'\b(?:introduction|method|result|conclusion|identification|discussion)s?\b|序論|識別|結果', h) for h in headings):
        issues.append('abstract_or_metadata_only')
    if kind in {'text', 'pdf'} and len(pages) == 1 and re.search(
            r'(?im)^\s*(?:abstract|要旨|抄録)\s*(?:[:：]|$)', text) and not re.search(
            r'(?im)^\s*(?:\d+\.?\s+)?(?:introduction|methods?|results?|conclusion|identification|discussion|序論|識別|結果)\b', text):
        issues.append('abstract_or_metadata_only')
    wall = re.sub(r'\s+', ' ', text or diagnostic_text).strip()
    headlines = [wall, metadata.get('title') or '']
    restricted = any(re.match(r'(?:access denied|forbidden|(?:please )?(?:sign|log) in to (?:read|access)|'
                              r'you do not have access|purchase (?:access|this article)|subscribe to (?:read|access)|'
                              r'just a moment|verify (?:that )?you are human|アクセスが拒否|ログインが必要)', h, re.I)
                     for h in headlines)
    broken = any(re.match(r'(?:404(?: not found)?|page not found|internal server error)(?:\b|$)|ページが見つかりません', h, re.I)
                 for h in headlines)
    if restricted:
        issues.append('access_restricted')
    if broken:
        issues.append('error_page')
    if not wall:
        issues.append('no_extractable_text')
    if kind != 'pdf' and raw.lstrip().startswith(b'%PDF-'):
        issues.append('format_mismatch')
    for page in pages:
        quality = page['quality']
        if quality['method'] == 'ocr':
            matched = next((check for check in opts['image_checks'] if check['page'] == page['page']
                            and check['raw_sha256'] == raw_hash and check['text_sha256'] == page['text_sha256']), None)
            if matched and quality['complete']:
                quality.update(image_check=matched, needs_review=False)
            quality['language'] = opts['ocr_language']
    for page in pages:
        if issues:
            page['quality']['needs_review'] = True
    failed = any(r['status'] != 'ok' for r in receipts)
    # Length is only a diagnostic; a one-page notice can be genuine evidence.
    cjk = len(re.findall(r'[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]', text))
    short = len(wall) < 200 and cjk < 40
    short_check = opts['short_verification']
    short_loc = short_check['locator'] if short_check else None
    valid_locator = short_loc and 1 <= short_loc['page'] <= len(pages) and (
        0 <= short_loc['start'] < short_loc['end'] <= len(pages[short_loc['page']-1]['text'])
        and short_check['text_sha256'] == pages[short_loc['page']-1]['text_sha256'])
    verified_short = bool(short and short_check and valid_locator and short_check['raw_sha256'] == raw_hash
                          and not issues and not failed and not any(p['quality']['needs_review'] for p in pages))
    if restricted:
        validity = 'restricted'
    elif broken or not pages or 'format_mismatch' in issues or (not wall and kind != 'pdf'):
        validity = 'error'
    elif issues or failed or any(p['quality']['needs_review'] for p in pages):
        validity = 'needs_review'
    elif short:
        validity = 'short'
    else:
        validity = 'valid'
    return {'kind': kind, 'raw_sha256': raw_hash, 'extractor_version': EXTRACTOR_VERSION,
            'document_validity': validity, 'issues': issues, 'decoding': decoding, 'metadata': metadata,
            'verified_short': verified_short, 'short_verification': short_check if verified_short else None,
            'receipts': receipts, 'options': opts, 'pages': pages,
            'evidence_allowed': not issues and bool(pages), 'complete': bool(pages) and not failed,
            'text': text}


def pages_from_bytes(raw, kind, **kwargs):
    """Compatibility wrapper for callers that only need ordered page strings."""
    result = extract_source(raw, kind, **kwargs)
    if result['document_validity'] == 'error':
        raise ValueError('source extraction failed: ' + str(result['issues'] or result['receipts']))
    return [page['text'] for page in result['pages']]


def page_evidence_allowed(extraction, page):
    quality = page.get('quality', {})
    return (extraction.get('evidence_allowed', True) and quality.get('complete', True)
            and not quality.get('needs_review', False) and bool(page['text'].strip()))


def current_observation(evidence, pages, extraction):
    page = evidence['page']
    if type(page) is not int or not 1 <= page <= len(pages):
        return False
    row = pages[page-1]
    start, end = evidence['start'], evidence['end']
    if not (type(start) is int and type(end) is int and 0 <= start < end <= len(row['text'])):
        return False
    text = row['text'][start:end]
    return (page_evidence_allowed(extraction, row) and evidence['source_id'] == row['source_id']
            and evidence['text_sha256'] == row['text_sha256'] and evidence['quote'] == text
            and evidence['quote_sha256'] == hashlib.sha256(text.encode('utf-8')).hexdigest())


def checked_page_rows(rows):
    if (not isinstance(rows, list) or any(not isinstance(page, dict) or page.get('page') != i + 1
            or not isinstance(page.get('text'), str)
            or hashlib.sha256(page['text'].encode('utf-8')).hexdigest() != page.get('text_sha256')
            for i, page in enumerate(rows))):
        raise ValueError('reused page hashes do not match text')
    for page in rows:
        if page.get('text_path') and Path(page['text_path']).is_file():
            if Path(page['text_path']).read_bytes() != page['text'].encode('utf-8'):
                raise ValueError('reused page file has conflicting bytes')


def retain_pages(owner, directory, pages, ident=None):
    """Retain original page hashes and stable IDs; never overwrite different bytes."""
    checked_page_rows(pages)
    for page in pages:
        page_bytes = page['text'].encode('utf-8')
        retained = Path(page['text_path']) if page.get('text_path') else None
        if retained is not None and retained.is_file():
            page_path = retained
        else:
            page_path = directory / 'pages' / (page['text_sha256'] + '.txt')
            if page_path.exists() and page_path.read_bytes() != page_bytes:
                raise ValueError('content-addressed page has conflicting bytes')
            if not page_path.exists():
                owner.atomic_write(page_path, page_bytes)
        if ident is not None:
            page['source_id'] = hashlib.sha256((ident + '\0' + str(page['page'])).encode()).hexdigest()
        page['text_path'] = str(page_path.resolve())


def extraction_digest(extraction, pages):
    identity = {**extraction, 'pages': [{k: p[k] for k in ('page', 'text_sha256', 'quality', 'locators')}
                                       for p in pages]}
    return hashlib.sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def design_proposition(claim):
    """Keep each comparison dimension attached to its own original passage."""
    dimensions = {}
    for facet, value in claim.get('facets', {}).items():
        if facet in DIMENSIONS:
            evidence = claim['evidence'][claim.get('facet_evidence', {}).get(facet, 0)]
            dimensions['identifying_variation' if facet == 'identification' else facet] = {
                'claim': value, 'evidence': {key: evidence[key] for key in ('source_id', 'start', 'end', 'quote')}}
    return {'id': claim['document_id'] + ':' + claim['id'], 'dimensions': dimensions}


def _corpus_text_owner():
    directory = Path(__file__).resolve().parents[2] / 'econ-writing' / 'scripts'
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    import exemplars
    return exemplars


def _index_key(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def corpus_extraction_key(kind, raw_hash, options, context, extractor_version=EXTRACTOR_VERSION):
    """Extraction identity independent of the research's document ID and bibliographic version."""
    return _index_key(kind, raw_hash, options, context, extractor_version)


class CorpusIndex:
    """Derived cross-research search index; source records remain the owners of their claims."""

    def __init__(self, path):
        self.text = _corpus_text_owner()
        self.db = self.text.connect_corpus_index(path)
        self.db.executescript('''
            create table if not exists corpus_sources(
                alias text primary key, registration text not null, text_key text not null,
                research_id text not null, source text not null);
            create index if not exists corpus_sources_text on corpus_sources(text_key);
            create index if not exists corpus_sources_registration on corpus_sources(registration);
            create table if not exists corpus_registrations(
                id text primary key, digest text not null, documents integer not null);
            create table if not exists corpus_claims(
                text_key text primary key, alias text not null, claim text not null);
            create index if not exists corpus_claims_alias on corpus_claims(alias);
            create table if not exists corpus_scopes(scope text primary key);
            create table if not exists corpus_current(
                scope text not null, registration text not null, primary key(scope, registration));
        ''')
        self._scope, self._seen = None, set()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    def begin_scope(self, scope):
        """Start naming the current search target of one project; earlier registrations stay as retained versions."""
        with self.db:
            self.db.execute('insert or ignore into corpus_scopes values(?)', (scope,))
        self._scope, self._seen = scope, set()

    def end_scope(self):
        """Keep exactly the registrations made since begin_scope as the project's current target."""
        scope, seen = self._scope, self._seen
        self._scope, self._seen = None, set()
        with self.db:
            for (registration,) in self.db.execute('select registration from corpus_current where scope=?', (scope,)).fetchall():
                if registration not in seen:
                    self.db.execute('delete from corpus_current where scope=? and registration=?', (scope, registration))

    def _mark_current(self, registration):
        if self._scope is not None:
            self._seen.add(registration)
            with self.db:
                self.db.execute('insert or ignore into corpus_current values(?,?)', (self._scope, registration))

    def _complete_key(self, key):
        row = self.db.execute('select extraction from corpus_texts where key=?', (key,)).fetchone()
        return row is not None and bool(json.loads(row[0]).get('complete'))

    def _searchable_key(self, key):
        if self._complete_key(key):
            return key
        # A partial extraction still has usable search text. Preserve its quality
        # flags and avoid re-running the same failed page extraction in each study.
        row = self.db.execute('''select t.key from corpus_texts t where t.key glob ?
            and exists (select 1 from corpus_pages p where p.key=t.key and length(p.text)>0)
            order by t.key limit 1''', (key + ':*',)).fetchone()
        return row[0] if row else None

    def cached_extraction(self, key):
        row = self.text.load_corpus_text(self.db, key)
        if row is not None and row[1].get('complete'):
            checked_page_rows(row[0])
            return row
        return None

    def _store(self, key, pages, extraction):
        # Partial page text is reusable for discovery, with the original quality flags;
        # the canonical corpus extraction cache selects complete results.
        if not extraction.get('complete'):
            key += ':' + extraction_digest(extraction, pages)
        elif self._complete_key(key):
            # Independent retained records can differ (e.g. an OCR engine upgrade).
            # Do not attach one record's locators to another record's derived text.
            old_pages, old_extraction = self.text.load_corpus_text(self.db, key)
            if extraction_digest(old_extraction, old_pages) != extraction_digest(extraction, pages):
                key += ':' + extraction_digest(extraction, pages)
        return key, self.text.store_corpus_text(self.db, key, pages, extraction)

    @staticmethod
    def _counts(**values):
        return {**dict.fromkeys(('extracted', 'reused', 'indexed', 'unchanged'), 0), **values}

    def _set_source(self, registration, key, source, claims):
        alias = _index_key(registration, source['document_id'])
        source['proposition_ids'] = []
        # The original claim text is a search unit; returned coordinates always belong to its evidence page.
        spans = []
        self.db.execute('delete from corpus_claims where alias=?', (alias,))
        if isinstance(claims, dict):
            claims = [{'id': ident, 'claim': claim['claim'], 'evidence': [claim]}
                      for ident, claim in claims.items()]
        for claim in claims:
            ident = source['document_id'] + ':' + claim['id']
            evidence = [{k: e[k] for k in ('page', 'start', 'end')} for e in claim.get('evidence', [])]
            if not evidence:
                continue
            spans.extend({**e, 'proposition_id': ident} for e in evidence)
            row = {'id': ident, 'text': claim['claim'], 'evidence': evidence}
            claim_key = 'claim:' + _index_key(alias, key, row)
            self.text.store_corpus_text(self.db, claim_key, [page_text(1, row['text'], 'proposition')],
                                        {'complete': True})
            self.db.execute('insert into corpus_claims values(?,?,?)',
                            (claim_key, alias, json.dumps(row, ensure_ascii=False)))
        source['proposition_spans'] = spans
        self.db.execute('insert or replace into corpus_sources values(?,?,?,?,?)',
                        (alias, registration, key, source['research_id'], json.dumps(source, ensure_ascii=False)))

    def _clear_registration(self, registration):
        self.db.execute('delete from corpus_claims where alias in (select alias from corpus_sources where registration=?)',
                        (registration,))
        self.db.execute('delete from corpus_sources where registration=?', (registration,))

    def register_corpus(self, path, expected_sha256=None, *, research_id=None):
        path = Path(path).resolve()
        research_id = str(research_id or path.parent)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if expected_sha256 is not None and digest != expected_sha256:
            raise ValueError('corpus source record hash differs from the adopted hash')
        registration = _index_key('corpus', str(path), research_id)
        self._mark_current(registration)
        prior = self.db.execute('select digest, documents from corpus_registrations where id=?', (registration,)).fetchone()
        if prior and prior[0] == digest:
            return self._counts(unchanged=prior[1])
        record, _ = verified_corpus_record(path, digest)
        counts = self._counts()
        with self.db:
            self._clear_registration(registration)
            for doc in record['documents']:
                if not doc.get('raw_sha256') or not doc.get('pages'):
                    continue
                checked_page_rows(doc['pages'])
                key = corpus_extraction_key(doc['format'], doc['raw_sha256'], doc.get('extraction_options', {}),
                                            doc.get('extraction_context', {}), doc.get('extractor_version'))
                extraction = doc.get('extraction', {'complete': True, 'evidence_allowed': True})
                key, inserted = self._store(key, doc['pages'], extraction)
                counts['indexed'] += int(inserted)
                counts['reused'] += int(not inserted)
                source = {'document_id': doc['id'], 'research_id': research_id, 'record_path': str(path),
                          'record_sha256': digest, 'path': doc.get('path'), 'paper_id': doc.get('paper_id'),
                          'version': doc.get('version'), 'raw_sha256': doc['raw_sha256'],
                          'extractor_version': doc.get('extractor_version'), 'format': doc['format']}
                self._set_source(registration, key, source, doc.get('propositions', []))
            self.db.execute('insert or replace into corpus_registrations values(?,?,?)',
                            (registration, digest, len(record['documents'])))
        return counts

    def register_file(self, path, *, document_id=None, research_id=None, kind=None, version=None,
                      options=None, context=None):
        path = Path(path).resolve()
        research_id = str(research_id or path.parent)
        document_id = str(document_id or path.name)
        if path.stat().st_size > MAX_BYTES:
            raise ValueError('document exceeds size limit')
        raw = path.read_bytes()
        raw_hash = hashlib.sha256(raw).hexdigest()
        kind = kind or {'.pdf': 'pdf', '.html': 'html', '.htm': 'html', '.xml': 'xml', '.jats': 'jats',
                        '.vtt': 'vtt'}.get(path.suffix.lower(), 'text')
        if kind in ('txt', 'md', 'qmd', 'tex'):
            kind = 'text'
        options = extraction_options(options)
        context = {'source_url': None, 'content_type': None, 'expected_doi': None, **(context or {})}
        key = corpus_extraction_key(kind, raw_hash, options, context)
        registration = _index_key('file', str(path), research_id, document_id)
        self._mark_current(registration)
        prior = self.db.execute('select digest from corpus_registrations where id=?', (registration,)).fetchone()
        cached = self._searchable_key(key)
        if prior and cached and prior[0] == _index_key(cached, version):
            return self._counts(unchanged=1)
        if not cached:
            extraction = extract_source(raw, kind, options=options, **context)
            pages = extraction.pop('pages')
            extraction.pop('text')
        with self.db:
            if cached:
                key, inserted = cached, False
            else:
                key, inserted = self._store(key, pages, extraction)
            self._clear_registration(registration)
            self._set_source(registration, key, {'document_id': document_id, 'research_id': research_id,
                'path': str(path), 'version': version, 'raw_sha256': raw_hash,
                'extractor_version': EXTRACTOR_VERSION, 'format': kind, 'record_path': None}, [])
            self.db.execute('insert or replace into corpus_registrations values(?,?,1)', (registration, _index_key(key, version)))
        return self._counts(extracted=int(not cached), reused=int(cached is not None), indexed=int(inserted))

    @staticmethod
    def _source_range(source, page, start, end):
        result = {k: v for k, v in source.items() if k != 'proposition_spans'}
        result['source_id'] = hashlib.sha256((source['document_id'] + '\0' + str(page)).encode()).hexdigest()
        result['proposition_ids'] = sorted({e['proposition_id'] for e in source['proposition_spans']
                                          if e['page'] == page and e['start'] < end and e['end'] > start})
        return result

    @staticmethod
    def _located(source):
        """The original (or, for a record without one, the source record) is on disk."""
        base = Path(source['record_path']).parent if source.get('record_path') else None
        name = source.get('path') or source.get('record_path')
        if not name:
            return False
        path = Path(name)
        if not path.is_absolute() and base is not None and not path.is_file():
            path = base / path
        if not path.is_file():
            return False
        # The indexed text belongs to the recorded original: a file changed since is not that original.
        if source.get('path') and source.get('raw_sha256'):
            return path.stat().st_size <= MAX_BYTES and hashlib.sha256(path.read_bytes()).hexdigest() == source['raw_sha256']
        return True

    def search(self, queries, *, research_ids=None, limit=20, context_chars=250, scope=None, include_retained=False):
        """Search the current target. With a scope, registrations the project no longer names are retained
        versions: left out, or returned as status 'retained' without evidence use when include_retained is set.
        An original that is missing or differs from the indexed one is left out of the current hits;
        include_retained returns it as status 'unavailable', never as evidence."""
        if isinstance(queries, str):
            queries = [queries]
        query_filter = ''
        params = []
        if research_ids:
            query_filter = ' where research_id in (' + ','.join('?' for _ in research_ids) + ')'
            params = list(research_ids)
        current = None
        if scope is not None and self.db.execute('select 1 from corpus_scopes where scope=?', (scope,)).fetchone():
            current = {row[0] for row in self.db.execute('select registration from corpus_current where scope=?', (scope,))}
        by_text, aliases = {}, {}
        for alias, registration, key, source in self.db.execute(
                'select alias,registration,text_key,source from corpus_sources' + query_filter + ' order by research_id, alias', params):
            source = json.loads(source)
            if current is not None and registration not in current:
                if not include_retained:
                    continue
                source['status'] = 'retained'
            aliases[alias] = (key, source)
            by_text.setdefault(key, []).append(source)
        claims = {key: (alias, json.loads(claim)) for key, alias, claim in
                  self.db.execute('select text_key,alias,claim from corpus_claims') if alias in aliases}
        if not by_text:
            return []

        def placed(source):
            if 'status' not in source:
                source['status'] = 'current' if self._located(source) else 'unavailable'
            return source

        def listed(source):
            # Unlocated originals are not current hits; they appear only with the retained past versions.
            return placed(source)['status'] == 'current' or include_retained

        hits = self.text.search_corpus_text(self.db, queries, keys=[*by_text, *claims], limit=limit,
                                           context_chars=context_chars)
        result = []
        for hit in hits:
            key = hit['key']
            if key in claims:
                alias, claim = claims[key]
                page_key, source = aliases[alias]
                if not listed(source):
                    continue
                usable = source['status'] == 'current'
                pages, extraction = self.text.load_corpus_text(self.db, page_key)
                for e in claim['evidence']:
                    page = pages[e['page'] - 1]
                    start, end = e['start'], e['end']
                    if not 0 <= start < end <= len(page['text']):
                        continue
                    result.append({**{k: v for k, v in hit.items() if k not in ('key', 'text', 'page', 'start', 'end', 'locators', 'quality', 'text_sha256', 'matches')},
                        'document_id': source['document_id'], 'page': page['page'], 'start': start, 'end': end,
                        'text': page['text'][start:end], 'text_sha256': page['text_sha256'], 'quality': page['quality'],
                        'locators': [loc for loc in page['locators'] if loc['start'] < end and loc['end'] > start],
                        'status': source['status'],
                        'evidence_allowed': usable and page_evidence_allowed(extraction, page), 'match_kind': 'proposition',
                        'proposition_ids': [claim['id']], 'matched_proposition': claim['text'],
                        'sources': [self._source_range(source, page['page'], start, end)]})
                    if len(result) >= limit:
                        return result
                continue
            page, start, end = hit['page'], hit['start'], hit['end']
            sources = [self._source_range(source, page, start, end) for source in by_text[key] if listed(source)]
            if not sources:
                continue
            extraction = json.loads(self.db.execute('select extraction from corpus_texts where key=?', (key,)).fetchone()[0])
            statuses = [s['status'] for s in sources]
            result.append({**{k: v for k, v in hit.items() if k != 'key'},
                'status': 'current' if 'current' in statuses else statuses[0],
                'evidence_allowed': any(s['status'] == 'current' for s in sources)
                                    and page_evidence_allowed(extraction, {'quality': hit['quality'], 'text': hit['text']}),
                'document_id': sources[0]['document_id'], 'raw_sha256': sources[0]['raw_sha256'],
                'sources': sources, 'match_kind': 'page',
                'proposition_ids': sorted({ident for source in sources for ident in source['proposition_ids']})})
            if len(result) >= limit:
                break
        return result


def corpus(owner, spec, directory, reuse=None, *, as_of=None, index=None):
    """Extract and rank propositions, sharing pages through an explicit index or ERS_CORPUS_INDEX."""
    if index is None and os.environ.get('ERS_CORPUS_INDEX'):
        with CorpusIndex(os.environ['ERS_CORPUS_INDEX']) as shared:
            return corpus(owner, spec, directory, reuse, as_of=as_of, index=shared)
    required = {'query', 'documents', 'limit'}
    if not isinstance(spec, dict) or not required <= set(spec) or set(spec) - required - {'selection', 'search_priority'}:
        raise ValueError('corpus requires query, documents and limit, with optional selection')
    if (not isinstance(spec['query'], str) or not spec['query'].strip()
            or not isinstance(spec['documents'], list) or not 1 <= len(spec['documents']) <= 500
            or type(spec['limit']) is not int or not 1 <= spec['limit'] <= 1000):
        raise ValueError('provide a query, 1..500 documents and limit 1..1000')
    selection = spec.get('selection', {})
    filters = {'document_ids', 'proposition_ids', 'kinds', 'facets', 'knowledge_ids', 'relation_kinds'}
    if (not isinstance(selection, dict) or set(selection) - filters or any(
            not isinstance(values, list) or not values or any(not isinstance(x, str) or not x.strip() for x in values)
            or len(set(values)) != len(values) for values in selection.values())):
        raise ValueError('selection filters must be nonempty lists of distinct IDs')
    facet_names = set(DIMENSIONS) | {'question', 'contribution', 'data', 'estimator', 'inference', 'counterfactual', 'welfare'}
    kinds = {'claim', 'model', 'identification', 'result', 'interpretation', 'adoption'}
    relation_kinds = {'supports', 'contradicts', 'extends', 'replicates', 'shares_data', 'shares_experiment',
                      'reuses_result', 'measurement_diff', 'population_diff', 'identification_diff', 'method_critique', 'version_of'}
    if (set(selection.get('facets', [])) - facet_names or set(selection.get('kinds', [])) - kinds
            or set(selection.get('relation_kinds', [])) - (relation_kinds | {'author_code', 'replication'})):
        raise ValueError('selection contains an unknown kind or facet')
    prior_docs, old_extractions = {}, {}
    if reuse is not None:
        prior = read_record(reuse)
        if prior.get('kind') != 'local_corpus' or not isinstance(prior.get('documents'), list):
            raise ValueError('reuse requires a local corpus source record')
        if _corpus_hash(prior['documents'], prior.get('schema_version')) != prior.get('corpus_sha256'):
            raise ValueError('reuse corpus contents differ from corpus_sha256')
        for row in prior['documents']:
            if row['id'] in prior_docs:
                raise ValueError('reuse contains duplicate document IDs')
            prior_docs[row['id']] = row
            if (row.get('extractor_version') == EXTRACTOR_VERSION and row.get('raw_sha256') is not None
                    and row.get('extraction', {}).get('complete')):
                key = (row['format'], row['raw_sha256'], json.dumps(row['extraction_options'], sort_keys=True),
                       json.dumps(row['extraction_context'], sort_keys=True))
                old_extractions[key] = row
    documents, passages, propositions, ids = [], [], [], set()
    for doc in spec['documents']:
        if (not isinstance(doc, dict) or not {'id', 'path', 'format'} <= set(doc)
                or set(doc) - {'id', 'path', 'format', 'propositions', 'relations', 'uses', 'metadata', 'paper_id', 'version',
                               'research_selection', 'reading_observations', 'extraction_options'}):
            raise ValueError('document requires id, path and format with optional annotations and metadata')
        ident = doc['id']
        if not isinstance(ident, str) or not ident.strip() or ident in ids:
            raise ValueError('document IDs must be unique nonempty strings')
        ids.add(ident)
        missing = doc['format'] == 'metadata'
        if missing and doc['path'] is not None:
            raise ValueError('metadata-only document cannot claim an original body path')
        path = None if missing else Path(doc['path']).resolve()
        if path is not None and path.stat().st_size > owner.MAX_BYTES:
            raise ValueError('document exceeds size limit')
        raw = None if missing else path.read_bytes()
        if raw is not None and len(raw) > owner.MAX_BYTES:
            raise ValueError('document exceeds size limit')
        raw_hash = hashlib.sha256(raw).hexdigest() if raw is not None else None
        previous = prior_docs.get(ident)
        metadata = doc.get('metadata', {})
        if not isinstance(metadata, dict):
            raise ValueError('metadata must be an object')
        json.dumps(metadata, allow_nan=False)
        old_version = previous.get('version') if previous else None
        version = doc.get('version', metadata.get('version', old_version))
        if version is not None and (not isinstance(version, str) or not version.strip()):
            raise ValueError('document version must be a nonempty string')
        same_original = bool(previous and previous['raw_sha256'] == raw_hash and old_version == version
                             and previous['format'] == doc['format'])
        if same_original or (previous and previous.get('raw_sha256') is None and old_version == version):
            metadata = {**previous.get('metadata', {}), **metadata}
        if previous:
            old_publication = {key: previous.get('metadata', {}).get(key) for key in PUBLICATION_FIELDS}
            new_publication = {key: metadata.get(key) for key in PUBLICATION_FIELDS}
            if old_publication != new_publication:
                history = copy.deepcopy(previous.get('metadata', {}).get('publication_history', []))
                history.append({'fields': old_publication, 'metadata_source': previous.get('metadata', {}).get('metadata_source'),
                                'metadata_response': previous.get('metadata', {}).get('metadata_response')})
                metadata['publication_history'] = history
        if 'paper_id' in doc and (not isinstance(doc['paper_id'], str) or not doc['paper_id'].strip()):
            raise ValueError('paper_id must be a nonempty string')
        paper_id = doc.get('paper_id') or (previous.get('paper_id') if previous else None)
        if paper_id is None:
            paper_id = owner.normalize_doi(metadata['doi']) if metadata.get('doi') else ident
        if not isinstance(paper_id, str) or not paper_id.strip():
            raise ValueError('paper_id must be a nonempty string')
        options = extraction_options(doc.get('extraction_options', previous.get('extraction_options') if previous else None))
        context = {'source_url': metadata.get('url'), 'content_type': metadata.get('content_type'),
                   'expected_doi': metadata.get('doi')}
        if doc['format'] == 'vtt':
            metadata['subtitle'] = subtitle_metadata(metadata.get('subtitle'))
            context['subtitle'] = metadata['subtitle']
            prior_subtitle = previous.get('extraction_context', {}).get('subtitle', {}) if previous else {}
            if previous and subtitle_identity(prior_subtitle) != subtitle_identity(context['subtitle']):
                # A review of one recording/track cannot be inherited by another.
                if 'extraction_options' not in doc:
                    options.pop('video_checks', None)
                same_original = False
        key = (doc['format'], raw_hash, json.dumps(options, sort_keys=True), json.dumps(context, sort_keys=True))
        index_key = corpus_extraction_key(doc['format'], raw_hash, options, context)
        cached = index.cached_extraction(index_key) if index is not None and not missing and key not in old_extractions else None
        reused = key in old_extractions or cached is not None
        if missing:
            page_rows = []
            extraction = {'document_validity': None, 'issues': ['original_missing'], 'complete': False,
                          'evidence_allowed': False}
        elif cached is not None:
            page_rows, extraction = copy.deepcopy(cached)
        elif reused:
            old = old_extractions[key]
            page_rows = copy.deepcopy(old['pages'])
            checked_page_rows(page_rows)
            extraction = copy.deepcopy(old['extraction'])
            if extraction_digest(extraction, page_rows) != old.get('extraction_sha256'):
                raise ValueError('reused extraction metadata differs from extraction hash')
        else:
            extraction = extract_source(raw, doc['format'], options=options, **context)
            page_rows = extraction.pop('pages')
            extraction.pop('text')
        if same_original:
            checked_page_rows(previous['pages'])
        same = same_original and [p['text_sha256'] for p in previous['pages']] == [p['text_sha256'] for p in page_rows]
        if (previous and not same and (previous.get('raw_sha256') is not None or
                any(previous.get(k) for k in ('propositions', 'relations', 'uses')))
                and any(k not in doc for k in ('propositions', 'relations', 'uses'))):
            raise ValueError('changed document or extraction requires explicit propositions, relations and uses')
        retain_pages(owner, directory, page_rows, ident)
        extraction_sha256 = extraction_digest(extraction, page_rows)
        if index is not None and not missing and cached is None:
            index._store(index_key, page_rows, extraction)
        history = copy.deepcopy(previous.get('extraction_history', []) if previous else [])
        if previous and previous.get('raw_sha256') is not None and extraction_sha256 != previous.get('extraction_sha256'):
            history.append({'extractor_version': previous.get('extractor_version'), 'raw_sha256': previous['raw_sha256'],
                            'source_version': previous.get('version'), 'format': previous['format'],
                            'extraction_sha256': previous.get('extraction_sha256'), 'extraction': previous.get('extraction'),
                            'pages': [{k: p[k] for k in ('page', 'source_id', 'text_sha256', 'text_path', 'locators', 'quality') if k in p}
                                      for p in previous['pages']],
                            'annotations': {k: copy.deepcopy(previous[k]) for k in ('propositions', 'relations', 'uses', 'research_selection')
                                            if k in previous}})
        available = any(page_evidence_allowed(extraction, page) for page in page_rows)
        props = copy.deepcopy(doc.get('propositions', previous.get('propositions', []) if same else []))
        relations = copy.deepcopy(doc.get('relations', previous.get('relations', []) if same else []))
        uses = copy.deepcopy(doc.get('uses', previous.get('uses', []) if same else []))
        research_selection = copy.deepcopy(doc.get('research_selection', previous.get('research_selection') if previous else None))
        if previous and not same and previous.get('research_selection') is not None and 'research_selection' not in doc:
            raise ValueError('changed document requires explicit research selection')
        if 'research_selection' in doc and research_selection is None:
            raise ValueError('research selection requires status, reason, actor and adoption authority')
        if research_selection is not None:
            if (not isinstance(research_selection, dict) or set(research_selection) != {'status', 'reason', 'actor', 'authority'}
                    or research_selection['status'] not in {'adopted', 'excluded', 'pending'}
                    or any(not isinstance(research_selection[k], str) or not research_selection[k].strip() for k in ('reason', 'actor'))
                    or not isinstance(research_selection['authority'], str)
                    or research_selection['status'] == 'adopted' and not research_selection['authority'].strip()):
                raise ValueError('research selection requires status, reason, actor and adoption authority')
            if research_selection['status'] == 'adopted' and not available and not missing:
                raise ValueError('adopted source requires an original page cleared for evidence')
        observations = copy.deepcopy(previous.get('reading_observations', []) if previous else [])
        cue_identity = list(subtitle_identity(context['subtitle'])) if doc['format'] == 'vtt' else None
        for observation in observations:
            observation['current'] = (observation['raw_sha256'] == raw_hash and observation.get('version') == version
                and observation.get('subtitle_identity') == cue_identity
                and all(current_observation(e, page_rows, extraction) for e in observation['evidence']))
        supplied = doc.get('reading_observations', [])
        if not isinstance(supplied, list):
            raise ValueError('reading observations must be a list')
        for observation in supplied:
            if (not isinstance(observation, dict) or set(observation) != {'kind', 'reader', 'basis', 'evidence'}
                    or observation['kind'] not in {'ai_inspected', 'human_asserted'}
                    or any(not isinstance(observation[k], str) or not observation[k].strip() for k in ('reader', 'basis'))
                    or not isinstance(observation['evidence'], list) or not observation['evidence']):
                raise ValueError('reading observation requires kind, reader, basis and exact source ranges')
            evidence = copy.deepcopy(observation['evidence'])
            for locator in evidence:
                if not isinstance(locator, dict) or set(locator) != {'page', 'start', 'end'}:
                    raise ValueError('reading observation requires exact page, start and end')
                page, start, end = (locator[k] for k in ('page', 'start', 'end'))
                if (any(type(v) is not int for v in (page, start, end)) or not 1 <= page <= len(page_rows)
                        or not 0 <= start < end <= len(page_rows[page-1]['text'])):
                    raise ValueError('reading observation falls outside extracted text')
                source = page_rows[page-1]
                if not page_evidence_allowed(extraction, source):
                    raise ValueError('reading evidence requires an original page cleared for evidence')
                quote = source['text'][start:end]
                locator.update(source_id=source['source_id'], text_sha256=source['text_sha256'], quote=quote,
                               quote_sha256=hashlib.sha256(quote.encode('utf-8')).hexdigest())
            saved = {**observation, 'evidence': evidence, 'raw_sha256': raw_hash, 'version': version, 'current': True}
            if cue_identity is not None:
                saved['subtitle_identity'] = cue_identity
            if saved not in observations:
                observations.append(saved)
        # Reused records retain generated evidence; reconstruct the single authored form.
        if 'propositions' not in doc and isinstance(props, list):
            for item in props:
                item.pop('proposition_sha256', None)
                item['evidence'] = [{k: e[k] for k in ('page', 'start', 'end')} for e in item['evidence']]
        if 'relations' not in doc:
            for item in relations:
                if 'evidence' in item:
                    item['evidence'] = [{k: e[k] for k in ('page', 'start', 'end')} for e in item['evidence']]
        legacy = isinstance(props, dict)
        if legacy and set(props) - set(DIMENSIONS):
            raise ValueError('legacy propositions must use the five comparison dimensions')
        if not legacy and not isinstance(props, list):
            raise ValueError('propositions must be a five-dimension map or a list')
        if not isinstance(relations, list) or not isinstance(uses, list):
            raise ValueError('relations and uses must be lists')
        claims = []
        if legacy:
            for dim, item in props.items():
                if (not isinstance(item, dict) or set(item) != {'claim', 'page', 'start', 'end'}
                        or not isinstance(item['claim'], str) or not item['claim'].strip()):
                    raise ValueError('legacy proposition requires claim, page, start and end')
                claims.append({'id': dim, 'kind': 'claim', 'claim': item['claim'],
                               'attribution': {'actor': 'researcher', 'role': 'researcher'},
                               'facets': {dim: item['claim']},
                               'evidence': [{k: item[k] for k in ('page', 'start', 'end')}]})
        else:
            claims = props
        claim_ids, spans = set(), []
        for claim in claims:
            required_claim = {'id', 'kind', 'claim', 'attribution', 'evidence'}
            if (not isinstance(claim, dict) or not required_claim <= set(claim)
                    or set(claim) - required_claim - {'facets', 'facet_evidence', 'content', 'knowledge_ids', 'decision', 'location'}
                    or not isinstance(claim['id'], str) or not claim['id'].strip() or claim['id'] in claim_ids
                    or claim['kind'] not in kinds or not isinstance(claim['claim'], str) or not claim['claim'].strip()):
                raise ValueError('invalid or duplicate proposition')
            claim_ids.add(claim['id'])
            attribution = claim['attribution']
            if (not isinstance(attribution, dict) or set(attribution) != {'actor', 'role'}
                    or not isinstance(attribution['actor'], str) or not attribution['actor'].strip()
                    or attribution['role'] not in {'author', 'researcher', 'decision_owner'}):
                raise ValueError('proposition attribution requires actor and role')
            facets = claim.get('facets', {})
            if (not isinstance(facets, dict) or set(facets) - facet_names
                    or any(not isinstance(value, str) or not value.strip() for value in facets.values())):
                raise ValueError('invalid proposition facets')
            if 'content' in claim:
                if not isinstance(claim['content'], dict): raise ValueError('proposition content must be an object')
                json.dumps(claim['content'], allow_nan=False)
            knowledge = claim.get('knowledge_ids', [])
            if not isinstance(knowledge, list) or any(not isinstance(x, str) or not x.strip() for x in knowledge) or len(set(knowledge)) != len(knowledge):
                raise ValueError('knowledge_ids must be distinct nonempty strings')
            if 'location' in claim:
                location = claim['location']
                if (not isinstance(location, dict) or not location or set(location) - {'section', 'equation', 'table', 'figure'}
                        or any(not isinstance(value, str) or not value.strip() for value in location.values())):
                    raise ValueError('invalid proposition location')
            if 'decision' in claim:
                decision = claim['decision']
                if (not isinstance(decision, dict) or set(decision) != {'decision_id', 'purpose', 'status', 'authority'}
                        or any(not isinstance(decision[k], str) or not decision[k].strip() for k in ('decision_id', 'purpose'))
                        or decision['status'] not in {'proposed', 'adopted'}
                        or not isinstance(decision['authority'], str)
                        or decision['status'] == 'adopted' and not decision['authority'].strip()):
                    raise ValueError('invalid proposition decision or adoption authority')
            if not isinstance(claim['evidence'], list) or not claim['evidence']:
                raise ValueError('proposition needs source evidence')
            facet_evidence = claim.get('facet_evidence', {})
            if (not isinstance(facet_evidence, dict) or set(facet_evidence) - set(facets)
                    or any(type(index) is not int or not 0 <= index < len(claim['evidence'])
                           for index in facet_evidence.values())):
                raise ValueError('facet_evidence must reference a proposition evidence index')
            spans.extend(('proposition', claim, evidence) for evidence in claim['evidence'])
        for relation in relations:
            if not isinstance(relation, dict) or not isinstance(relation.get('basis'), str) or not relation['basis'].strip():
                raise ValueError('relation requires kind and nonempty basis')
            if relation.get('kind') in {'author_code', 'replication'}:
                if set(relation) != {'kind', 'url', 'basis'}: raise ValueError('invalid source URL relation')
                owner.validate_url(relation['url'])
            else:
                if (set(relation) - {'kind', 'target', 'basis', 'evidence', 'conditions'}
                        or not {'kind', 'target', 'basis', 'evidence'} <= set(relation)
                        or relation['kind'] not in relation_kinds or not isinstance(relation['target'], dict)
                        or set(relation['target']) not in ({'document_id'}, {'document_id', 'proposition_id'})
                        or any(not isinstance(v, str) or not v.strip() for v in relation['target'].values())
                        or not isinstance(relation['evidence'], list) or not relation['evidence']
                        or 'conditions' in relation and (not isinstance(relation['conditions'], str) or not relation['conditions'].strip())):
                    raise ValueError('invalid typed relation')
                spans.extend(('relation', relation, evidence) for evidence in relation['evidence'])
        for use in uses:
            if (not isinstance(use, dict) or set(use) != {'decision_id', 'purpose', 'page', 'start', 'end'}
                    or any(not isinstance(use[k], str) or not use[k].strip() for k in ('decision_id', 'purpose'))):
                raise ValueError('use requires decision_id, purpose, page, start and end')
            spans.append(('use', use, {k: use[k] for k in ('page', 'start', 'end')}))
        for kind, parent, evidence in spans:
            if not isinstance(evidence, dict) or set(evidence) != {'page', 'start', 'end'}:
                raise ValueError('evidence locator requires exactly page, start and end')
            page, start, end = (evidence[k] for k in ('page', 'start', 'end'))
            if (any(type(v) is not int for v in (page, start, end)) or not 1 <= page <= len(page_rows)
                    or not 0 <= start < end <= len(page_rows[page-1]['text'])):
                raise ValueError('evidence locator falls outside extracted text')
            if not page_evidence_allowed(extraction, page_rows[page-1]):
                raise ValueError('evidence page requires extraction or original-image review before adoption')
            try:
                span_quantities(page_rows[page-1]['text'], start, end)
            except ValueError as exc:
                raise ValueError(f'{kind} evidence on page {page} of {ident} rejected: {exc}') from exc
            if kind != 'use':
                source = page_rows[page-1]
                quote_text = source['text'][start:end]
                evidence.update(source_id=source['source_id'], text_sha256=source['text_sha256'],
                                quote=quote_text, quote_sha256=hashlib.sha256(quote_text.encode('utf-8')).hexdigest())
        for claim in claims:
            authored = {k: v for k, v in claim.items() if k != 'evidence'}
            authored['evidence'] = [{k: e[k] for k in ('page', 'start', 'end')} for e in claim['evidence']]
            identity = {'document_id': ident, 'paper_id': paper_id, 'version': version, 'raw_sha256': raw_hash,
                        'authored': authored, 'page_hashes': [e['text_sha256'] for e in claim['evidence']]}
            if cue_identity is not None:
                identity['subtitle_identity'] = cue_identity
            claim['proposition_sha256'] = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True,
                separators=(',', ':'), allow_nan=False).encode()).hexdigest()
            propositions.append({'document_id': ident, 'paper_id': paper_id, 'version': version,
                                 'raw_sha256': raw_hash, **claim})
        for page in page_rows:
            if not page_evidence_allowed(extraction, page):
                continue
            text = page['text']
            for match in re.finditer(r'\S(?:.*?\S)?(?=\n[ \t]*\n|\s*\Z)', text, re.S):
                for start in range(match.start(), match.end(), 1200):
                    end = min(start + 1200, match.end())
                    passages.append({'document_id': ident, 'page': page['page'], 'start': start, 'end': end,
                                     'text': text[start:end]})
        document = {'id': ident, 'paper_id': paper_id, 'version': version, 'metadata': metadata,
                          'path': str(path) if path is not None else None, 'format': doc['format'], 'raw_sha256': raw_hash,
                          'bytes': len(raw) if raw is not None else None,
                          'extractor_version': EXTRACTOR_VERSION, 'pages': page_rows, 'reused': reused,
                          'propositions': props, 'relations': relations, 'uses': uses,
                          'body_status': 'missing' if missing else 'available' if available else 'unavailable',
                          'document_validity': extraction['document_validity'], 'extraction': extraction,
                          'extraction_options': options, 'extraction_context': context, 'extraction_sha256': extraction_sha256}
        if history:
            document['extraction_history'] = history
        if research_selection is not None: document['research_selection'] = research_selection
        if observations: document['reading_observations'] = observations
        documents.append(document)
    by_id = {doc['id']: doc for doc in documents}
    for doc in documents:
        for relation in doc['relations']:
            if 'target' not in relation: continue
            target = relation['target']
            if target['document_id'] not in by_id:
                raise ValueError('relation target document does not exist')
            if 'proposition_id' in target and not any(p['document_id'] == target['document_id'] and p['id'] == target['proposition_id'] for p in propositions):
                raise ValueError('relation target proposition does not exist')
    priority_result = None
    priority_documents = set(by_id)
    priority_order = {}
    if 'search_priority' in spec:
        priority_result = rank_studies({'documents': documents}, spec['search_priority'], as_of, spec['limit'])
        priority_order = _priority_document_order(priority_result)
        priority_documents = set(priority_order)
    selected = []
    for claim in propositions:
        document = by_id[claim['document_id']]
        if (claim['document_id'] not in priority_documents
                or 'document_ids' in selection and claim['document_id'] not in selection['document_ids']
                or 'proposition_ids' in selection and claim['id'] not in selection['proposition_ids']
                    and claim['document_id'] + ':' + claim['id'] not in selection['proposition_ids']
                or 'kinds' in selection and claim['kind'] not in selection['kinds']
                or 'facets' in selection and not set(selection['facets']) & set(claim.get('facets', {}))
                or 'knowledge_ids' in selection and not set(selection['knowledge_ids']) & set(claim.get('knowledge_ids', []))
                or 'relation_kinds' in selection and not set(selection['relation_kinds']) & {r['kind'] for r in document['relations']}):
            continue
        selected.append(claim)
    selected_docs = set(selection.get('document_ids', by_id))
    selected_docs &= priority_documents
    proposition_filter = bool(set(selection) - {'document_ids'})
    if proposition_filter: selected_docs &= {claim['document_id'] for claim in selected}
    passages = [row for row in passages if row['document_id'] in selected_docs and (not proposition_filter or any(
        claim['document_id'] == row['document_id'] and any(e['page'] == row['page'] and e['start'] < row['end'] and e['end'] > row['start']
                                                             for e in claim['evidence']) for claim in selected))]
    tokenize = lambda value: re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', value).casefold(), flags=re.UNICODE)
    terms = list(dict.fromkeys(tokenize(spec['query'])))
    if not terms: raise ValueError('query has no lexical terms')
    ranked_documents = [{'document_id': doc['id'], 'body_status': doc['body_status'],
                         'document_validity': doc['document_validity'],
                         **({'research_selection': doc['research_selection']} if 'research_selection' in doc else {})}
                        for doc in documents]
    bibliography_fields = {'title', 'authors', 'year', 'doi', 'jel', 'keywords', 'citation_key', 'abstract'}
    rank_groups = [[(row, row['text']) for row in passages],
                   [(row, ' '.join([row['claim'], *row.get('facets', {}).values(),
                                    json.dumps(row.get('content', {}), ensure_ascii=False, sort_keys=True),
                                    ' '.join(row.get('knowledge_ids', [])),
                                    json.dumps({key: value for key, value in by_id[row['document_id']]['metadata'].items()
                                                if key in bibliography_fields},
                                               ensure_ascii=False, sort_keys=True)]))
                    for row in selected],
                   [(row, json.dumps({key: value for key, value in by_id[row['document_id']]['metadata'].items()
                                      if key in bibliography_fields}, ensure_ascii=False, sort_keys=True))
                    for row in ranked_documents]]
    rank_statistics = []
    for rank_items in rank_groups:
        tokens = [tokenize(value) for _, value in rank_items]
        counts = [Counter(value) for value in tokens]
        mean = sum(map(len, tokens))/len(tokens) if tokens else 0.
        df = {term: sum(term in count for count in counts) for term in terms}
        rank_statistics.append((df, mean))
        for (row, _), count, words in zip(rank_items, counts, tokens):
            score = 0.
            for term in terms:
                frequency = count[term]
                if frequency:
                    score += math.log(1 + (len(tokens)-df[term]+.5)/(df[term]+.5))*frequency*2.2/(frequency+1.2*(.25+.75*len(words)/mean))
            row['bm25'] = score
    # A candidate that matches no query term scores 0: it is not a result.
    passages = [row for row in passages if row['bm25'] > 0]
    selected = [row for row in selected if row['bm25'] > 0]
    passages.sort(key=lambda row: (-row['bm25'], row['document_id'], row['page'], row['start']))
    selected.sort(key=lambda row: (-row['bm25'], row['document_id'], row['id']))
    document_scores = {row['document_id']: row['bm25'] for row in ranked_documents}
    for item in passages + selected:
        ident = item['document_id']
        document_scores[ident] = max(document_scores[ident], item['bm25'])
    for row in ranked_documents:
        row['bm25'] = document_scores[row['document_id']]
    ranked_documents.sort(key=lambda row: (-row['bm25'], row['document_id']))
    if priority_result is not None:
        for row in ranked_documents:
            row['literature_rank'] = priority_order.get(row['document_id'])
        ranked_documents.sort(key=lambda row: (row['literature_rank'] or len(documents)+1, -row['bm25'], row['document_id']))
        selected.sort(key=lambda row: (priority_order[row['document_id']], -row['bm25'], row['id']))
        passages.sort(key=lambda row: (priority_order[row['document_id']], -row['bm25'], row['page'], row['start']))
    delivered = selected[:spec['limit']]
    for claim in delivered:
        claim['relations'] = [relation for relation in by_id[claim['document_id']]['relations']
                              if 'relation_kinds' not in selection or relation['kind'] in selection['relation_kinds']]
        if 'research_selection' in by_id[claim['document_id']]:
            claim['research_selection'] = by_id[claim['document_id']]['research_selection']
        claim['evidence_status'] = 'source-location-only'
        claim['relation_status'] = 'researcher-asserted'
    design_sources, design_propositions = {}, []
    for claim in delivered:
        for evidence in claim['evidence']:
            page = by_id[claim['document_id']]['pages'][evidence['page']-1]
            design_sources[evidence['source_id']] = {'path': page['text_path'], 'sha256': evidence['text_sha256']}
        design_propositions.append(design_proposition(claim))
    # The original five-dimension object remains a single compatible design row.
    for doc in documents:
        if isinstance(doc['propositions'], dict) and doc['id'] in selected_docs and 'proposition_ids' not in selection:
            matching = [claim for claim in (delivered if proposition_filter else propositions)
                        if claim['document_id'] == doc['id']]
            dimensions = {}
            for claim in matching:
                evidence = claim['evidence'][0]
                page = doc['pages'][evidence['page']-1]
                design_sources[evidence['source_id']] = {'path': page['text_path'], 'sha256': evidence['text_sha256']}
                dim, value = next(iter(claim['facets'].items()))
                dimensions['identifying_variation' if dim == 'identification' else dim] = {'claim': value,
                    'evidence': {key: evidence[key] for key in ('source_id', 'start', 'end', 'quote')}}
            design_propositions = [row for row in design_propositions if not row['id'].startswith(doc['id'] + ':')]
            design_propositions.append({'id': doc['id'], 'dimensions': dimensions})
    corpus_hash = _corpus_hash(documents)
    versions, unit_owners = [], {}
    for collection in (prior_docs.values(), documents):
        units = {}
        for doc in collection:
            entries = doc['propositions'].items() if isinstance(doc['propositions'], dict) else (
                (claim['id'], claim) for claim in doc['propositions'])
            for local_id, claim in entries:
                reference = doc['id'] + ':' + local_id
                if reference in unit_owners and unit_owners[reference] != doc['id']:
                    raise ValueError('proposition reference collides between document IDs')
                unit_owners[reference] = doc['id']
                units[reference] = (doc['raw_sha256'], doc.get('version'), claim)
        versions.append(units)
    before, after = versions
    altered = {key for key in before.keys() & after.keys() if before[key] != after[key]}
    relations_changed = [doc['id'] for doc in documents if doc['id'] in prior_docs
                         and doc['relations'] != prior_docs[doc['id']]['relations']]
    changed_documents = {doc['id'] for doc in documents if doc['id'] in prior_docs and (
        (doc['raw_sha256'], doc.get('version'), doc.get('extraction_sha256')) !=
        (prior_docs[doc['id']]['raw_sha256'], prior_docs[doc['id']].get('version'), prior_docs[doc['id']].get('extraction_sha256')))}
    whole_documents = changed_documents | set(relations_changed) | (prior_docs.keys() - by_id.keys())
    affected_ids = altered | (before.keys() - after.keys()) | (after.keys() - before.keys())
    changed_documents.update(unit_owners[key] for key in affected_ids if unit_owners[key] in prior_docs)
    changed_documents.update(prior_docs.keys() - by_id.keys())
    changed_documents.update(relations_changed)
    reassess = []
    for doc in [*prior_docs.values(), *documents]:
        if doc['id'] in changed_documents:
            spans = [span for version in (before, after) for key in affected_ids if key in version
                     and unit_owners[key] == doc['id']
                     for span in version[key][2].get('evidence', [version[key][2]])]
            for use in doc.get('uses', []):
                if doc['id'] not in whole_documents and not any(
                        span.get('page') == use['page'] and span.get('start', 0) < use['end']
                        and span.get('end', 0) > use['start'] for span in spans):
                    continue
                row = {'document_id': doc['id'], **use}
                if row not in reassess:
                    reassess.append(row)
    changes = {'added': sorted(after.keys() - before.keys()), 'changed': sorted(altered),
               'removed': sorted(before.keys() - after.keys()), 'relations_changed': sorted(relations_changed),
               'documents_changed': sorted(changed_documents), 'uses_to_reassess': reassess,
               'publication_changed': [doc['id'] for doc in documents if doc['id'] in prior_docs and any(
                   doc['metadata'].get(key) != prior_docs[doc['id']].get('metadata', {}).get(key) for key in PUBLICATION_FIELDS)]}
    source_use = []
    for doc in documents:
        if doc['body_status'] != 'available' or doc['id'] not in selected_docs or proposition_filter and not any(
                claim['document_id'] == doc['id'] for claim in delivered):
            continue
        claims = [claim for claim in delivered if claim['document_id'] == doc['id']]
        uses = doc['uses'] if not selection else [use for use in doc['uses'] if any(
            use['decision_id'] == claim.get('decision', {}).get('decision_id') or any(
                e['page'] == use['page'] and e['start'] < use['end'] and e['end'] > use['start']
                for e in claim['evidence']) for claim in claims)]
        source_use.append({'document_id': doc['id'], 'raw_sha256': doc['raw_sha256'],
                           'relations': [relation for relation in doc['relations'] if 'relation_kinds' not in selection
                                         or relation['kind'] in selection['relation_kinds']], 'uses': uses})
    comparisons = [{'document_id': d['id'], **{dim: d['propositions'].get(dim)
                   for dim in DIMENSIONS}} for d in documents if isinstance(d['propositions'], dict) and d['id'] in selected_docs]
    comparisons.extend({'document_id': row['document_id'], 'proposition_id': row['id'],
                        **{dim: row.get('facets', {}).get(dim) for dim in DIMENSIONS}} for row in delivered
                       if isinstance(by_id[row['document_id']]['propositions'], list))
    record = {'schema_version': 2, 'kind': 'local_corpus', 'query': spec['query'], 'corpus_sha256': corpus_hash,
              'documents': documents, 'comparison_matrix': comparisons,
              'design_sources': design_sources, 'design_propositions': design_propositions,
              'ranked_passages': passages[:spec['limit']], 'passage_count': len(passages),
              'ranked_documents': ranked_documents,
              'returned': min(len(passages), spec['limit']), 'ranked_propositions': delivered,
              'proposition_count': len(selected), 'selection': selection, 'changes': changes,
              'bm25': {'k1': 1.2, 'b': .75, 'document_frequency': rank_statistics[0][0],
                       'average_passage_tokens': rank_statistics[0][1],
                       'proposition_document_frequency': rank_statistics[1][0],
                       'average_proposition_tokens': rank_statistics[1][1]},
              'source_use': source_use}
    if priority_result is not None:
        record['search_priority'] = priority_result
    owner.save_record(directory, record)
    if index is not None:
        index.register_corpus(Path(directory) / 'source_record.json')
    return record


def _corpus_hash(documents, version=2):
    if version == 2:
        fields = ('id', 'paper_id', 'version', 'raw_sha256', 'propositions', 'relations', 'uses')
        identity = [{**{key: doc[key] for key in fields},
                     **({'research_selection': doc['research_selection']} if 'research_selection' in doc else {}),
                     **({'extraction_sha256': doc['extraction_sha256']} if 'extraction_sha256' in doc else {})}
                    for doc in documents]
        encoded = json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    elif version in (None, 1):
        encoded = json.dumps([(doc['id'], doc['raw_sha256']) for doc in documents],
                             ensure_ascii=False, separators=(',', ':'))
    else:
        raise ValueError('unsupported corpus source record version')
    return hashlib.sha256(encoded.encode()).hexdigest()


def verified_corpus_record(path, expected_sha256):
    """Verify the adopted record before selecting metadata, pages or propositions."""
    raw_record = Path(path).read_bytes()
    actual_record = hashlib.sha256(raw_record).hexdigest()
    if not isinstance(expected_sha256, str) or actual_record != expected_sha256:
        raise ValueError('corpus source record hash differs from the adopted hash')
    record = read_record(path, raw_record)
    if record.get('kind') != 'local_corpus' or not isinstance(record.get('documents'), list):
        raise ValueError('expected a local corpus source record')
    documents = record['documents']
    if len({d['id'] for d in documents}) != len(documents):
        raise ValueError('corpus contains duplicate document IDs')
    for doc in documents:
        if 'extraction_sha256' in doc and extraction_digest(doc['extraction'], doc['pages']) != doc['extraction_sha256']:
            raise ValueError('corpus extraction metadata differs from extraction hash')
    if _corpus_hash(documents, record.get('schema_version')) != record.get('corpus_sha256'):
        raise ValueError('corpus contents differ from corpus_sha256')
    return record, actual_record


def corpus_view(path, expected_sha256, *, limit=20, document_ids=None, as_of=None):
    record, digest = verified_corpus_record(path, expected_sha256)
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('view limit must be 1..1000')
    docs = {row['id']: row for row in record['documents']}
    if document_ids is not None and (not isinstance(document_ids, list) or not document_ids or set(document_ids)-docs.keys()):
        raise ValueError('view document IDs must exist in the corpus')
    priority = record.get('search_priority')
    if priority:
        priority = rank_studies(record, priority['specification'], as_of, limit)
        order = [row['document_id'] for row in priority['ranked_studies']]
    else:
        order = [row['document_id'] for row in record.get('ranked_documents', [])] or list(docs)
    chosen = (document_ids if document_ids is not None else order)[:limit]
    rows = []
    for ident in chosen:
        doc = docs[ident]
        metadata = doc.get('metadata', {})
        rows.append({'document_id': ident, 'paper_id': doc.get('paper_id'), 'version': doc.get('version'),
                     'raw_sha256': doc.get('raw_sha256'), 'body_status': doc.get('body_status'),
                     'document_validity': doc.get('document_validity'), 'extractor_version': doc.get('extractor_version'),
                     'extraction_issues': doc.get('extraction', {}).get('issues', []),
                     'page_quality': [{'page': p['page'], 'text_sha256': p['text_sha256'], **p.get('quality', {}),
                                       'evidence_allowed': page_evidence_allowed(doc.get('extraction', {}), p)} for p in doc['pages']],
                     'title': metadata.get('title'), 'authors': metadata.get('authors', []), 'doi': metadata.get('doi'),
                     'url': metadata.get('url'), 'journal': metadata.get('journal', metadata.get('container_title')),
                     'publication': publication_details(metadata, as_of), 'page_count': len(doc['pages']),
                     'proposition_count': len(doc['propositions']), 'research_selection': doc.get('research_selection'),
                     'reading_observation_count': sum(bool(row.get('current')) for row in doc.get('reading_observations', []))})
        if doc['format'] == 'vtt':
            rows[-1]['subtitle'] = doc['extraction']['metadata']['subtitle']
    return {'record_sha256': digest, 'corpus_sha256': record['corpus_sha256'], 'documents': rows,
            'document_count': len(docs), 'returned': len(rows),
            'search_priority': compact_priority(priority) if priority else None}


def compact_priority(priority):
    if priority is None:
        return None
    keys = ('rank', 'document_id', 'paper_id', 'version', 'raw_sha256', 'title', 'authors', 'doi', 'url',
            'publication', 'priority', 'match_document_id', 'first_release_date', 'latest_manuscript_document_id', 'versions',
            'edition_reconciliation')
    rows = [{**{key: row[key] for key in keys},
             'match': {key: value for key, value in row['match'].items() if key != 'evidence'}}
            for row in priority['ranked_studies']]
    return {**{key: priority[key] for key in ('as_of', 'year', 'windows', 'policy_id', 'policy_sha256',
                                            'candidate_count', 'study_count', 'eligible_count')}, 'ranked_studies': rows}


def corpus_passage(path, expected_sha256, document_id, page, start=None, end=None, *, max_chars=12000):
    record, digest = verified_corpus_record(path, expected_sha256)
    if type(max_chars) is not int or not 1 <= max_chars <= 100000:
        raise ValueError('passage max_chars must be 1..100000')
    matches = [row for row in record['documents'] if row['id'] == document_id]
    if len(matches) != 1:
        raise ValueError('selected document ID does not exist')
    result = verified_passage(matches[0], page, start, end, require_evidence=False)
    if result['end'] - result['start'] > max_chars:
        raise ValueError('selected passage exceeds max_chars; select explicit start and end offsets')
    return {'record_sha256': digest, 'corpus_sha256': record['corpus_sha256'], 'passage': result,
            'reading_status': 'returned_source_range' if result.get('evidence_allowed', True) else 'returned_unverified_range',
            'reading_observation_written': False}


def load_corpus_record(path, expected_sha256, *, proposition_ids=None, as_of=None):
    """Retrieve selected stored claims after checking the record and their current sources."""
    record, actual_record = verified_corpus_record(path, expected_sha256)
    documents = record['documents']
    if proposition_ids is not None and (not isinstance(proposition_ids, list) or not proposition_ids
            or any(not isinstance(item, str) or not item.strip() for item in proposition_ids)
            or len(set(proposition_ids)) != len(proposition_ids)):
        raise ValueError('proposition_ids must be a nonempty list of distinct IDs')
    candidates = []
    for doc in documents:
        if isinstance(doc['propositions'], dict):
            for facet, value in doc['propositions'].items():
                if facet not in DIMENSIONS or not isinstance(value, dict):
                    raise ValueError('invalid stored legacy proposition')
                candidates.append((doc, {'id': facet, 'kind': 'claim', 'claim': value['claim'],
                    'attribution': {'actor': 'researcher', 'role': 'researcher'}, 'facets': {facet: value['claim']},
                    'evidence': [{key: value[key] for key in ('page', 'start', 'end')}]}, True))
        elif isinstance(doc['propositions'], list):
            candidates.extend((doc, copy.deepcopy(value), False) for value in doc['propositions'])
        else:
            raise ValueError('invalid stored propositions')
    full_ids = [doc['id'] + ':' + claim['id'] for doc, claim, _ in candidates]
    if len(full_ids) != len(set(full_ids)):
        raise ValueError('corpus contains duplicate proposition IDs')
    chosen = []
    priority = record.get('search_priority')
    priority_order = None
    if priority is not None:
        priority = rank_studies(record, priority['specification'], as_of, len(documents))
        priority_order = _priority_document_order(priority)
    if proposition_ids is None:
        chosen = [i for i, (doc, _, _) in enumerate(candidates) if priority_order is None or doc['id'] in priority_order]
        if priority_order is not None:
            chosen.sort(key=lambda i: priority_order[candidates[i][0]['id']])
    else:
        for identity in proposition_ids:
            matches = [i for i, (doc, claim, _) in enumerate(candidates)
                       if identity == doc['id'] + ':' + claim['id'] or identity == claim['id']]
            if len(matches) != 1 or matches[0] in chosen:
                raise ValueError('proposition ID is missing, ambiguous or selected twice: ' + identity)
            chosen.append(matches[0])
    ranked = {(row['document_id'], row['id']): row.get('bm25') for row in record.get('ranked_propositions', [])}
    selected, design_sources, checked_documents = [], {}, set()
    for index in chosen:
        doc, claim, legacy = candidates[index]
        ident = doc['id']
        if not isinstance(claim.get('evidence'), list) or not claim['evidence']:
            raise ValueError('stored proposition needs source evidence')
        if ident not in checked_documents:
            _verify_original(doc)
            checked_documents.add(ident)
        for evidence in claim['evidence']:
            page, start, end = (evidence.get(key) for key in ('page', 'start', 'end'))
            page_path, span = _verified_page_span(doc, page, start, end)
            if not legacy:
                _check_saved_quote(evidence, span, 'proposition')
            evidence.update(span)
            design_sources[span['source_id']] = {'path': str(page_path), 'sha256': span['text_sha256']}
        authored = {key: value for key, value in claim.items() if key not in {'evidence', 'proposition_sha256'}}
        authored['evidence'] = [{key: evidence[key] for key in ('page', 'start', 'end')} for evidence in claim['evidence']]
        identity = {'document_id': ident, 'paper_id': doc.get('paper_id', ident), 'version': doc.get('version'),
                    'raw_sha256': doc['raw_sha256'], 'authored': authored,
                    'page_hashes': [e['text_sha256'] for e in claim['evidence']]}
        if doc['format'] == 'vtt':
            identity['subtitle_identity'] = list(subtitle_identity(doc['extraction']['metadata']['subtitle']))
        prop_hash = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True,
            separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        if not legacy and claim.get('proposition_sha256') != prop_hash:
            raise ValueError('stored proposition hash differs from its source and authored content')
        selected.append({'document_id': ident, 'paper_id': doc.get('paper_id', ident), 'version': doc.get('version'),
                         'raw_sha256': doc['raw_sha256'], **claim, 'proposition_sha256': prop_hash,
                         'bm25': ranked.get((ident, claim['id'])), 'relations': doc['relations'],
                         **({'research_selection': doc['research_selection']} if 'research_selection' in doc else {}),
                         'evidence_status': 'source-location-only', 'relation_status': 'researcher-asserted'})
    design_propositions = []
    for claim in selected:
        design_propositions.append(design_proposition(claim))
    for doc in documents:
        if isinstance(doc['propositions'], dict):
            matching = [item for item in selected if item['document_id'] == doc['id']]
            if matching:
                combined = {}
                for item in matching:
                    evidence = item['evidence'][0]
                    facet, value = next(iter(item['facets'].items()))
                    combined['identifying_variation' if facet == 'identification' else facet] = {
                        'claim': value, 'evidence': {key: evidence[key] for key in ('source_id', 'start', 'end', 'quote')}}
                design_propositions = [row for row in design_propositions if not row['id'].startswith(doc['id'] + ':')]
                design_propositions.append({'id': doc['id'], 'dimensions': combined})
    source_use = []
    for doc in documents:
        claims = [item for item in selected if item['document_id'] == doc['id']]
        if not claims:
            continue
        uses = [use for use in doc.get('uses', []) if any(
            use['decision_id'] == claim.get('decision', {}).get('decision_id') or any(
                e['page'] == use['page'] and e['start'] < use['end'] and e['end'] > use['start']
                for e in claim['evidence']) for claim in claims)]
        for relation in doc['relations']:
            target = relation.get('target')
            if target is not None and (target.get('document_id') not in {item['id'] for item in documents}
                    or 'proposition_id' in target and target['document_id'] + ':' + target['proposition_id'] not in full_ids):
                raise ValueError('stored relation target does not exist')
        locators = [('relation', e) for relation in doc['relations'] for e in relation.get('evidence', [])]
        locators.extend(('use', {key: use[key] for key in ('page', 'start', 'end')}) for use in uses)
        for kind, evidence in locators:
            page, start, end = (evidence.get(key) for key in ('page', 'start', 'end'))
            _, span = _verified_page_span(doc, page, start, end)
            if kind == 'relation':
                _check_saved_quote(evidence, span, kind)
        source_use.append({'document_id': doc['id'], 'raw_sha256': doc['raw_sha256'],
                           'relations': doc['relations'], 'uses': uses})
    return {'record_sha256': actual_record, 'corpus_sha256': record['corpus_sha256'],
            'propositions': selected, 'design_sources': design_sources,
            'design_propositions': design_propositions, 'source_use': source_use,
            'search_priority': compact_priority(priority) if priority else None}


# Evidence report helpers: candidates are never reading observations or adopted quotes.
def _quote_key(text):
    """NFC and collapsed whitespace, with original character intervals per output character."""
    clusters = []
    for i, char in enumerate(text):
        if char.isspace() and clusters and clusters[-1][0].isspace():
            prior, start, _ = clusters[-1]
            clusters[-1] = (prior + char, start, i + 1)
        elif clusters and not char.isspace() and not clusters[-1][0].isspace() and (
                unicodedata.combining(char) or unicodedata.normalize('NFC', clusters[-1][0] + char) !=
                unicodedata.normalize('NFC', clusters[-1][0]) + unicodedata.normalize('NFC', char)):
            prior, start, _ = clusters[-1]
            clusters[-1] = (prior + char, start, i + 1)
        else:
            clusters.append((char, i, i + 1))
    normalized, offsets = [], []
    for cluster, start, end in clusters:
        value = ' ' if cluster.isspace() else unicodedata.normalize('NFC', cluster)
        normalized.append(value)
        offsets.extend([(start, end)] * len(value))
    return ''.join(normalized), offsets


# One bounded, regex-only reader of the quantities in original text, shared by proposition
# registration, citation candidates and reports. Every quantity is a signed number with its
# unit, or a range of two such numbers with its unit; a span may not cut through one.
_SIGN = r'[+\-−–﹣＋－]'
_NUMBER = r'(?:\d+(?:[,.]\d+)*|[.,]\d+)(?:[eE][+\-−]?\d+|[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+)?'
_SIGNED = r'(?:' + _SIGN + r'[ \t]{0,2})?' + _NUMBER
_UNIT = (r'(?:percentage[ -]points?\b|per[ -]?cent\b|percent\b|pp\b|bps?\b|basis points?\b|[%％‰]|ポイント|円|人|ドル|万円|'
         r'(?:thousand|million|billion|trillion)s?\b|USD\b|JPY\b|EUR\b|'
         r'(?:standard deviations?|SDs?|hours?|days?|weeks?|months?|years?|kg|km|mm|cm)\b)')
_RAW_QUANTITY = re.compile(r'(?<![\w.])[$€£¥]?' + _SIGNED +
    r'(?:\s{0,8}(?:[–—~〜～−-]|\bto\b)\s{0,8}[$€£¥]?' + _SIGNED + r')?'
    r'(?:[ \t]{0,2}' + _UNIT + r')*', re.I)
_MATH_RANGE = re.compile(r'(?<!\$)\$\$[^$]+\$\$|(?<!\$)\$[^$\n]+\$|\\\([^\n]+?\\\)|\\\[[\s\S]+?\\\]')
_SIGN_ONLY = re.compile(_SIGN)
_QUANTITY_CACHE = {}


def source_quantities(text):
    """Quantities and delimited equations of one page: (start, end, raw, kind) sorted by start, one linear scan each."""
    key = hashlib.sha256(text.encode('utf-8', 'surrogatepass')).digest()
    if key not in _QUANTITY_CACHE:
        found = [(m.start(), m.end(), m[0], 'quantity') for m in _RAW_QUANTITY.finditer(text)]
        found += [(m.start(), m.end(), m[0], 'equation') for m in _MATH_RANGE.finditer(text)]
        if len(_QUANTITY_CACHE) >= 8:
            _QUANTITY_CACHE.pop(next(iter(_QUANTITY_CACHE)))
        _QUANTITY_CACHE[key] = sorted(found)
    return _QUANTITY_CACHE[key]


def span_quantities(text, start, end):
    """Verify the unit, sign and range of every quantity the span touches against the page, then list those it holds.

    A span that starts or ends inside a quantity (0.8 of 0.8%, 1.2 of -1.2, 0.8 of 0.8 to 1.7%) or inside a
    delimited equation is rejected with the part it drops."""
    quantities = source_quantities(text)
    hit = bisect.bisect_left(quantities, (end,))
    for a, b, raw, kind in quantities[:hit]:
        for point, side in ((start, 'start'), (end, 'end')):
            if a < point < b:
                dropped = raw[:point - a] if side == 'start' else raw[point - a:]
                raise ValueError(f'quote cuts through a signed quantity, unit, range or equation: {raw.strip()!r} '
                                 f'at [{a},{b}); the span drops {dropped.strip()!r}')
    if (start and unicodedata.combining(text[start]) or end < len(text) and unicodedata.combining(text[end])):
        raise ValueError('quote cuts through a combined character')
    return [{'start': a, 'end': b, 'raw': raw.strip(), 'negative': bool(_SIGN_ONLY.match(raw.lstrip('$€£¥ '))),
             'range': bool(re.search(r'\d\s{0,8}(?:[–—~〜～−-]|\bto\b)\s{0,8}[$€£¥]?[+\-−–﹣＋－]?[ \t]{0,2}[\d.,]', raw))}
            for a, b, raw, kind in quantities[bisect.bisect_left(quantities, (start,)):hit]
            if kind == 'quantity' and b <= end]


def check_quote_boundary(text, start, end):
    """Reject an excerpt that cuts through a signed quantity, range, unit or delimited equation."""
    span_quantities(text, start, end)


def quote_candidates(document, page, transcription):
    """Locate all possible spans; do not select a repeated match automatically."""
    if not isinstance(transcription, str) or not transcription.strip():
        raise ValueError('a nonempty transcription is required')
    whole = verified_passage(document, page)
    text = whole['quote']
    key, offsets = _quote_key(text)
    target = _quote_key(transcription)[0].strip()
    found, pos = [], 0
    while (at := key.find(target, pos)) != -1:
        pos = at + 1
        start, end = offsets[at][0], offsets[at + len(target)-1][1]
        if _quote_key(text[start:end])[0].strip() != target:
            continue
        try:
            quantities = span_quantities(text, start, end)
        except ValueError:
            continue
        span = {**verified_passage(document, page, start, end), 'quantities': quantities}
        if span not in found:
            found.append(span)
    return {'normalization': 'NFC + collapsed whitespace (candidate only)', 'candidates': found}


def _writing_owner():
    # Both repository and .agents installations place harness beside skills.
    harness = Path(__file__).resolve().parents[3] / 'harness'
    if harness.is_dir() and str(harness) not in sys.path:
        sys.path.insert(0, str(harness))
    import claim_record
    return claim_record


def _report_text(row, key):
    if not isinstance(row, dict) or not isinstance(row.get(key), str) or not row[key].strip():
        raise ValueError(f'{key} requires nonempty text')
    return row[key]


def _report_rows(value, label):
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ValueError(f'{label} requires an array of objects')
    return value


def _report_index(value, key):
    result = {}
    for row in _report_rows(value, key):
        ident = _report_text(row, key)
        if ident in result:
            raise ValueError(f'duplicate {key}: {ident}')
        result[ident] = row
    return result


def _language(row):
    language = _report_text(row, 'language')
    if not re.fullmatch(r'[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*', language):
        raise ValueError('language must be a language tag')
    direction = row.get('direction', 'rtl' if language.split('-')[0].lower() in
                        {'ar', 'fa', 'he', 'ur', 'ps', 'yi', 'dv', 'ku'} else 'ltr')
    if direction not in ('ltr', 'rtl'):
        raise ValueError('direction must be ltr or rtl')
    return {'language': language, 'direction': direction}


def _contained(fragment, span):
    return (fragment['page'] == span['page'] and span['start'] <= fragment['start'] < fragment['end'] <= span['end']
            and fragment['text_sha256'] == span['text_sha256'])


def verified_readings(document):
    """Recheck current observations without promoting an inspection to adoption."""
    result = []
    for row in document.get('reading_observations', []):
        if not row.get('current'):
            continue
        if row['raw_sha256'] != document['raw_sha256'] or row.get('version') != document.get('version'):
            raise ValueError('current reading observation differs from corpus edition')
        if document.get('format') == 'vtt' and row.get('subtitle_identity') != list(subtitle_identity(document['extraction']['metadata']['subtitle'])):
            raise ValueError('reading observation differs from subtitle identity')
        for evidence in row['evidence']:
            span = verified_passage(document, evidence['page'], evidence['start'], evidence['end'])
            _check_saved_quote(evidence, span, 'reading')
        result.append(row)
    return result


def evidence_extracts(path, expected_sha256, specification):
    """Project issue/claim extracts from verified corpus propositions, never from copied quotations."""
    record, digest = verified_corpus_record(path, expected_sha256)
    docs = {d['id']: d for d in record['documents']}
    extracts = _report_index(specification, 'extract_id')
    claim_ids = list(dict.fromkeys(_report_text(row, 'claim_id') for row in extracts.values()))
    loaded = load_corpus_record(path, expected_sha256, proposition_ids=claim_ids)['propositions'] if claim_ids else []
    claims = {row['document_id'] + ':' + row['id']: row for row in loaded}
    result, passages = [], {}
    for row in extracts.values():
        issue, claim_id = _report_text(row, 'issue_id'), row['claim_id']
        claim = claims.get(claim_id)
        if claim is None:
            raise ValueError('extract claim_id must use the full corpus proposition ID')
        doc = docs[claim['document_id']]
        fragments, omissions = [], []
        if 'annotation' in row and not isinstance(row['annotation'], str):
            raise ValueError('researcher annotation requires text')
        for locator in _report_rows(row.get('fragments'), 'fragments'):
            passage_id = _report_text(locator, 'passage_id')
            if (locator.get('document_id') != doc['id'] or 'version' not in locator
                    or locator['version'] != doc.get('version') or locator.get('raw_sha256') != doc['raw_sha256']):
                raise ValueError('fragment must identify the original document and edition')
            if any(type(locator.get(k)) is not int for k in ('page', 'start', 'end')):
                raise ValueError('fragment requires explicit page, start and end')
            span = verified_passage(doc, locator['page'], locator['start'], locator['end'])
            if any(locator[k] != span[k] for k in ('quote', 'quote_sha256', 'text_sha256', 'source_id') if k in locator):
                raise ValueError('supplied fragment quote or hash differs from original')
            if not any(_contained(span, evidence) for evidence in claim['evidence']):
                raise ValueError('fragment falls outside the cited proposition evidence')
            page_text = doc['pages'][span['page']-1]['text']
            quantities = span_quantities(page_text, span['start'], span['end'])
            if fragments:
                prev = fragments[-1]
                if (span['page'], span['start']) < (prev['page'], prev['end']):
                    raise ValueError('fragments must be in original order without overlap')
                if (prev['page'], prev['end']) != (span['page'], span['start']):
                    omissions.append({'after': prev['passage_id'], 'before': passage_id,
                                      'from': [prev['page'], prev['end']], 'to': [span['page'], span['start']], 'marker': '…'})
            context = []
            for start, end in ((max(0, span['start']-120), span['start']),
                               (span['end'], min(len(page_text), span['end']+120))):
                if start < end:
                    context.append(verified_passage(doc, span['page'], start, end))
            value = {**span, 'quantities': quantities, 'passage_id': passage_id, 'study_id': doc.get('paper_id', doc['id']),
                     **_language(locator), 'context': context,
                     'page_path': doc['pages'][span['page']-1]['text_path'],
                     'locators': [loc for loc in doc['pages'][span['page']-1].get('locators', [])
                                  if loc['start'] < span['end'] and loc['end'] > span['start']]}
            for key in ('section', 'table', 'equation', 'figure'):
                registered = claim.get('location', {}).get(key)
                if key in locator:
                    label = _report_text(locator, key)
                    if registered is not None and registered != label:
                        raise ValueError('fragment exhibit label differs from registered proposition')
                    value[key] = label
                elif registered is not None:
                    value[key] = registered
            if passage_id in passages and passages[passage_id] != value:
                raise ValueError('passage ID refers to different original ranges or metadata')
            passages[passage_id] = value
            fragments.append(value)
        if not fragments:
            raise ValueError('extract must have at least one original fragment')
        if omissions:
            _report_text(row, 'omission_judgment')
        translations = []
        for translation in _report_rows(row.get('translations', []), 'translations'):
            original_id = _report_text(translation, 'original_passage_id')
            if original_id not in {p['passage_id'] for p in fragments}:
                raise ValueError('translation must reference an original fragment of this extract')
            translations.append({'original_passage_id': original_id, 'translator': _report_text(translation, 'translator'),
                                 'text': _report_text(translation, 'text'), **_language(translation),
                                 'status': 'translation-not-authenticated-by-original-match'})
        metadata = doc.get('metadata', {})
        quote = fragments[0]['quote']
        for previous, current in zip(fragments, fragments[1:]):
            quote += ('' if (previous['page'], previous['end']) == (current['page'], current['start']) else ' […] ') + current['quote']
        result.append({'extract_id': row['extract_id'], 'issue_id': issue, 'claim_id': claim_id,
                       'claim': claim['claim'], 'attribution': claim['attribution'], 'proposition_sha256': claim['proposition_sha256'],
                       'study_id': doc.get('paper_id', doc['id']), 'document_id': doc['id'], 'version': doc.get('version'),
                       'raw_sha256': doc['raw_sha256'], 'original_path': doc['path'],
                       'bibliography': {key: metadata.get(key) for key in ('title', 'authors', 'year', 'doi', 'url', 'retrieval_url')},
                       'selection': doc.get('research_selection'), 'fragments': fragments, 'omissions': omissions,
                       'quote': quote, 'translations': translations, 'annotation': row.get('annotation', ''),
                       'omission_judgment': row.get('omission_judgment'), 'status': 'source-location-only'})
    return {'record_sha256': digest, 'corpus_sha256': record['corpus_sha256'], 'extracts': result}


DIGEST_SECTIONS = {'undergraduate': ('intuition', 'choice'), 'graduate': ('model', 'identification'),
                   'reviewer': ('estimand', 'assumptions', 'falsification', 'unresolved')}
EXERCISE_KINDS = {'comparative_statics', 'identification', 'external_validity'}


def literature_digest(record, extracts, specification):
    """Validate authored explanations against one pool of adopted, inspected evidence.

    Scientific and translation validity remain researcher judgments. No prose is
    invented by the projection; the writing workflow supplies the sentences.
    """
    owner = _writing_owner()
    import research_artifacts
    docs = {row['id']: row for row in record['documents']}
    if (not isinstance(specification, dict) or not isinstance(specification.get('levels'), dict)
            or set(specification['levels']) != set(DIGEST_SECTIONS)):
        raise ValueError('digest requires undergraduate, graduate and reviewer levels')
    selected = specification.get('study_ids')
    if (not isinstance(selected, list) or not selected or any(not isinstance(s, str) or not s for s in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError('digest requires distinct study_ids')
    pool = {}
    for extract in extracts['extracts']:
        doc = docs[extract['document_id']]
        if (extract['study_id'] not in selected or (doc.get('research_selection') or {}).get('status') != 'adopted'):
            continue
        readings = [e for obs in verified_readings(doc) for e in obs['evidence']]
        for fragment in extract['fragments']:
            if (fragment['document_id'] != doc['id'] or fragment['version'] != doc.get('version')
                    or fragment['raw_sha256'] != doc['raw_sha256']):
                raise ValueError('digest fragment differs from its source edition')
            verified = verified_passage(doc, fragment['page'], fragment['start'], fragment['end'])
            _check_saved_quote(fragment, verified, 'digest')
            if any(_contained(fragment, e) for e in readings):
                pool.setdefault(extract['claim_id'], {})[fragment['passage_id']] = (extract, fragment)
    if set(selected) != {ex['study_id'] for claim in pool.values() for ex, _ in claim.values()}:
        raise ValueError('digest studies require adopted, currently inspected passages')
    seen, exercise_kinds = set(), set()

    def numeric_keys(text):
        return Counter((q.get('kind'), q.get('canonical_value'), q.get('canonical_unit'), q.get('bound'))
                       for q in research_artifacts.revision_quantities(text))

    def sentences(rows, studies):
        result = []
        for row in _report_rows(rows, 'sentences'):
            sid, claim_id, text = (_report_text(row, key) for key in ('sentence_id', 'claim_id', 'text'))
            if sid in seen:
                raise ValueError('duplicate digest sentence_id: ' + sid)
            seen.add(sid)
            parts = list(owner.draft_claims(text))
            if len(parts) != 1 or not parts[0][1]:
                raise ValueError(f'{sid}: each marked row must contain one complete sentence or equation')
            kind = row.get('inference_kind')
            if kind not in ('author_claim', 'researcher_inference'):
                raise ValueError(f'{sid}: distinguish author_claim from researcher_inference')
            refs = row.get('passage_ids')
            claim = pool.get(claim_id, {})
            if (not isinstance(refs, list) or not refs or any(not isinstance(p, str) or p not in claim for p in refs)
                    or len(set(refs)) != len(refs)):
                raise ValueError(f'{sid}: passage_ids must reference adopted, read evidence for the claim and edition')
            evidence = [claim[p] for p in refs]
            original_claim = evidence[0][0]['claim']
            if kind == 'author_claim' and evidence[0][0]['attribution']['role'] != 'author':
                raise ValueError(f'{sid}: researcher-attributed claim cannot be presented as an author claim')
            if 'intent_id' in row:
                _report_text(row, 'intent_id')
            if 'requirement_ids' in row and (not isinstance(row['requirement_ids'], list) or
                    any(not isinstance(r, str) or not r.strip() for r in row['requirement_ids']) or
                    len(set(row['requirement_ids'])) != len(row['requirement_ids'])):
                raise ValueError(f'{sid}: requirement IDs must be distinct existing record references')
            original = '\n'.join(p['quote'] for _, p in evidence)
            # Reuse the established claim-record numerical and inline-notation checks.
            # Simpler explanations may omit a quantity, but cannot add or change one.
            if (Counter(owner.numbers(text)) - Counter(owner.numbers(original_claim)) or
                    numeric_keys(text) - numeric_keys(original_claim) or
                    owner.units_in(text) - owner.units_in(original_claim) or
                    any(formula not in _MATH_RANGE.findall(original_claim) for formula in _MATH_RANGE.findall(text)) or
                    any(formula not in owner.INLINE.findall(original_claim) for formula in owner.INLINE.findall(text))):
                raise ValueError(f'{sid}: sentence changes the registered claim quantity, unit or notation')
            if kind == 'author_claim' and (numeric_keys(text) - numeric_keys(original) or
                                          Counter(owner.numbers(text)) - Counter(owner.numbers(original))):
                raise ValueError(f'{sid}: author quantity differs from cited original')
            if owner.DISPLAY.fullmatch(text) and text not in original_claim:
                raise ValueError(f'{sid}: display equation differs from registered claim')
            studies.update(ex['study_id'] for ex, _ in evidence)
            result.append({'sentence_id': sid, 'claim_id': claim_id, 'passage_ids': refs, 'text': text,
                           'inference_kind': kind, 'proposition_sha256': evidence[0][0]['proposition_sha256'],
                           'locators': [{key: p[key] for key in ('passage_id', 'document_id', 'study_id', 'version',
                                                                'raw_sha256', 'page', 'start', 'end', 'quote_sha256')}
                                        for _, p in evidence],
                           **{key: row[key] for key in ('intent_id', 'requirement_ids') if key in row}})
        if not result:
            raise ValueError('every explanation section and exercise answer requires evidence-marked sentences')
        return result

    levels = {}
    for level, required in DIGEST_SECTIONS.items():
        row = specification['levels'][level]
        if not isinstance(row, dict) or not isinstance(row.get('sections'), dict):
            raise ValueError('each level requires sections')
        sections = row['sections']
        if not set(required) <= sections.keys() or set(sections) - set(required) - {'summary', 'terms', 'people_places', 'issue_answers'}:
            raise ValueError(f'{level}: required sections: {", ".join(required)}')
        studies = set()
        checked = {key: sentences(value, studies) for key, value in sections.items()}
        exercises = []
        for exercise in _report_rows(row.get('exercises'), 'exercises'):
            topic = exercise.get('kind')
            if topic not in EXERCISE_KINDS:
                raise ValueError('exercise kind must be comparative_statics, identification or external_validity')
            exercise_kinds.add(topic)
            exercises.append({'kind': topic, 'question': _report_text(exercise, 'question'),
                              'answer': sentences(exercise.get('answer'), studies)})
        if not 2 <= len(exercises) <= 3:
            raise ValueError(f'{level}: provide two or three exercises with answers')
        if studies != set(selected):
            raise ValueError(f'{level}: every selected study must be represented')
        for key in ('reader_id', 'genre_id', 'brief_id'):
            if key in row:
                _report_text(row, key)
        levels[level] = {'sections': checked, 'exercises': exercises,
                         **{key: row[key] for key in ('reader_id', 'genre_id', 'brief_id') if key in row}}
    if exercise_kinds != EXERCISE_KINDS:
        raise ValueError('exercises must cover comparative statics, identification and external validity')
    return {'study_ids': selected, 'record_sha256': extracts['record_sha256'], 'levels': levels,
            'status': 'source-location-and-registered-quantity-checked; scientific judgment by researcher'}
