#!/usr/bin/env python3
"""Register the exact sources, results and model code for a selected manuscript.

The host supplies and retains the substantive judgments; this operation checks
the identities and exact correspondences on which those judgments depend.
"""
from __future__ import annotations

import argparse
import copy
import gzip
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/econ-literature/scripts'))
import paragraph
import state


class EvidenceError(ValueError):
    """A selected evidence binding cannot be verified."""


def require(condition, message):
    if not condition:
        raise EvidenceError(message)


def text(value, context):
    require(isinstance(value, str) and value.strip(), context + ' must contain text')
    return value


def obj(value, context):
    require(isinstance(value, dict), context + ' must be an object')
    return value


def rows(value, context):
    require(isinstance(value, list), context + ' must be a list')
    return value


def file_bytes(root, ref, context, *, cache=None):
    obj(ref, context)
    path = state.relative(root, text(ref.get('path'), context + '.path'))
    expected = text(ref.get('sha256'), context + '.sha256')
    files = cache.setdefault('files', {}) if cache is not None else {}
    if path not in files:
        raw = (root / path).read_bytes()
        files[path] = (raw, paragraph.sha(raw))
    raw, digest = files[path]
    require(digest == expected, context + ' hash differs: ' + path)
    if 'content_sha256' in ref:
        decoded_hashes = cache.setdefault('decoded_hashes', {}) if cache is not None else {}
        if digest not in decoded_hashes:
            try:
                content = gzip.decompress(raw) if raw.startswith(b'\x1f\x8b') else raw
            except (OSError, EOFError, zlib.error) as exc:
                raise EvidenceError(context + ': invalid gzip content') from exc
            decoded_hashes[digest] = paragraph.sha(content)
        require(decoded_hashes[digest] == ref['content_sha256'],
                context + ' decoded content hash differs: ' + path)
    return raw


def result_json(root, ref, context, *, cache):
    """Load each pinned result once during this binding operation."""
    raw = file_bytes(root, ref, context, cache=cache)
    results = cache.setdefault('results', {})
    key = ref['sha256']
    if key not in results:
        results[key] = read_json(raw, context)
    return results[key]


def utf8(raw, context):
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise EvidenceError(context + ' must be UTF-8') from exc


def read_json(raw, context):
    try:
        if raw.startswith(b'\x1f\x8b'):
            raw = gzip.decompress(raw)
        data = state.gate.parse_json(raw)
        if isinstance(data, dict) and data.get('schema') == 'research-artifact-registry-v1':
            from research_artifacts import expand_registry
            return expand_registry(data)
        return data
    except state.gate.GateError as exc:
        raise EvidenceError(context + ': ' + str(exc)) from exc
    except (OSError, EOFError, zlib.error) as exc:
        raise EvidenceError(context + ': invalid gzip JSON') from exc


def lookup(data, keys, context):
    """Resolve object keys and zero-based array indices in a saved result."""
    require(isinstance(keys, list) and keys and all(
        (isinstance(key, str) and key) or (type(key) is int and key >= 0) for key in keys),
        context + ' needs a nonempty JSON path of object keys and nonnegative array indices')
    for key in keys:
        if isinstance(key, str):
            require(isinstance(data, dict) and key in data, context + ' missing JSON key: ' + key)
        else:
            require(isinstance(data, list) and key < len(data),
                    context + ' missing JSON array index: ' + str(key))
        data = data[key]
    return data


def registry_records(result, key=None):
    """Records a registry selection rests on: the whole registry, or the records named by the selected key."""
    records = obj(result.get('records'), 'registry records')
    if not key:
        return records
    if key[0] == 'items':
        require(len(key) > 1 and key[1] in obj(result.get('items'), 'gallery items'),
                'selected saved gallery item is missing')
        ids = obj(result['items'][key[1]], 'gallery item').get('result_ids')
        require(isinstance(ids, list) and ids and all(isinstance(name, str) and name in records for name in ids),
                'selected gallery item needs saved result records')
        return {name: records[name] for name in ids}
    if len(key) > 1 and key[0] in {'statistics', 'records'}:
        name = key[1].split('.', 1)[0] if key[0] == 'statistics' else key[1]
        require(name in records, 'selected registry source is missing')
        return {name: records[name]}
    return records


def check_registered_inputs(result, root, key=None, *, cache=None):
    """Recheck the selected producing record, or the whole registry when required."""
    if not isinstance(result, dict) or result.get('schema') != 'research-artifact-registry-v1':
        return
    for name, record in registry_records(result, key).items():
        refs = obj(obj(record, 'registry record').get('references'), 'registry references')
        require('result' in refs and 'code' in refs, 'registry source needs result and code references')
        for kind, reference in refs.items():
            file_bytes(root, reference, f'registry {name} {kind}', cache=cache)


def units_agree(stored, display, unit_map=None):
    """Equal or registered-synonym units; unregistered pairs need an explicit map or identical text."""
    from research_artifacts import quantity_unit, REVISION_UNITS
    left, right = quantity_unit(stored, REVISION_UNITS), quantity_unit(display, REVISION_UNITS)
    if left != 'unitless' or right != 'unitless':
        return left == right
    return stored.strip().casefold() == display.strip().casefold() or (
        isinstance(unit_map, dict) and unit_map == {'result': stored, 'display': display})


def check_identity(result, keys, adopted, context):
    obj(keys, context + '.identity_keys')
    require(set(keys) == set(adopted), context + ' must bind every adopted identity')
    for name, expected in adopted.items():
        actual = lookup(result, keys[name], context + '.' + name)
        require(type(actual) is type(expected) and actual == expected, context + ' identity differs: ' + name)


def check_judgment(value, context, *, require_support=False):
    obj(value, context)
    text(value.get('reviewer'), context + '.reviewer')
    text(value.get('rationale'), context + '.rationale')
    require(value.get('decision') in {'supported', 'revision-required', 'unresolved'},
            context + ' decision must name the actual assessment')
    if require_support:
        require(value['decision'] == 'supported', context + ' needs support for this coverage account')


span = paragraph._span


def institutional_anchor(claim, date_record):
    """Match an institutional date to a primary-source edition and exact indexed passage."""
    try:
        from datetime import date
        decided, effective = (date.fromisoformat(date_record[key]) for key in ('decision_date', 'effective_date'))
        return (date_record['source_kind'] == 'primary' and bool(claim['version'])
                and date_record['version'] == claim['version'] and decided <= effective
                and all(isinstance(date_record[key], str) and date_record[key].strip()
                        for key in ('scope', 'authority'))
                and any(e['page'] == date_record['page'] and e['quote_sha256'] == date_record['quote_sha256']
                        for e in claim['evidence']))
    except (KeyError, ValueError, TypeError):
        return False


def literature_bindings(contract, root):
    """Retrieve selected literature once, using the original source-corpus owner."""
    contract = copy.deepcopy(contract)
    reference = contract.get('corpus')
    if reference is None:
        return contract, None
    import research_search
    require(isinstance(reference, dict) and {'path', 'sha256', 'proposition_ids'} <= reference.keys()
            and set(reference) <= {'path', 'sha256', 'proposition_ids', 'as_of'},
            'corpus requires path, sha256 and selected proposition_ids; as_of is optional')
    path = root / state.relative(root, reference['path'])
    selected = research_search.load_corpus_record(path, reference['sha256'],
                                                 proposition_ids=reference['proposition_ids'],
                                                 as_of=reference.get('as_of'))
    by_id = {row['document_id'] + ':' + row['id']: row for row in selected['propositions']}
    sources = contract.setdefault('sources', {})
    for key, source in selected['design_sources'].items():
        local = Path(source['path'])
        local = local.relative_to(root) if local.is_absolute() else local
        value = {**source, 'path': state.relative(root, local.as_posix()), 'metadata': {'identities': {}}}
        require(key not in sources or sources[key] == value, 'conflicting literature source identity: ' + key)
        sources[key] = value
    for claim in contract.get('claims', []):
        anchors = claim.setdefault('sources', [])
        for use in claim.get('literature', []):
            require(isinstance(use, dict) and {'id', 'proposition_sha256'} <= set(use) <= {'id', 'proposition_sha256', 'institution'} and use['id'] in by_id,
                    'claim literature anchor must select a loaded proposition and its hash')
            source = by_id[use['id']]
            require(use['proposition_sha256'] == source['proposition_sha256'], 'claim literature proposition changed')
            if 'institution' in use:
                require(institutional_anchor(source, use['institution']),
                        'institutional dates require a primary-source version and locator')
            for evidence in source['evidence']:
                anchor = {'id': evidence['source_id'],
                          'span': {key: evidence[key] for key in ('start', 'end', 'quote')}}
                if anchor not in anchors:
                    anchors.append(anchor)
    return contract, selected


def claim_coverage(manuscript, claims, coverage=None):
    """Locate review candidates; the owner judges materiality and unmarked claims."""
    coverage = coverage or {}
    scopes = coverage.get('spans', [{'start': 0, 'end': len(manuscript), 'quote': manuscript}])
    accounts = coverage.get('claim_accounts', [])
    for account in accounts:
        span(account['target'], manuscript, 'claim account')
        check_judgment(account['judgment'], 'claim account judgment', require_support=True)
    patterns = {
        'citation': r'\\cite\w*\{|\[@[^\]]+\]|\([^\n)]*\b(?:19|20)\d{2}[a-z]?[^\n)]*\)',
        'quantity': paragraph.QUANTITY.pattern,
        'inference': r'\b(?:confidence|significan\w*|estimat\w*|standard errors?|p[- ]values?)\b|信頼区間|推定|有意',
        'causal': r'\b(?:caus\w*|effect|impact|identif\w*)\b|因果|効果|識別',
        'theory': r'\b(?:equilibrium|welfare|optimal|theorem|proposition|implies)\b|均衡|厚生|最適|定理|命題',
    }
    candidates, seen = [], set()
    for scope in scopes:
        span(scope, manuscript, 'claim coverage scope')
        for match in re.finditer(r'.+?(?:[。！？]|[.!?](?=\s|$)|\n|$)', scope['quote'], re.S):
            quote = match.group().strip()
            if not quote:
                continue
            start = scope['start'] + match.start() + len(match.group()) - len(match.group().lstrip())
            end = start + len(quote)
            if (start, end) in seen:
                continue
            seen.add((start, end))
            signals = [key for key, pattern in patterns.items() if re.search(pattern, quote, re.I)]
            if not signals:
                continue
            target = {'start': start, 'end': end, 'quote': quote}
            registered = [claim['id'] for claim in claims
                          if claim['target']['start'] <= start and end <= claim['target']['end']]
            accounted = any(row['target']['start'] <= start and end <= row['target']['end'] for row in accounts)
            candidates.append({'target': target, 'signals': signals, 'claim_ids': registered, 'accounted': accounted})
    missing = [row for row in candidates if not row['claim_ids'] and not row['accounted']]
    return {'candidates': candidates, 'unregistered': missing, 'semantic_completeness': 'owner-judgment-required'}


