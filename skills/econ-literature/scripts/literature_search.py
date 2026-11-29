#!/usr/bin/env python3
"""Federated economics literature search: several sources at once, merged, deduplicated and ranked by the
journal and working-paper policy of research_search.py.

  search    --query Q [--query Q2 ...] [--from YEAR] [--to YEAR] [--field FIELD ...]
            [--sources journals,openalex,crossref,semanticscholar,arxiv,cinii,jstage] [--limit N] --output DIR
            ('journals' searches the top five, the fields' journals and NBER directly through Crossref)
  snowball  --doi DOI [--limit N] --output DIR       backward references and forward citations of one paper
  contexts  --doi DOI [--limit N] --output DIR       sentences in citing papers that cite this paper (Semantic Scholar)

Sources: OpenAlex (works, citations; set OPENALEX_API_KEY or a proxy credential when the shared quota is used),
Crossref (journal metadata), Semantic Scholar (relevance search, citation contexts; SEMANTIC_SCHOLAR_API_KEY
raises the rate limit), arXiv (econ.* preprints), CiNii Research and J-STAGE (Japanese literature).
  lookup KEY [--author NAME --year YEAR --affiliation INSTITUTION] --output DIR
  author KEY [--from YEAR --to YEAR --jel CODE --topic Q] --output DIR
  neighbors --parent-study-id ID (--issn ISSN --volume VOL --issue ISSUE | --series NAME --number NUM) --output DIR
  links --parent-study-id ID --input JSON [--index-event-id ID] --output DIR

Every raw response is saved under DIR/raw; DIR/works.json holds the merged records and DIR/ranked.md the table.
Search events retain all candidates and raw hashes; --event-dir shares a ledger across command outputs.
"""
import argparse
import hashlib
import html
import json
import math
import os
import re
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from contextvars import ContextVar
from datetime import date
from pathlib import Path
from urllib.parse import quote, unquote, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landscape import append_search_event, make_search_event, read_search_events  # noqa: E402
from research_search import journal_policy, publication_details, search_windows, venue_priority  # noqa: E402
from research_sources import retrieve, safe_record_url, urlopen, validate_url  # noqa: E402

USER_AGENT = 'econ-literature-search/1.0'
ALL_SOURCES = ('journals', 'openalex', 'crossref', 'semanticscholar', 'arxiv', 'cinii', 'jstage')
ARXIV_CATEGORIES = ('econ.EM', 'econ.GN', 'econ.TH', 'q-fin.EC', 'stat.ME')
# DOI prefixes of working-paper series that Crossref lists without a container title
WP_PREFIXES = {'10.3386': 'NBER Working Papers', '10.1596': 'World Bank Policy Research Working Paper',
               '10.5089': 'IMF Working Papers', '10.21033': 'Federal Reserve Bank Working Paper'}
# Japanese academic venues and discussion-paper series ranked as listed venues (tier 3)
JA_VENUES = ('経済研究', '日本経済研究', '日本労働研究雑誌', '社会保障研究', '季刊社会保障研究', 'フィナンシャル・レビュー',
             '経済分析', '金融研究', '経済学論集', '経済論叢', '国民経済雑誌', '三田学会雑誌', '経済セミナー',
             'RIETI Discussion Paper', 'RIETI Policy Discussion Paper', '日本銀行ワーキングペーパー', 'Bank of Japan Working Paper',
             'ESRI Discussion Paper', 'JILPT', '労働政策研究報告書', 'CIRJE', 'Japanese Economic Review',
             'Journal of the Japanese and International Economies', 'Japan and the World Economy', '応用経済学研究',
             '行動経済学', '医療経済研究', '社会政策', '人口学研究', '地域学研究', '都市計画論文集')
TIER_LABEL = {0: 'Top 5', 1: 'Field leader', 2: 'W1 working paper (recent)', 3: 'Listed venue / W2', 4: 'Other'}


# ---------------------------------------------------------------- HTTP

def frozen_response(raw_dir, payload):
    """Store the exact bytes once. The display-oriented legacy raw names can be reused."""
    data = payload if isinstance(payload, bytes) else (
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode('utf-8'))
    digest = hashlib.sha256(data).hexdigest()
    path = raw_dir / 'responses' / (digest + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError('raw response hash mismatch')
    else:
        path.write_bytes(data)
    return {'response_hash': digest, 'response_path': str(path.resolve())}


CAPTURE = ContextVar('literature_capture', default=None)


def _fetch(url, raw, name, headers=None):
    """Capture transport results even when a fixture replaces fetch()."""
    body, status = fetch(url, raw, name, headers)
    capture = CAPTURE.get()
    if capture is not None:
        transport = capture.get('transport', {}).pop(name, None)
        if transport is None:
            # An adapter fixture has no acquisition receipt. Do not associate it
            # with the previous real request's receipt for a reused raw name.
            payload = {'url': url, 'status': status, 'body': body, 'trust': 'data'}
            snapshot = frozen_response(raw, payload)
            attempts = [snapshot]
            path = raw / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({**payload, 'attempts': attempts}), encoding='utf-8')
            transport = dict(snapshot, status=status, name=name, attempts=attempts, trust='data')
        capture['responses'].append(transport)
    return body, status


def observe_response(hits, error=None):
    """Record unfiltered rows for provider calls whose ranked view has local filters."""
    capture = CAPTURE.get()
    if capture is not None and capture['responses']:
        capture['observations'][len(capture['responses']) - 1] = (hits, error)


def fetch(url, raw_dir, name, headers=None, retries=2, *, visibility='public'):
    """Use the common acquisition owner; retain the index's (text, status) API."""
    raw_dir = Path(raw_dir)
    capture = CAPTURE.get()
    try:
        data, meta = retrieve(url, raw_dir, name,
                              headers={'User-Agent': USER_AGENT, **(headers or {})},
                              retries=retries, open_request=urlopen, purpose='index',
                              visibility=capture['visibility'] if capture is not None else visibility,
                              event_dir=capture['event_dir'] if capture is not None else raw_dir)
        body, status = data.decode('utf-8', 'replace'), meta['http_status']
        history = meta['attempts']
    except (ValueError, RuntimeError) as exc:
        # The shared owner records failure details and redacts credentials.
        # No failed response body or exception URL becomes an index document.
        history = getattr(exc, 'attempts', [])
        last = history[-1] if history else {}
        status = last.get('http_status') or 0
        if status < 400:
            status = 0
        body = last.get('error_class') or 'acquisition_error'
    attempts = []
    for row in history:
        attempt_status = row.get('http_status') or 0
        payload = {'url': row.get('requested_url'), 'status': attempt_status,
                   'body': body if row['status'] == 'ok' else row.get('error_class'),
                   'fetch_id': row['fetch_id'], 'trust': 'data'}
        attempts.append(dict(frozen_response(raw_dir, payload), fetch_id=row['fetch_id'],
                             status=attempt_status, trust='data',
                             source_id=row.get('source_id'), error_class=row.get('error_class')))
    last = history[-1] if history else {}
    payload = {'url': last.get('requested_url'), 'status': status, 'body': body,
               'trust': 'data', 'fetch_id': last.get('fetch_id')}
    snapshot = frozen_response(raw_dir, payload)
    if not attempts:
        attempts = [snapshot]
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / name).write_text(json.dumps({**payload, 'attempts': attempts}),
                                encoding='utf-8')
    if capture is not None:
        capture.setdefault('transport', {})[name] = dict(
            snapshot, status=status, name=name, attempts=attempts, trust='data')
    return body, status


def openalex_headers():
    key = os.environ.get('OPENALEX_API_KEY')
    return {'Authorization': 'Bearer ' + key} if key else {}


def s2_headers():
    key = os.environ.get('SEMANTIC_SCHOLAR_API_KEY')
    return {'x-api-key': key} if key else {}


# ---------------------------------------------------------------- normalization

def norm_title(title):
    text = unicodedata.normalize('NFKC', title or '').lower()
    return re.sub(r'[^\w]+', ' ', text).strip()


def norm_doi(doi):
    if not doi:
        return None
    doi = doi.strip().lower()
    doi = re.sub(r'^(?:https?://(dx\.)?doi\.org/|doi:\s*)', '', doi)
    doi = unquote(doi)
    return doi or None


def record(source, **fields):
    base = {'title': None, 'authors': [], 'year': None, 'venue': None, 'type': None, 'doi': None, 'url': None,
            'oa_url': None, 'cited_by': None, 'abstract': None, 'publisher': None, 'publication_dates': {},
            'ids': {}, 'sources': [source]}
    base.update({k: v for k, v in fields.items() if v not in (None, '', [], {})})
    base['doi'] = norm_doi(base.get('doi'))
    for key in ('title', 'venue', 'abstract'):
        if isinstance(base.get(key), str):
            base[key] = ' '.join(re.sub(r'<[^>]+>', ' ', html.unescape(html.unescape(base[key]))).split()) or None
    return base