def response_draft(settings, root, packet, *, writing=None):
    """Compose a response from the assessed revision through the existing writer."""
    obj(settings, 'response_draft')
    language = settings.get('language', 'en')
    require(language in {'ja', 'en'}, 'response_draft language must be ja or en')
    require(packet['status'] == 'reviewed', 'response draft requires a completed current assessment')
    findings = {row['id']: row for row in packet['review']['findings']}
    selected = settings.get('finding_ids', list(findings))
    require(isinstance(selected, list) and selected and all(isinstance(key, str) for key in selected)
            and len(selected) == len(set(selected)) and set(selected) <= set(findings),
            'response_draft must select distinct current finding IDs')
    claims = {row['id']: row for row in packet['claims']}
    manuscript = packet['manuscript_text']
    labels = ('査読コメント', '回答', '本文', '根拠') if language == 'ja' else (
        'Referee comment', 'Response', 'Manuscript', 'Evidence')
    entries = []
    for ident in selected:
        finding = findings[ident]
        require(finding['decision'] in {'supported', 'removed'},
                'response draft requires a resolved finding: ' + ident)
        origin = obj(finding.get('origin'), 'finding origin')
        original = utf8(file_bytes(root, origin['manuscript'], 'original manuscript'), 'original manuscript')
        span(origin['target'], original, 'original passage')
        comment = origin['rationale']
        if origin.get('comment'):
            ref = origin['comment']
            comment = span(ref['span'], utf8(file_bytes(root, ref, 'referee comment'), 'referee comment'),
                           'referee comment')
        current = claims.get(finding['claim_id'])
        require(current is not None or finding['decision'] == 'removed',
                'supported response finding requires its current claim: ' + ident)
        changes = copy.deepcopy(finding.get('changes', []))
        if current and current['target']['quote'] != origin['target']['quote']:
            require(changes and any(row['start'] < current['target']['end']
                                    and current['target']['start'] < row['end'] for row in changes),
                    'changed claim requires its current revised passage: ' + ident)
        passages = changes or ([copy.deepcopy(current['target'])] if current else [])
        for passage in passages:
            span(passage, manuscript, 'response manuscript passage')
        references = copy.deepcopy(finding['references'])
        for ref in references:
            raw = file_bytes(root, ref, 'response evidence')
            if 'span' in ref:
                span(ref['span'], utf8(raw, 'response evidence'), 'response evidence')
        entry = {'finding_id': ident, 'claim_id': finding['claim_id'],
                 'criterion': next(copy.deepcopy(row) for row in packet['review']['criteria']
                                   if row['id'] == finding['criterion_id']),
                 'decision': finding['decision'], 'comment': comment,
                 'origin': copy.deepcopy(origin), 'rationale': finding['rationale'],
                 'manuscript': copy.deepcopy(packet['manuscript']), 'passages': passages,
                 'changes': changes, 'references': references,
                 'bindings': {key: copy.deepcopy(packet['binding_context'][key])
                              for key in current['bindings']} if current else {}}
        entries.append(entry)
    execution = None
    if writing is not None:
        obj(writing, 'response writing')
        mode = writing.get('mode', 'compose')
        require(mode in {'compose', 'revise', 'translate'}, 'response writing uses compose, revise or translate')
        request = text(writing.get('request'), 'response writing request')
        source_ids = {anchor['id'] for entry in entries
                      for anchor in claims.get(entry['claim_id'], {}).get('sources', [])}
        payload = {'original_request': request, 'language': language,
                   'adopted': copy.deepcopy(packet['adopted']),
                   'manuscript': copy.deepcopy(packet['manuscript']),
                   'entries': copy.deepcopy(entries),
                   'source_context': {key: copy.deepcopy(packet['source_context'][key]) for key in sorted(source_ids)},
                   'output_contract': {'responses': 'Map each finding_id to its completed response text. '
                       'Answer the economic issue using the assessed decision, actual revised passages, '
                       'evidence and manuscript location. Preserve quantities, definitions and citations.'}}
        task = paragraph._task('econ-writing:' + mode, payload,
                              paragraph.instruction_packet(request, writing['rules']))
        result, execution = paragraph.invoke_host(
            writing['host'], task, writing['observe'],
            execution_kind=writing.get('execution_kind', 'single-agent-sequential'),
            author_id=writing.get('author_id'))
        responses = obj(result.get('responses'), 'written responses')
        require(set(responses) == set(selected), 'written responses must cover the selected findings exactly')
        for entry in entries:
            entry['response'] = text(responses[entry['finding_id']], 'written response')
    sections = []
    for entry in entries:
        body = [f"## {entry['finding_id']}", f'**{labels[0]}**', entry['comment'],
                f'**{labels[1]}**', entry.get('response', entry['rationale'])]
        if writing is None and entry['passages']:
            body.append(f'**{labels[2]}**')
            for passage in entry['passages']:
                body.append('\n'.join('> ' + line for line in passage['quote'].split('\n')))
        quoted_evidence = [ref for ref in entry['references'] if 'span' in ref]
        if writing is None and quoted_evidence:
            body.append(f'**{labels[3]}**')
            for ref in quoted_evidence:
                body.extend([ref['path'], '\n'.join('> ' + line for line in ref['span']['quote'].split('\n'))])
        sections.append('\n\n'.join(body))
    draft = {'language': language, 'manuscript': copy.deepcopy(packet['manuscript']),
             'evidence_sha256': packet['evidence_sha256'], 'entries': entries,
             'text': '\n\n'.join(sections) + '\n'}
    if execution is not None:
        draft['execution'] = execution
    return draft


def review_round(contract, root, packet, *, writing=None):
    """Record the evidence results used in each requested review round, never release authority."""
    settings = obj(contract.get('review', {}), 'review')
    if not settings:
        return packet
    previous_ref = settings.get('previous')
    previous = read_json(file_bytes(root, previous_ref, 'previous review'), 'previous review') if previous_ref else None
    if previous:
        require(previous.get('status') == 'reviewed', 'previous review must contain a completed evidence assessment')
        require(previous['adopted'] == packet['adopted'], 're-review cannot silently change the adopted research specification')
    criteria = settings.get('criteria', previous['review']['criteria'] if previous else None)
    require(isinstance(criteria, list) and criteria, 'review requires fixed initial criteria')
    criterion_ids = set()
    for item in criteria:
        text(item.get('id'), 'criterion id'); text(item.get('text'), 'criterion text')
        require(item['id'] not in criterion_ids, 'duplicate review criterion')
        criterion_ids.add(item['id'])
    if previous:
        require(criteria == previous['review']['criteria'], 're-review criteria changed')
    fingerprints = packet['claim_fingerprints']
    old_fingerprints = previous.get('claim_fingerprints', {}) if previous else {}
    reusable = {key for key in fingerprints if fingerprints[key] == old_fingerprints.get(key)}
    packet['changes'] = {'reusable_claims': sorted(reusable),
                         'claims_to_reassess': sorted(set(fingerprints) - reusable),
                         'removed_claims': sorted(set(old_fingerprints) - set(fingerprints))}
    response_after = settings.get('response_after')
    if response_after or 'author_response' in settings:
        require('response_draft' not in settings, 'draft a response from the current assessment before comparing an author response')
        require(response_after and 'author_response' in settings and 'assessment' not in settings,
                'author response requires a separately saved completed evidence assessment')
        assessed = read_json(file_bytes(root, response_after, 'evidence-first review'), 'evidence-first review')
        require(assessed.get('status') == 'reviewed' and assessed.get('evidence_sha256') == packet['evidence_sha256']
                and assessed['review']['criteria'] == criteria, 'author response requires the current evidence-first review')
        response = settings['author_response']
        body = utf8(file_bytes(root, response, 'author response'), 'author response')
        packet.update(status='response-comparison-required', review=assessed['review'],
                      evidence_first_review=response_after, author_response={**response, 'text': body})
        return packet
    assessment = settings.get('assessment')
    supplied = rows(obj(assessment, 'assessment').get('findings'), 'review findings') if assessment is not None else []
    replacement_ids = {row.get('id') for row in supplied}
    old_findings = {row['id']: row for row in previous['review']['findings']} if previous else {}
    findings = []
    for row in old_findings.values():
        if row['id'] in replacement_ids:
            continue
        if row['claim_id'] not in reusable:
            if (row['decision'] != 'removed' or row['claim_id'] in fingerprints or not row.get('origin')
                    or row['origin']['target']['quote'] in packet['manuscript_text']):
                continue
        reused = {**copy.deepcopy(row), 'reused_from': previous_ref}
        old_target = next((c['target'] for c in previous['claims'] if c['id'] == row['claim_id']), None)
        current_target = next((c['target'] for c in packet['claims'] if c['id'] == row['claim_id']), None)
        if old_target:
            reused.setdefault('origin', {'manuscript': copy.deepcopy(previous['manuscript']),
                                         'target': copy.deepcopy(old_target), 'rationale': row['rationale'],
                                         **({'comment': copy.deepcopy(row['comment'])} if row.get('comment') else {})})
        for changed in reused.get('changes', []):
            start, end = changed['start'], changed['end']
            overlaps = True
            if old_target and current_target:
                shift = current_target['start'] - old_target['start']
                start, end = start + shift, end + shift
                overlaps = old_target['start'] < changed['end'] and changed['start'] < old_target['end']
            if not (overlaps and start >= 0 and packet['manuscript_text'][start:end] == changed['quote']):
                start = packet['manuscript_text'].find(changed['quote'])
                require(start >= 0 and packet['manuscript_text'].find(changed['quote'], start + 1) < 0,
                        'reused revised passage requires its current span: ' + row['id'])
                end = start + len(changed['quote'])
            changed.update(start=start, end=end)
        findings.append(reused)
    if assessment is not None:
        reviewer = text(assessment.get('reviewer'), 'reviewer')
        supplied_ids = set()
        for row in supplied:
            ident = text(row.get('id'), 'finding id')
            require(ident not in supplied_ids, 'duplicate review finding')
            supplied_ids.add(ident)
            require(row.get('criterion_id') in criterion_ids, 'finding must use the fixed review criteria')
            claim_id = row.get('claim_id')
            require(claim_id in fingerprints or claim_id in old_fingerprints, 'finding must identify a reviewed claim')
            require(row.get('decision') in {'supported', 'revision-required', 'unresolved', 'removed'}, 'invalid review finding decision')
            text(row.get('rationale'), 'finding rationale')
            references = rows(row.get('references'), 'finding references')
            require(references, 'finding requires actual evidence references')
            for reference in references:
                raw = file_bytes(root, reference, 'finding reference')
                if 'span' in reference:
                    span(reference['span'], utf8(raw, 'finding reference'), 'finding reference')
            for changed in row.get('changes', []):
                span(changed, packet['manuscript_text'], 'revised passage')
            if ident in old_findings:
                require(all(row[key] == old_findings[ident][key] for key in ('claim_id', 'criterion_id')),
                        'a re-review finding cannot replace its initial target or criterion')
            old = old_findings.get(ident)
            origin = copy.deepcopy(old.get('origin')) if old else None
            if origin is None:
                source = previous if old or claim_id not in fingerprints else packet
                original_claim = next(c for c in source['claims'] if c['id'] == claim_id)
                origin = {'manuscript': copy.deepcopy(source['manuscript']),
                          'target': copy.deepcopy(original_claim['target']),
                          'rationale': (old or row)['rationale']}
                if (old or row).get('comment'):
                    origin['comment'] = copy.deepcopy((old or row)['comment'])
            if 'comment' in row:
                require(not old or row['comment'] == origin.get('comment'), 'initial referee comment changed')
                comment = row['comment']
                span(comment['span'], utf8(file_bytes(root, comment, 'referee comment'), 'referee comment'),
                     'referee comment')
            if row['decision'] == 'removed':
                require(claim_id not in fingerprints and previous is not None,
                        'removed finding requires an actually removed claim')
                old_claim = next(c for c in previous['claims'] if c['id'] == claim_id)
                require(old_claim['target']['quote'] not in packet['manuscript_text'], 'removed claim remains in manuscript')
            findings = [old for old in findings if old['id'] != ident]
            findings.append({**copy.deepcopy(row), 'reviewer': reviewer, 'origin': origin})
        if previous:
            require(set(old_findings) <= {row['id'] for row in findings}, 're-review omitted an initial finding')
    covered = {row['claim_id'] for row in findings}
    retained = set(old_findings) <= {row['id'] for row in findings}
    packet['review'] = {'criteria': copy.deepcopy(criteria), 'previous': previous_ref, 'findings': findings}
    packet['status'] = 'reviewed' if set(fingerprints) <= covered and findings and retained else 'review-required'
    if 'response_draft' in settings:
        packet['response_draft'] = response_draft(settings['response_draft'], root, packet, writing=writing)
    return packet


def review(contract, root, *, claim_ids=None, writing=None):
    """Supply the actual claim and source context for the selected specialist judgment."""
    root = Path(root).resolve(strict=True)
    cache = {}
    if writing is not None:
        require(claim_ids is None and 'response_draft' in contract.get('review', {}),
                'response writing requires the current complete review and response_draft selection')
    if claim_ids is not None:
        require(isinstance(claim_ids, list) and claim_ids and len(set(claim_ids)) == len(claim_ids)
                and set(claim_ids) <= {c['id'] for c in contract.get('claims', [])}, 'Select existing distinct claim IDs')
        contract = copy.deepcopy(contract)
        contract['claims'] = [c for c in contract['claims'] if c['id'] in claim_ids]
        if 'corpus' in contract:
            contract['corpus']['proposition_ids'] = list(dict.fromkeys(
                r['id'] for c in contract['claims'] for r in c.get('literature', [])))
            if not contract['corpus']['proposition_ids']:
                contract.pop('corpus')
    contract, selected = literature_bindings(contract, root)
    manuscript = utf8(file_bytes(root, contract['manuscript'], 'manuscript', cache=cache), 'manuscript')
    used_sources = {anchor['id'] for claim in contract.get('claims', []) for anchor in claim.get('sources', [])}
    sources = {key: utf8(file_bytes(root, ref, 'source ' + key, cache=cache), 'source ' + key)
               for key, ref in contract.get('sources', {}).items() if key in used_sources}
    claims, source_context, seen = [], {}, set()
    for claim in rows(contract.get('claims'), 'claims'):
        require(isinstance(claim.get('id'), str) and claim['id'] and claim['id'] not in seen,
                'review claim IDs must be distinct')
        seen.add(claim['id'])
        span(claim['target'], manuscript, 'review claim')
        original = []
        for anchor in claim.get('sources', []):
            require(anchor['id'] in sources, 'unknown review source')
            span(anchor['span'], sources[anchor['id']], 'review source')
            if 'role' in anchor:
                text(anchor['role'], 'source evidence role')
            original.append(copy.deepcopy(anchor))
            source_context[anchor['id']] = {**contract['sources'][anchor['id']], 'text': sources[anchor['id']]}
        binding_ids = claim.get('bindings', [])
        require(isinstance(binding_ids, list) and all(isinstance(key, str) for key in binding_ids), 'claim bindings must be IDs')
        require(original or binding_ids, 'review needs the actual source or result context')
        claims.append({'id': claim['id'], 'target': claim['target'], 'sources': original,
                       'bindings': binding_ids, 'literature': claim.get('literature', [])})
    binding_context = {}
    needed = {key for claim in claims for key in claim['bindings']}
    for kind in ('numbers', 'models', 'mappings'):
        for row in contract.get(kind, []):
            if row['id'] not in needed:
                continue
            require(row['id'] not in binding_context, 'duplicate result binding')
            ref = row['result']
            data = result_json(root, ref, 'review result', cache=cache)
            key = ref.get('key') or ref.get('residual_key') or (ref.get('quantity') or {}).get('key')
            check_registered_inputs(data, root, key, cache=cache)
            check_identity(data, ref.get('identity_keys', {}), contract.get('adopted', {}), 'review result')
            context = {'kind': kind, 'binding': copy.deepcopy(row), 'selected_result': lookup(data, key, 'review result') if key else None}
            context['producing_inputs'] = {name: data[name] for name in
                ('spec_sha256', 'data_sha256', 'script_sha256', 'provenance', 'engine') if name in data}
            if data.get('schema') == 'research-artifact-registry-v1' and key:
                def producing(record):
                    inputs = {name: value for name, value in record.items()
                              if name not in {'source_result', 'references', 'quantity_origins'}}
                    inputs['references'] = {name: ref for name, ref in record['references'].items() if name != 'result'}
                    return inputs
                if key[0] == 'items':
                    context['producing_inputs'] = {name: producing(record)
                                                   for name, record in registry_records(data, key).items()}
                else:
                    source_id = key[1].split('.', 1)[0] if key[0] == 'statistics' else key[1]
                    context['producing_inputs'] = producing(data['records'][source_id])
            if 'code' in row:
                code = utf8(file_bytes(root, row['code'], 'review code', cache=cache), 'review code')
                context['code_quote'] = span(row['code']['span'], code, 'review code')
            binding_context[row['id']] = context
    require(needed <= set(binding_context), 'claim refers to an unknown result binding')
    fingerprints = {}
    for claim in claims:
        selected_bindings = copy.deepcopy({key: binding_context[key] for key in claim['bindings']})
        for context in selected_bindings.values():
            context['binding']['result'].pop('sha256', None)
            for field in ('target', 'equation', 'unit_target'):
                if field in context['binding']:
                    context['binding'][field] = context['binding'][field]['quote']
        identity = {'claim': claim['target']['quote'], 'adopted': contract.get('adopted', {}),
                    'sources': [{**anchor,
                                 'sha256': contract['sources'][anchor['id']]['sha256']} for anchor in claim['sources']],
                    'literature': claim['literature'], 'bindings': selected_bindings}
        fingerprints[claim['id']] = state.content_hash(identity)
    packet = {'status': 'review-required', 'manuscript': contract['manuscript'], 'adopted': contract.get('adopted', {}),
            'claims': claims, 'source_context': source_context,
            'binding_context': binding_context, 'claim_fingerprints': fingerprints,
            'evidence_sha256': state.content_hash({key: value for key, value in contract.items() if key != 'review'}),
            'source_knowledge': [{key: row[key] for key in ('document_id', 'paper_id', 'version', 'id',
                                   'kind', 'attribution', 'proposition_sha256')} for row in selected['propositions']] if selected else [],
            'comparison': 'Strengthen the answer to the original economic question using its actual sources and results. '
                          'Apply econ-review to derive the weakest sufficient premises and strongest supported conclusion '
                          'for the same target and evidence. Record the strengthened interpretation and economic implications '
                          'in the assessment rationale. Select public content as verdict, decisive economic reason and consequence; routine conditions, definitions and technical mappings are internal proof work. Lead with the substantive judgment and decisive economic reason '
                          'in affirmative clauses under WRITING. Follow ECONOMIST Requested work for the delivered analysis; '
                          'extra sensitivity analysis, assumption testing and routine procedure explanation serve explicit requests. '
                          'Prioritize impact under ECONOMIST Economic priority: require revision '
                          'only for evident errors established directly by the theorem, calculation or original source; '
                          'disregard conjectural doubts. For choice claims follow ECONOMIST Selecting an action: '
                          'derive contrasting economic settings, responses and preferred actions, then choose one. '
                          'Omit self-evident premises and objective-restatement boundaries.'}
    if contract.get('coverage', {}).get('claims') is True:
        packet['claim_coverage'] = claim_coverage(manuscript, claims, contract['coverage'])
    if claim_ids is None:
        packet['manuscript_text'] = manuscript
        packet = review_round(contract, root, packet, writing=writing)
        packet.pop('manuscript_text')
    else:
        # This is input identity, never a new review or a partial replacement
        # for the fixed initial criteria and full prior review history.
        packet['status'] = 'binding-only'
        packet.pop('claim_coverage', None)
    return packet