def openalex_abstract(index):
    if not isinstance(index, dict):
        return None
    words = sorted((pos, word) for word, positions in index.items() for pos in positions)
    return ' '.join(word for _, word in words) or None


# ---------------------------------------------------------------- sources

def search_openalex(query, years, limit, raw):
    params = {'search': query, 'per-page': min(limit, 100),
              'select': 'id,doi,title,publication_year,publication_date,type,cited_by_count,primary_location,'
                        'authorships,open_access,best_oa_location,locations,abstract_inverted_index'}
    if years:
        params['filter'] = f'publication_year:{years[0]}-{years[1]}'
    body, status = _fetch('https://api.openalex.org/works?' + urlencode(params), raw, f'openalex-{slug(query)}.json',
                         openalex_headers())
    if status != 200:
        return [], f'OpenAlex HTTP {status}: {body[:160]}'
    return openalex_records(body), None


def search_crossref(query, years, limit, raw):
    params = {'query.bibliographic': query, 'rows': min(limit, 100),
              'select': 'DOI,title,container-title,issued,published-print,published-online,type,author,'
                        'is-referenced-by-count,publisher,abstract,URL,link,license,relation'}
    if years:
        params['filter'] = f'from-pub-date:{years[0]}-01-01,until-pub-date:{years[1]}-12-31'
    body, status = _fetch('https://api.crossref.org/works?' + urlencode(params), raw, f'crossref-{slug(query)}.json')
    if status != 200:
        return [], f'Crossref HTTP {status}: {body[:160]}'
    return [crossref_record(w) for w in json_rows(body, 'message', 'items')], None


def crossref_record(w):
    def date_of(key):
        parts = ((w.get(key) or {}).get('date-parts') or [[None]])[0]
        return '-'.join(f'{p:02d}' if i else str(p) for i, p in enumerate(parts) if p) or None
    dates = {k: v for k, v in {'issued': date_of('issued'), 'published_print': date_of('published-print'),
                               'published_online': date_of('published-online')}.items() if v}
    issued = dates.get('issued')
    doi = w.get('DOI') or ''
    series = WP_PREFIXES.get(doi.split('/')[0])
    return record('crossref', title=(w.get('title') or [None])[0], year=int(issued[:4]) if issued else None,
                  venue=(w.get('container-title') or [None])[0] or series,
                  type='working-paper' if series else w.get('type'), doi=doi,
                  url=w.get('URL'), cited_by=w.get('is-referenced-by-count'), publisher=w.get('publisher'),
                  abstract=re.sub(r'<[^>]+>', ' ', w.get('abstract') or '').strip() or None,
                  authors=[' '.join(x for x in (a.get('given'), a.get('family')) if x) for a in w.get('author', [])][:12],
                  publication_dates=dates, ids={'crossref': w.get('DOI')},
                  declared_links=w.get('link'), declared_licenses=w.get('license'),
                  declared_relations=w.get('relation'),
                  author_ids=[a['ORCID'].removeprefix('https://orcid.org/') for a in w.get('author', []) if a.get('ORCID')],
                  affiliations=[i.get('name') for a in w.get('author', []) for i in a.get('affiliation', []) if i.get('name')],
                  author_affiliations=[{'name': ' '.join(x for x in (a.get('given'), a.get('family')) if x),
                                        'affiliations': [i.get('name') for i in a.get('affiliation', []) if i.get('name')]}
                                       for a in w.get('author', [])],
                  volume=w.get('volume'), issue=w.get('issue'), number=w.get('article-number') or w.get('report-number'))


def search_crossref_targeted(query, years, limit, raw, fields=()):
    """Crossref restricted to the leading journals of the plan (top five and the fields' journals) and to the
    NBER DOI prefix, so that leading publications surface even when general relevance search ranks them low."""
    plan = journal_policy(list(fields))
    venues = list(dict.fromkeys(venue for group in plan['groups'].values() for venue in group))
    for field in plan['fields'].values():
        venues += [v for v in field.get('journals', []) if v not in venues]
    out, errors = [], []
    succeeded = False

    def items(body, status, label):
        nonlocal succeeded
        if status != 200:
            errors.append(f'{label} HTTP {status}')
            observe_response([], errors[-1])
            return []
        try:
            rows = json_rows(body, 'message', 'items')
        except (ValueError, KeyError, TypeError) as exc:
            errors.append(f'{label}: {exc}')
            observe_response([], errors[-1])
            return []
        succeeded = True
        return rows

    for venue in venues:
        params = {'query.bibliographic': query, 'query.container-title': plan['venues'][venue]['name'],
                  'rows': max(5, min(limit, 10)),
                  'select': 'DOI,title,container-title,issued,published-print,published-online,type,author,'
                            'is-referenced-by-count,publisher,URL'}
        if years:
            params['filter'] = f'from-pub-date:{years[0]}-01-01,until-pub-date:{years[1]}-12-31,type:journal-article'
        else:
            params['filter'] = 'type:journal-article'
        body, status = _fetch('https://api.crossref.org/works?' + urlencode(params), raw, f'crossref-{venue}-{slug(query)}.json')
        names = {norm_title(plan['venues'][venue]['name'])} | {norm_title(a) for a in plan['venues'][venue]['aliases']}
        raw_hits = []
        for w in items(body, status, venue):
            row = dict(crossref_record(w), sources=['journals'])
            if norm_title((w.get('container-title') or [''])[0]) in names:
                out.append(row)
                raw_hits.append(row)
            else:
                raw_hits.append(dict(row, excluded_reason='container does not match targeted venue'))
        if status == 200 and CAPTURE.get() is not None and len(CAPTURE.get()['responses']) - 1 not in CAPTURE.get()['observations']:
            observe_response(raw_hits)
        time.sleep(0.2)
    nber = {'query.bibliographic': query, 'rows': min(limit, 20), 'filter': 'prefix:10.3386' +
            (f',from-pub-date:{years[0]}-01-01,until-pub-date:{years[1]}-12-31' if years else '')}
    body, status = _fetch('https://api.crossref.org/works?' + urlencode(nber), raw, f'crossref-nber-{slug(query)}.json')
    nber_hits = [dict(crossref_record(w), sources=['journals']) for w in items(body, status, 'NBER')]
    out += nber_hits
    if status == 200 and CAPTURE.get() is not None and len(CAPTURE.get()['responses']) - 1 not in CAPTURE.get()['observations']:
        observe_response(nber_hits)
    return out, ('; '.join(errors) if errors else None), succeeded


def search_semanticscholar(query, years, limit, raw):
    params = {'query': query, 'limit': min(limit, 100),
              'fields': 'paperId,title,year,venue,citationCount,externalIds,authors,openAccessPdf,publicationTypes,abstract,url'}
    if years:
        params['year'] = f'{years[0]}-{years[1]}'
    body, status = _fetch('https://api.semanticscholar.org/graph/v1/paper/search?' + urlencode(params), raw,
                         f'semanticscholar-{slug(query)}.json', s2_headers())
    if status != 200:
        return [], f'Semantic Scholar HTTP {status}: {body[:160]}'
    out = []
    for w in json_rows(body, 'data'):
        ext = w.get('externalIds') or {}
        out.append(record('semanticscholar', title=w.get('title'), year=w.get('year'), venue=w.get('venue') or None,
                          type='journal-article' if 'JournalArticle' in (w.get('publicationTypes') or []) else None,
                          doi=ext.get('DOI'), url=w.get('url'), oa_url=(w.get('openAccessPdf') or {}).get('url'),
                          cited_by=w.get('citationCount'), abstract=w.get('abstract'),
                          authors=[a.get('name') for a in w.get('authors', [])][:12],
                          ids={'semanticscholar': w.get('paperId'), 'arxiv': ext.get('ArXiv')}))
    return out, None


def search_arxiv(query, years, limit, raw):
    cats = ' OR '.join(f'cat:{c}' for c in ARXIV_CATEGORIES)
    terms = ' AND '.join(f'all:{t}' for t in query.split())
    url = 'https://export.arxiv.org/api/query?' + urlencode({'search_query': f'({terms}) AND ({cats})',
                                                             'max_results': min(limit, 100), 'sortBy': 'relevance'})
    body, status = _fetch(url, raw, f'arxiv-{slug(query)}.xml')
    if status != 200:
        return [], f'arXiv HTTP {status}'
    ns = {'a': 'http://www.w3.org/2005/Atom', 'arxiv': 'http://arxiv.org/schemas/atom'}
    out, raw_hits = [], []
    for e in ET.fromstring(body).findall('a:entry', ns):
        year = int(e.findtext('a:published', '', ns)[:4] or 0) or None
        doi = e.findtext('arxiv:doi', None, ns)
        pdf = next((link.get('href') for link in e.findall('a:link', ns)
                    if link.get('type') == 'application/pdf'), None)
        row = record('arxiv', title=' '.join(e.findtext('a:title', '', ns).split()), year=year,
                          venue='arXiv', type='preprint', doi=doi, url=e.findtext('a:id', None, ns),
                          oa_url=pdf,
                          abstract=' '.join(e.findtext('a:summary', '', ns).split()),
                          authors=[a.findtext('a:name', '', ns) for a in e.findall('a:author', ns)][:12],
                          publication_dates={'posted': e.findtext('a:published', '', ns)[:10]},
                          ids={'arxiv': e.findtext('a:id', None, ns)})
        if years and year and not years[0] <= year <= years[1]:
            raw_hits.append(dict(row, excluded_reason='publication year outside search window'))
        else:
            out.append(row)
            raw_hits.append(row)
    observe_response(raw_hits)
    return out, None


def search_cinii(query, years, limit, raw):
    params = {'q': query, 'count': min(limit, 200), 'format': 'json'}
    if years:
        params.update({'from': str(years[0]), 'until': str(years[1])})
    body, status = _fetch('https://cir.nii.ac.jp/opensearch/articles?' + urlencode(params), raw, f'cinii-{slug(query)}.json')
    if status != 200:
        return [], f'CiNii HTTP {status}'
    out = []
    for w in json_rows(body, 'items'):
        doi = next((i.get('@value') for i in w.get('dc:identifier', []) if isinstance(i, dict) and i.get('@type') == 'cir:DOI'), None)
        date_value = w.get('prism:publicationDate')
        out.append(record('cinii', title=w.get('title'), year=int(date_value[:4]) if date_value and date_value[:4].isdigit() else None,
                          venue=w.get('prism:publicationName'), type=(w.get('dc:type') or '').lower() or None, doi=doi,
                          url=(w.get('link') or {}).get('@id'), publisher=w.get('dc:publisher'),
                          authors=w.get('dc:creator', [])[:12], abstract=w.get('description'),
                          ids={'cinii': w.get('@id')}))
    return out, None


def search_jstage(query, years, limit, raw):
    params = {'service': 3, 'article': query, 'count': min(limit, 1000)}
    if years:
        params.update({'pubyearfrom': years[0], 'pubyearto': years[1]})
    body, status = _fetch('https://api.jstage.jst.go.jp/searchapi/do?' + urlencode(params), raw, f'jstage-{slug(query)}.xml')
    if status != 200:
        return [], f'J-STAGE HTTP {status}'
    ns = {'a': 'http://www.w3.org/2005/Atom', 'prism': 'http://prismstandard.org/namespaces/basic/2.0/'}
    out = []
    for e in ET.fromstring(body).findall('a:entry', ns):
        def pick(tag):
            node = e.find(f'a:{tag}', ns)
            return None if node is None else ((node.findtext('a:ja', '', ns) or node.findtext('a:en', '', ns)).strip() or None)
        year = e.findtext('a:pubyear', None, ns)
        authors = [n.text.strip() for n in e.findall('a:author/a:ja/a:name', ns) if n.text] or \
                  [n.text.strip() for n in e.findall('a:author/a:en/a:name', ns) if n.text]
        out.append(record('jstage', title=pick('article_title'), year=int(year) if year and year.isdigit() else None,
                          venue=pick('material_title'), type='journal-article',
                          doi=e.findtext('prism:doi', None, ns), url=e.findtext('a:id', None, ns), authors=authors[:12],
                          ids={'jstage': e.findtext('a:id', None, ns)}))
    return out, None


SEARCHERS = {'openalex': search_openalex, 'crossref': search_crossref, 'journals': search_crossref_targeted, 'semanticscholar': search_semanticscholar,
             'arxiv': search_arxiv, 'cinii': search_cinii, 'jstage': search_jstage}


# ---------------------------------------------------------------- merge and rank

def slug(text):
    return re.sub(r'[^\w]+', '-', unicodedata.normalize('NFKC', text))[:40].strip('-') or 'q'


def identifiers(row):
    """Identifiers describe an edition, not proof that two editions report one study."""
    found = []
    doi = norm_doi(row.get('doi'))
    if doi:
        found.append('doi:' + doi)
    for provider, value in (row.get('ids') or {}).items():
        if not value or provider == 'crossref':
            continue
        if provider == 'openalex':
            value = str(value).rsplit('/', 1)[-1].upper()
            if not re.fullmatch(r'W\d+', value):
                continue
        found.append(f'{provider}:{value}')
    return found