def bind(contract, root):
    """Associate exact source/result correspondences without pre-approving their claims."""
    root = Path(root).resolve(strict=True)
    cache = {}
    obj(contract, 'contract')
    contract, literature = literature_bindings(contract, root)
    manuscript_ref = obj(contract.get('manuscript'), 'manuscript')
    manuscript = utf8(file_bytes(root, manuscript_ref, 'manuscript', cache=cache), 'manuscript')
    adopted = obj(contract.get('adopted', {}), 'adopted')
    for name, value in adopted.items():
        text(name, 'adopted identity name')
        require(value is not None and not isinstance(value, (dict, list)), 'adopted identity must be scalar')
        require(not isinstance(value, float) or math.isfinite(value), 'adopted identity must be finite')

    source_refs = obj(contract.get('sources', {}), 'sources')
    source_texts = {}
    for name, ref in source_refs.items():
        text(name, 'source id')
        source_texts[name] = {'text': utf8(file_bytes(root, ref, 'source ' + name, cache=cache), 'source ' + name),
                              'sha256': ref['sha256']}
        metadata = obj(ref.get('metadata'), 'source ' + name + '.metadata')
        identities = obj(metadata.get('identities', {}), 'source ' + name + ' identities')
        for key, value in identities.items():
            require(key in adopted and type(value) is type(adopted[key]) and value == adopted[key],
                    'source identity differs: ' + key)
    if source_texts:
        source_texts = paragraph.normalize_sources(source_texts)

    claims = rows(contract.get('claims', []), 'claims')
    numbers = rows(contract.get('numbers', []), 'numbers')
    models = rows(contract.get('models', []), 'models')
    mappings = rows(contract.get('mappings', []), 'mappings')
    require(claims or numbers or models or mappings, 'at least one binding is required')
    if models or mappings:
        require({'model', 'specification'} <= set(adopted),
                'model bindings require adopted model and specification identities')
    ids = set()
    claim_ids = set()
    binding_ids = {row['id'] for group in (numbers, models, mappings) for row in group
                   if isinstance(row, dict) and isinstance(row.get('id'), str)}
    for claim in claims:
        obj(claim, 'claim')
        name = text(claim.get('id'), 'claim.id')
        require(name not in ids, 'duplicate binding id: ' + name)
        ids.add(name)
        claim_ids.add(name)
        span(claim.get('target'), manuscript, 'claim ' + name + ' target')
        anchors = rows(claim.get('sources'), 'claim ' + name + ' sources')
        selected_bindings = claim.get('bindings', [])
        require(isinstance(selected_bindings, list) and set(selected_bindings) <= binding_ids, 'unknown claim result binding')
        require(anchors or selected_bindings, 'claim needs cited source anchors or result bindings: ' + name)
        for anchor in anchors:
            obj(anchor, 'source anchor')
            sid = anchor.get('id')
            require(isinstance(sid, str) and sid in source_texts, 'unknown source anchor')
            span(anchor.get('span'), source_texts[sid]['text'], 'source anchor ' + sid)
            if 'role' in anchor:
                text(anchor['role'], 'source evidence role')
        if 'judgment' in claim:
            check_judgment(claim['judgment'], 'claim ' + name + ' judgment')
        if claim.get('literature') and 'judgment' in claim:
            comparison = obj(claim['judgment'].get('comparison'), 'literature support comparison')
            for key in ('claim_meaning', 'source_meaning', 'inference'):
                text(comparison.get(key), 'literature support comparison.' + key)

    numeric_spans, statistic_checks = [], []
    for row in numbers:
        obj(row, 'number')
        name = text(row.get('id'), 'number.id')
        require(name not in ids, 'duplicate binding id: ' + name)
        ids.add(name)
        ref = obj(row.get('result'), 'number result')
        result = result_json(root, ref, 'number result', cache=cache)
        check_registered_inputs(result, root, ref.get('key'), cache=cache)
        check_identity(result, ref.get('identity_keys', {}), adopted, 'number result')
        statistic = obj(lookup(result, ref.get('key'), 'statistic'), 'statistic')
        unit = text(ref.get('unit'), 'number result.unit')
        require(statistic.get('unit') == unit, 'statistic unit differs: ' + name)
        value = statistic.get('value')
        require(type(value) in (int, float) and math.isfinite(value), 'statistic must be finite: ' + name)
        fmt = ref.get('format')
        require(isinstance(fmt, str) and re.fullmatch(r'(?:\.[0-9]{1,2})?[fge]', fmt), 'invalid numeric format')
        target = row.get('target')
        require(span(target, manuscript, 'number ' + name + ' target') == format(value, fmt),
                'formatted statistic differs: ' + name)
        display_unit = text(row.get('unit_display'), 'number unit_display')
        require(span(row.get('unit_target'), manuscript, 'number ' + name + ' unit') == display_unit,
                'display unit differs: ' + name)
        require(units_agree(unit, display_unit, row.get('unit_map')),
                'display unit differs: ' + name + ' (stored unit ' + unit + ' is not ' + display_unit + ')')
        numeric_spans.append((target['start'], target['end']))
        statistic_checks.append({'id': name, 'value': value, 'formatted': format(value, fmt),
                                 'unit': unit, 'unit_display': display_unit,
                                 'result_path': ref['path'], 'result_sha256': ref['sha256'],
                                 'key': copy.deepcopy(ref['key'])})

    residuals = []
    for row in models:
        obj(row, 'model')
        name = text(row.get('id'), 'model.id')
        require(name not in ids, 'duplicate binding id: ' + name)
        ids.add(name)
        span(row.get('equation'), manuscript, 'model ' + name + ' equation')
        code = obj(row.get('code'), 'model code')
        code_text = utf8(file_bytes(root, code, 'model code', cache=cache), 'model code')
        span(code.get('span'), code_text, 'model ' + name + ' code')
        if 'judgment' in row:
            check_judgment(row['judgment'], 'model ' + name + ' judgment')
        ref = obj(row.get('result'), 'model result')
        result = result_json(root, ref, 'model result', cache=cache)
        check_registered_inputs(result, root, ref.get('residual_key'), cache=cache)
        check_identity(result, ref.get('identity_keys', {}), adopted, 'model result')
        residual = lookup(result, ref.get('residual_key'), 'model residual')
        tolerance = ref.get('tolerance')
        require(type(tolerance) in (int, float) and math.isfinite(tolerance) and tolerance >= 0,
                'invalid residual tolerance')
        require(type(residual) in (int, float) and math.isfinite(residual), 'residual must be finite')
        require(abs(residual) <= tolerance, 'residual exceeds tolerance: ' + name)
        residuals.append({'id': name, 'value': residual, 'absolute_value': abs(residual), 'tolerance': tolerance})

    mapping_checks = []
    for row in mappings:
        obj(row, 'mapping')
        name = text(row.get('id'), 'mapping.id')
        require(name not in ids, 'duplicate binding id: ' + name)
        ids.add(name)
        require(row.get('kind') in ('symbol', 'parameter'), 'invalid mapping kind')
        require(row.get('status') in ('derived', 'fixed', 'calibrated', 'estimated'), 'invalid mapping status')
        span(row.get('target'), manuscript, 'mapping ' + name + ' manuscript')
        code = obj(row.get('code'), 'mapping code')
        code_text = utf8(file_bytes(root, code, 'mapping code', cache=cache), 'mapping code')
        span(code.get('span'), code_text, 'mapping ' + name + ' code')
        if 'judgment' in row:
            check_judgment(row['judgment'], 'mapping ' + name + ' judgment')
        ref = obj(row.get('result'), 'mapping result')
        result = result_json(root, ref, 'mapping result', cache=cache)
        check_registered_inputs(result, root, (ref.get('quantity') or {}).get('key'), cache=cache)
        check_identity(result, ref.get('identity_keys', {}), adopted, 'mapping result')
        origin = obj(row.get('origin'), 'mapping origin')
        require(set(origin) in ({'source'}, {'specification'}), 'mapping needs one source or specification origin')
        if 'source' in origin:
            source = obj(origin['source'], 'mapping source')
            sid = source.get('id')
            require(isinstance(sid, str) and sid in source_texts, 'unknown mapping source')
            span(source.get('span'), source_texts[sid]['text'], 'mapping source ' + sid)
        else:
            spec = obj(origin['specification'], 'mapping specification')
            spec_data = result_json(root, spec, 'mapping specification', cache=cache)
            require(spec['sha256'] == adopted['specification'], 'mapping specification identity differs')
            actual = lookup(spec_data, spec.get('key'), 'mapping specification')
            expected = spec.get('value')
            require(type(actual) in (str, int, float, bool) and type(actual) is type(expected) and actual == expected,
                    'mapping specification value differs')
            require(not isinstance(actual, float) or math.isfinite(actual), 'mapping specification value must be finite')
            text(spec.get('unit'), 'mapping specification.unit')
        if row['status'] in ('fixed', 'calibrated'):
            require(row['kind'] == 'parameter' and 'specification' in origin,
                    'fixed or calibrated parameters need their specification key')
        quantity = ref.get('quantity')
        if row['status'] == 'estimated':
            require(quantity is not None, 'estimated mapping requires a named result quantity')
        if quantity is not None:
            obj(quantity, 'mapping quantity')
            statistic = obj(lookup(result, quantity.get('key'), 'mapping quantity'), 'mapping quantity')
            value = quantity.get('value')
            require(type(value) in (int, float) and math.isfinite(value), 'mapping quantity must be finite')
            require(type(statistic.get('value')) in (int, float) and math.isfinite(statistic['value'])
                    and statistic['value'] == value, 'mapping result value differs')
            unit = text(quantity.get('unit'), 'mapping quantity.unit')
            require(statistic.get('unit') == unit, 'mapping result unit differs')
        mapping_checks.append({'id': name, 'kind': row['kind'], 'status': row['status'],
                               'origin': copy.deepcopy(origin), 'result_path': ref['path'],
                               'result_sha256': ref['sha256'], 'quantity': copy.deepcopy(quantity)})

    coverage_result = None
    if 'coverage' in contract:
        coverage = obj(contract['coverage'], 'coverage')
        selections = rows(coverage.get('spans'), 'coverage.spans')
        require(selections, 'coverage needs selected spans')
        for selected in selections:
            span(selected, manuscript, 'coverage selection')
        accounted = rows(coverage.get('accounted', []), 'coverage.accounted')
        exceptions = []
        for item in accounted:
            obj(item, 'coverage account')
            target = item.get('target')
            token = span(target, manuscript, 'coverage account target')
            require(paragraph.QUANTITY.fullmatch(token) is not None, 'coverage account must select one numeric token')
            require(item.get('kind') in ('source', 'assumption', 'citation'), 'invalid coverage account kind')
            require(item.get('claim') in claim_ids, 'coverage account requires a source-bound claim')
            claim = next(c for c in claims if c['id'] == item['claim'])
            require(claim['target']['start'] <= target['start'] and target['end'] <= claim['target']['end'],
                    'coverage account must lie in its cited claim')
            exceptions.append((target['start'], target['end']))
        seen, unbound = set(), []
        for selected in selections:
            for match in paragraph.QUANTITY.finditer(selected['quote']):
                a, b = selected['start'] + match.start(), selected['start'] + match.end()
                if (a, b) not in seen:
                    seen.add((a, b))
                    if (a, b) not in numeric_spans and (a, b) not in exceptions:
                        unbound.append({'start': a, 'end': b, 'quote': match.group()})
        require(not unbound, 'unbound quantitative claims: ' + json.dumps(unbound, ensure_ascii=False))
        coverage_result = {'checked_tokens': len(seen), 'unbound': []}
        if coverage.get('claims') is True:
            checked_claims = claim_coverage(manuscript, claims, coverage)
            require(not checked_claims['unregistered'], 'unregistered important claim candidates')
            check_judgment(coverage.get('claim_judgment'), 'whole-scope claim coverage judgment', require_support=True)
            coverage_result['claims'] = checked_claims

    return {'version': 1, 'status': 'bound', 'bindings': copy.deepcopy(contract),
            'statistic_checks': statistic_checks, 'residual_checks': residuals,
            'mapping_checks': mapping_checks, 'coverage': coverage_result,
            'source_knowledge': literature['propositions'] if literature else []}


# Revision comparison reads the existing pinned binding contract. Textual
# matches remain provisional; only selected exact bindings reach bind().
_REVISION_ORIGINS = {'primary', 'official', 'secondary', 'research-record', 'author-approved',
                     'adopted-result', 'corpus'}
_REVISION_LOCATORS = {'page', 'section', 'table-cell', 'code-line', 'line', 'json-key'}
_REVISION_NAMES = re.compile(r'\b[A-Z][A-Z0-9_-]{1,}\b|\b[A-Z][a-z]+(?:[ -][A-Z][a-z]+)+\b|'
                             r'(?<=\x60)[A-Za-z_]\w*(?=\x60)|(?<=[「『])[^」』\n]{2,40}(?=[」』])')
_REVISION_CERTAINTY = {
    'provisional': r'暫定|速報|未確定|provisional|preliminary',
    'scenario': r'シナリオ|仮想|scenario|counterfactual',
    'conjecture': r'推測|可能性|示唆|may\b|suggest\w*|conjectur\w*',
    'prediction': r'予測|見込|predict\w*|forecast\w*',
    'conditional': r'条件下|仮定|限り|conditional|assuming|provided that|under the assumption',
    'estimate': r'推定値|推定|標準誤差|estimat\w*|standard errors?',
    'observed': r'実測|観測|集計|observ\w*|recorded|actual',
    'final': r'(?<!未)確定(?:値)?|final\b|definitive',
    'causal': r'因果|引き起こ|caus\w*|identif\w*',
}
_REVISION_VAGUE = re.compile(r'大幅|大きな効果|有意な改善|厚生改善|安定性向上|構造的障壁|'
                             r'\b(?:substantial|large effect|major impact|welfare improvement|significant improvement)\b', re.I)


def _revision_normalized(value):
    import unicodedata
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def _revision_span(body, start, end):
    require(type(start) is int and type(end) is int and 0 <= start < end <= len(body),
            'revision evidence span outside manuscript/source')
    return {'start': start, 'end': end, 'quote': body[start:end]}


def _revision_locator(value, context):
    obj(value, context)
    require(value.get('kind') in _REVISION_LOCATORS and
            (isinstance(value.get('value'), str) and value['value'].strip()
             or type(value.get('value')) is int and value['value'] > 0
             or value.get('kind') == 'json-key' and isinstance(value.get('value'), list) and value['value']),
            context + ' needs typed location')
    return copy.deepcopy(value)


def _revision_certainty(value):
    return [name for name, pattern in _REVISION_CERTAINTY.items() if re.search(pattern, value, re.I)]


def _revision_anchor(source, body, excerpt, locator=None):
    quote = span(excerpt, body, 'revision evidence excerpt')
    return {'source_id': source['source_id'], 'version': source['version'],
            'sha256': source['sha256'], 'locator': _revision_locator(locator or source['locator'], 'excerpt locator'),
            'span': copy.deepcopy(excerpt), 'quote_sha256': paragraph.sha(quote)}


def _revision_excerpt(body, start, end):
    return _revision_span(body, body.rfind('\n', 0, start) + 1,
                          len(body) if (line_end := body.find('\n', end)) < 0 else line_end)


def _revision_quantities(body):
    from research_artifacts import revision_quantities
    for q in revision_quantities(body):
        # Locator labels are not amounts or dates.
        if not re.search(r'(?i)(?:\b(?:table|fig(?:ure)?\.?|section|page|p\.|chapter|appendix)\s*|'
                         r'(?:表|図|第|節|頁)\s*)$', body[max(0, q['raw_start']-20):q['raw_start']]):
            yield q


def _revision_names(body, declared=()):
    # Acronyms and quoted nouns are candidates, not a named entity parser.
    return sorted({value for value in declared if value and value in body} |
                  {m[0] for m in _REVISION_NAMES.finditer(body)})


def _revision_units(correspondence, bodies):
    pairs = correspondence.get('correspondence') if isinstance(correspondence, dict) else correspondence
    result, seen = [], [set(), set()]
    for pair in rows(pairs, 'revision correspondence'):
        projected = {}
        for i, side in enumerate(('old', 'new')):
            units = []
            for unit in rows(pair.get(side), 'revision ' + side + ' units'):
                excerpt = _revision_span(bodies[i], unit.get('raw_start'), unit.get('raw_end'))
                # R3 uses display text; the raw span remains authoritative.
                index = unit.get('index')
                require(type(index) is int and index >= 0 and index not in seen[i], 'duplicate/missing correspondence index')
                seen[i].add(index)
                ids = list(unit.get('ids', []))
                units.append({'sentence_id': ids[0] if ids else side + ':' + str(index),
                              'ids': ids, 'claim_ids': list(unit.get('claim_ids', [])),
                              'kind': unit.get('kind'), **excerpt})
            projected[side] = units
        result.append({**projected, 'basis': pair.get('basis'), 'confidence': pair.get('confidence')})
    _revision_coverage(result, bodies)
    return result


def _revision_coverage(pairs, bodies):
    """Every old and new sentence of the documents must lie in a corresponded unit; zero pairs need zero sentences."""
    import revision_diff
    import slop
    for i, side in enumerate(('old', 'new')):
        spans = [(unit['start'], unit['end']) for pair in pairs for unit in pair[side]]
        view = slop.source_view(bodies[i], 'draft.md')
        for sentence in revision_diff.document_units(view):
            if sentence['kind'] != 'sentence':
                continue
            require(any(a < sentence['raw_end'] and sentence['raw_start'] < b for a, b in spans),
                    'revision correspondence does not cover ' + side + ' sentence: ' + sentence['text'][:60])