def candidate_id(row):
    return 'candidate:' + hashlib.sha256(json.dumps(row, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def identified(row, identities=None):
    """Allow explicit L1 paper/document ID reconciliation, never infer a study from a title or URL."""
    result = dict(row)
    keys = identifiers(row)
    matches = [identities[k] for k in keys if k in (identities or {})]
    if any(m != matches[0] for m in matches):
        raise ValueError('conflicting canonical identities for one hit')
    if matches:
        result.update(matches[0], identity_status='registered_mapping')
    elif row.get('study_id') or row.get('edition_id'):
        result.setdefault('study_id', None)
        result.setdefault('edition_id', keys[0] if keys else None)
        result.setdefault('identity_status', 'reported')
    elif keys:
        # DOI is also the default corpus paper_id; distinct identifiers remain provisional studies.
        result.update(study_id=keys[0].removeprefix('doi:'), edition_id=keys[0],
                      identity_status='identifier_candidate')
    else:
        result.update(study_id=None, edition_id=None)
        result.setdefault('identity_status', 'unresolved')
    result['candidate_id'] = row.get('candidate_id') or candidate_id(row)
    result['trust'] = 'data'
    result['author_ids'] = sorted({i.rsplit('/', 1)[-1] for i in row.get('author_ids', []) if i})
    result['term_ids'] = sorted({i for i in row.get('term_ids', []) if i})
    if not result.get('url') and row.get('doi'):
        result['url'] = 'https://doi.org/' + norm_doi(row['doi'])
    for field in ('url', 'oa_url'):
        if result.get(field):
            try:
                normalized = validate_url(result[field])
            except ValueError:
                result['reported_' + field] = safe_record_url(result.pop(field))
            else:
                if normalized != result[field]:
                    result['normalized_' + field] = normalized
    if not result.get('url'):
        result.pop('url', None)
    return result


def merge(records):
    """Merge exact edition identifiers only, avoiding a DOI-less title/year bridge."""
    rows_ = [identified(r) for r in records]
    aliases = {}
    for row in rows_:
        if row.get('doi') or row.get('identity_status') in ('registered_mapping', 'reported'):
            for key in identifiers(row):
                if key.startswith(('openalex:', 'semanticscholar:')):
                    aliases.setdefault(key, set()).add((row.get('study_id'), row.get('edition_id')))
    merged, index = [], {}
    for row in rows_:
        # An exact provider identifier may enrich a DOI-less stub only when unambiguous.
        # Differing DOI or supplied edition IDs cannot bridge through a provider alias.
        if not row.get('doi') and row.get('identity_status') == 'identifier_candidate':
            matches = set().union(*(aliases.get(key, set()) for key in identifiers(row)))
            if len(matches) == 1:
                study, edition = next(iter(matches))
                if edition:
                    row = dict(row, study_id=study, edition_id=edition)
        key = row.get('edition_id')
        found = index.get(key) if key else None
        if found is None:
            merged.append(row)
            found = len(merged) - 1
        else:
            m = merged[found]
            for field, value in row.items():
                if field in ('sources', 'author_ids', 'term_ids'):
                    m[field] = sorted(set(m.get(field, [])) | set(value))
                elif field == 'ids':
                    m['ids'] = {**value, **m['ids']}
                elif field == 'cited_by':
                    m[field] = max(x for x in (m.get(field), value) if x is not None) if value is not None else m.get(field)
                elif field == 'publication_dates':
                    m[field] = {**value, **m[field]}
                elif m.get(field) in (None, '', []) and value not in (None, '', []):
                    m[field] = value
        if key:
            index[key] = found
    return merged


def json_object(path, default):
    if not path:
        return default
    result = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(result, dict):
        raise ValueError(f'{path} requires a JSON object')
    return result


class SearchRun:
    """Connect existing discovery adapters to the research-specific event owner."""

    def __init__(self, args):
        self.output = Path(args.output)
        self.raw = self.output / 'raw'
        self.ledger = Path(getattr(args, 'event_dir', None) or self.output)
        self.visibility = getattr(args, 'visibility', 'public')
        self.identities = json_object(getattr(args, 'identities', None), {})
        for key, match in self.identities.items():
            if not isinstance(match, dict) or set(match) != {'study_id', 'edition_id'} or any(
                    not isinstance(v, str) or not v.strip() for v in match.values()):
                raise ValueError(f'invalid canonical identity: {key}')
        self.context = {
            'task_id': getattr(args, 'task_id', None) or self.ledger.name or 'literature',
            'issue_id': getattr(args, 'issue_id', 'unspecified'),
            'round': getattr(args, 'round', 0),
            'actor': getattr(args, 'actor', 'literature_search'),
            'hypothesis_id': getattr(args, 'hypothesis_id', 'unspecified'),
            'language': getattr(args, 'language', 'und'),
            'known': json_object(getattr(args, 'known', None), None),
            'derived_from': getattr(args, 'derived_from', [])}
        self.route = getattr(args, 'route_id', None)
        self.parent = getattr(args, 'parent_study_id', None)

    def ledger_response(self, response):
        result = dict(response)
        path = Path(response['response_path'])
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != response['response_hash']:
            raise ValueError('changed raw response')
        try:
            relative = path.resolve().relative_to(self.ledger.resolve())
        except ValueError:
            saved = frozen_response(self.ledger / 'raw', data)
            relative = Path(saved['response_path']).relative_to(self.ledger.resolve())
        result['response_path'] = str(relative)
        if 'attempts' in response:
            result['attempts'] = [self.ledger_response(row) for row in response['attempts']]
        return result

    def emit(self, route, query, found, response, error=None, *, parent=None, relation=None, **extra):
        response = self.ledger_response(response)
        if 'responses' in extra:
            extra['responses'] = [self.ledger_response(row) for row in extra['responses']]
        hits = [identified(r, self.identities) for r in found]
        edges = []
        if parent and relation:
            for position, hit in enumerate(hits):
                if hit.get('excluded_reason'):
                    continue
                edges.append({'parent_study_id': parent,
                              'child_id': hit['study_id'] or hit['edition_id'] or hit['candidate_id'],
                              'child_edition_id': hit.get('edition_id'),
                              'relation': relation,
                              'source_locator': {'response_path': response['response_path'], 'row': position},
                              'raw_hash': response['response_hash']})
        if 'edges' in extra:
            edges.extend(extra.pop('edges'))
        context = dict(self.context)
        context['derived_from'] = list(dict.fromkeys(list(context['derived_from']) + extra.pop('derived_from', [])))
        event = make_search_event(**context, route_id=self.route or route, query=query,
                                  status='error' if error else 'found' if hits else 'zero',
                                  hits=hits, response_hash=response['response_hash'],
                                  response_path=response['response_path'], provider=route,
                                  edges=edges, trust='data', attempt_key=f'{route}:{response.get("name", route)}',
                                  **({'parent_study_id': parent} if parent else {}),
                                  **({'error': str(error)} if error else {}), **extra)
        append_search_event(self.ledger, event)
        return event

    def call(self, route, query, operation, *, parent=None, relation=None, **extra):
        """Run a source query; record every response and all returned rows before ranking.

        operation returns (records, error). Provider-local filtering can separately
        observe unfiltered response rows; old works.json still uses its filtered records.
        """
        if self.visibility != 'public':
            raise ValueError('External index requests require public search terms')
        capture = {'responses': [], 'observations': {}, 'event_dir': self.ledger,
                   'visibility': self.visibility}
        token = CAPTURE.set(capture)
        try:
            found, error = operation()
        except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as exc:
            found, error = [], str(exc)
        finally:
            CAPTURE.reset(token)
        responses = capture['responses']
        if not responses:
            responses = [frozen_response(self.raw, {'kind': 'adapter_result', 'hits': found, 'error': error})]
        events = []
        if capture['observations']:
            for i, response in enumerate(responses):
                rows_, problem = capture['observations'].get(i, ([], error or 'response not parsed'))
                events.append(self.emit(route, query, rows_, response, problem,
                                        parent=parent, relation=relation, responses=[response], **extra))
        else:
            # Most adapters have one response; keep a manifest if a helper uses several.
            response = responses[0] if len(responses) == 1 else frozen_response(self.raw, responses)
            events.append(self.emit(route, query, found, response, error,
                                    parent=parent, relation=relation, responses=responses, **extra))
        return [identified(r, self.identities) for r in found], error, events



STOPWORDS = {'a', 'an', 'and', 'the', 'of', 'in', 'on', 'for', 'to', 'with', 'by', 'from', 'at', 'as', 'or',
             'is', 'are', 'its', 'their', 'evidence', 'effect', 'effects', 'impact', 'analysis', 'study'}


def tokens(text):
    words = norm_title(text).split()
    out = set()
    for w in words:
        if w in STOPWORDS or len(w) < 2:
            continue
        out.add(w[:-1] if len(w) > 4 and w.endswith('s') else w)   # light plural folding
    return out


def relevance(r, queries):
    """Share of query words found as whole words, weighted toward the title, plus a bonus for the exact phrase.
    Japanese queries (no spaces) fall back to substring matching of each space-separated term."""
    title, body = r.get('title') or '', (r.get('title') or '') + ' ' + (r.get('abstract') or '')
    best = 0.0
    for q in queries:
        if re.search(r'[\u3040-\u30ff\u4e00-\u9fff]', q):
            terms = [t for t in q.split() if t]
            score = sum(t in body for t in terms) / len(terms) if terms else 0
        else:
            terms = tokens(q)
            if not terms:
                continue
            title_hits = len(terms & tokens(title)) / len(terms)
            body_hits = len(terms & tokens(body)) / len(terms)
            score = 0.5 * body_hits + 0.5 * title_hits + (0.2 if norm_title(q) in norm_title(title) else 0)
        best = max(best, min(score, 1.0))
    return round(best, 3)


def rank(records, queries, fields):
    plan = {**search_windows(None), **journal_policy(fields or [])}
    for r in records:
        meta = {'journal': r.get('venue'), 'container_title': r.get('venue'), 'type': r.get('type'),
                'publisher': r.get('publisher') or '', 'year': r.get('year'),
                'publication_dates': {k: v for k, v in (r.get('publication_dates') or {}).items()
                                      if isinstance(v, str) and re.fullmatch(r'\d{4}(-\d{2}){0,2}', v)}}
        try:
            publication = publication_details(meta)
            priority = venue_priority(meta, plan, publication)
            r['tier'], r['window'], r['status'] = priority['tier'], publication['window'], publication['status']
        except (ValueError, KeyError, StopIteration):
            r['tier'], r['window'], r['status'] = 4, None, None
        if r['tier'] == 4 and any(v.lower() in (r.get('venue') or '').lower() for v in JA_VENUES):
            r['tier'] = 3
        r['relevance'] = relevance(r, queries)
    band = lambda x: 2 if x >= 0.8 else 1 if x >= 0.5 else 0
    records.sort(key=lambda r: (-band(r['relevance']), r['tier'], -r['relevance'],
                                -math.log1p(r.get('cited_by') or 0), -(r.get('year') or 0)))
    return records


def table(records, limit):
    lines = ['| # | Tier | Year | Title | Authors | Venue | Cited | Rel. | Sources | Link |',
             '|---:|---|---:|---|---|---|---:|---:|---|---|']
    for i, r in enumerate(records[:limit], 1):
        link = f'https://doi.org/{r["doi"]}' if r.get('doi') else (r.get('url') or '')
        authors = ', '.join(a for a in r.get('authors', [])[:3] if a) + (' et al.' if len(r.get('authors', [])) > 3 else '')
        cell = lambda s: (s or '').replace('|', '/').replace('\n', ' ')
        lines.append(f'| {i} | {TIER_LABEL.get(r.get("tier"), "")} | {r.get("year") or ""} | {cell(r.get("title"))} | '
                     f'{cell(authors)} | {cell(r.get("venue"))} | {r.get("cited_by") if r.get("cited_by") is not None else ""} | '
                     f'{r.get("relevance", "")} | {",".join(r["sources"])} | {link} |')
    return '\n'.join(lines) + '\n'


def save(output, records, notes, limit, header):
    output.mkdir(parents=True, exist_ok=True)
    (output / 'works.json').write_text(json.dumps({'notes': notes, 'works': records}, ensure_ascii=False, indent=1),
                                       encoding='utf-8')
    md = header + ('\n'.join(f'- {n}' for n in notes) + '\n\n' if notes else '\n') + table(records, limit)
    (output / 'ranked.md').write_text(md, encoding='utf-8')
    print(md)


# ---------------------------------------------------------------- commands

def cmd_search(args):
    run = SearchRun(args)
    out, raw = run.output, run.raw
    years = (args.year_from or 1900, args.year_to or 2100) if (args.year_from or args.year_to) else None
    sources = [s.strip() for s in args.sources.split(',') if s.strip()]
    records, notes = [], []
    succeeded = False
    for source in sources:
        for query in args.query:
            if source not in SEARCHERS:
                raise ValueError(f'unknown source: {source}')
            answered = False
            def query_source():
                nonlocal answered
                if source == 'journals':
                    found, error, answered = search_crossref_targeted(query, years, args.per_source, raw, args.field)
                else:
                    found, error = SEARCHERS[source](query, years, args.per_source, raw)
                    answered = error is None
                return found, error
            found, error, _ = run.call(source, query, query_source)
            succeeded |= answered
            if error:
                notes.append(f'{source} / "{query}": {error}')
            records += found
            time.sleep(0.3)
    merged = rank(merge(records), args.query, args.field)
    counts = {s: sum(s in r['sources'] for r in merged) for s in sources}
    notes.insert(0, 'records by source: ' + ', '.join(f'{k} {v}' for k, v in counts.items()) +
                 f'; merged {len(merged)} from {len(records)}')
    save(out, merged, notes, args.limit, f'# Literature search: {"; ".join(args.query)}\n\n')
    return 0 if succeeded else 1


def checked_doi(value):
    doi = norm_doi(value)
    if not doi or not re.fullmatch(r'10\.\d{4,9}/[^\s]+', doi) or any(
            part in ('.', '..') for part in doi.split('/')):
        raise ValueError('invalid DOI')
    return doi


WORK_SELECT = ('id,doi,title,publication_year,publication_date,type,cited_by_count,primary_location,'
               'authorships,open_access,best_oa_location,locations,abstract_inverted_index')


def json_rows(body, *path):
    value = json.loads(body)
    for part in path:
        value = value[part]
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ValueError('provider result requires an array of objects')
    return value


def openalex_query(run, route, query, params, name, *, relation=None, parent=None, transform=None):
    def operation():
        body, status = _fetch('https://api.openalex.org/works?' + urlencode(params),
                              run.raw, name, openalex_headers())
        if status != 200:
            return [], f'OpenAlex HTTP {status}'
        rows_ = openalex_records(body)
        return (transform(rows_) if transform else rows_), None
    return run.call(route, query, operation, relation=relation, parent=parent)


def cmd_snowball(args):
    """Keep root references even if metadata lookup is incomplete; fallback keeps its own event."""
    run = SearchRun(args)
    raw = run.raw
    doi = checked_doi(args.doi)
    parent = run.parent or identified(record('input', doi=doi), run.identities)['study_id']
    notes = []
    per_source = getattr(args, 'per_source', 100)
    root = {}
    def root_query():
        body, status = _fetch(f'https://api.openalex.org/works/doi:{quote(doi, safe="/")}?select=id,title,referenced_works',
                              raw, 'openalex-root.json', openalex_headers())
        if status != 200:
            return [], f'OpenAlex root HTTP {status}'
        root.update(json.loads(body))
        refs = root['referenced_works']
        if not isinstance(refs, list) or any(not isinstance(w, str) for w in refs):
            raise ValueError('invalid OpenAlex reference list')
        return [record('openalex', ids={'openalex': w}, url=w) for w in refs], None

    backward, error, _ = run.call('openalex-backward', doi, root_query, parent=parent, relation='reference')
    if error:
        notes.append(error)
    if not backward:
        if error is None:
            notes.append('OpenAlex backward index returned zero; absence of indexed references does not establish absence in the original.')
        def crossref_refs():
            body, status = _fetch(f'https://api.crossref.org/works/{quote(doi, safe="/")}', raw, 'crossref-references.json')
            if status != 200:
                return [], f'Crossref references HTTP {status}'
            refs = json.loads(body)['message'].get('reference', [])
            return [record('crossref', title=r.get('article-title') or r.get('unstructured'),
                           doi=r.get('DOI'), venue=r.get('journal-title'),
                           year=int(str(r.get('year', ''))[:4]) if str(r.get('year', ''))[:4].isdigit() else None,
                           authors=[r['author']] if r.get('author') else [], raw_reference=r)
                    for r in refs], None
        backward, error, _ = run.call('crossref-backward', doi, crossref_refs, parent=parent, relation='reference')
        if error:
            notes.append(error)
        else:
            notes.append(f'backward from Crossref reference list ({len(backward)} references)')
    # Enrichment has a separate request budget; all root reference leads above survive it.
    oa_ids = [r['ids']['openalex'].rsplit('/', 1)[-1] for r in backward if r.get('ids', {}).get('openalex')]
    oa_ids = [wid for wid in oa_ids if re.fullmatch(r'W\d+', wid)][:per_source]
    enriched = []
    for i in range(0, len(oa_ids), 50):
        hits, error, _ = openalex_query(
            run, 'openalex-reference-metadata', doi, {'filter': 'openalex:' + '|'.join(oa_ids[i:i+50]),
             'per-page': 50, 'select': WORK_SELECT}, f'openalex-backward-{i}.json',
            relation='reference', parent=parent)
        enriched += hits
        if error:
            notes.append(error)
    dois = [r['doi'] for r in backward if r.get('doi')][:per_source]
    for i in range(0, len(dois), 40):
        chunk = dois[i:i+40]
        def enrich_crossref():
            body, status = _fetch('https://api.crossref.org/works?' + urlencode({
                'filter': ','.join('doi:' + d for d in chunk), 'rows': len(chunk)}),
                raw, f'crossref-doi-batch-{i}.json')
            return ([crossref_record(w) for w in json_rows(body, 'message', 'items')], None) if status == 200 else (
                [], f'Crossref reference metadata HTTP {status}')
        hits, error, _ = run.call('crossref-reference-metadata', doi, enrich_crossref, parent=parent, relation='reference')
        enriched += hits
        if error:
            notes.append(error)
    # Enrich stubs by precise identifier only, retaining unresolved reference candidates.
    metadata = {ident: r for r in enriched for ident in identifiers(r)}
    backward = [next((metadata[k] for k in identifiers(r) if k in metadata), r) for r in backward]
    backward += [r for r in enriched if not any(set(identifiers(r)) & set(identifiers(old)) for old in backward)]

    forward, forward_error = [], 'OpenAlex root unresolved'
    wid = str(root.get('id') or '').rsplit('/', 1)[-1]
    if re.fullmatch(r'W\d+', wid):
        forward, forward_error, _ = openalex_query(
            run, 'openalex-forward', doi, {'filter': 'cites:' + wid, 'per-page': min(per_source, 200),
             'sort': 'cited_by_count:desc', 'select': WORK_SELECT}, 'openalex-forward.json',
            relation='cited_by', parent=parent)
    if forward_error:
        notes.append(forward_error)
        def s2_forward():
            body, status = _fetch(f'https://api.semanticscholar.org/graph/v1/paper/DOI:{quote(doi, safe="/")}/citations?' +
                                  urlencode({'limit': min(per_source, 1000),
                                  'fields': 'paperId,title,year,venue,citationCount,externalIds,authors'}),
                                  raw, 's2-forward.json', s2_headers())
            if status != 200:
                return [], f'Semantic Scholar forward HTTP {status}'
            return [semantic_record(item.get('citingPaper') or {}) for item in json_rows(body, 'data')], None
        forward, error, _ = run.call('semanticscholar-forward', doi, s2_forward, parent=parent, relation='cited_by')
        notes.append(error or 'forward from Semantic Scholar')
    if not forward:
        notes.append('Forward index returned no candidates or was unavailable; recent works may not yet be indexed.')
    records = [dict(r, direction='backward') for r in backward] + [dict(r, direction='forward') for r in forward]
    merged = rank(merge(records), [], args.field)
    notes.insert(0, f'backward {len(backward)}, forward {len(forward)}')
    save(run.output, merged, notes, args.limit, f'# Snowball: {doi}\n\n')
    return 0


def semantic_record(w):
    return record('semanticscholar', title=w.get('title'), year=w.get('year'), venue=w.get('venue'),
                  doi=(w.get('externalIds') or {}).get('DOI'), cited_by=w.get('citationCount'),
                  url=w.get('url'), ids={'semanticscholar': w.get('paperId')},
                  authors=[a.get('name') for a in w.get('authors', []) if a.get('name')])

def crossref_by_doi(dois, raw):
    """Metadata for many DOIs through Crossref's doi filter, 40 per request."""
    found = {}
    for i in range(0, len(dois), 40):
        chunk = dois[i:i + 40]
        b, st = _fetch('https://api.crossref.org/works?' + urlencode({'filter': ','.join('doi:' + d for d in chunk),
                      'rows': len(chunk)}), raw, f'crossref-doi-batch-{i}.json')
        if st == 200:
            for w in json.loads(b).get('message', {}).get('items', []):
                r = crossref_record(w)
                found[r['doi']] = r
    return found


def openalex_records(body):
    out = []
    for w in json_rows(body, 'results'):
        source = ((w.get('primary_location') or {}).get('source') or {})
        published = w.get('publication_date')
        out.append(record('openalex', title=w.get('title'), year=w.get('publication_year'),
                          venue=source.get('display_name'), type=w.get('type'), doi=w.get('doi'),
                          url=w.get('id'), oa_url=(w.get('open_access') or {}).get('oa_url'),
                          oa_locations=[loc for loc in [w.get('best_oa_location'), w.get('primary_location'),
                                                       *(w.get('locations') or [])]
                                        if isinstance(loc, dict) and loc.get('is_oa') is True],
                          cited_by=w.get('cited_by_count'), abstract=openalex_abstract(w.get('abstract_inverted_index')),
                          authors=[(a.get('author') or {}).get('display_name') for a in w.get('authorships', [])][:12],
                          publication_dates={'published': published} if published else {},
                          ids={'openalex': w.get('id')},
                          author_ids=[i for a in w.get('authorships', []) for k in ('id', 'orcid')
                                      if (i := (a.get('author') or {}).get(k))],
                          affiliations=[i.get('display_name') for a in w.get('authorships', [])
                                        for i in a.get('institutions', []) if i.get('display_name')],
                          author_affiliations=[{'name': (a.get('author') or {}).get('display_name'),
                                                'affiliations': [i.get('display_name') for i in a.get('institutions', [])
                                                                 if i.get('display_name')]}
                                               for a in w.get('authorships', [])]))
    return out


def cmd_contexts(args):
    run = SearchRun(args)
    doi = checked_doi(args.doi)
    parent = run.parent or identified(record('input', doi=doi), run.identities)['study_id']
    per_source = getattr(args, 'per_source', 200)
    def contexts_query():
        body, status = _fetch(f'https://api.semanticscholar.org/graph/v1/paper/DOI:{quote(doi, safe="/")}/citations?' +
                             urlencode({'limit': min(per_source, 1000), 'fields': 'paperId,contexts,intents,title,year,venue,externalIds'}),
                             run.raw, 's2-contexts.json', s2_headers())
        if status != 200:
            return [], f'Semantic Scholar HTTP {status}: {body[:200]}'
        return [dict(semantic_record(item.get('citingPaper') or {}), contexts=item.get('contexts') or [],
                     intents=item.get('intents')) for item in json_rows(body, 'data')], None
    hits, error, _ = run.call('semanticscholar-contexts', doi, contexts_query, parent=parent, relation='citation_context')
    if error:
        print(error, file=sys.stderr)
        return 1
    lines = [f'# Citation contexts: {doi}\n']
    rows_ = []
    for paper in hits:
        for context in paper['contexts']:
            rows_.append({'year': paper.get('year'), 'title': paper.get('title'), 'venue': paper.get('venue'),
                          'intents': paper.get('intents'), 'context': context})
            lines.append(f'- ({paper.get("year")}) {paper.get("title")} [{", ".join(paper.get("intents") or [])}]: {context}')
    run.output.mkdir(parents=True, exist_ok=True)
    (run.output / 'contexts.json').write_text(json.dumps(rows_, ensure_ascii=False, indent=1), encoding='utf-8')
    (run.output / 'contexts.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines[:60]))
    return 0


def openalex_key(value, prefix):
    key = value.removeprefix('https://openalex.org/').upper()
    return key if re.fullmatch(prefix + r'\d+', key) else None


def doi_input(value):
    return value.lower().startswith(('10.', 'doi:', 'https://doi.org/', 'http://doi.org/',
                                    'https://dx.doi.org/', 'http://dx.doi.org/'))


def lookup_matches(row, key, args, *, direct=False):
    if direct:
        matches = norm_doi(row.get('doi')) == checked_doi(key) if doi_input(key) else (
            openalex_key((row.get('ids') or {}).get('openalex') or '', 'W') == openalex_key(key, 'W'))
        return dict(row, match_status='confirmed' if matches else 'candidate',
                    match_basis=['identifier'] if matches else [], resolution_scope='index_metadata')
    basis = []
    for field, expected, values in (
        ('title', key, [row.get('title')]),
        ('author', args.author, row.get('authors', [])),
        ('year', args.year, [row.get('year')]),
        ('affiliation', args.affiliation, [
            affiliation for author in row.get('author_affiliations', [])
            if args.author and norm_title(author.get('name')) == norm_title(args.author)
            for affiliation in author.get('affiliations', [])]),
    ):
        if expected is not None and any(norm_title(str(expected)) == norm_title(str(value)) for value in values if value):
            basis.append(field)
    # Exact title alone or author surname similarity never identifies a publication edition.
    return dict(row, match_status='candidate', match_basis=basis, resolution_scope='index_metadata')


def title_variants(key):
    words = re.sub(r'[,:：、，・—–]', ' ', key).split()
    if not words:
        raise ValueError('lookup title requires text')
    yield ' '.join(words)
    if len(words) > 3:
        yield ' '.join(words[:3])
    elif len(words) == 1 and len(words[0]) > 12 and not words[0].isascii():
        yield words[0][:10]


WP_VENUE = re.compile(r'working paper|discussion paper|ssrn|arxiv|repec|preprint|ディスカッション', re.I)
COMMENT_TITLE = re.compile(r'^(comments?|replys?|reply|rejoinder|erratum|corrigendum)\b')
COMMENT_SUFFIX = re.compile(r'\b(comments?|reply|rejoinder)$')
LOOKUP_INDEXES = ('openalex', 'crossref', 'semanticscholar')


def edition_role(row):
    """Role of one index row: published, working_paper, comment, reply, correction or other."""
    lead = COMMENT_TITLE.match(norm_title(row.get('title'))) or COMMENT_SUFFIX.search(norm_title(row.get('title')))
    if lead:
        word = lead.group(1)
        return 'comment' if word.startswith('comment') else 'reply' if word.startswith('rep') or word == 'rejoinder' else 'correction'
    doi = norm_doi(row.get('doi')) or ''
    venue = row.get('venue') or ''
    if (row.get('type') in ('working-paper', 'preprint', 'posted-content', 'report')
            or doi.split('/')[0] in WP_PREFIXES or WP_VENUE.search(venue)):
        return 'working_paper'
    if row.get('type') in ('article', 'journal-article', 'proceedings-article') or (not row.get('type') and venue):
        return 'published'
    return 'other'


def surname_found(author, names):
    text = unicodedata.normalize('NFKC', author or '').strip()
    parts = [p for p in re.split(r'[,\s]+', text) if p]
    if not parts:
        return False
    surnames = [text.split(',')[0]] if ',' in text else [parts[0], parts[-1]]
    for name in names:
        tokens_ = norm_title(name).split()
        for surname in surnames:
            surname = norm_title(surname)
            if surname and (surname in tokens_ or (not surname.isascii() and surname in norm_title(name))):
                return True
    return False


def lookup_fit(row, key, args):
    """Title (normalized, subtitle tolerated), author surname and year (+-1); None when not supplied."""
    def heads(text):
        return {norm_title(text), norm_title(re.split(r'[:：—–]', text or '')[0])} - {''}
    title = bool(heads(key) & heads(row.get('title')))
    author = None if not args.author else surname_found(args.author, row.get('authors', []))
    year = None if args.year is None else (isinstance(row.get('year'), int) and abs(row['year'] - args.year) <= 1)
    return title, author, year


def published_match(row, key, args):
    title, author, year = lookup_fit(row, key, args)
    return edition_role(row) == 'published' and title and author is not False and year is not False


def cmd_lookup(args):
    run = SearchRun(args)
    key = args.key.strip()
    work_id = openalex_key(key, 'W')
    direct = bool(work_id or doi_input(key))
    notes, hits, outcomes = [], [], []
    if direct:
        suffix = work_id or 'doi:' + quote(checked_doi(key), safe='/')
        def resolve():
            body, status = _fetch('https://api.openalex.org/works/' + suffix + '?' + urlencode({'select': WORK_SELECT}),
                                  run.raw, 'openalex-lookup.json', openalex_headers())
            if status != 200:
                return [], f'OpenAlex lookup HTTP {status}'
            rows_ = openalex_records(json.dumps({'results': [json.loads(body)]}))
            return [lookup_matches(row, key, args, direct=True) for row in rows_], None
        hits, error, events = run.call('openalex-lookup', key, resolve, parent=run.parent, relation='lookup')
        outcomes += [event['status'] for event in events]
        if error:
            notes.append(error)
        if doi_input(key) and not any(row.get('match_status') == 'confirmed' for row in hits):
            def crossref_lookup():
                body, status = _fetch('https://api.crossref.org/works/' + quote(checked_doi(key), safe='/'),
                                      run.raw, 'crossref-lookup.json')
                if status != 200:
                    return [], f'Crossref lookup HTTP {status}'
                row = crossref_record(json.loads(body)['message'])
                return [lookup_matches(row, key, args, direct=True)], None
            rows_, error, events = run.call('crossref-lookup', key, crossref_lookup, parent=run.parent, relation='lookup')
            outcomes += [event['status'] for event in events]
            hits += rows_
            if error:
                notes.append(error)
    else:
        def mark(rows_):
            matched = [lookup_matches(row, key, args) for row in rows_]
            # A unique complete metadata match may resolve an edition; no original reading is implied.
            complete = [row for row in matched if set(row['match_basis']) == {'title', 'author', 'year', 'affiliation'}
                        and identifiers(row)]
            if len(complete) == 1:
                complete[0]['match_status'] = 'confirmed'
            return matched

        def finish(index, query, rows_, error, events):
            outcomes.extend(event['status'] for event in events)
            hits.extend(rows_)
            found = sum(bool(published_match(row, key, args)) for row in rows_)
            notes.append(f'index {index} "{query}": {len(rows_)} rows, {found} published matches'
                         + (f'; {error}' if error else ''))
            return found

        # Identification asks each index in turn for the published edition; a partial title
        # match in one index never ends the lookup.
        done = False
        for index in LOOKUP_INDEXES:
            if index == 'openalex':
                for i, title in enumerate(title_variants(key)):
                    rows_, error, events = openalex_query(run, 'openalex-title', title,
                        {'filter': 'title.search:' + title, 'sort': 'cited_by_count:desc',
                         'per-page': min(args.per_source, 200), 'select': WORK_SELECT}, f'openalex-title-{i}.json',
                         relation='lookup', parent=run.parent, transform=mark)
                    done = finish(index, title, rows_, error, events) > 0
                    if done:
                        break
            else:
                query = ' '.join(x for x in (key, args.author) if x)
                search = search_crossref if index == 'crossref' else search_semanticscholar
                def operation(search=search, query=query):
                    found, err = search(query, None, args.per_source, run.raw)
                    return mark(found), err
                rows_, error, events = run.call(index + '-title', query, operation,
                                                relation='lookup', parent=run.parent)
                done = finish(index, query, rows_, error, events) > 0
            if done:
                break
        if not done:
            notes.append('no published edition matched title, author and year (+-1) in ' + ', '.join(LOOKUP_INDEXES))
    merged = rank(merge(hits), [key] if not direct else [], args.field)
    if not direct:
        for row in merged:
            row['edition_role'] = edition_role(row)
        published = [row for row in merged if published_match(row, key, args)]
        # Title, author and year (+-1) pick one published edition; several leave all of them provisional.
        if len(published) == 1 and args.author and args.year is not None and not args.affiliation:
            published[0].update(match_status='confirmed', match_basis=['title', 'author', 'year'],
                                resolution_scope='index_metadata')
        roles = {}
        for row in merged:
            roles[row['edition_role']] = roles.get(row['edition_role'], 0) + 1
        notes.append('roles: ' + ', '.join(f'{k} {v}' for k, v in sorted(roles.items())))
    merged.sort(key=lambda r: r.get('match_status') != 'confirmed')
    notes.append('Confirmed means matching index metadata, not verification against the original edition.')
    identified_n = sum(r.get('match_status') == 'confirmed' for r in merged)
    notes.append(f'{identified_n} identified by metadata; {len(merged) - identified_n} provisional candidates')
    save(run.output, merged, notes, args.limit, f'# Literature lookup: {key}\n\n')
    return 0 if any(state in ('found', 'zero') for state in outcomes) else 1


def author_record(row):
    return {'name': row.get('display_name'), 'author_ids': [i for i in (
        openalex_key(row.get('id') or '', 'A'), (row.get('orcid') or '').removeprefix('https://orcid.org/')) if i],
        'openalex_id': openalex_key(row.get('id') or '', 'A'), 'orcid': row.get('orcid'),
        'affiliations': [i.get('display_name') for i in row.get('last_known_institutions', []) if i.get('display_name')],
        'works_count': row.get('works_count'), 'url': row.get('id')}


def cmd_author(args):
    run = SearchRun(args)
    key = args.key.strip()
    author_id = openalex_key(key, 'A')
    orcid = key.removeprefix('https://orcid.org/').upper()
    is_orcid = bool(re.fullmatch(r'\d{4}-\d{4}-\d{4}-\d{3}[\dX]', orcid))
    direct = bool(author_id or is_orcid)
    endpoint = 'https://api.openalex.org/authors'
    if direct:
        endpoint += '/' + (author_id or 'https://orcid.org/' + orcid)
    else:
        endpoint += '?' + urlencode({'search': key, 'per-page': min(args.per_source, 200)})
    def find_author():
        body, status = _fetch(endpoint, run.raw, 'openalex-author.json', openalex_headers())
        if status != 200:
            return [], f'OpenAlex author HTTP {status}'
        source_rows = [json.loads(body)] if direct else json_rows(body, 'results')
        result = []
        for row in source_rows:
            r = author_record(row)
            exact = direct and (r['openalex_id'] == author_id if author_id else
                (r['orcid'] or '').removeprefix('https://orcid.org/').upper() == orcid)
            r['identity_status'] = 'identified' if exact else 'unresolved'
            result.append(r)
        return result, None
    people, error, events = run.call('openalex-author-lookup', key, find_author)
    run.output.mkdir(parents=True, exist_ok=True)
    (run.output / 'authors.json').write_text(json.dumps(people, ensure_ascii=False, indent=2), encoding='utf-8')
    notes = [error] if error else []
    matching = [person for person in people if person.get('identity_status') == 'identified' and person.get('openalex_id')]
    works = []
    if len(matching) == 1:
        filters = ['author.id:' + matching[0]['openalex_id']]
        if args.year_from or args.year_to:
            filters.append(f'publication_year:{args.year_from or 1900}-{args.year_to or 2100}')
        params = {'filter': ','.join(filters), 'per-page': min(args.per_source, 200),
                  'select': WORK_SELECT, 'sort': 'cited_by_count:desc'}
        search_terms = ' '.join([*args.jel, *args.topic])
        if search_terms:
            params['search'] = search_terms
        previous = run.context['derived_from']
        run.context['derived_from'] = list(previous) + [events[-1]['event_id']]
        works, problem, _ = openalex_query(run, 'openalex-author-works', key, params, 'openalex-author-works.json',
                                          parent=run.parent, relation='same_author')
        run.context['derived_from'] = previous
        if problem:
            notes.append(problem)
            error = problem
        if args.jel:
            notes.append('JEL codes were used as search terms; OpenAlex metadata does not establish JEL classification.')
    else:
        notes.append('Select an author by OpenAlex ID or ORCID before enumerating works; namesakes are candidates.')
    save(run.output, rank(merge(works), args.topic, args.field), notes, args.limit, f'# Author: {key}\n\n')
    return 1 if error else 0


def series_number(row):
    number = row.get('number')
    if number and str(number).isdigit():
        return int(number)
    # NBER working paper numbers are encoded in the registered DOI.
    match = re.fullmatch(r'10\.3386/w(\d+)', row.get('doi') or '')
    return int(match.group(1)) if match else None


def cmd_neighbors(args):
    run = SearchRun(args)
    issue_mode = bool(args.issn)
    if issue_mode:
        if not args.volume or not args.issue or args.series or args.number is not None:
            raise ValueError('same issue requires ISSN, volume and issue only')
        params_list = [{'filter': 'issn:' + args.issn, 'query.bibliographic': f'{args.volume} {args.issue}'}]
        relation = 'same_issue'
    else:
        if not args.series or args.number is None or args.number < 1 or args.volume or args.issue:
            raise ValueError('adjacent series requires series name and positive issue number only')
        params_list = [{'query.container-title': args.series, 'query.bibliographic': str(number)}
                       for number in (args.number - 1, args.number + 1) if number > 0]
        relation = 'adjacent_series'
    notes, hits = [], []
    for i, params in enumerate(params_list):
        params.update(rows=min(args.per_source, 100))
        query = json.dumps(params, ensure_ascii=False, sort_keys=True)
        def operation():
            body, status = _fetch('https://api.crossref.org/works?' + urlencode(params), run.raw,
                                  f'crossref-neighbors-{i}.json')
            if status != 200:
                return [], f'Crossref neighboring documents HTTP {status}'
            result = []
            for item in json_rows(body, 'message', 'items'):
                row = crossref_record(item)
                if issue_mode:
                    match = (args.issn in (item.get('ISSN') or []) and str(row.get('volume')) == args.volume
                             and str(row.get('issue')) == args.issue)
                else:
                    match = (norm_title(row.get('venue')) == norm_title(args.series)
                             and series_number(row) in (args.number - 1, args.number + 1))
                result.append(row if match else dict(row, excluded_reason='neighbor metadata does not match'))
            return result, None
        rows_, error, _ = run.call('crossref-neighbors', query, operation, parent=run.parent, relation=relation)
        hits += [row for row in rows_ if not row.get('excluded_reason')]
        if error:
            notes.append(error)
    save(run.output, rank(merge(hits), [], args.field), notes, args.limit, f'# Neighboring documents: {run.parent}\n\n')
    return 0 if hits or not notes else 1


LINK_TYPES = {'reference', 'policy', 'data', 'implementation', 'law', 'same_issue',
              'adjacent_series', 'related_material'}


def cmd_links(args):
    """Register confirmed source locators as discovery leads, with the original strings retained."""
    run = SearchRun(args)
    raw_input = Path(args.input).read_bytes()
    input_rows = json.loads(raw_input)
    if not isinstance(input_rows, list):
        raise ValueError('links input must be an array')
    if args.publication_date:
        date.fromisoformat(args.publication_date)
    extra = {}
    if args.index_event_id:
        events = read_search_events(run.ledger)
        matches = [event for event in events if event['event_id'] == args.index_event_id]
        if len(matches) != 1 or matches[0]['status'] != 'zero':
            raise ValueError('index-event-id requires a recorded zero search event')
        if (matches[0].get('parent_study_id') != run.parent
                or any(matches[0].get(key) != run.context[key] for key in ('task_id', 'issue_id'))
                or matches[0].get('provider') not in ('openalex-backward', 'crossref-backward', 'openalex-forward',
                                                     'semanticscholar-forward', 'semanticscholar-contexts')):
            raise ValueError('zero citation index event must refer to this task, issue and parent study')
        extra.update(derived_from=[args.index_event_id], index_status='zero',
                     index_note='Index has no recorded hits; indexing may lag. Source references are separate discovery leads.',
                     publication_date=args.publication_date)
    rows_, edges = [], []
    response = frozen_response(run.raw, raw_input)
    for row in input_rows:
        relation = row.get('relation')
        loc = row.get('source_locator')
        quote_text = row.get('raw_text')
        if relation not in LINK_TYPES or not isinstance(quote_text, str) or not quote_text.strip() or not isinstance(loc, dict):
            raise ValueError('a typed relation, original raw_text and source_locator are required')
        if loc.get('document_id'):
            if not isinstance(loc.get('raw_sha256'), str) or not re.fullmatch('[0-9a-f]{64}', loc['raw_sha256']) or not (
                    type(loc.get('page')) is int and loc['page'] > 0 or isinstance(loc.get('locator'), str) and loc['locator'].strip()):
                raise ValueError('registered source locator requires edition hash and page or section locator')
        elif not loc.get('url') or not isinstance(loc.get('locator'), str) or not loc['locator'].strip():
            raise ValueError('unregistered source requires original URL and locator')
        if loc.get('url'):
            parsed = urlsplit(loc['url'])
            if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username is not None:
                raise ValueError('source locator requires an original HTTP(S) URL')
        hit = identified(record('source-reading', title=row.get('title') or quote_text, doi=row.get('doi'),
                               url=row.get('url'), study_id=row.get('study_id'), edition_id=row.get('edition_id'),
                               raw_text=quote_text, source_locator=loc, relation=relation, match_status='candidate'), run.identities)
        rows_.append(hit)
        edges.append({'parent_study_id': run.parent, 'child_id': hit['study_id'] or hit['edition_id'] or hit['candidate_id'],
                      'child_edition_id': hit.get('edition_id'),
                      'relation': relation, 'source_locator': loc, 'raw_hash': loc.get('raw_sha256') or response['response_hash']})
    run.emit('source-links', f'Links read from {run.parent}', rows_, response, edges=edges,
             parent=run.parent, **extra)
    save(run.output, rank(merge(rows_), [], []), [extra['index_note']] if extra else [], args.limit,
         f'# Source links: {run.parent}\n\n')
    return 0


def event_arguments(parser):
    parser.add_argument('--visibility', choices=('public', 'private'), default='public',
                        help='external search terms must be public; private terms are not sent')
    parser.add_argument('--task-id')
    parser.add_argument('--issue-id', default='unspecified')
    parser.add_argument('--route-id')
    parser.add_argument('--round', type=int, default=0)
    parser.add_argument('--actor', default='literature_search')
    parser.add_argument('--hypothesis-id', default='unspecified')
    parser.add_argument('--language', default='und')
    parser.add_argument('--known', help='JSON round-start study_ids/author_ids/term_ids')
    parser.add_argument('--identities', help='JSON exact edition identifiers mapped to study_id and edition_id')
    parser.add_argument('--derived-from', action='append', default=[])
    parser.add_argument('--event-dir', help='shared project ledger; default is output')
    parser.add_argument('--parent-study-id')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    s = sub.add_parser('search')
    s.add_argument('--query', action='append', required=True)
    s.add_argument('--from', dest='year_from', type=int)
    s.add_argument('--to', dest='year_to', type=int)
    s.add_argument('--sources', default=','.join(ALL_SOURCES))
    b = sub.add_parser('snowball')
    b.add_argument('--doi', required=True)
    c = sub.add_parser('contexts')
    c.add_argument('--doi', required=True)
    l = sub.add_parser('lookup')
    l.add_argument('key')
    l.add_argument('--author')
    l.add_argument('--year', type=int)
    l.add_argument('--affiliation')
    a = sub.add_parser('author')
    a.add_argument('key')
    a.add_argument('--from', dest='year_from', type=int)
    a.add_argument('--to', dest='year_to', type=int)
    a.add_argument('--jel', action='append', default=[])
    a.add_argument('--topic', action='append', default=[])
    n = sub.add_parser('neighbors')
    mode = n.add_mutually_exclusive_group(required=True)
    mode.add_argument('--issn')
    mode.add_argument('--series')
    n.add_argument('--volume')
    n.add_argument('--issue')
    n.add_argument('--number', type=int)
    k = sub.add_parser('links')
    k.add_argument('--input', required=True)
    k.add_argument('--index-event-id')
    k.add_argument('--publication-date')
    for p, limit, per_source in ((s, 40, 25), (b, 100, 100), (c, 200, 200),
                                 (l, 40, 25), (a, 40, 100), (n, 40, 100), (k, 40, 100)):
        p.add_argument('--field', action='append', default=[])
        p.add_argument('--per-source', type=int, default=per_source)
        p.add_argument('--limit', type=int, default=limit)
        p.add_argument('--output', required=True)
        event_arguments(p)
    args = parser.parse_args(argv)
    if args.command != 'links' and args.visibility != 'public':
        parser.error('external index requests require public search terms')
    if args.limit < 1 or args.per_source < 1 or args.round < 0:
        parser.error('limits must be positive, round must be nonnegative')
    if args.command in ('neighbors', 'links') and not args.parent_study_id:
        parser.error('--parent-study-id is required for neighboring and source-linked material')
    if (getattr(args, 'year_from', None) and getattr(args, 'year_to', None)
            and args.year_from > args.year_to):
        parser.error('--from must not exceed --to')
    if args.command == 'author' and any(not re.fullmatch('[A-Z][0-9]{0,2}', code) for code in args.jel):
        parser.error('--jel requires a JEL code')
    return {'search': cmd_search, 'snowball': cmd_snowball, 'contexts': cmd_contexts,
            'lookup': cmd_lookup, 'author': cmd_author, 'neighbors': cmd_neighbors, 'links': cmd_links}[args.command](args)


if __name__ == '__main__':
    sys.exit(main())