def _revision_materials(contract, root, bodies, source_metadata, selected, cache):
    from datetime import date, datetime
    from difflib import SequenceMatcher
    corpus_metadata = {}
    for prop in (selected or {}).get('propositions', []):
        for evidence in prop['evidence']:
            sid = evidence['source_id']
            info = corpus_metadata.setdefault(sid, {'version': prop.get('version') or prop['raw_sha256'],
                'origin': 'corpus', 'role': 'evidence', 'locator': {'kind': 'page', 'value': evidence['page']},
                'document_id': prop['document_id'], 'original_sha256': prop['raw_sha256'], 'excerpts': []})
            info['excerpts'].append({'span': {k: evidence[k] for k in ('start', 'end', 'quote')},
                                     'locator': {'kind': 'page', 'value': evidence['page']}})
    sources, material_values, material_names, mismatch = [], [], [], []
    refs = obj(contract.get('sources', {}), 'revision sources')
    metadata = obj(source_metadata or {}, 'revision source metadata')
    require(set(metadata) <= set(refs), 'metadata refers to an unknown source ID')
    for sid, ref in sorted(refs.items()):
        source_info = obj(ref.get('metadata', {}), 'revision source metadata')
        for key, value in obj(source_info.get('identities', {}), 'revision source identity').items():
            adopted = contract.get('adopted', {})
            require(key in adopted and type(value) is type(adopted[key]) and value == adopted[key],
                    'source identity differs: ' + key)
        info = {**source_info.get('revision', {}), **metadata.get(sid, {})}
        original = corpus_metadata.get(sid, {})
        for field in ('version', 'origin', 'document_id', 'original_sha256'):
            if field in original:
                require(field not in info or info[field] == original[field], 'corpus source identity differs: ' + sid)
        if original:
            require('locator' not in info or info['locator'] == original['locator'], 'corpus source locator differs')
            additions = info.get('excerpts', [])
            info = {**original, **info}
            if additions:
                info['excerpts'] = [*additions, *(row for row in original['excerpts']
                                     if not any(x['span'] == row['span'] for x in additions))]
        require(info.get('origin') in _REVISION_ORIGINS, 'inadmissible or unknown revision source origin: ' + sid)
        role = text(info.get('role'), 'revision source role')
        require(role.casefold() not in {'draft', 'manuscript', 'revision', 'prompt', 'ai', 'ai-generated'},
                'manuscript/prompt/AI text cannot supply independent evidence')
        acquired = info.get('retrieved_at')
        if acquired is not None:
            try:
                require(isinstance(acquired, str), 'revision source retrieval date must be text')
                if len(acquired) == 10:
                    date.fromisoformat(acquired)
                else:
                    datetime.fromisoformat(acquired)
            except (TypeError, ValueError) as exc:
                raise EvidenceError('invalid revision source retrieval date: ' + sid) from exc
        else:
            require(sid in corpus_metadata, 'revision source retrieval date is required: ' + sid)
        body = utf8(file_bytes(root, ref, 'revision source ' + sid, cache=cache), 'revision source ' + sid)
        require(body.strip(), 'empty revision source: ' + sid)
        normalized = _revision_normalized(body)
        for title, manuscript in zip(('old', 'new'), bodies):
            other = _revision_normalized(manuscript)
            require(normalized != other, 'draft/source role mismatch (identical body): ' + sid + ' / ' + title)
            if min(len(normalized), len(other)) >= max(40, .82 * max(len(normalized), len(other))):
                similarity = SequenceMatcher(None, normalized, other, autojunk=False)
                if similarity.quick_ratio() >= .9 and similarity.ratio() >= .9:
                    mismatch.append({'source_id': sid, 'side': title, 'status': 'candidate', 'reason': 'near-draft source; confirm version/role'})
        source = {'source_id': sid, 'path': ref['path'], 'sha256': ref['sha256'],
                  'version': text(info.get('version'), 'revision source version'), 'origin': info['origin'],
                  'role': role, 'retrieved_at': acquired, 'retrieval_status': 'recorded' if acquired else 'unknown',
                  'locator': _revision_locator(info.get('locator'), 'revision source locator')}
        for key in ('document_id', 'original_sha256', 'author', 'url'):
            if key in info:
                source[key] = info[key]
        anchors = []
        source_excerpts = list(rows(info.get('excerpts', []), 'revision source excerpts'))
        # Use claim anchors even when no additional annotation was supplied.
        for claim in contract.get('claims', []):
            for anchor in claim.get('sources', []):
                if anchor['id'] == sid and not any(x['span'] == anchor['span'] for x in source_excerpts):
                    source_excerpts.append({'span': anchor['span']})
        for row in source_excerpts:
            anchor = _revision_anchor(source, body, row['span'], row.get('locator'))
            require('quote_sha256' not in row or row['quote_sha256'] == anchor['quote_sha256'],
                    'source excerpt hash differs')
            require(type(row.get('required', False)) is bool, 'required source value flag must be boolean')
            if 'certainty' in row:
                require(row['certainty'] in _REVISION_CERTAINTY, 'unknown evidence certainty')
            if 'names' in row:
                require(isinstance(row['names'], list) and all(isinstance(n, str) and n in anchor['span']['quote'] for n in row['names']),
                        'source names must occur in cited excerpt')
            anchors.append({**anchor, **{k: copy.deepcopy(row[k]) for k in
                           ('label', 'specification', 'result_id', 'certainty', 'required', 'names', 'period') if k in row}})
        source['excerpts'] = anchors
        sources.append(source)
        for quantity in _revision_quantities(body):
            start, end = quantity['raw_start'], quantity['raw_end']
            anchored = [a for a in anchors if a['span']['start'] <= start and end <= a['span']['end']]
            if not anchored:
                excerpt = _revision_excerpt(body, start, end)
                locator = {'kind': 'line', 'value': quantity['line']} if source['locator']['kind'] == 'line' else source['locator']
                anchored = [_revision_anchor(source, body, excerpt, locator)]
            for anchor in anchored:
                material_values.append({'evidence': anchor, 'quantity': quantity,
                    'certainty': list(dict.fromkeys(([anchor['certainty']] if 'certainty' in anchor else []) +
                                                  _revision_certainty(anchor['span']['quote']))),
                    'required': bool(anchor.get('required'))})
        for name in _revision_names(body, [n for a in anchors for n in a.get('names', [])]):
            for match in re.finditer(re.escape(name), body):
                excerpt = _revision_excerpt(body, *match.span())
                covering = [a for a in anchors if a['span']['start'] <= match.start() and match.end() <= a['span']['end']]
                anchor = covering[0] if covering else _revision_anchor(source, body, excerpt)
                material_names.append({'name': name, 'evidence': anchor})
    return sources, material_values, material_names, mismatch


def _revision_period(body):
    return sorted(set(re.findall(r'(?<!\d)(?:19|20)\d{2}(?!\d)', body)))


def _revision_match_value(quantity, material, context, certainty, passage):
    from decimal import Decimal
    other, anchor = material['quantity'], material['evidence']
    def val(q, field):
        return Decimal(q[field]) if q['kind'] == 'number' else q[field]
    if quantity['kind'] != other['kind']:
        return None
    raw_equal = val(quantity, 'value') == val(other, 'value')
    canonical_equal = (val(quantity, 'canonical_value'), quantity['canonical_unit']) == (
        val(other, 'canonical_value'), other['canonical_unit'])
    same_identity = all(context.get(k) is not None and context[k] == anchor.get(k)
                        for k in ('label', 'specification', 'result_id'))
    if not (raw_equal or canonical_equal or same_identity):
        return None
    differences = [] if canonical_equal else ['value-differs']
    if 'unitless' in (quantity['unit'], other['unit']):
        differences.append('unit-unresolved')
    elif quantity['canonical_unit'] != other['canonical_unit']:
        differences.append('unit-differs')
    for key in ('label', 'specification', 'result_id'):
        if context.get(key) is None or anchor.get(key) is None:
            differences.append(key + '-unresolved')
        elif context[key] != anchor[key]:
            differences.append(key + '-differs')
    if quantity.get('scope') != other.get('scope'):
        differences.append('scope-differs-or-unresolved')
    source_period = anchor.get('period') or _revision_period(anchor.get('span', {}).get('quote', ''))
    target_period = context.get('period') or _revision_period(passage)
    if (source_period or target_period) and source_period != target_period:
        differences.append('period-differs-or-unresolved')
    if any(quantity.get(k) != other.get(k) for k in ('bound', 'approximate', 'range_endpoint', 'inclusive', 'deadline')):
        differences.append('bound-differs')
    for qualifier in material['certainty']:
        if qualifier in ('provisional', 'scenario', 'conditional', 'conjecture', 'prediction') and qualifier not in certainty:
            differences.append('source-' + qualifier + '-not-stated')
    return {'evidence': anchor, 'source_quantity': other, 'certainty': material['certainty'],
            'match': 'value-unit' if canonical_equal and 'unit-unresolved' not in differences else
                     'number-only' if raw_equal else 'identity-only',
            'differences': differences, 'status': 'candidate'}


def _revision_registered(contract, root, original, cache):
    """Resolve existing numeric bindings rather than make a new result ledger."""
    entries = {}
    quantities = list(_revision_quantities(original))
    for row in contract.get('numbers', []):
        key, ref = row['id'], row['result']
        require(key not in entries, 'duplicate revision result binding')
        result = result_json(root, ref, 'revision numeric result', cache=cache)
        check_registered_inputs(result, root, ref['key'], cache=cache)
        check_identity(result, ref.get('identity_keys', {}), contract.get('adopted', {}), 'revision numeric result')
        statistic = obj(lookup(result, ref['key'], 'revision statistic'), 'revision statistic')
        require(statistic.get('unit') == ref['unit'] and type(statistic.get('value')) in (int, float)
                and math.isfinite(statistic['value']), 'invalid registered statistic')
        require(isinstance(ref.get('format'), str) and re.fullmatch(r'(?:\.[0-9]{1,2})?[fge]', ref['format']),
                'invalid registered statistic format')
        # A faulty original contract is an input error, not evidence against the revision.
        bind({'manuscript': contract['manuscript'], 'adopted': contract.get('adopted', {}), 'numbers': [row]}, root)
        matches = [q for q in quantities if q['raw_start'] <= row['target']['start'] and row['target']['end'] <= q['raw_end']
                   and q['raw_start'] <= row['unit_target']['start'] and row['unit_target']['end'] <= q['raw_end']]
        quote = json.dumps(statistic, ensure_ascii=False, sort_keys=True, allow_nan=False)
        entries[key] = {'binding': copy.deepcopy(row), 'formatted': format(statistic['value'], ref['format']),
                        'unit': statistic['unit'], 'quantity': matches[0] if len(matches) == 1 else None,
                        'identity': {**contract.get('adopted', {}), **{k: statistic[k] for k in ('label', 'result_id') if k in statistic}},
                        'evidence': {'source_id': key, 'version': ref['sha256'], 'sha256': ref['sha256'],
                                     'path': ref['path'], 'locator': {'kind': 'json-key', 'value': ref['key']},
                                     'quote': quote, 'quote_kind': 'decoded-selected-json',
                                     'quote_sha256': paragraph.sha(quote), 'origin': 'adopted-result',
                                     'role': 'registered-result', 'retrieved_at': ref.get('retrieved_at'),
                                     'identity': copy.deepcopy(contract.get('adopted', {}))}}
    return entries


def _revision_binding_check(entry, quantity, unit, body, contract, revised, root, context):
    """Use the exact existing gate for a selected numeric binding, not guessed matches."""
    from decimal import Decimal, InvalidOperation
    from research_artifacts import quantity_unit, REVISION_UNITS
    if quantity['kind'] != 'number' or quantity['unit_status'] != 'known':
        return {'status': 'candidate', 'reason': 'numeric unit or value unresolved'}
    row = copy.deepcopy(entry['binding'])
    old_unit = quantity_unit(row['unit_display'], REVISION_UNITS)
    raw = quantity['raw']
    token = paragraph.QUANTITY.search(raw)
    unit_text = quantity['unit_text']
    if not token or not unit_text or unit_text not in raw:
        return {'status': 'candidate', 'reason': 'exact numeric and unit spans required'}
    a = unit['start'] + quantity['raw_start']
    unit_offset = raw.rfind(unit_text)
    row['target'] = _revision_span(body, a + token.start(), a + token.end())
    row['unit_target'] = _revision_span(body, a + unit_offset, a + unit_offset + len(unit_text))
    old_quantity = entry['quantity']
    if old_quantity is None:
        return {'status': 'candidate', 'reason': 'original quantity/unit pairing unresolved'}
    if any(key in context and key in entry['identity'] and context[key] != entry['identity'][key]
           for key in ('label', 'specification', 'result_id')):
        return {'status': 'candidate', 'reason': 'selected result identity differs; review estimand/specification'}
    old_scope, new_scope = old_quantity.get('scope', {}), quantity.get('scope', {})
    if any(old_scope[key] != new_scope[key] for key in old_scope.keys() & new_scope.keys()):
        return {'status': 'candidate', 'reason': 'selected result scope differs; review estimand'}
    if (old_quantity['canonical_unit'] == quantity['canonical_unit'] and
            Decimal(old_quantity['canonical_value']) == Decimal(quantity['canonical_value']) and old_unit != quantity['unit']):
        return {'status': 'candidate', 'reason': 'equivalent explicit unit conversion; inspect display binding'}
    if old_unit == quantity['unit']:
        row['unit_display'] = unit_text
    scoped = {'manuscript': revised, 'adopted': contract.get('adopted', {}), 'numbers': [row]}
    try:
        # Equal rounded values with a different display are not economic contradictions.
        if (Decimal(quantity['value']) == Decimal(entry['formatted']) and old_unit == quantity['unit']
                and row['target']['quote'] != entry['formatted']):
            return {'status': 'candidate', 'reason': 'equivalent value; inspect registered precision/display'}
    except InvalidOperation:
        return {'status': 'candidate', 'reason': 'numeric rendering unresolved'}
    try:
        bind(scoped, root)
    except EvidenceError as exc:
        if not str(exc).startswith(('formatted statistic differs:', 'display unit differs:')):
            raise
        return {'status': 'contradiction', 'reason': str(exc), 'gate_input': scoped}
    return {'status': 'confirmed', 'reason': 'pinned result, exact selected target and unit verified'}


def _revision_dispositions(findings, decisions, author_authority):
    ledger, by_id = [], {r['finding_id']: r for r in findings}
    handled = set()
    for decision in decisions:
        fid = decision.get('finding_id')
        require(fid in by_id and fid not in handled, 'unknown or duplicate revision decision')
        handled.add(fid)
        action = decision.get('decision')
        require(action in ('preserve', 'supplement', 'correct', 'question'), 'invalid revision disposition')
        reason = text(decision.get('reason'), 'revision decision reason')
        item = by_id[fid]
        available = [m.get('evidence', m) for m in item['matches']]
        accepted = []
        for ref in decision.get('source_refs', []):
            matches = [a for a in available if all(ref.get(k) == a.get(k) for k in ('source_id', 'version', 'quote_sha256'))
                       and ('locator' not in ref or ref['locator'] == a['locator'])]
            unique = {state.content_hash(a): a for a in matches}
            matches = list(unique.values())
            require(len(matches) == 1, 'decision source selection must pin one verified excerpt')
            accepted.append(matches[0])
        authority = decision.get('authority')
        authorized = bool(author_authority and authority == author_authority)
        require(action not in ('supplement', 'correct') or accepted and authorized,
                'supplement/correct requires exact evidence and author authority; otherwise record question')
        ledger.append({'finding_id': fid, 'decision': action, 'reason': reason, 'authority': authority,
                       'status': 'author-declared' if authorized and action != 'question' else 'review-required',
                       'old': item['old'], 'new': item['new'], 'sources': accepted})
    for item in findings:
        if item['finding_id'] not in handled:
            ledger.append({'finding_id': item['finding_id'], 'decision': 'question' if item['status'] != 'confirmed' else 'preserve',
                           'status': 'review-required' if item['status'] != 'confirmed' else 'binding-verified',
                           'reason': 'source match does not establish interpretation', 'old': item['old'], 'new': item['new'],
                           'sources': [m['evidence'] for m in item['matches'] if m.get('status') == 'confirmed']})
    return ledger


def compare_revision_evidence(contract, root, revised, correspondence, *, source_metadata=None,
                              target_context=None, decisions=(), expected_manifest_sha256=None,
                              author_authority=None):
    """Read-only R4 source/result comparison projected onto R3 sentence IDs.

    contract is the existing bind/review contract for the original. Optional
    source metadata is keyed by existing source ID, with version, retrieved_at,
    origin, role, locator and exact excerpt spans. A target context keyed by a
    new sentence ID may declare label/specification/result_id/certainty/names
    and a selected existing numeric binding_id (one quantity in that sentence).
    Neither lexical matches nor host assertions approve factual edits.
    """
    root = Path(root).resolve(strict=True)
    cache = {}
    original_contract = contract
    contract, selected = literature_bindings(contract, root)
    old_ref = contract['manuscript']
    bodies = [utf8(file_bytes(root, r, 'revision manuscript', cache=cache), 'revision manuscript')
              for r in (old_ref, revised)]
    pairs = _revision_units(correspondence, bodies)
    if isinstance(correspondence, dict) and 'inputs' in correspondence:
        require(correspondence['inputs'] == {'old': old_ref['sha256'], 'new': revised['sha256']},
                'revision correspondence refers to another manuscript version')
    sources, values, names, mismatch = _revision_materials(contract, root, bodies, source_metadata, selected, cache)
    registered = _revision_registered(contract, root, bodies[0], cache)
    claims = contract.get('claims', [])
    original_review = review(original_contract, root, claim_ids=[c['id'] for c in claims]) if claims else None
    nonnumeric = []
    for kind in ('models', 'mappings'):
        for row in contract.get(kind, []):
            # Keep the existing owner for nonnumeric selected records as well.
            bind({'manuscript': old_ref, 'adopted': contract.get('adopted', {}), 'sources': contract.get('sources', {}),
                  kind: [row]}, root)
            nonnumeric.append({'source_id': row['id'], 'version': row['result']['sha256'],
                               'origin': 'adopted-result', 'role': kind,
                               'result': copy.deepcopy(row['result']), 'code': copy.deepcopy(row.get('code')),
                               'locator': {'kind': 'json-key', 'value': row['result'].get('residual_key') or
                                           (row['result'].get('quantity') or {}).get('key')}})
    manifest = {'sources': sources, 'result_references': [entry['evidence'] for entry in registered.values()] + nonnumeric,
                'corpus': copy.deepcopy(contract.get('corpus'))}
    fingerprint = state.content_hash(manifest)
    require(expected_manifest_sha256 is None or expected_manifest_sha256 == fingerprint,
            'revision source set/version changed; start a separate comparison')
    target_context = obj(target_context or {}, 'revision target context')
    require(set(target_context) <= {u['sentence_id'] for p in pairs for u in p['new']}, 'unknown revision sentence context')
    findings, new_claims, used, gates, registered_used = [], [], set(), [], set()
    unresolved = [{'priority': 1, 'origin': 'editor-unknown', 'source_id': row['source_id'],
                   'question': 'Is this closely matching body an independent evidence source or another manuscript version?'}
                  for row in mismatch]
    for pair in pairs:
        for unit in pair['new']:
            if unit['kind'] == 'heading':
                continue
            context = obj(target_context.get(unit['sentence_id'], {}), 'revision target context')
            certainty = _revision_certainty(unit['quote'])
            if context.get('certainty'):
                require(context['certainty'] in _REVISION_CERTAINTY, 'unknown target certainty')
            old_units = pair['old']
            origin = ('original-hold' if any(re.search(r'未定|未確認|未推定|pending|unknown', u['quote'], re.I)
                                            for u in old_units) else 'editor-unknown')
            claim_ids = set(unit['ids'] + unit['claim_ids'])
            for claim in claims:
                if claim['id'] in claim_ids:
                    new_claims.append({'id': claim['id'], 'target': {key: unit[key] for key in ('start', 'end', 'quote')}})
            quantities = list(_revision_quantities(unit['quote']))
            binding_id = context.get('binding_id')
            if binding_id is not None:
                require(binding_id in registered and len(quantities) == 1, 'selected existing binding needs one exact quantity')
                binding = registered[binding_id]['binding']
                require(any(old['start'] <= binding['target']['start'] and binding['target']['end'] <= old['end']
                            for old in old_units) or any(c['id'] in claim_ids and binding_id in c.get('bindings', [])
                            and any(old['start'] <= c['target']['start'] and c['target']['end'] <= old['end'] for old in old_units)
                            for c in claims),
                        'selected numeric binding is not aligned with original sentence/claim')
            def finding(kind, **fields):
                row = {'finding_id': 'e' + str(len(findings)+1), 'kind': kind, 'old': old_units,
                       'new': unit, 'certainty': certainty, 'declared_certainty': context.get('certainty'),
                       'status': 'candidate', **fields}
                findings.append(row)
                return row
            for quantity in quantities:
                matches = []
                for index, value in enumerate(values):
                    match = _revision_match_value(quantity, value, context, certainty, unit['quote'])
                    if match is not None:
                        matches.append(match)
                        # Count a compatible occurrence separately from a contradiction;
                        # unknown identity fields remain explicitly unresolved in matches.
                        if match['match'] == 'value-unit' and not any('differs' in d or 'not-stated' in d for d in match['differences']):
                            used.add(index)
                check = {'status': 'candidate' if matches else 'unmatched'}
                if binding_id is not None:
                    entry = registered[binding_id]
                    check = _revision_binding_check(entry, quantity, unit, bodies[1], contract, revised, root, context)
                    matches.append({'evidence': entry['evidence'], 'status': check['status'],
                                    'reason': check.get('reason'), 'binding_id': binding_id})
                    if check['status'] == 'contradiction':
                        gates.append(check['gate_input'])
                    elif check['status'] == 'confirmed':
                        registered_used.add(binding_id)
                else:
                    from decimal import Decimal
                    for key, entry in registered.items():
                        other = entry['quantity']
                        if other and quantity['kind'] == 'number' and (
                                Decimal(quantity['value']) == Decimal(other['value']) or
                                (quantity['canonical_unit'] == other['canonical_unit'] and
                                 Decimal(quantity['canonical_value']) == Decimal(other['canonical_value']))):
                            matches.append({'evidence': entry['evidence'], 'status': 'candidate', 'binding_id': key,
                                            'reason': 'numeric match only; select registered binding and check identity'})
                    if matches:
                        check['status'] = 'candidate'
                target = _revision_span(bodies[1], unit['start'] + quantity['raw_start'], unit['start'] + quantity['raw_end'])
                row = finding('quantity', quantity=quantity, target=target, matches=matches, **check)
                if row['status'] != 'confirmed':
                    unresolved.append({'finding_id': row['finding_id'], 'priority': 1 if binding_id or claim_ids else 2,
                        'origin': origin, 'question': 'Which registered estimand, unit, specification and source location support this value?'})
            declared = context.get('names', [])
            require(isinstance(declared, list) and all(isinstance(n, str) and n in unit['quote'] for n in declared),
                    'target names must occur in the revised sentence')
            general = context.get('general_terms', [])
            require(isinstance(general, list) and all(isinstance(n, str) and n in unit['quote'] for n in general),
                    'general terms must occur in the revised sentence')
            for name in _revision_names(unit['quote'], declared + general):
                matches = [n['evidence'] for n in names if _revision_normalized(n['name']) == _revision_normalized(name)]
                preserved = any(name in old['quote'] for old in old_units)
                row = finding('name', name=name, matches=matches, in_original=preserved,
                              classification='general-term' if name in general else 'name-or-variable',
                              status='candidate' if matches or preserved or name in general else 'unmatched')
                if not matches and not preserved and name not in general:
                    unresolved.append({'finding_id': row['finding_id'], 'priority': 2, 'origin': origin,
                                       'question': 'Which original source identifies this name or variable?'})
            for match in _REVISION_VAGUE.finditer(unit['quote']):
                links = [v['evidence'] for v in values if context.get('label') and
                         context['label'] == v['evidence'].get('label')]
                row = finding('unspecified-magnitude-or-mechanism', term=match[0], matches=links)
                unresolved.append({'finding_id': row['finding_id'], 'priority': 1, 'origin': origin,
                    'question': 'State the outcome, actor, comparison, value, precision and conditions, or retain the author’s qualification.'})
    coverage = claim_coverage(bodies[1], new_claims) if bodies[1] else {
        'candidates': [], 'unregistered': [], 'semantic_completeness': 'owner-judgment-required'}
    for row in coverage['unregistered']:
        unresolved.append({'priority': 2, 'origin': 'editor-unknown', 'target': row['target'],
                           'question': 'Which existing claim and evidence IDs cover this passage?'})
    unused = [v for i, v in enumerate(values) if i not in used]
    unused.extend({'evidence': entry['evidence'], 'quantity': entry['quantity'], 'required': True,
                   'status': 'unverified-registered-binding'} for key, entry in registered.items() if key not in registered_used)
    return {'format_version': 1, 'execution_status': 'ok', 'visibility': 'private',
            'source_manifest': manifest, 'source_manifest_sha256': fingerprint,
            'manuscripts': {'old': copy.deepcopy(old_ref), 'new': copy.deepcopy(revised)},
            'role_mismatches': mismatch, 'findings': findings, 'unused': unused,
            'unresolved': sorted(unresolved, key=lambda r: r['priority']),
            'decisions': _revision_dispositions(findings, decisions, author_authority),
            'claim_coverage': coverage, 'original_review': original_review, 'gate_inputs': gates,
            'semantic_status': 'owner-judgment-required'}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in {'artifacts', 'gallery'}:
        import research_artifacts
        return (research_artifacts.gallery_main if argv[0] == 'gallery' else research_artifacts.main)(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('bind', 'review'):
        command = commands.add_parser(name)
        command.add_argument('contract')
        command.add_argument('--root', required=True)
        command.add_argument('--output', required=True)
        if name == 'review':
            command.add_argument('--host')
            command.add_argument('--rules')
            command.add_argument('--request')
            command.add_argument('--writing-mode', choices=('compose', 'revise', 'translate'), default='compose')
            command.add_argument('--execution-kind', choices=paragraph.EXECUTION_KINDS,
                                 default='single-agent-sequential')
            command.add_argument('--author-id')
            command.add_argument('--response-output')
    args = parser.parse_args(argv)
    try:
        root = Path(args.root).resolve(strict=True)
        contract_path = Path(args.contract)
        if contract_path.is_absolute():
            contract_path = contract_path.relative_to(root)
        contract_path = state.relative(root, contract_path.as_posix())
        raw = (root / contract_path).read_bytes()
        contract = read_json(raw, 'contract')
        writing, writing_inputs = None, []
        if args.command == 'review':
            require(bool(args.host) == bool(args.rules) == bool(args.request),
                    'response writing requires --host, --rules and --request together')
            if args.host:
                for value in (args.host, args.rules):
                    selected = Path(value)
                    if selected.is_absolute():
                        selected = selected.relative_to(root)
                    writing_inputs.append(state.relative(root, selected.as_posix()))
                host, observe = paragraph.load_host_adapter(root / writing_inputs[0])
                writing = {'host': host, 'observe': observe,
                           'rules': read_json((root / writing_inputs[1]).read_bytes(), 'writing rules'),
                           'request': args.request, 'mode': args.writing_mode,
                           'execution_kind': args.execution_kind, 'author_id': args.author_id}
        output = Path(args.output)
        if output.is_absolute():
            output = output.relative_to(root)
        output = state.relative(root, output.as_posix(), exists=False)
        result = bind(contract, root) if args.command == 'bind' else review(contract, root, writing=writing)
        refs = [contract_path, contract.get('manuscript', {}).get('path'), *writing_inputs]
        refs += [x.get('path') for x in contract.get('sources', {}).values()]
        refs += [x.get('result', {}).get('path') for x in contract.get('numbers', [])]
        refs += [x.get(k, {}).get('path') for x in contract.get('models', []) for k in ('result', 'code')]
        refs += [x.get(k, {}).get('path') for x in contract.get('mappings', []) for k in ('result', 'code')]
        refs += [x.get('origin', {}).get('specification', {}).get('path') for x in contract.get('mappings', [])]
        refs += [(contract.get('corpus') or {}).get('path')]
        review_settings = contract.get('review', {})
        refs += [(review_settings.get(key) or {}).get('path')
                 for key in ('previous', 'response_after', 'author_response')]
        for finding in result.get('review', {}).get('findings', []):
            refs += [ref.get('path') for ref in finding.get('references', [])]
            origin = finding.get('origin', {})
            refs += [(origin.get(key) or {}).get('path') for key in ('manuscript', 'comment')]
            refs.append((finding.get('comment') or {}).get('path'))
        actual_sources = result['bindings'].get('sources', {}) if args.command == 'bind' else result['source_context']
        refs += [source['path'] for source in actual_sources.values()]
        protected = {state.relative(root, ref) for ref in refs if isinstance(ref, str) and ref}
        require(output not in protected,
                'output cannot overwrite a binding input')
        result['contract'] = {'path': contract_path, 'sha256': paragraph.sha(raw)}
        response_output = getattr(args, 'response_output', None)
        if response_output:
            require('response_draft' in result, '--response-output requires response_draft')
            destination = Path(response_output)
            if destination.is_absolute():
                destination = destination.relative_to(root)
            response_output = state.relative(root, destination.as_posix(), exists=False)
            require(response_output not in protected | {output},
                    'response output cannot overwrite a binding input or review output')
            destination = root / response_output
            response_text = result['response_draft']['text']
            fd, temporary = tempfile.mkstemp(prefix='.' + destination.name + '-', dir=destination.parent)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                    stream.write(response_text)
                    stream.flush()
                    os.fsync(stream.fileno())
                state.gate.replace_path(temporary, destination)
                state.gate.sync_directory(destination.parent)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
            result['response_draft']['output'] = {'path': response_output, 'sha256': paragraph.sha(response_text)}
        state.save(root / output, result)
        return 0
    except (EvidenceError, paragraph.ParagraphError, ValueError, TypeError, OSError, KeyError) as exc:
        print('research_evidence: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
