#!/usr/bin/env python3
"""Execute versioned paragraph contracts through observed host operations.

The host supplies generation, semantic review and its original event records.
This module verifies their bindings and maintains the paragraph dependency state.
Completion follows the current manuscript, source bindings and actual requested operation responses.
"""
from __future__ import annotations

import argparse
import base64
import copy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from contextlib import contextmanager
from functools import lru_cache
import zlib

SCHEMA_VERSION = 1
WRITING_BUNDLE_VERSION = 1
WRITING_REUSE = ('review-only', 'cited-reference')
OPERATIONS = tuple('econ-writing:' + mode for mode in ('compose', 'revise', 'translate', 'explain', 'convert'))
STATES = ('specified', 'source-ready', 'assigned', 'drafted', 'locally-reviewed', 'integrated', 'globally-reviewed')
EXECUTION_KINDS = ('independent-subagent', 'single-agent-sequential')
LOCAL_CHECKS = ('mandatory-content', 'evidence-correspondence', 'required-reasoning',
                'sentence-coherence', 'central-proposition', 'scope', 'terminology', 'prose-compliance')
INTEGRATION_CHECKS = ('logical-order', 'no-duplication', 'connections', 'terminology',
                      'claim-evidence-placement', 'argument-completeness', 'purpose', 'content-preservation')
GLOBAL_CHECKS = INTEGRATION_CHECKS + ('question-answer', 'introduction-body', 'reverse-outline')
# Japanese text places quantities directly after ordinary words.  ASCII
# identifier prefixes still distinguish variable names from displayed numbers.
QUANTITY = re.compile(r'(?<![A-Za-z0-9_])[-+−]?\d+(?:[,.]\d+)*(?:[eE][-+]?\d+)?')
MAX_EXPANDED_PACKET_BYTES = 256 * 1024 * 1024


class ParagraphError(ValueError):
    """An execution record or contract fails the named requirement."""


def require(condition, message):
    if not condition:
        raise ParagraphError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def sha(value):
    return hashlib.sha256(value.encode('utf-8') if isinstance(value, str) else value).hexdigest()


def content_hash(value):
    return sha(canonical(value))


def compact_packet(packet):
    """Deduplicate exact host records without changing their original contents."""
    require(isinstance(packet, dict) and 'execution_blobs' not in packet, 'packet is already compact or invalid')
    require(packet.get('packet_sha256') == content_hash({k: v for k, v in packet.items() if k != 'packet_sha256'}),
            'paragraph packet checksum differs')
    blobs = {}
    def pack(value):
        if isinstance(value, dict):
            is_record = {'worker_id', 'event_id', 'input_sha256', 'return_text'} <= set(value)
            is_task = {'operation', 'payload', 'instruction_context', 'input_sha256'} <= set(value)
            if is_record or is_task:
                raw = canonical(value)
                digest = sha(raw)
                if digest not in blobs:
                    blobs[digest] = {'encoding': 'zlib+base64', 'uncompressed_bytes': len(raw),
                                     'data': base64.b64encode(zlib.compress(raw)).decode('ascii')}
                return {'$paragraph_blob': digest}
            return {key: pack(item) for key, item in value.items()}
        if isinstance(value, list):
            return [pack(item) for item in value]
        return value
    result = pack({k: v for k, v in packet.items() if k != 'packet_sha256'})
    result['execution_blobs'] = blobs
    result['packet_encoding'] = 'observed-record-blobs-v1'
    result['packet_sha256'] = content_hash(result)
    return result


def unpack_packet(packet):
    """Restore original host records using bounded decompression and exact hashes."""
    require(isinstance(packet, dict) and packet.get('packet_sha256') == content_hash({k: v for k, v in packet.items() if k != 'packet_sha256'}),
            'paragraph packet checksum differs')
    if 'execution_blobs' not in packet:
        return copy.deepcopy(packet)
    require(packet.get('packet_encoding') == 'observed-record-blobs-v1', 'packet encoding differs')
    blobs = packet['execution_blobs']
    require(isinstance(blobs, dict) and len(blobs) <= 4096, 'execution blob catalog differs')
    decoded, used, total = {}, set(), 0
    for digest, blob in blobs.items():
        require(isinstance(blob, dict) and blob.get('encoding') == 'zlib+base64', 'execution blob encoding differs')
        size = blob.get('uncompressed_bytes')
        require(type(size) is int and 0 < size <= MAX_EXPANDED_PACKET_BYTES, 'execution blob size differs')
        total += size
        require(total <= MAX_EXPANDED_PACKET_BYTES, 'expanded execution packet exceeds byte budget')
        try:
            compressed = base64.b64decode(blob['data'], validate=True)
            stream = zlib.decompressobj()
            raw = stream.decompress(compressed, size + 1)
            require(stream.eof and not stream.unconsumed_tail and not stream.unused_data and len(raw) == size,
                    'execution blob expansion size differs')
            require(sha(raw) == digest, 'execution blob original hash differs')
            decoded[digest] = json.loads(raw)
        except (ValueError, TypeError, zlib.error) as exc:
            raise ParagraphError('execution blob cannot restore its original JSON') from exc
    expanded_total = 0
    def expand(value):
        nonlocal expanded_total
        if isinstance(value, dict):
            if set(value) == {'$paragraph_blob'}:
                digest = value['$paragraph_blob']
                require(digest in decoded, 'execution blob reference is absent')
                used.add(digest)
                expanded_total += blobs[digest]['uncompressed_bytes']
                require(expanded_total <= MAX_EXPANDED_PACKET_BYTES, 'expanded execution references exceed byte budget')
                return copy.deepcopy(decoded[digest])
            return {key: expand(item) for key, item in value.items()}
        if isinstance(value, list):
            return [expand(item) for item in value]
        return copy.deepcopy(value)
    result = expand({k: v for k, v in packet.items() if k not in ('execution_blobs', 'packet_encoding', 'packet_sha256')})
    require(used == set(blobs), 'execution blob catalog contains unused records')
    result['packet_sha256'] = content_hash(result)
    return result


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _fields(value, names, context):
    require(isinstance(value, dict), context + ' must be an object')
    require(set(names) <= set(value), context + ' missing fields: ' + ', '.join(sorted(set(names) - set(value))))


def _texts(value, names, context):
    _fields(value, names, context)
    for key in names:
        require(_text(value[key]), context + '.' + key + ' must contain text')


def _span(value, text, context):
    _fields(value, ('start', 'end', 'quote'), context)
    a, b = value['start'], value['end']
    require(type(a) is int and type(b) is int and 0 <= a < b <= len(text), context + ' invalid character span')
    require(value['quote'] == text[a:b], context + ' quote differs from original bytes')
    return text[a:b]


def normalize_sources(sources, *, research_results=None):
    require(isinstance(sources, dict), 'sources must be a mapping')
    result = copy.deepcopy(sources)
    if research_results is not None:
        from research_artifacts import composition_context
        require(isinstance(research_results, dict), 'research result selection must be an object')
        context = composition_context(**research_results)
        for sid, source in context['sources'].items():
            require(sid not in result or result[sid] == source,
                    'selected research source differs from the supplied source: ' + sid)
            result[sid] = source
    require(result, 'sources must be a nonempty mapping')
    for key, source in result.items():
        require(_text(key), 'source id must contain text')
        _texts(source, ('text',), 'source ' + key)
        digest = sha(source['text'])
        require(source.get('sha256', digest) == digest, 'source hash differs: ' + key)
        source['sha256'] = digest
    return result


def validate_rules(rules):
    _fields(rules, ('policy_id', 'texts', 'dictionary', 'profile'), 'rules')
    require(_text(rules['policy_id']), 'policy id missing')
    _texts(rules['texts'], ('CORE', 'PROSE', 'econ-writing', 'prose-guide'), 'rule bodies')
    dictionary = rules['dictionary']
    require(isinstance(dictionary, dict) and isinstance(dictionary.get('rules'), list), 'dictionary missing')
    ids = [row.get('id') for row in dictionary['rules']]
    require(ids and len(ids) == len(set(ids)), 'dictionary rules must be nonempty and distinct')
    require(isinstance(rules['profile'], (dict, str)) and bool(rules['profile']), 'writing profile missing')
    return content_hash(rules)


def instruction_packet(request, rules, *, paragraph_id=None, event='task-start', unmet=()):
    validate_rules(rules)
    text = _argument_io().policy.primary_instruction('')
    return {
        'event': event, 'text': text,
        'short_text': text,
        'original_request': request, 'request_sha256': sha(request), 'policy_id': rules['policy_id'],
        'rules_sha256': content_hash(rules), 'paragraph_id': paragraph_id,
        'unmet': list(unmet), 'next_action': 'Complete the requested text with its source bindings and integrated substantive review.',
        'rule_texts': copy.deepcopy(rules['texts']), 'dictionary': copy.deepcopy(rules['dictionary']),
        'profile': copy.deepcopy(rules['profile']),
    }


def _task(operation, payload, instructions):
    task = {'operation': operation, 'payload': copy.deepcopy(payload), 'instruction_context': copy.deepcopy(instructions)}
    task['input_sha256'] = content_hash(task)
    return task


def observed_return(task, returned, observe, *, execution_kind, author_id=None):
    """Compare exact responses with the caller's host-owned event lookup."""
    require(execution_kind in EXECUTION_KINDS, 'invalid execution kind')
    require(task.get('input_sha256') == content_hash({k: v for k, v in task.items() if k != 'input_sha256'}),
            'host assignment checksum differs')
    require(callable(observe), 'host event observer is required')
    _texts(returned, ('worker_id', 'event_id', 'input_sha256', 'return_text'), 'host return')
    require(returned['input_sha256'] == task['input_sha256'], 'return belongs to another assignment')
    original = returned['return_text']
    event = observe(returned['event_id'])
    _fields(event, ('worker_id', 'input_sha256', 'return_sha256', 'status', 'execution_kind'), 'host observation')
    require(event['status'] == 'completed', 'host response has no completed event')
    require(event['worker_id'] == returned['worker_id'] and event['input_sha256'] == task['input_sha256'], 'host actor or assignment differs')
    require(event['return_sha256'] == sha(original), 'host original response differs')
    require(event['execution_kind'] == execution_kind, 'execution kind differs from host event')
    if execution_kind == 'independent-subagent':
        _texts(returned, ('launch_ref',), 'subagent return')
        require(event.get('launch_ref') == returned['launch_ref'], 'launch reference differs from host event')
        launch = observe(returned['launch_ref'])
        require(isinstance(launch, dict) and launch.get('worker_id') == returned['worker_id'], 'subagent launch actor differs')
        require(launch.get('input_sha256') == task['input_sha256'], 'subagent launch assignment differs')
        require(launch.get('status') in ('running', 'completed') and launch.get('execution_kind') == execution_kind, 'subagent launch not observed')
        require(author_id is None or returned['worker_id'] != author_id, 'author cannot be recorded as an independent subagent')
    else:
        _texts(returned, ('turn_ref',), 'sequential return')
        require(event.get('turn_ref') == returned['turn_ref'], 'sequential turn reference differs')
    try:
        value = json.loads(original)
    except (ValueError, TypeError) as exc:
        raise ParagraphError('host return must contain an original JSON object') from exc
    require(isinstance(value, dict), 'host response must contain an object')
    record = {key: copy.deepcopy(returned[key]) for key in returned}
    record.update({'return_sha256': sha(original), 'execution_kind': execution_kind,
                   'host_observation': copy.deepcopy(event), 'input': copy.deepcopy(task)})
    if execution_kind == 'independent-subagent':
        record['launch_observation'] = copy.deepcopy(launch)
    return value, record


def invoke_host(host, task, observe, *, execution_kind='single-agent-sequential', author_id=None):
    require(callable(host), 'host executor must be callable')
    return observed_return(task, host(copy.deepcopy(task)), observe, execution_kind=execution_kind, author_id=author_id)


@lru_cache(maxsize=1)
def _argument_io():
    parent = Path(__file__).resolve().parent
    file = next((parent / name for name in ('argument.py', 'ARGUMENT.py') if (parent / name).is_file()), None)
    require(file is not None, 'argument engine missing')
    spec = importlib.util.spec_from_file_location('paragraph_argument_engine', file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _ArgumentHost:
    """Adapt a paragraph callback to the same observed argument host protocol."""

    def __init__(self, host, observe, execution_kind, author_id=None):
        self.host, self.observe = host, observe
        self.execution_kind, self.author_id = execution_kind, author_id

    def __call__(self, task):
        _, record = invoke_host(self.host, task, self.observe, execution_kind=self.execution_kind,
                                author_id=self.author_id)
        return record


def _record_parts(record):
    task = record.get('task', record.get('input'))
    event = record.get('observation', record.get('host_observation'))
    require(isinstance(task, dict) and isinstance(event, dict), 'execution task or observation missing')
    require('task' not in record or 'input' not in record or record['task'] == record['input'], 'execution task aliases differ')
    require('observation' not in record or 'host_observation' not in record or record['observation'] == record['host_observation'],
            'execution observation aliases differ')
    require(task.get('input_sha256') == content_hash({k: v for k, v in task.items() if k != 'input_sha256'}),
            'execution task checksum differs')
    return task, event


def _record_observer(record):
    _, event = _record_parts(record)
    events = {record['event_id']: event}
    if record.get('execution_kind') == 'independent-subagent':
        events[record['launch_ref']] = record.get('launch_observation')
    return lambda event_id: copy.deepcopy(events.get(event_id))


def validate_execution_record(record, *, execution_kind=None, author_id=None, observe=None):
    """Recheck original execution bytes; an observer also verifies live host records."""
    task, _ = _record_parts(record)
    require(record.get('return_sha256') == sha(record.get('return_text', '')), 'execution original response hash differs')
    kind = execution_kind or record.get('execution_kind')
    value, _ = observed_return(task, record, observe or _record_observer(record),
                               execution_kind=kind, author_id=author_id)
    return value


class _RecordedArgumentHost:
    """Replay one original for validation; this performs no new semantic work."""

    def __init__(self, record, execution_kind, author_id=None, observe=None):
        validate_execution_record(record, execution_kind=execution_kind, author_id=author_id, observe=observe)
        self.record = record
        self.observe = observe or _record_observer(record)

    def __call__(self, task):
        original_task, _ = _record_parts(self.record)
        require(task == original_task, 'argument execution input differs from current adopted content')
        return copy.deepcopy(self.record)


BRIEF_FIELDS = ('audience_context', 'credited_author', 'authorized_voice', 'experience_source_ids',
                'writer_id', 'scope_items', 'evidence_constraints', 'outlet_constraints', 'private_notes',
                'requirements', 'send_authority')
AUDIENCE_FIELDS = ('venue', 'channels', 'audience_range', 'knowledge_baseline',
                   'author_role', 'recipient_role', 'relationship')
METADATA_FIELDS = ('title', 'jel', 'keywords', 'authors', 'acknowledgments', 'preregistration',
                   'disclosure', 'deadline', 'visibility')


def _unique_texts(values, context):
    require(isinstance(values, list) and all(_text(v) for v in values) and
            len(set(values)) == len(values), context + ' must contain distinct text values')
    return set(values)


def _rows_by_id(rows, key, context):
    require(isinstance(rows, list), context + ' must be a list')
    result = {}
    for row in rows:
        _texts(row, (key,), context)
        require(row[key] not in result, context + ' duplicate ID: ' + row[key])
        result[row[key]] = row
    return result


def _versioned(value, revision, *, summary=None, reason=None):
    require(type(revision) is int and revision > 0, 'revision must be a positive integer')
    if revision > 1:
        require(_text(summary) and _text(reason) and '\n' not in summary, 'revised version requires summary and reason')
    record = {'revision': revision, 'value': copy.deepcopy(value),
              'version_summary': summary, 'reason': reason}
    record['sha256'] = content_hash(record)
    return record


def _verify_version(record):
    _fields(record, ('revision', 'value', 'version_summary', 'reason', 'sha256'), 'version')
    require(record == _versioned(record['value'], record['revision'],
                                summary=record['version_summary'], reason=record['reason']), 'version hash differs')
    return record['value']


def validate_brief(brief, sources=None):
    """Validate the optional writing contract without changing legacy briefs."""
    _texts(brief, ('original_request', 'authority', 'purpose', 'reader'), 'writing brief')
    audience = brief.get('audience_context', {})
    require(isinstance(audience, dict) and set(audience) <= set(AUDIENCE_FIELDS), 'invalid audience context axis')
    for axis, row in audience.items():
        _fields(row, ('value', 'provenance', 'source_ref'), 'audience ' + axis)
        require(row['provenance'] in ('explicit', 'inferred', 'unknown'), 'invalid audience provenance')
        if row['provenance'] == 'unknown':
            require(row['value'] is None and row['source_ref'] is None, 'unknown audience must remain unset')
        else:
            require(_text(row['value']) or (isinstance(row['value'], list) and bool(_unique_texts(row['value'], axis))),
                    'audience value missing')
            require(_text(row['source_ref']), 'audience requires explicit or inferred source reference')
    for key in ('credited_author', 'authorized_voice', 'writer_id', 'send_authority'):
        if key in brief:
            require(_text(brief[key]), 'invalid ' + key)
    experiences = _unique_texts(brief.get('experience_source_ids', []), 'experience sources')
    if sources is not None:
        require(experiences <= set(sources), 'author experience source not admitted')
    for key in ('evidence_constraints', 'outlet_constraints', 'private_notes'):
        if key in brief:
            _unique_texts(brief[key], key)
    scopes = _rows_by_id(brief.get('scope_items', []), 'scope_id', 'scope items')
    for row in scopes.values():
        _texts(row, ('estimand', 'population', 'period'), 'scope item')
        _fields(row, ('non_scope', 'explanation_needed'), 'scope item')
        exclusions = _unique_texts(row['non_scope'], 'non-scope')
        require(type(row['explanation_needed']) is bool, 'scope explanation_needed must be boolean')
        require(not exclusions.intersection((row['estimand'], row['population'], row['period'])),
                'scope includes its own exclusion')
        if row['explanation_needed']:
            require(exclusions and _text(row.get('explanation_reason')), 'scope boundary needs a reader-facing reason')
    requirements = _rows_by_id(brief.get('requirements', []), 'item_id', 'requirements')
    for row in requirements.values():
        _texts(row, ('text', 'kind', 'provenance', 'reader_gain'), 'requirement')
        require(row['kind'] in ('content', 'noncontent'), 'invalid requirement kind')
        require(row['provenance'] in ('user', 'source', 'inferred', 'unknown'), 'invalid requirement provenance')
        require('source_ref' in row, 'requirement source_ref missing')
        if row['provenance'] == 'unknown':
            require(row['source_ref'] is None, 'unknown requirement cannot assert a source')
        else:
            require(_text(row['source_ref']), 'requirement source reference missing')
        if row['provenance'] == 'source' and sources is not None:
            require(row['source_ref'] in sources, 'requirement source not admitted')
        require(_unique_texts(row.get('scope_ids', []), 'requirement scope IDs') <= set(scopes),
                'requirement references absent scope')
    return content_hash(brief)


def seal_requirements(brief, sources=None, *, revision=1, summary=None, reason=None):
    validate_brief(brief, sources)
    return _versioned(brief, revision, summary=summary, reason=reason)


def audience_binding(requirements):
    brief = _verify_version(requirements)
    context = brief.get('audience_context', {})
    return {'audience_id': content_hash([brief['original_request'], brief.get('credited_author')]),
            'revision': requirements['revision'], 'sha256': content_hash(context)}


def audience_review(requirements, *, explanation_reasons=(), alternatives=(), interactive=True, asked=False):
    """Use audience evidence to limit edits; return one consolidated question only if operations differ."""
    brief = _verify_version(requirements)
    audience = brief.get('audience_context', {})
    knowledge = audience.get('knowledge_baseline', {'provenance': 'unknown'})
    explicit = knowledge['provenance'] == 'explicit'
    choices = list(alternatives)
    for choice in choices:
        _texts(choice, ('label',), 'audience alternative')
        _unique_texts(choice.get('operations', []), 'audience operations')
    differs = len({tuple(sorted(c.get('operations', []))) for c in choices}) > 1
    return {**audience_binding(requirements), 'audience_context': copy.deepcopy(audience),
            'credited_author': brief.get('credited_author'), 'authorized_voice': brief.get('authorized_voice'),
            'writer_id': brief.get('writer_id'), 'experience_source_ids': brief.get('experience_source_ids', []),
            'send_authority': brief.get('send_authority'),
            'allow_source_explanation': explicit, 'allow_explanation_split': explicit,
            'explanation_reasons': list(explanation_reasons),
            'question': choices if differs and interactive and not asked and not explicit else [],
            'preserve': ['estimand', 'population', 'evidence', 'certainty', 'technical_terms', 'authorized_voice'],
            'beginner_order': ['definition', 'budget_constraint', 'choice', 'equilibrium']}


def requirement_coverage(blueprint):
    """Diagnose both directions of coverage; noncontent belongs to outlet checks."""
    record = blueprint.get('requirements')
    if record is None:
        return {'missing_content_requirements': [], 'orphan_paragraphs': [], 'scope_conflicts': [],
                'unknown_requirement_ids': [], 'requirement_paragraph_ids': {}, 'noncontent_requirements': []}
    brief = _verify_version(record)
    rows = _rows_by_id(brief.get('requirements', []), 'item_id', 'requirements')
    scopes = _rows_by_id(brief.get('scope_items', []), 'scope_id', 'scope items')
    content = {rid for rid, row in rows.items() if row['kind'] == 'content'}
    reverse = {rid: [] for rid in rows}
    orphan, unknown, conflicts = [], [], []
    paragraphs = {row['paragraph_id']: row for row in blueprint['paragraphs']}
    for pid, para in paragraphs.items():
        ids = _unique_texts(para.get('requirement_ids', []), 'paragraph requirement IDs')
        if 'requirements' in brief and not ids & content:
            orphan.append(pid)
        unknown.extend(sorted(ids - set(rows)))
        for rid in ids & set(rows):
            reverse[rid].append(pid)
        scope_ids = _unique_texts(para.get('scope_ids', []), 'paragraph scope IDs')
        required_scopes = {sid for rid in ids & set(rows) for sid in rows[rid].get('scope_ids', [])}
        if not required_scopes <= scope_ids <= set(scopes):
            conflicts.append(pid + ': scope binding differs')
        scope = para['scope']
        if isinstance(scope, dict):
            included = scope.get('included', [])
            included = [included] if isinstance(included, str) else included
            if any(term in included for sid in scope_ids & set(scopes) for term in scopes[sid]['non_scope']):
                conflicts.append(pid + ': includes a non-scope population or estimand')
        _unique_texts(para.get('audience_fields', list(AUDIENCE_FIELDS)), 'paragraph audience fields')
        require(set(para.get('audience_fields', AUDIENCE_FIELDS)) <= set(AUDIENCE_FIELDS), 'unknown audience field')
        if 'requirements' in brief:
            require(_text(para.get('predecessor_relation')), 'paragraph predecessor relation missing: ' + pid)
    notes = blueprint.get('scope_note_paragraph_ids', {})
    require(isinstance(notes, dict), 'scope note placement must map scope IDs to paragraphs')
    for sid in set(notes) - set(scopes):
        conflicts.append(sid + ': unknown scope note')
    for sid, scope in scopes.items():
        note_ids = _unique_texts(notes.get(sid, []), 'scope note paragraph IDs')
        if bool(note_ids) != scope['explanation_needed'] or not note_ids <= set(paragraphs):
            conflicts.append(sid + ': scope note placement differs')
        for pid in note_ids & set(paragraphs):
            if sid not in paragraphs[pid].get('scope_ids', []):
                conflicts.append(pid + ': scope note lacks matching scope binding')
    return {'missing_content_requirements': sorted(rid for rid in content if not reverse[rid]),
            'orphan_paragraphs': orphan, 'scope_conflicts': conflicts,
            'unknown_requirement_ids': sorted(set(unknown)), 'requirement_paragraph_ids': reverse,
            'noncontent_requirements': sorted(set(rows) - content)}


def check_outlet(requirements, *, satisfied=()):
    """Keep technical submission requirements separate from evidence and claim coverage."""
    brief = _verify_version(requirements)
    required = list(brief.get('outlet_constraints', []))
    required.extend(row['item_id'] for row in brief.get('requirements', []) if row['kind'] == 'noncontent')
    return {'unmet': [rule for rule in required if rule not in satisfied], 'constraints': required}


def manuscript_hashes(raw):
    """Only normalize BOM and line endings; preserve Unicode mathematics and whitespace."""
    require(isinstance(raw, bytes), 'manuscript must be UTF-8 bytes')
    text = raw.decode('utf-8-sig')
    normalized = text.replace('\r\n', '\n').replace('\r', '\n')
    eols = re.findall(r'\r\n|\r|\n', text)
    return {'bytes_sha256': sha(raw), 'body_sha256': sha(normalized),
            'eol_sha256': content_hash(eols), 'bom': raw.startswith(b'\xef\xbb\xbf')}


def _atomic_save(path, raw, *, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.is_symlink(), 'state path is a symlink')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.' + path.name, mode='wb', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        if exclusive:
            os.link(temporary, path)
            temporary.unlink()
        else:
            os.replace(temporary, path)
        temporary = None
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@lru_cache(maxsize=1)
def _state_io():
    spec = importlib.util.spec_from_file_location('paragraph_state_owner', Path(__file__).with_name('state.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_blueprint(blueprint, sources=None, *, current_order=True):
    _texts(blueprint, ('version', 'purpose', 'reader', 'central_question', 'central_answer', 'contribution'), 'blueprint')
    _fields(blueprint, ('schema_version', 'completion_conditions', 'argument_structure', 'sections',
                        'paragraphs', 'definitions', 'quantities', 'conditions', 'writing_rules', 'prohibited_rules'), 'blueprint')
    require(blueprint['schema_version'] == SCHEMA_VERSION, 'blueprint schema version differs')
    require(isinstance(blueprint['paragraphs'], list) and blueprint['paragraphs'], 'blueprint paragraphs missing')
    require(isinstance(blueprint['sections'], list) and blueprint['sections'], 'blueprint sections missing')
    sections, ids = set(), set()
    for section in blueprint['sections']:
        _texts(section, ('section_id', 'role', 'claim'), 'section')
        require(section['section_id'] not in sections, 'duplicate section id')
        sections.add(section['section_id'])
    for paragraph in blueprint['paragraphs']:
        _texts(paragraph, ('paragraph_id', 'section_id', 'central_proposition', 'role'), 'blueprint paragraph')
        _fields(paragraph, ('depends_on', 'source_ids', 'scope'), 'blueprint paragraph')
        pid = paragraph['paragraph_id']
        require(pid not in ids and paragraph['section_id'] in sections, 'paragraph id or section differs')
        require(isinstance(paragraph['depends_on'], list) and isinstance(paragraph['source_ids'], list), 'paragraph dependencies must be lists')
        ids.add(pid)
    graph = blueprint['argument_structure']
    checked = _argument_io().validate_argument(graph, sources)
    require(checked['valid'], 'blueprint argument is invalid: ' + '; '.join(r['message'] for r in checked['issues']))
    require(graph['central_question'] == blueprint['central_question'] and graph['central_answer'] == blueprint['central_answer'],
            'blueprint central question or answer differs from argument')
    owners = {}
    for node in graph['nodes']:
        require(node['section_id'] in sections, 'argument node section is absent from blueprint')
        for pid in node['paragraph_ids']:
            require(pid in ids and pid not in owners, 'argument paragraph ownership differs or repeats')
            owners[pid] = node
    require(set(owners) == ids, 'argument does not own every blueprint paragraph')
    for paragraph in blueprint['paragraphs']:
        node = owners[paragraph['paragraph_id']]
        require(node['claim'] == paragraph['central_proposition'] and node['section_id'] == paragraph['section_id'],
                'blueprint paragraph differs from its argument node')
    if current_order:
        _validate_storyline_order(blueprint)
    else:
        # Archived plans retain the structural contract under which they were
        # accepted. Resuming a draft uses the current order before dispatch.
        _layers({p['paragraph_id']: p['depends_on'] for p in blueprint['paragraphs']})
    if 'requirements' in blueprint:
        brief = _verify_version(blueprint['requirements'])
        validate_brief(brief, sources)
        coverage = requirement_coverage(blueprint)
        for key in ('missing_content_requirements', 'orphan_paragraphs', 'scope_conflicts', 'unknown_requirement_ids'):
            require(not coverage[key], key + ': ' + '; '.join(coverage[key]))
    return content_hash({k: v for k, v in blueprint.items() if k != 'sha256'})


def _paragraph_dependencies(blueprint):
    projected = _argument_io().paragraph_dependencies(blueprint['argument_structure'])
    return {p['paragraph_id']: list(dict.fromkeys(p['depends_on'] + projected[p['paragraph_id']]))
            for p in blueprint['paragraphs']}


def _validate_storyline_order(blueprint):
    # The adopted claim sequence governs the document, rather than the order
    # of separate headings or an independently entered dependency list.
    deps = _paragraph_dependencies(blueprint)
    _layers(deps)
    positions = {pid: index for index, pid in enumerate(deps)}
    for pid, predecessors in deps.items():
        for predecessor in predecessors:
            require(positions[predecessor] < positions[pid],
                    f'{pid} precedes its explanatory prerequisite {predecessor}')


def _layers(dependencies):
    ids = set(dependencies)
    require(all(set(values) <= ids for values in dependencies.values()), 'dependency target absent')
    pending, done, layers = set(ids), set(), []
    while pending:
        ready = [key for key in dependencies if key in pending and set(dependencies[key]) <= done]
        require(bool(ready), 'paragraph dependency cycle')
        layers.append(ready)
        done.update(ready)
        pending.difference_update(ready)
    return layers


def seal_blueprint(blueprint, sources=None):
    value = copy.deepcopy(blueprint)
    value['sha256'] = validate_blueprint(value, sources)
    return value


def validate_specification(spec, blueprint, sources=None):
    _texts(spec, ('paragraph_id', 'section_id', 'blueprint_version'), 'paragraph specification')
    require(spec['blueprint_version'] == blueprint['version'], 'specification blueprint version differs')
    bp = next((p for p in blueprint['paragraphs'] if p['paragraph_id'] == spec['paragraph_id']), None)
    require(bp is not None and bp['section_id'] == spec['section_id'], 'paragraph is absent from blueprint')
    for field, keys in {
        'role': ('purpose', 'contribution_to_global_argument'),
        'central_proposition': ('claim', 'logical_status'),
        'relationships': ('preceding_paragraph', 'inherited_information', 'following_paragraph', 'information_to_pass_forward'),
        'terminology': ('adopted_definitions', 'fixed_quantities', 'required_terms'),
        'scope': ('included', 'excluded', 'content_change_authority'),
        'writing': ('language', 'profile', 'paragraph_rules', 'prohibited_functions', 'instruction_packet', 'source_references'),
        'completion': ('mandatory_claims', 'evidence_correspondence', 'logical_coherence', 'prose_compliance'),
    }.items():
        require(field in spec, 'specification missing field: ' + field)
        _fields(spec[field], keys, field)
    if 'logical_structure' in spec:
        _fields(spec['logical_structure'], ('opening', 'development', 'mechanism', 'implication'), 'logical_structure')
    _texts(spec['role'], ('purpose', 'contribution_to_global_argument'), 'role')
    _texts(spec['central_proposition'], ('claim', 'logical_status'), 'central proposition')
    require(spec['central_proposition']['claim'] == bp['central_proposition'], 'specification central proposition differs from blueprint')
    require(isinstance(spec.get('required_content'), list) and spec['required_content'], 'required content missing')
    ids = set()
    for row in spec['required_content']:
        _texts(row, ('proposition_id', 'exact_content', 'source_id', 'evidence_type', 'required_reasoning'), 'required content')
        require(row['proposition_id'] not in ids, 'duplicate proposition in paragraph specification')
        ids.add(row['proposition_id'])
        require('source_location' in row and isinstance(row['source_location'], dict), 'exact source location missing')
        if sources is not None:
            require(row['source_id'] in sources, 'required source missing: ' + row['source_id'])
            _span(row['source_location'], sources[row['source_id']]['text'], 'required source')
    require(isinstance(spec['completion']['mandatory_claims'], list) and set(spec['completion']['mandatory_claims']) == ids,
            'mandatory claims differ from required content')
    _fields(spec, ('argument_node_id', 'parent_proposition', 'local_question', 'supporting_propositions',
                   'inference_form', 'proposition_order', 'logical_completion'), 'paragraph argument')
    require(spec['inference_form'] in ('atomic', 'deductive', 'inductive'), 'invalid paragraph inference form')
    require(_text(spec['local_question']) and _text(spec['argument_node_id']), 'paragraph argument identity missing')
    graph = blueprint['argument_structure']
    argument = _argument_io()
    node = next((n for n in graph['nodes'] if n['node_id'] == spec['argument_node_id']), None)
    require(node is not None and spec['paragraph_id'] in node['paragraph_ids'], 'specification argument ownership differs')
    expected_argument = argument.paragraph_argument(graph, spec['argument_node_id'])
    require(all(spec.get(key) == value for key, value in expected_argument.items()),
            'paragraph argument fields differ from adopted graph')
    require(isinstance(spec['proposition_order'], list) and
            len(spec['proposition_order']) == len(ids) and set(spec['proposition_order']) == ids,
            'paragraph proposition order differs from mandatory content')
    source_ids = spec['writing']['source_references']
    require(isinstance(source_ids, list) and all(_text(sid) for sid in source_ids),
            'paragraph source references must be source IDs')
    if sources is not None:
        require(set(source_ids) | set(bp['source_ids']) <= set(sources),
                'paragraph references an absent source')
    policy = argument.policy
    instruction = str(spec['writing']['instruction_packet'])
    require(policy.PRIMARY_EXPRESSION_RULE in instruction and
            any(rule in instruction for rule in (policy.PRIMARY_STYLE_RULE, policy.LEGACY_PRIMARY_JAPANESE_RULE)),
            'canonical instruction literals missing from paragraph contract')
    if 'requirements' in blueprint:
        brief = _verify_version(blueprint['requirements'])
        scopes = _rows_by_id(brief.get('scope_items', []), 'scope_id', 'scope items')
        for sid in bp.get('scope_ids', []):
            scope = scopes[sid]
            included, excluded = spec['scope']['included'], spec['scope']['excluded']
            included = [included] if isinstance(included, str) else included
            excluded = [excluded] if isinstance(excluded, str) else excluded
            require(not set(included) & set(scope['non_scope']), 'specification scope includes excluded population')
            if spec['paragraph_id'] in blueprint.get('scope_note_paragraph_ids', {}).get(sid, []):
                require(set(scope['non_scope']) <= set(excluded), 'specification omits required scope boundary')
        if 'requirement_ids' in spec:
            require(spec['requirement_ids'] == bp.get('requirement_ids', []), 'specification requirement binding differs')
        if 'scope_ids' in spec:
            require(spec['scope_ids'] == bp.get('scope_ids', []), 'specification scope binding differs')
    return content_hash(spec)


def _completed_body(sources, completed_run, paragraph_ids):
    if completed_run is None:
        require(not paragraph_ids, 'paragraph selection requires a completed run')
        return None
    context = completed_run.composition_context(paragraph_ids)
    for sid, source in context['sources'].items():
        require(sid in sources and sources[sid] == source,
                'composition source or saved-result identity differs: ' + sid)
    return context


def generate_blueprint(brief, sources, rules, host, observe, *, execution_kind='single-agent-sequential', author_id=None,
                       completed_run=None, paragraph_ids=()):
    _texts(brief, ('original_request', 'authority', 'purpose', 'reader'), 'writing brief')
    sources = normalize_sources(sources, research_results=brief.get('research_results'))
    validate_brief(brief, sources)
    contract = seal_requirements(brief, sources) if any(key in brief for key in BRIEF_FIELDS) else None
    payload = {'brief': brief, 'sources': sources,
        'design_instruction': ('Use the adopted W1–W2/G1 storyline. Select the ordered paragraph claims from the '
            'reader’s question and adopted result before assigning section headings. Identify the question raised '
            'by the preceding claim and the proposition answering it; bind explanatory prerequisites through the '
            'existing argument dependencies. Preserve saved results, conditions and quantities.')}
    if contract is not None:
        payload['requirements'] = contract
        payload['audience_review'] = audience_review(contract)
        payload['design_instruction'] += (' Bind each paragraph to its content requirement IDs, predecessor relation, '
            'scope_ids and audience_fields. Assign required scope notes to specific paragraphs. '
            'Use source-backed definitions only; preserve estimand, certainty and author voice. '
            'Do not turn outlet constraints, private notes or unverifiable facts into evidence or prose.')
    completed = _completed_body(sources, completed_run, paragraph_ids)
    if completed is not None:
        payload['completed_body'] = completed
    task = _task('writing:architect', payload, instruction_packet(brief['original_request'], rules))
    result, record = invoke_host(host, task, observe, execution_kind=execution_kind, author_id=author_id)
    require(isinstance(result.get('blueprint'), dict), 'architect did not return a blueprint')
    if completed is not None:
        for key in ('central_question', 'central_answer', 'contribution'):
            require(result['blueprint'].get(key) == completed[key], 'architecture changes the adopted ' + key)
    if contract is not None:
        require(result['blueprint'].get('requirements', contract) == contract, 'architect changed writing requirements')
        result['blueprint']['requirements'] = contract
    return {'blueprint': seal_blueprint(result['blueprint'], sources), 'execution': record, 'sources': sources}


def generate_specifications(blueprint, sources, rules, host, observe, *, request, authority,
                            execution_kind='single-agent-sequential', author_id=None,
                            completed_run=None, paragraph_ids=(), brief=None):
    sources = normalize_sources(sources, research_results=brief.get('research_results') if brief is not None else None)
    blueprint = seal_blueprint(blueprint, sources)
    payload = {'blueprint': blueprint, 'sources': sources, 'original_request': request, 'authority': authority,
        'design_instruction': ('Specify the paragraphs in the adopted claim order. In the existing relationships, '
            'explain what the earlier claim establishes, the question it raises and the '
            'next proposition and evidence; the moves inside a paragraph follow its exemplar paragraphs. Use the current adopted claims, quantities and exhibits.')}
    if 'requirements' in blueprint:
        payload['audience_review'] = audience_review(blueprint['requirements'])
        payload['design_instruction'] += (' Keep the adopted scientific scope and claims; explain necessary boundaries '
            'in scope_note_paragraph_ids. Do not use private notes or outlet constraints as evidence.')
    if brief is not None:
        validate_brief(brief, sources)
        if 'requirements' in blueprint:
            require(brief == _verify_version(blueprint['requirements']), 'specification brief differs from sealed requirements')
        require(brief.get('original_request') == request and brief.get('authority') == authority,
                'composition brief differs from the requested specification')
        payload['brief'] = copy.deepcopy(brief)
    completed = _completed_body(sources, completed_run, paragraph_ids)
    if completed is not None:
        for key in ('central_question', 'central_answer', 'contribution'):
            require(blueprint[key] == completed[key], 'specification changes the adopted ' + key)
        payload['completed_body'] = completed
    task = _task('writing:specify', payload, instruction_packet(request, rules))
    result, record = invoke_host(host, task, observe, execution_kind=execution_kind, author_id=author_id)
    specs = result.get('specifications')
    require(isinstance(specs, list), 'designer did not return specifications')
    ids = [p['paragraph_id'] for p in blueprint['paragraphs']]
    require([p.get('paragraph_id') for p in specs] == ids, 'designer specification order or coverage differs')
    for spec in specs:
        validate_specification(spec, blueprint, sources)
    return {'specifications': specs, 'execution': record, 'blueprint_sha256': blueprint['sha256'], 'sources': sources}


@lru_cache(maxsize=1)
def _local_io():
    parent = Path(__file__).resolve().parent
    file = next((parent / name for name in ('local_checks.py', 'LOCAL_CHECKS.py') if (parent / name).is_file()), None)
    require(file is not None, 'local dictionary checker missing')
    spec = importlib.util.spec_from_file_location('paragraph_local_checks', file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@lru_cache(maxsize=1)
def _sentence_io():
    spec = importlib.util.spec_from_file_location('paragraph_sentence_annotation',
                                                 Path(__file__).with_name('sentence_annotation.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def scan_paragraph(text, dictionary):
    require(dictionary.get('rules'), 'lexical dictionary rules are required')
    return _local_io().scan({'paragraph.txt': text.encode('utf-8')}, dictionary)


def _check_rows(rows, required, text, context):
    require(isinstance(rows, list), context + ' checks missing')
    ids = [row.get('check_id') for row in rows if isinstance(row, dict)]
    require(set(ids) == set(required) and len(ids) == len(required), context + ' check coverage differs')
    for row in rows:
        _texts(row, ('assessment',), context + ' check')
        require(row.get('verdict') in ('pass', 'fail'), context + ' check verdict missing')
        require(isinstance(row.get('spans'), list) and row['spans'], context + ' inspected text spans missing')
        for span in row['spans']:
            _span(span, text, context + ' check')
    return all(row['verdict'] == 'pass' for row in rows)


def validate_local_review(review, spec, text, sources, hits, *, independent=True, diagnosis_only=False):
    """Validate concrete paragraph assessments; preserve their original meaning decisions."""
    _fields(review, ('paragraph_id', 'text_sha256', 'spec_sha256', 'findings'), 'local review')
    require(review['paragraph_id'] == spec['paragraph_id'], 'local review paragraph differs')
    require(review['text_sha256'] == sha(text) and review['spec_sha256'] == content_hash(spec), 'local review is stale')
    require(isinstance(review['findings'], list), 'local review findings missing')
    if not independent:
        _texts(review, ('assessment',), 'local review')
        for finding in review['findings']:
            _texts(finding, ('problem',) if diagnosis_only else ('problem', 'repair'), 'local finding')
            if diagnosis_only:
                require('repair' not in finding, 'freeze the diagnosis before proposing a repair')
            _span(finding['span'], text, 'local finding')
        return {'passed': not review['findings'], 'semantic_review_performed': True}
    _fields(review, ('checks', 'claim_evidence', 'reasoning', 'quantity_evidence'), 'independent local review')
    passed = _check_rows(review['checks'], LOCAL_CHECKS, text, 'paragraph')
    for finding in review['findings']:
        _texts(finding, ('check_id', 'problem') if diagnosis_only else ('check_id', 'problem', 'repair'), 'local finding')
        if diagnosis_only:
            require('repair' not in finding, 'freeze the diagnosis before proposing a repair')
        require(finding['check_id'] in LOCAL_CHECKS, 'local finding check id differs')
        _span(finding['span'], text, 'local finding')
    expected = {r['proposition_id']: r for r in spec['required_content']}
    mapped = {}
    for row in review['claim_evidence']:
        _texts(row, ('proposition_id', 'assessment', 'source_id', 'source_sha256'), 'claim evidence')
        pid = row['proposition_id']
        require(pid in expected and pid not in mapped, 'claim evidence id differs or repeats')
        _span(row['target'], text, 'claim target')
        sid = row['source_id']
        require(sid == expected[pid]['source_id'] and sid in sources, 'claim source differs from contract')
        require(row['source_sha256'] == sources[sid]['sha256'], 'claim source hash differs')
        _span(row['source'], sources[sid]['text'], 'claim source')
        require(row['source'] == expected[pid]['source_location'], 'claim source location differs from contract')
        mapped[pid] = row
    missing_claims = set(expected) - set(mapped)
    require(not missing_claims or (not passed and set(review.get('missing_claims', [])) == missing_claims),
            'mandatory claim has no text and source correspondence')
    reasoning = review['reasoning']
    require(isinstance(reasoning, list), 'reasoning correspondence missing')
    reasoning_ids = {r.get('proposition_id') for r in reasoning}
    require(reasoning_ids <= set(expected) and len(reasoning_ids) == len(reasoning), 'required reasoning coverage repeats or differs')
    require(reasoning_ids == set(expected) or (not passed and set(review.get('missing_reasoning', [])) == set(expected) - reasoning_ids),
            'required reasoning coverage differs')
    for row in reasoning:
        _texts(row, ('assessment',), 'reasoning')
        require(row.get('required_reasoning') == expected[row['proposition_id']]['required_reasoning'], 'reasoning contract differs')
        _span(row['target'], text, 'reasoning target')
    quantities = review['quantity_evidence']
    require(isinstance(quantities, list), 'quantity evidence missing')
    expected_quantities = {(m.start(), m.end()) for m in QUANTITY.finditer(text)}
    quantity_targets = set()
    for row in quantities:
        _texts(row, ('source_id', 'source_sha256', 'assessment'), 'quantity evidence')
        target = _span(row['target'], text, 'quantity target')
        location = (row['target']['start'], row['target']['end'])
        require(location in expected_quantities and location not in quantity_targets, 'quantity coverage repeats or splits a token')
        sid = row['source_id']
        require(sid in sources and row['source_sha256'] == sources[sid]['sha256'], 'quantity source differs')
        admitted = {r['source_id'] for r in spec['required_content']} | set(spec['writing']['source_references'])
        require(sid in admitted, 'quantity source is outside the paragraph contract')
        source_quantity = _span(row['source'], sources[sid]['text'], 'quantity source')
        require(target == source_quantity, 'quantity spelling differs from the adopted calculation or source')
        require(any(m.start() == row['source']['start'] and m.end() == row['source']['end'] for m in QUANTITY.finditer(sources[sid]['text'])),
                'quantity source span splits another number')
        quantity_targets.add(location)
    require(quantity_targets == expected_quantities, 'paragraph quantity lacks source correspondence')
    return {'passed': passed and not review['findings'], 'semantic_review_performed': True,
            'lexical_hits': len(hits)}


def _design_snapshot(blueprint, specs):
    value = {'blueprint': copy.deepcopy(blueprint), 'specifications': copy.deepcopy(specs)}
    return {**value, 'sha256': content_hash(value)}


def _projection(blueprint, spec, pid):
    """Local design content, excluding revision labels and unrelated reader axes."""
    para = next(p for p in blueprint['paragraphs'] if p['paragraph_id'] == pid)
    brief = _verify_version(blueprint['requirements'])
    req_ids = para.get('requirement_ids', [])
    scope_ids = para.get('scope_ids', [])
    audience = brief.get('audience_context', {})
    return {'paragraph': para, 'specification': {k: v for k, v in spec.items() if k != 'blueprint_version'},
            'requirements': [r for r in brief.get('requirements', []) if r['item_id'] in req_ids],
            'scopes': [r for r in brief.get('scope_items', []) if r['scope_id'] in scope_ids],
            'scope_notes': [sid for sid, ids in blueprint.get('scope_note_paragraph_ids', {}).items() if pid in ids],
            'audience': {key: audience.get(key) for key in para.get('audience_fields', AUDIENCE_FIELDS)},
            'author': {k: brief.get(k) for k in ('credited_author', 'authorized_voice', 'experience_source_ids', 'writer_id')},
            'evidence_constraints': brief.get('evidence_constraints', []),
            'global_claim': {k: blueprint[k] for k in ('central_question', 'central_answer', 'contribution', 'definitions',
                                                      'quantities', 'conditions', 'writing_rules', 'prohibited_rules')}}


def _current_design(state):
    return _design_snapshot(state['blueprint'], {pid: row['spec'] for pid, row in state['paragraphs'].items()})


def _design_versions(state):
    versions = list(state.get('design_history', [])) + [_current_design(state)]
    for row in versions:
        require(row['sha256'] == content_hash({k: v for k, v in row.items() if k != 'sha256'}), 'design history hash differs')
        require(row['blueprint']['sha256'] == validate_blueprint(row['blueprint'], current_order=False),
                'historical blueprint differs')
        for pid, spec in row['specifications'].items():
            require(pid == spec['paragraph_id'], 'historical specification identity differs')
            validate_specification(spec, row['blueprint'])
    # A requirement revision identifies exactly one immutable record.
    requirements = {}
    for row in versions:
        record = row['blueprint'].get('requirements')
        if record is not None:
            _verify_version(record)
            rev = record['revision']
            require(rev not in requirements or requirements[rev] == record, 'requirement revision overwritten')
            requirements[rev] = record
    require(not requirements or sorted(requirements) == list(range(1, max(requirements) + 1)), 'requirement history gap')
    return versions


def _known_design_binding(state, pid, binding, versions=None):
    """Verify an old design reference without pretending it is the current design."""
    if not isinstance(binding, dict) or binding.get('paragraph_id') != pid:
        return False
    if 'local_design_sha256' not in binding:
        return False
    for record in _design_versions(state) if versions is None else versions:
        blueprint = record['blueprint']
        spec = record['specifications'].get(pid)
        if spec is None or 'requirements' not in blueprint:
            continue
        para = next(row for row in blueprint['paragraphs'] if row['paragraph_id'] == pid)
        if (binding.get('blueprint_sha256') == blueprint['sha256'] and
                binding.get('spec_sha256') == content_hash(spec) and
                binding.get('requirement_sha256') == blueprint['requirements']['sha256'] and
                binding.get('audience') == audience_binding(blueprint['requirements']) and
                binding.get('local_design_sha256') == content_hash(_projection(blueprint, spec, pid)) and
                binding.get('requirement_ids') == para.get('requirement_ids', []) and
                binding.get('scope_ids') == para.get('scope_ids', []) and
                binding.get('proposition_ids') == spec['proposition_order'] and
                binding.get('request_sha256') == state['request_sha256']):
            return True
    return False


def _validate_metadata(metadata):
    require(isinstance(metadata, dict) and set(metadata) <= set(METADATA_FIELDS), 'unknown submission metadata field')
    for key, value in metadata.items():
        require(_text(value) or (isinstance(value, list) and bool(_unique_texts(value, key))),
                'invalid metadata field: ' + key)
    if 'visibility' in metadata:
        require(metadata['visibility'] in ('private', 'blind-review', 'public'), 'invalid metadata visibility')


def _verify_revision_history(records):
    require(isinstance(records, list), 'revision history must be a list')
    for revision, record in enumerate(records, 1):
        _verify_version(record)
        require(record['revision'] == revision, 'revision history gap or overwrite')


def _unit_span_map(annotations, paragraph_ids, revision=None):
    """Project unit-local spans into the exact joined paragraph manuscript."""
    spans, char_offset, byte_offset = [], 0, 0
    for pid in paragraph_ids:
        part = _sentence_io().compose(annotations, pid, revision=revision)
        for span in part['spans']:
            item = {**span, 'paragraph_id': pid}
            for key in ('start', 'end'):
                item[key] += char_offset
            for key in ('byte_start', 'byte_end'):
                item[key] += byte_offset
            spans.append(item)
        char_offset += len(part['text']) + 2
        byte_offset += len(part['text'].encode('utf-8')) + 2
    return spans


# Detailed reviews use the same unit coordinates and read-only expression provider
# as the rest of the writing pipeline. A diagnosis is never a manuscript edit.
WRITING_ASSESSMENTS = ('intent-increment', 'intent-realization', 'primary-role', 'role-overload',
                       'requirement-coverage', 'argument-coverage', 'repetition', 'connection',
                       'heading', 'local-finding', 'core-necessity', 'element-purpose')


@lru_cache(maxsize=1)
def _prose_io():
    spec = importlib.util.spec_from_file_location('paragraph_prose_review', Path(__file__).with_name('slop.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _review_policy(run):
    slop = _prose_io()
    dictionary = run.state['rules']['dictionary']
    return (slop.delivery_policy(dictionary) if {'version', 'allowlist'} <= set(dictionary)
            else slop.delivery_policy())


def _review_input(run, ids):
    annotations = run.state.get('sentence_annotations')
    require(annotations is not None, 'detailed writing diagnosis requires sentence annotations')
    units = _sentence_io()
    value = units.current(annotations)
    require(value['pending_intent'] is None, 'consume the pending sentence intent before reviewing')
    require(ids and len(ids) == len(set(ids)) and set(ids) <= set(value['paragraph_ids']),
            'review needs distinct current paragraph IDs')
    paragraphs = {pid: units.compose(annotations, pid)['text'] for pid in ids}
    require(all(_text(text) for text in paragraphs.values()), 'review requires nonempty finalized paragraphs')
    spans = _unit_span_map(annotations, ids)
    return {'paragraph_ids': list(ids), 'text': '\n\n'.join(paragraphs.values()),
            'spans': spans, 'paragraphs': paragraphs,
            'units': {span['unit_id']: value['units'][span['unit_id']] for span in spans},
            'annotation_sha256': units.state_hash(annotations),
            'bindings': {pid: run.contract_binding(pid) for pid in ids},
            'rules_sha256': run.state['rules_sha256'],
            'argument_sha256': _argument_io().argument_sha256(run.state['blueprint']['argument_structure']),
            'scientific_context': {pid: {
                'central_proposition': run.state['paragraphs'][pid]['spec']['central_proposition']['claim'],
                'scope': run.state['paragraphs'][pid]['spec']['scope'],
                'scope_items': [item for item in run.state['blueprint'].get('requirements', {}).get('value', {}).get('scope_items', [])
                                if item['scope_id'] in run._bp(pid).get('scope_ids', [])]}
                for pid in ids}}


def _target(text, start, end):
    return {'start': start, 'end': end, 'quote': text[start:end]}


def _target_units(snapshot, target):
    return [{'unit_id': row['unit_id'], 'generation': row['generation']}
            for row in snapshot['spans'] if row['start'] < target['end'] and target['start'] < row['end']]


def _overlapping_protection(report, target):
    excluded = report['excluded']
    return [row for key in ('protected_ranges', 'protected_terms')
            for row in excluded.get(key, []) if row['raw_start'] < target['end'] and target['start'] < row['raw_end']]


def _seal_diagnosis(snapshot, kind, target, reason, evidence):
    _span(target, snapshot['text'], 'writing diagnosis')
    require(_text(kind) and _text(reason) and isinstance(evidence, dict), 'diagnosis kind, reason or evidence missing')
    body = {'kind': kind, 'target': copy.deepcopy(target),
            'unit_refs': _target_units(snapshot, target), 'reason': reason, 'evidence': copy.deepcopy(evidence)}
    digest = content_hash(body)
    return {**body, 'diagnosis_id': 'd:' + digest, 'diagnosis_sha256': digest}


def _validate_diagnosis(record):
    _fields(record, ('input', 'candidates', 'prose_report', 'sha256'), 'writing diagnosis ledger')
    require(record['sha256'] == content_hash({k: v for k, v in record.items() if k != 'sha256'}),
            'writing diagnosis checksum differs')
    snapshot = record['input']
    _fields(snapshot, ('paragraph_ids', 'paragraphs', 'text', 'spans', 'units', 'annotation_sha256',
                       'bindings', 'rules_sha256', 'argument_sha256'), 'diagnosis input')
    text = snapshot['text']
    require(text == '\n\n'.join(snapshot['paragraphs'][pid] for pid in snapshot['paragraph_ids']),
            'diagnosis manuscript assembly differs')
    for row in snapshot['spans']:
        unit = snapshot['units'][row['unit_id']]
        require(row['generation'] == unit['generation'] and row['kind'] == unit['kind']
                and 0 <= row['start'] <= row['end'] <= len(text)
                and text[row['start']:row['end']].startswith(unit['text'])
                and row['byte_start'] == len(text[:row['start']].encode('utf-8'))
                and row['byte_end'] == len(text[:row['end']].encode('utf-8')), 'diagnosis unit span differs')
    report = record['prose_report']
    require(report['input_sha256'] == sha(text), 'expression report belongs to another manuscript')
    for row in report['candidates']:
        a, b = row['raw_start'], row['raw_end']
        require(type(a) is int and type(b) is int and 0 <= a < b <= len(text)
                and row['original_text'] == text[a:b], 'expression candidate quote differs from original')
    for row in (*report['excluded'].get('protected_ranges', []), *report['excluded'].get('protected_terms', [])):
        require(type(row['raw_start']) is int and type(row['raw_end']) is int and
                0 <= row['raw_start'] < row['raw_end'] <= len(text), 'invalid original protection interval')
    ids, common_ids = set(), []
    for row in record['candidates']:
        sealed = _seal_diagnosis(snapshot, row['kind'], row['target'], row['reason'], row['evidence'])
        require(row == sealed and row['diagnosis_id'] not in ids, 'diagnosis identity, span or generation differs')
        ids.add(row['diagnosis_id'])
        if row['kind'] == 'expression':
            hit = row['evidence']['candidate']
            common_ids.append(hit['candidate_id'])
            require(hit in report['candidates'] and row['target'] == _target(text, hit['raw_start'], hit['raw_end']),
                    'diagnosis differs from common expression candidate')
            require(row['evidence']['protected'] == _overlapping_protection(report, row['target']),
                    'expression protection differs from common report')
        for related in row['evidence'].get('related_targets', []):
            _span(related, text, 'related diagnosis target')
    require(sorted(common_ids) == sorted(hit['candidate_id'] for hit in report['candidates']),
            'diagnosis omits or duplicates common expression candidates')
    return record['sha256']


def _diagnosis_references(snapshot, diagnosis):
    rows = [snapshot['units'][row['unit_id']] for row in diagnosis['unit_refs']]
    claims = sorted({claim for unit in rows for claim in
                     unit['claim_ids'] + (unit.get('annotation') or {}).get('claim_ids', [])})
    sources = sorted({ref if isinstance(ref, str) else ref['source_id'] for unit in rows
                      for ref in unit['source_refs'] + (unit.get('annotation') or {}).get('source_refs', [])})
    return claims, sources


def _preserve_replacement(record, diagnosis, option):
    """Exact protected material and explicit economic preservation, not automatic semantic approval."""
    snapshot, report = record['input'], record['prose_report']
    target = diagnosis['target']
    claims, sources = _diagnosis_references(snapshot, diagnosis)
    _fields(option, ('replacement', 'reason', 'preservation'), 'repair option')
    _texts(option, ('reason',), 'repair option')
    preservation = option['preservation']
    _fields(preservation, ('claim_ids', 'source_refs', 'meaning_changed'), 'repair preservation')
    require(preservation['meaning_changed'] is False and set(preservation['claim_ids']) == set(claims)
            and set(preservation['source_refs']) == set(sources), 'repair changes adopted scientific meaning or references')
    replacement = option['replacement']
    if replacement is None:
        return  # Plan/inspection only; never applied as manuscript text.
    require(isinstance(replacement, str), 'replacement must be text or null for a planning option')
    require(not diagnosis['evidence'].get('exception_reason'), 'respect the recorded indivisible condition or result')
    candidate = diagnosis['evidence'].get('candidate', {})
    require(not candidate.get('edit_blocked_reason') or replacement == target['quote'],
            'shared expression provider blocked this edit')
    quote = target['quote']
    text = snapshot['text']
    # R1 protection intervals are in raw-source coordinates. A partial overlap
    # is not permission to alter an enclosing protected item.
    for protected in _overlapping_protection(report, target):
        a, b = max(target['start'], protected['raw_start']), min(target['end'], protected['raw_end'])
        require(text[a:b] in replacement, 'repair would remove protected original material')
    require([m.group() for m in QUANTITY.finditer(quote)] == [m.group() for m in QUANTITY.finditer(replacement)],
            'repair changes a recorded quantity')
    # Use the existing claim-review signals rather than a second vocabulary.
    # These are conservative guards for already expressed limits, not a claim
    # that an unflagged paraphrase is scientifically equivalent.
    import claim_record
    markers = getattr(claim_record, 'REVISION_MARKERS', {})
    def matched(axis, value):
        return {name for name, pattern in markers.get(axis, {}).items() if re.search(pattern, value, re.I)}
    previous, revised = matched('evidence_kind', quote), matched('evidence_kind', replacement)
    require(not ('association' in previous and 'causal' not in previous and 'causal' in revised),
            'repair strengthens an association into a causal claim')
    require(not claim_record.ASSUMPTION.search(quote) or claim_record.ASSUMPTION.search(replacement),
            'repair removes an expressed assumption or condition')
    for axis in ('condition', 'scope', 'precision'):
        require(matched(axis, quote) <= matched(axis, replacement), 'repair removes economic ' + axis)
    require('conditional' not in previous or 'conditional' in revised, 'repair removes a conditional claim')
    pids = {row['paragraph_id'] for row in snapshot['spans']
            if row['unit_id'] in {ref['unit_id'] for ref in diagnosis['unit_refs']}}
    for pid in pids:
        context = snapshot.get('scientific_context', {}).get(pid, {})
        scope = context.get('scope', {})
        for term in scope.get('excluded', []) if isinstance(scope.get('excluded'), list) else [scope.get('excluded')]:
            if _text(term):
                require(term.casefold() not in replacement.casefold() or term.casefold() in quote.casefold(),
                        'repair introduces an excluded population or estimand')
        terms = scope.get('included', [])
        terms = [terms] if isinstance(terms, str) else terms
        terms = terms + [item.get(key) for item in context.get('scope_items', [])
                         for key in ('estimand', 'population', 'period')]
        for term in terms:
            if _text(term) and term.casefold() in quote.casefold():
                require(term.casefold() in replacement.casefold(), 'repair removes the adopted scope')
        if diagnosis['kind'] == 'heading' and 'causal' in revised and 'causal' not in previous:
            require('causal' in matched('evidence_kind', context.get('central_proposition', '')),
                    'heading adds a causal claim not expressed in its adopted proposition')
    for ref in diagnosis['unit_refs']:
        unit = snapshot['units'][ref['unit_id']]
        intent = unit.get('intent') or {}
        intent = intent.get('intent', intent)
        for field in ('scope', 'conditions', 'identification', 'estimand', 'target'):
            terms = intent.get(field)
            terms = [terms] if isinstance(terms, str) else terms if isinstance(terms, list) else []
            for term in terms:
                if _text(term) and term.casefold() in quote.casefold():
                    require(term.casefold() in replacement.casefold(), 'repair removes the adopted ' + field)


def _validate_proposals(record, diagnosis):
    _fields(record, ('diagnosis_sha256', 'proposals', 'sha256'), 'writing proposals')
    require(record['diagnosis_sha256'] == _validate_diagnosis(diagnosis) and
            record['sha256'] == content_hash({k: v for k, v in record.items() if k != 'sha256'}),
            'proposal ledger or diagnosis binding differs')
    by_id = {row['diagnosis_id']: row for row in diagnosis['candidates']}
    seen = set()
    require(isinstance(record['proposals'], list), 'repair proposals must be a list')
    for row in record['proposals']:
        _fields(row, ('diagnosis_id', 'options', 'recommended_index', 'recommendation_reason'), 'repair proposal')
        ident = row['diagnosis_id']
        require(ident in by_id and ident not in seen, 'repair references an absent or repeated diagnosis')
        seen.add(ident)
        options = row['options']
        require(isinstance(options, list) and 1 <= len(options) <= 3
                and (by_id[ident]['kind'] != 'heading' or len(options) >= 2)
                and type(row['recommended_index']) is int and 0 <= row['recommended_index'] < len(options)
                and _text(row['recommendation_reason']), 'repair needs 1–3 options (2–3 for headings) and recommendation')
        require(len({content_hash(option) for option in options}) == len(options), 'duplicate repair option')
        for option in options:
            _preserve_replacement(diagnosis, by_id[ident], option)
    return record['sha256']


def _verify_writing_reviews(state, *, observe=None):
    history = state.get('writing_review')
    if history is None:
        require(not any((row.get('review') or {}).get('result', {}).get('diagnosis_sha256')
                        for row in state['paragraphs'].values()), 'writing review history absent')
        return
    require(isinstance(history, dict) and {'diagnoses', 'proposals'} <= set(history) <= {'diagnoses', 'proposals', 'events'}
            and all(isinstance(rows, list) for rows in history.values()), 'writing review history differs')
    annotations = state.get('sentence_annotations')
    require(annotations is not None or not (history['diagnoses'] or history['proposals']), 'writing diagnosis requires the original unit history')
    versions = {row['sha256']: row['revision'] for row in (annotations or {}).get('history', [])}
    diagnoses = {}
    for record in history['diagnoses']:
        ident = _validate_diagnosis(record)
        require(ident not in diagnoses, 'duplicate diagnosis ledger')
        diagnoses[ident] = record
        snapshot = record['input']
        revision = versions.get(snapshot['annotation_sha256'])
        require(revision is not None, 'diagnosis annotation revision absent')
        ids = snapshot['paragraph_ids']
        require(snapshot['spans'] == _unit_span_map(annotations, ids, revision=revision)
                and snapshot['paragraphs'] == {pid: _sentence_io().compose(annotations, pid, revision)['text'] for pid in ids},
                'diagnosis original unit coordinates differ')
        old_units = _sentence_io().current(annotations, revision)['units']
        require(snapshot['units'] == {row['unit_id']: old_units[row['unit_id']] for row in snapshot['spans']},
                'diagnosis unit generation or original data differs')
    proposals = {}
    for record in history['proposals']:
        require(record['diagnosis_sha256'] in diagnoses, 'repair diagnosis absent')
        ident = _validate_proposals(record, diagnoses[record['diagnosis_sha256']])
        require(ident not in proposals, 'duplicate repair ledger')
        proposals[ident] = record
    for pid, row in state['paragraphs'].items():
        review = row.get('review')
        if not review:
            continue
        result = review['result']
        task, _ = _record_parts(review['record'])
        if not task['payload'].get('diagnosis_only') or result.get('structural_errors'):
            continue
        diagnosis = diagnoses.get(result.get('diagnosis_sha256'))
        require(diagnosis is not None and diagnosis['input']['paragraph_ids'] == [pid]
                and diagnosis['input']['text'] == row['text']
                and diagnosis['input']['bindings'][pid] == review['binding'],
                'detailed local review diagnosis binding differs')
        original = validate_execution_record(review['record'], execution_kind=state['execution_kind'], observe=observe)
        local = [item for item in diagnosis['candidates'] if item['kind'] == 'local-finding']
        require(all(any(item['target'] == finding['span'] and item['reason'] == finding['problem']
                        and item['evidence']['local_review_event_id'] == review['record']['event_id']
                        for item in local) for finding in original['findings']),
                'detailed local findings differ from frozen diagnosis')
        if diagnosis['candidates']:
            ledger = proposals.get(result.get('proposals_sha256'))
            require(ledger is not None and ledger['diagnosis_sha256'] == diagnosis['sha256'],
                    'detailed local review proposal ledger absent or differs')
            execution = result.get('proposal_execution')
            require(isinstance(execution, dict), 'detailed proposal execution absent')
            task, _ = _record_parts(execution)
            returned = validate_execution_record(execution, execution_kind=state['execution_kind'], observe=observe)
            require(task['operation'] == 'writing:paragraph-repair-options' and task['payload']['diagnosis'] == diagnosis
                    and returned.get('diagnosis_sha256') == diagnosis['sha256']
                    and returned.get('proposals') == ledger['proposals']
                    and {item['diagnosis_id'] for item in local} <= {item['diagnosis_id'] for item in ledger['proposals']},
                    'frozen diagnosis or proposals differ from their execution')



# Version-specific review events extend the W4 diagnosis/proposal history.  The
# run owns the ledger; status is a projection, never an editable comment field.
READER_TYPES = tuple(range(1, 9))
READER_INSTRUCTION = (
    'Read only the supplied public units in order, using the declared prior knowledge. '
    'Return packet_sha256 and findings (an empty list is valid). Each finding contains '
    'unit_id, generation, quote, type (1–8), reader_problem, suggested_edit. '
    'Types: 1 ambiguous referent; 2 renamed or invented term; 3 undefined borrowed term; '
    '4 denial of an unstated claim; 5 paragraph restatement; 6 claim scope; '
    '7 claim/example mismatch; 8 unnecessary information. '
    'Keep necessary identification, replication and uncertainty information. '
    'If facts are missing ask the author to supply them; do not invent evidence.'
)
REVIEW_ACTIONS = ('respond', 'propose', 'review-ready', 'accept', 'reject', 'reopen', 'migrate')


def _review_events(state):
    return state.get('writing_review', {}).get('events', [])


def _design_review_hash(snapshot, ident):
    blueprint, spec = snapshot['blueprint'], snapshot['specifications'][ident]
    return content_hash(_projection(blueprint, spec, ident) if 'requirements' in blueprint else {
        'specification': {k: v for k, v in spec.items() if k != 'blueprint_version'},
        'paragraph': next(row for row in blueprint['paragraphs'] if row['paragraph_id'] == ident)})


def _review_targets(state, kind, ident):
    """Return immutable historical targets, including the current target if active."""
    if kind == 'unit':
        for version in state.get('sentence_annotations', {}).get('history', []):
            unit = version['value']['units'].get(ident)
            if unit and unit['tombstone'] is None:
                yield ({'kind': kind, 'id': ident, 'generation': unit['generation'],
                        'sha256': sha(unit['text'])}, unit['text'])
    elif kind in ('requirement', 'design'):
        for generation, snapshot in enumerate(_design_versions(state), 1):
            if kind == 'requirement':
                contract = snapshot['blueprint'].get('requirements')
                if not contract:
                    continue
                row = next((r for r in contract['value'].get('requirements', []) if r['item_id'] == ident), None)
                if row is not None:
                    yield ({'kind': kind, 'id': ident, 'generation': contract['revision'],
                            'sha256': content_hash(row)}, row['text'])
            else:
                spec = snapshot['specifications'].get(ident)
                if spec is not None:
                    yield ({'kind': kind, 'id': ident, 'generation': generation,
                            'sha256': _design_review_hash(snapshot, ident)}, spec)
    else:
        raise ParagraphError('unknown review target kind')


def _current_review_target(state, kind, ident):
    if kind == 'unit':
        annotations = state.get('sentence_annotations')
        unit = _sentence_io().current(annotations)['units'].get(ident) if annotations else None
        if not unit or unit['tombstone'] is not None:
            return None
        return {'kind': kind, 'id': ident, 'generation': unit['generation'], 'sha256': sha(unit['text'])}
    if kind == 'requirement':
        contract = state['blueprint'].get('requirements')
        row = next((r for r in (contract or {}).get('value', {}).get('requirements', [])
                    if r['item_id'] == ident), None)
        return ({'kind': kind, 'id': ident, 'generation': contract['revision'],
                 'sha256': content_hash(row)} if row else None)
    if kind == 'design':
        row = state['paragraphs'].get(ident)
        return ({'kind': kind, 'id': ident, 'generation': len(_design_versions(state)),
                 'sha256': _design_review_hash(_current_design(state), ident)} if row else None)
    raise ParagraphError('unknown review target kind')


def _target_value(state, target):
    _fields(target, ('kind', 'id', 'generation', 'sha256'), 'review target')
    require(set(target) == {'kind', 'id', 'generation', 'sha256'} and
            _text(target['id']) and type(target['generation']) is int, 'review target fields differ')
    values = [value for known, value in _review_targets(state, target['kind'], target['id']) if known == target]
    require(bool(values) and all(value == values[0] for value in values), 'review target version absent or ambiguous')
    return values[0]


def _comment_projection(events, comment_id):
    rows = [event for event in events if event.get('comment_id') == comment_id
            and event['event'] in ('comment', *REVIEW_ACTIONS)]
    require(rows and rows[0]['event'] == 'comment', 'comment ID absent')
    opening = rows[0]
    result = {k: copy.deepcopy(opening[k]) for k in ('comment_id', 'reviewer_id', 'target', 'original', 'diagnostic_id', 'research_review')}
    result.update(status='open', proposal=None, learning_consent=False, needs_review=False, accepted_sha256=None)
    for row in rows[1:]:
        action = row['event']
        if action == 'propose':
            result['proposal'] = copy.deepcopy(row['proposal'])
            result['status'] = 'open'
            result['learning_consent'] = False
            result['accepted_sha256'] = None
        elif action == 'migrate':
            result.update(target=copy.deepcopy(row['target']), status='reopened', proposal=None,
                          learning_consent=False, needs_review=True, accepted_sha256=None)
        elif action == 'review-ready':
            result.update(status='review-ready', needs_review=False)
        elif action in ('accept', 'reject'):
            result.update(status={'accept': 'accepted', 'reject': 'rejected'}[action],
                          learning_consent=row['learning_consent'], accepted_sha256=row['sha256'] if action == 'accept' else None)
        elif action == 'reopen':
            result.update(status='reopened', learning_consent=False, needs_review=True, accepted_sha256=None)
    result['latest_sha256'] = rows[-1]['sha256']
    return result


def _seal_review_event(events, body):
    value = {'sequence': len(events) + 1, 'previous_sha256': events[-1]['sha256'] if events else None, **body}
    return {**value, 'sha256': content_hash(value)}


def _check_comment_action(state, events, event):
    status = _comment_projection(events, event['comment_id'])
    action = event['event']
    require(event['expected_sha256'] == status['latest_sha256'], 'comment changed since the recorded generation')
    _texts(event, ('actor_id', 'reason', 'authority'), 'comment response')
    if action in ('accept', 'reject', 'migrate', 'reopen'):
        require(event['actor_id'] == state['author_id'], 'author authority required for review decision')
    if action in ('propose', 'review-ready'):
        require(event['actor_id'] in (status['reviewer_id'], state['author_id']), 'comment actor is not assigned')
        require(status['status'] not in ('accepted', 'rejected'), 'reopen the comment before another proposal or review')
    if action == 'review-ready':
        require(event['actor_id'] == status['reviewer_id'], 'review-ready requires the comment reviewer')
    if action == 'propose':
        proposal = event['proposal']
        require(isinstance(proposal, dict) and (isinstance(proposal.get('replacement'), str) or _text(proposal.get('plan'))),
                'repair proposal requires text or a plan')
    if action == 'migrate':
        _target_value(state, event['target'])
        require(event['target'] != status['target'], 'migration requires a different target version')
    if event.get('target_at_action') is not None:
        _target_value(state, event['target_at_action'])
    if action in ('accept', 'reject', 'review-ready', 'propose'):
        require(event.get('target_at_action') == status['target'], 'comment action refers to another target generation')
    if action in ('accept', 'reject'):
        require(not status['needs_review'] and status['status'] in ('open', 'review-ready'),
                'comment needs renewed review before decision')
    require(type(event['learning_consent']) is bool and
            (not event['learning_consent'] or action == 'accept'), 'learning consent requires explicit acceptance')
    return status


def _public_reader_units(state, revision, selected=None):
    units = _sentence_io()
    annotations = state['sentence_annotations']
    value = units.current(annotations, revision)
    require(value['pending_intent'] is None, 'reader requires finalized units')
    selected = None if selected is None else set(selected)
    rows = []
    parents = units._parents(value)
    for pid in value['paragraph_ids']:
        for span in units.compose(annotations, pid, revision)['spans']:
            uid = span['unit_id']
            unit = value['units'][uid]
            if selected is not None and uid not in selected:
                continue
            attrs = unit['attributes']
            if unit['kind'] in ('raw', 'code') or attrs.get('private') or attrs.get('visibility') == 'private' or attrs.get('public') is False:
                continue
            # Parent privacy also covers its children. Containers supply their own
            # text only (not duplicated child text).
            parent = parents.get(uid)
            while parent in value['units']:
                ancestor = value['units'][parent]
                a = ancestor['attributes']
                if ancestor['kind'] in ('raw', 'code') or a.get('private') or a.get('visibility') == 'private' or a.get('public') is False:
                    break
                parent = parents.get(parent)
            if parent in value['units']:
                continue
            raw = unit['text']
            if not raw.strip():
                continue
            # Strip hidden source syntax with the common R1 protection records.
            view = _prose_io().source_view(raw, (value.get('import_record') or {}).get('path', 'manuscript.md'))
            hidden = [(r['raw_start'], r['raw_end']) for r in view.protected_ranges
                      if r.get('reason') in ('html_comment', 'tex_comment', 'tex_hidden', 'header',
                                           'claim_marker', 'quarto', 'shortcode', 'link_metadata', 'reference_definition')
                      or r.get('category') in ('comment', 'frontmatter')]
            # HTML comments are never part of a public reader's text, including
            # malformed/unclosed comments.
            hidden.extend((m.start(), m.end()) for m in re.finditer(r'<!--.*?(?:-->|\Z)', raw, re.S))
            if hidden:
                parts = []
                cursor = 0
                for left, right in sorted(hidden):
                    if left > cursor:
                        parts.append(raw[cursor:left])
                    cursor = max(cursor, right)
                raw = ''.join(parts) + raw[cursor:]
            if raw.strip():
                rows.append({'unit_id': uid, 'generation': unit['generation'], 'paragraph_id': pid,
                             'kind': unit['kind'], 'text': raw})
    require(rows, 'public reader manuscript is empty')
    return rows


def _validate_reader_packet(state, packet):
    require(isinstance(packet, dict) and set(packet) == {'prior_knowledge', 'units', 'annotation_revision',
            'public_unit_ids', 'manuscript_sha256', 'sha256'}, 'reader packet fields differ')
    require(_text(packet['prior_knowledge']), 'reader prior knowledge required')
    require(packet['sha256'] == content_hash({k: v for k, v in packet.items() if k != 'sha256'}),
            'reader packet checksum differs')
    rows = _public_reader_units(state, packet['annotation_revision'], packet['public_unit_ids'])
    require(packet['public_unit_ids'] is None or (isinstance(packet['public_unit_ids'], list) and
            len(packet['public_unit_ids']) == len(rows) and set(packet['public_unit_ids']) == {r['unit_id'] for r in rows}),
            'reader packet public selection differs')
    require(packet['units'] == rows and packet['manuscript_sha256'] == content_hash(rows),
            'reader packet differs from frozen public units')


def _validate_reader_findings(packet, findings):
    require(isinstance(findings, list), 'reader findings must be a list (empty is valid)')
    rows = {row['unit_id']: row for row in packet['units']}
    for finding in findings:
        require(isinstance(finding, dict) and set(finding) == {'unit_id', 'generation', 'quote', 'type',
                'reader_problem', 'suggested_edit'}, 'reader finding fields differ')
        _texts(finding, ('unit_id', 'quote', 'reader_problem', 'suggested_edit'), 'reader finding')
        row = rows.get(finding['unit_id'])
        require(row is not None and row['generation'] == finding['generation'] and
                finding['quote'] in row['text'], 'reader quote or generation differs from frozen public text')
        require(type(finding['type']) is int and finding['type'] in READER_TYPES, 'reader finding type differs')
    require(len({content_hash(row) for row in findings}) == len(findings), 'duplicate reader finding')


def _review_evidence(state, evidence):
    """Anchor a reason to existing text or an admitted source; retain its exact version."""
    require(isinstance(evidence, list) and evidence, 'decision requires existing evidence')
    result = []
    for ref in evidence:
        _texts(ref, ('quote',), 'review evidence')
        if 'unit_id' in ref:
            matches = [t for t, text in _review_targets(state, 'unit', ref['unit_id'])
                       if t['generation'] == ref.get('generation') and ref['quote'] in text]
            require(matches, 'review evidence quote or unit version absent')
            result.append({**ref, 'sha256': matches[-1]['sha256']})
        else:
            source = state['sources'].get(ref.get('source_id'))
            require(source is not None and ref['quote'] in source['text'], 'review evidence source quote absent')
            result.append({**ref, 'sha256': source['sha256'], 'source_text': source['text']})
    return result


def _verify_review_evidence(state, refs):
    require(isinstance(refs, list) and refs, 'review evidence absent')
    for ref in refs:
        if 'unit_id' in ref:
            require(any(t['generation'] == ref['generation'] and t['sha256'] == ref['sha256'] and ref['quote'] in text
                        for t, text in _review_targets(state, 'unit', ref['unit_id'])), 'review unit evidence altered')
        else:
            require(sha(ref['source_text']) == ref['sha256'] and ref['quote'] in ref['source_text'],
                    'review source evidence altered')


def _verify_editing_packet(state, packet):
    require(packet['sha256'] == content_hash({k: v for k, v in packet.items() if k != 'sha256'}),
            'editor packet checksum differs')
    annotations = state['sentence_annotations']
    rev = next((r['revision'] for r in annotations['history'] if
                r['sha256'] == packet['annotation_sha256']), None)
    require(rev is not None and packet['design_sha256'] == packet['design']['sha256'] and
            packet['design'] in _design_versions(state), 'editor packet design or sentence version absent')
    ids = packet['paragraph_ids']
    paragraphs = {pid: _sentence_io().compose(annotations, pid, rev)['text'] for pid in ids}
    require(packet['paragraphs'] == paragraphs and packet['text'] == '\n\n'.join(paragraphs.values()) and
            packet['manuscript_sha256'] == sha(packet['text']) and packet['spans'] == _unit_span_map(annotations, ids, rev),
            'editor packet manuscript differs from frozen units')
    for source in packet['sources'].values():
        require(source['sha256'] == sha(source['text']), 'editor packet evidence differs')
    report = packet['prose_report']
    # The scanner owns raw/normalized offsets, dictionary provenance and
    # contextual exclusions. Keep their original results with unit references.
    require(report['input_sha256'] == packet['manuscript_sha256'], 'editor packet scan input differs')
    expected = []
    for candidate in report['candidates']:
        target = _target(packet['text'], candidate['raw_start'], candidate['raw_end'])
        require(target['quote'] == candidate['original_text'], 'editor candidate span differs')
        expected.append({'candidate_id': candidate['candidate_id'], 'span': target,
                         'unit_refs': _target_units(packet, target), 'decision': 'pending',
                         'reason': candidate['reason']})
    require(packet['unit_candidates'] == expected, 'editor candidate correspondence differs')


def _verify_review_events(state, *, observe=None):
    previous = []
    for row in _review_events(state):
        body = {k: v for k, v in row.items() if k not in ('sequence', 'previous_sha256', 'sha256')}
        require(row == _seal_review_event(previous, body), 'writing review event checksum or sequence differs')
        require(_text(row.get('recorded_at')), 'writing review event time missing')
        event = row['event']
        if event == 'editing-packet':
            _verify_editing_packet(state, row['packet'])
        elif event == 'comment':
            _texts(row, ('comment_id', 'reviewer_id', 'original', 'diagnostic_id'), 'comment')
            require(not any(r.get('comment_id') == row['comment_id'] for r in previous), 'duplicate comment ID')
            _target_value(state, row['target'])
            if row['target_at_open'] is not None:
                _target_value(state, row['target_at_open'])
            diagnosis_rows = [d for record in state.get('writing_review', {}).get('diagnoses', [])
                              for d in record['candidates'] if d['diagnosis_id'] == row['diagnostic_id']]
            diagnosis_rows.extend(d for item in previous if item['event'] == 'editing-packet'
                                  for d in item['packet']['unit_candidates'] if d['candidate_id'] == row['diagnostic_id'])
            for diagnosis in diagnosis_rows:
                require(row['target']['kind'] == 'unit' and any(
                    ref['unit_id'] == row['target']['id'] and ref['generation'] == row['target']['generation']
                    for ref in diagnosis['unit_refs']), 'comment diagnostic target generation differs')
            if row['research_review'] is not None:
                _texts(row['research_review'], ('review_sha256', 'finding_id'), 'research review reference')
        elif event in REVIEW_ACTIONS:
            _check_comment_action(state, previous, row)
            if row.get('evidence'):
                _verify_review_evidence(state, row['evidence'])
        elif event == 'reader-review':
            _validate_reader_packet(state, row['packet'])
            _validate_reader_findings(row['packet'], row['findings'])
            if row['execution'] is not None:
                execution = row['execution']
                task, _ = _record_parts(execution)
                require(task == _task('writing:reader-review', row['packet'], {'instruction': READER_INSTRUCTION}),
                        'reader host received nonpublic context')
                returned = validate_execution_record(execution, execution_kind=row['execution_kind'],
                                                     author_id=state['author_id'], observe=observe)
                require(returned == {'packet_sha256': row['packet']['sha256'], 'findings': row['findings']} and
                        execution['worker_id'] == row['reviewer_id'], 'reader response differs from observation')
            else:
                require(row['execution_kind'] == 'single-agent-sequential', 'independent reader has no host observation')
        elif event == 'reader-decision':
            reader = next((r for r in previous if r['sha256'] == row['review_sha256'] and r['event'] == 'reader-review'), None)
            require(reader is not None and type(row['index']) is int and 0 <= row['index'] < len(reader['findings'])
                    and row['actor_id'] == state['author_id'] and row['decision'] in ('accept', 'reject', 'research-review'),
                    'reader decision refers to absent observation or author')
            _verify_review_evidence(state, row['evidence'])
            visible = {(r['unit_id'], r['generation']): r['text'] for r in reader['packet']['units']}
            require(all('unit_id' not in ref or ref['quote'] in visible.get((ref['unit_id'], ref['generation']), '')
                        for ref in row['evidence']), 'reader evidence was not public')
            require(not any(r['event'] == 'reader-decision' and r['review_sha256'] == row['review_sha256'] and
                            r['index'] == row['index'] for r in previous), 'duplicate reader disposition')
        elif event == 'revision':
            status = _comment_projection(previous, row['comment_id'])
            require(status['status'] == 'accepted' and status['accepted_sha256'] == row['acceptance_sha256'] and
                    status['latest_sha256'] == row['comment_head_sha256'],
                    'revision lacks accepted comment generation')
            require(any(r['event'] == 'editing-packet' and r['packet']['sha256'] == row['packet_sha256']
                        for r in previous), 'revision editorial input absent')
            _target_value(state, row['before'])
            if row['after'] is not None:
                _target_value(state, row['after'])
            require(row['diff']['inputs'] == {'old': row['before']['sha256'], 'new': sha(row['proposed_text'])},
                    'revision comparison body differs')
            if row['status'] == 'applied':
                if row['after'] is None:
                    annotation = next((v for v in state['sentence_annotations']['history']
                                       if v['sha256'] == row['annotation_sha256']), None)
                    require(not row['proposed_text'] and annotation is not None and
                            annotation['value']['units'][row['before']['id']]['tombstone'] is not None,
                            'deleted unit retirement version differs')
                else:
                    require(row['after']['generation'] == row['before']['generation'] + 1 and
                            row['after']['sha256'] == sha(row['proposed_text']), 'revision generation differs')
            else:
                require(row['status'] == 'research-reassessment-required' and row['before'] == row['after'],
                        'unapproved scientific edit changed the unit')
        elif event == 'dictionary-candidate':
            status = _comment_projection(previous, row['comment_id'])
            require(status['status'] == 'accepted' and status['learning_consent'] and
                    status['accepted_sha256'] == row['approval_sha256'], 'dictionary candidate approval absent')
            _target_value(state, row['target'])
            require(any(r['event'] == 'editing-packet' and r['packet']['sha256'] == row['packet_sha256']
                        for r in previous), 'dictionary context packet absent')
        elif event == 'recheck':
            revision = next((r for r in previous if r['sha256'] == row['revision_sha256'] and r['event'] == 'revision'), None)
            require(revision is not None and revision['status'] == 'applied' and row['target'] == revision['after'],
                    'recheck has no applied revision')
            if row['target'] is not None:
                _target_value(state, row['target'])
            _target_value(state, row['baseline'])
            require(row['diff']['inputs'] == {'old': row['baseline']['sha256'],
                        'new': row['target']['sha256'] if row['target'] else sha('')},
                    'recheck comparison differs from the recorded generations')
            require(row['design_sha256'] == revision['design_sha256'] and row['binding'] == revision['binding'],
                    'recheck design/evidence version differs')
            _verify_review_evidence(state, row['evidence'])
        else:
            raise ParagraphError('unknown writing review event')
        previous.append(row)


_UNSET = object()


FINAL_DECISIONS = ('pass', 'confirmed', 'not-applicable', 'false-positive', 'retained',
                   'resolved', 'fail', 'unresolved')
RECEIPT_KIND = 'revision-review'


def _genre_io():
    if str(Path(__file__).parent) not in os.sys.path:
        os.sys.path.insert(0, str(Path(__file__).parent))
    import genre_structures
    return genre_structures


def _verify_final_checks(state):
    rows = state.get('final_checks', [])
    require(isinstance(rows, list), 'final check history must be a list')
    for row in rows:
        _texts(row, ('check_id', 'binding_sha256', 'body_sha256', 'evidence', 'sha256'), 'final check')
        require(row['sha256'] == content_hash({k: v for k, v in row.items() if k != 'sha256'}),
                'final check receipt checksum differs')
        _check_dispositions(row['candidates'], row['dispositions'])
        versions = row['candidate_versions']
        require(isinstance(versions, list) and [v['unit_id'] for v in versions] == row['candidates']
                and all(type(v['generation']) is int and v['generation'] >= 1 and
                        re.fullmatch('[0-9a-f]{64}', v['text_sha256']) for v in versions),
                'final check candidate versions differ')
    config = state.get('final_check_config')
    if config is not None:
        require(isinstance(config, dict) and set(config) == {
            'genre', 'research_type', 'language', 'outlet', 'task', 'selection'}, 'final checklist configuration differs')
        require(all(_text(config[k]) for k in ('genre', 'research_type', 'language')),
                'final checklist genre, research type or language missing')
    require(not rows or config is not None, 'final check configuration missing')
    require([e['check_sha256'] for e in state.get('events', []) if e['kind'] == 'final-check-confirmed'] ==
            [row['sha256'] for row in rows], 'final check history differs from run events')


def _check_dispositions(candidates, dispositions):
    expected = _unique_texts(candidates, 'final checklist candidates')
    require(isinstance(dispositions, list), 'final checklist dispositions missing')
    by_id = _rows_by_id(dispositions, 'candidate_id', 'final checklist dispositions')
    require(set(by_id) == expected, 'final checklist candidate coverage differs')
    for row in dispositions:
        _texts(row, ('decision', 'reason'), 'candidate disposition')
        require(row['decision'] in FINAL_DECISIONS, 'candidate disposition decision differs')


def _verify_revision_receipt(receipt, digest):
    require(isinstance(receipt, dict) and set(receipt) == {
        'kind', 'format_version', 'input_sha256', 'passed'}, 'revision receipt fields differ')
    require(receipt['kind'] == RECEIPT_KIND and type(receipt['format_version']) is int
            and receipt['format_version'] == 1 and type(receipt['passed']) is bool,
            'revision receipt type or format differs')
    require(receipt['input_sha256'] == digest, 'revision receipt input version differs')
    require(receipt['passed'], 'revision receipt failed')


def _source_format(value):
    path = (value.get('import_record') or {}).get('path', 'manuscript.md')
    return {'.tex': 'latex', '.latex': 'latex', '.qmd': 'quarto'}.get(Path(path).suffix.lower(), 'markdown')


def _private_attributes(attrs):
    return (attrs.get('private') or attrs.get('public') is False or
            attrs.get('visibility') == 'private' or attrs.get('author_note'))


def _public_unit_text(row, source_format):
    raw = row['text']
    if row['kind'] == 'code':
        return raw
    # Comments are editorial notes unless they carry the existing public genre
    # structure marker. Preserve math, footnotes, raw macros and code syntax.
    view = _prose_io().source_view(raw, 'manuscript.tex' if source_format == 'latex' else 'manuscript.md')
    cuts = []
    for part in view.protected_ranges:
        if part.get('category') not in ('comment', 'frontmatter') and part.get('reason') not in (
                'html_comment', 'tex_comment', 'header'):
            continue
        start, end = part['raw_start'], part['raw_end']
        excerpt = raw[start:end]
        if re.match(r'\s*(?:<!--|%)\s*ers-(?:structure|slot|move)\s', excerpt):
            continue
        cuts.append((start, end))
    code_ranges = [(r['raw_start'], r['raw_end']) for r in view.protected_ranges
                   if r.get('category') == 'code' or r.get('reason') == 'backticks']
    cuts.extend((m.start(), m.end()) for m in re.finditer(r'<!--.*?(?:-->|\Z)', raw, re.S)
                if not re.match(r'<!--\s*ers-(?:structure|slot|move)\s', m.group())
                and not any(a <= m.start() < b for a, b in code_ranges))
    cuts = [(a, b) for a, b in cuts if not any(left <= a and b <= right for left, right in code_ranges)]
    cursor, parts = 0, []
    for left, right in sorted(cuts):
        if left > cursor:
            parts.append(raw[cursor:left])
        cursor = max(cursor, right)
    return ''.join(parts) + raw[cursor:]


def validate_writing_bundle_record(record, body):
    """Validate a public, non-resumable writing projection and its rendered body."""
    fields = {'schema_version', 'source_origin', 'document_id', 'revision', 'revision_sha256',
              'unit_revision', 'unit_revision_sha256', 'author_id', 'authority', 'reuse', 'format',
              'body_sha256', 'paragraph_ids', 'sources', 'units', 'reviewer_responses'}
    require(isinstance(record, dict) and set(record) == fields, 'writing bundle record fields differ')
    require(type(record['schema_version']) is int and record['schema_version'] == WRITING_BUNDLE_VERSION
            and record['source_origin'] == 'shared', 'unsupported writing bundle version or origin')
    _texts(record, ('document_id', 'author_id', 'authority'), 'writing bundle')
    require(re.fullmatch(r'[A-Za-z0-9_-]{1,200}', record['document_id']) and
            all(type(record[k]) is int and record[k] > 0 for k in ('revision', 'unit_revision')),
            'invalid writing bundle identity or revision')
    hash_ok = _state_io().gate.hexhash
    require(all(hash_ok(record[k]) for k in ('revision_sha256', 'unit_revision_sha256', 'body_sha256')),
            'invalid writing bundle hashes')
    require(record['reuse'] in WRITING_REUSE and record['format'] in ('markdown', 'quarto', 'latex'),
            'unsupported writing format or reuse permission')
    require(isinstance(body, str) and body.strip() and sha(body) == record['body_sha256'],
            'shared manuscript body hash differs')
    ids = _unique_texts(record['paragraph_ids'], 'shared paragraph IDs')
    sources = record['sources']
    require(isinstance(sources, dict) and all(_text(k) and hash_ok(v) for k, v in sources.items()),
            'invalid approved source manifest')
    unit_fields = {'unit_id', 'generation', 'kind', 'paragraph_id', 'parent_id', 'text',
                   'separator', 'source_span', 'attributes', 'source_refs'}
    units = record['units']
    by_id = _rows_by_id(units, 'unit_id', 'shared units')
    depth, seen, active_paragraphs = {}, {}, []
    for unit in units:
        require(set(unit) == unit_fields, 'shared unit contains unsupported or private fields')
        uid, pid, parent = unit['unit_id'], unit['paragraph_id'], unit['parent_id']
        require(_text(pid) and pid in ids and type(unit['generation']) is int and unit['generation'] > 0
                and unit['kind'] in _sentence_io().KINDS and isinstance(unit['text'], str)
                and isinstance(unit['separator'], str), 'invalid shared unit identity or body')
        require(not unit['separator'].strip(), 'shared unit separator contains non-whitespace text')
        if not active_paragraphs or active_paragraphs[-1] != pid:
            require(pid not in active_paragraphs, 'shared paragraph order is not contiguous')
            active_paragraphs.append(pid)
        if parent is not None:
            require(_text(parent) and parent in seen and seen[parent] == pid,
                    'shared unit parent is missing or out of scope')
        seen[uid] = pid
        depth[uid] = 1 if parent is None else depth[parent] + 1
        require(depth[uid] <= 64, 'shared unit nesting exceeds limit')
        span = unit['source_span']
        require(span is None or (isinstance(span, dict) and set(span) == {'start', 'end', 'byte_start', 'byte_end'}
                and all(type(v) is int and v >= 0 for v in span.values())
                and span['start'] <= span['end'] and span['byte_start'] <= span['byte_end']),
                'invalid shared original span')
        attrs = unit['attributes']
        require(isinstance(attrs, dict) and set(attrs) <= {'label', 'level', 'ordered', 'inline',
                'footnote_refs', 'exhibit_id', 'saved_result_id', 'body'}, 'unsupported shared unit attribute')
        for k, v in attrs.items():
            require((type(v) is bool if k in ('ordered', 'inline') else
                     type(v) is int and 1 <= v <= 6 if k == 'level' else
                     isinstance(v, list) and all(_text(x) for x in v) if k == 'footnote_refs' else
                     _text(v)), 'invalid shared unit attribute: ' + k)
        require('body' not in attrs or (unit['kind'] == 'display-math' and not unit['text'] and span is None),
                'a shared formula body must be displayed')
        require(_public_unit_text(unit, record['format']) == unit['text'], 'shared unit contains private notes')
        refs = _rows_by_id(unit['source_refs'], 'source_id', 'shared source references')
        require(all(set(ref) == {'source_id', 'source_sha256'} and sid in sources
                    and ref['source_sha256'] == sources[sid] for sid, ref in refs.items()),
                'shared record references an unapproved source or source version')
    require(active_paragraphs == record['paragraph_ids'] and ids, 'shared unit paragraph coverage differs')
    for response in _rows_by_id(record['reviewer_responses'], 'comment_id', 'shared reviewer responses').values():
        require(set(response) == {'comment_id', 'unit_id', 'generation', 'reason'} and
                _text(response['reason']) and response['unit_id'] in by_id and
                type(response['generation']) is int and response['generation'] == by_id[response['unit_id']]['generation'],
                'shared reviewer response target differs')
    rendered = _genre_io().render_units(units, record['format'], source_format=record['format'])
    require(rendered['text'] == body, 'shared record and manuscript body differ')
    return True


def _check_record_references(run):
    """Resolve current cross-record IDs, without treating historical staleness as corruption."""
    state = run.state
    ids = [p['paragraph_id'] for p in state['blueprint']['paragraphs']]
    require(set(ids) == set(state['paragraphs']), 'record paragraph coverage differs')
    for pid, row in state['paragraphs'].items():
        require(row['paragraph_id'] == pid and row['spec']['paragraph_id'] == pid,
                'record specification paragraph ID differs: ' + pid)
        validate_specification(row['spec'], state['blueprint'], state['sources'])
    annotations = state.get('sentence_annotations')
    if not annotations:
        return []
    units = _sentence_io()
    value = units.current(annotations)
    findings = []
    designs = _design_versions(state)
    if value['pending_intent']:
        pending = value['pending_intent']
        parent = pending['parent_id']
        while parent in value['units']:
            parent = units._parents(value)[parent]
        try:
            run._check_unit_references(parent, pending['intent'])
        except (ValueError, KeyError, TypeError) as exc:
            findings.append({'rule_id': 'pending-intent-reference', 'unit_id': pending['intent']['unit_id'],
                             'generation': None, 'message': str(exc), 'severity': 'error'})
    for pid in value['paragraph_ids']:
        for span in units.compose(annotations, pid)['spans']:
            uid = span['unit_id']
            unit = value['units'][uid]
            try:
                run._check_unit_references(pid, unit)
                a = unit.get('annotation')
                if a:
                    require(set(a['depends_on']) <= set(value['units']) and
                            (not a.get('predecessor_id') or a['predecessor_id'] in value['units']),
                            'annotation references an unknown unit')
                    if 'paragraph_ref' in a:
                        ref = a['paragraph_ref']
                        require(any(ref['blueprint_sha256'] == d['blueprint']['sha256'] and
                                    ref['paragraph_id'] in d['specifications'] for d in designs),
                                'annotation references an unknown paragraph design/version')
                    for ref in a.get('requirements_refs', []):
                        require(any(ref['requirements_sha256'] == (d['blueprint'].get('requirements') or {}).get('sha256')
                                    and ref['requirement_id'] in {r['item_id'] for r in
                                    (d['blueprint'].get('requirements') or {}).get('value', {}).get('requirements', [])}
                                    for d in designs), 'annotation references an unknown requirement/version')
                    require(set(a.get('argument_node_ids', [])) <= {n['node_id'] for d in designs
                            for n in d['blueprint']['argument_structure']['nodes']},
                            'annotation references an unknown argument node')
                    run._check_unit_references(pid, {'source_refs': a['source_refs']})
                    binding = run.contract_binding(pid)
                    if units._annotation_current(value, unit, binding):
                        units.validate_annotation_context(value, state['blueprint'], state['sources'],
                                                          unit_ids=[uid], bindings={pid: binding})
                    else:
                        findings.append({'rule_id': 'annotation-stale', 'unit_id': uid,
                                         'generation': unit['generation'], 'severity': 'warning',
                                         'message': 'Existing annotation needs review against the current unit and design.'})
                attrs = unit['attributes']
                for field, key, id_key in (('saved_result_id', 'research_result', 'result_id'),
                                           ('exhibit_id', 'display_item', 'id')):
                    ident = attrs.get(field)
                    # Imported labels are not necessarily saved-gallery IDs.
                    if ident and (field == 'saved_result_id' or unit.get('source_span') is None):
                        require(any(state['sources'][sid].get(key, {}).get(id_key) == ident
                                    for sid in run._source_ids(pid)), 'unknown ' + field + ': ' + ident)
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                findings.append({'rule_id': 'unit-reference', 'unit_id': uid,
                                 'generation': unit['generation'], 'message': str(exc), 'severity': 'error'})
    return findings


def _verify_writing_state(state, *, observe=None):
    require(state.get('source_origin', 'own') == 'own',
            'received writing projections are not own-author checkpoints')
    _verify_final_checks(state)
    annotations = state.get('sentence_annotations')
    if annotations is not None:
        require(state.get('composition_mode') in ('detailed', 'import'), 'sentence composition mode differs')
        units = _sentence_io()
        units.validate_state(annotations)
        unit_value = units.current(annotations)
        require(set(unit_value['paragraph_ids']) == set(state['paragraphs']),
                'sentence annotation paragraph coverage differs')
        if 'target' in state:
            require(unit_value['pending_intent'] is None, 'submitted packet contains an unconsumed sentence intent')
        for pid, original in state.get('original_paragraphs', {}).items():
            require(units.compose(annotations, pid, revision=1)['text'] == original,
                    'imported original paragraph differs: ' + pid)
        for pid, row in state['paragraphs'].items():
            if row['status'] in ('drafted', 'locally-reviewed', 'integrated', 'globally-reviewed'):
                projection = units.compose(annotations, pid)
                require(projection['text'] == row['text'],
                        'paragraph text differs from its current units: ' + pid)
                writer = row.get('writer')
                if writer and writer.get('execution_kind') != 'preserved-original':
                    task, _ = _record_parts(writer)
                    assigned = task['payload'].get('sentence_annotation')
                    require(task['operation'] == 'writing:paragraph' and isinstance(assigned, dict) and
                            task['payload'].get('sentence_annotation_sha256') == content_hash(assigned) and
                            all(assigned.get(key) == val for key, val in projection.items()),
                            'writer assignment differs from current unit generation or order: ' + pid)
        for result in [*state.get('sections', {}).values(), state.get('manuscript')]:
            if result and result.get('status') == 'integrated':
                require(result.get('unit_span_map') == _unit_span_map(annotations, result['paragraph_ids']),
                        'integration span map differs from its current units')
    else:
        require(state.get('composition_mode', 'legacy') == 'legacy', 'sentence annotation history missing')
    _verify_writing_reviews(state, observe=observe)
    _verify_review_events(state, observe=observe)
    require([e['review_sha256'] for e in state['events'] if e['kind'] == 'writing-review-event'] ==
            [e['sha256'] for e in _review_events(state)], 'review events differ from run history')
    if 'requirements' in state['blueprint'] or state.get('design_history') or state.get('document_id'):
        designs = _design_versions(state)
    else:
        designs = []
    if 'requirements' in state['blueprint']:
        brief = _verify_version(state['blueprint']['requirements'])
        require(brief['original_request'] == state['request'] and brief['authority'] == state['authority'],
                'restored writing requirements differ from request or authority')
    for key in ('manuscript_versions', 'metadata_versions'):
        _verify_revision_history(state.get(key, []))
    for record in state.get('metadata_versions', []):
        _validate_metadata(record['value'])
    if designs:
        for pid, row in state['paragraphs'].items():
            bindings = [row.get('binding'), *(entry.get('binding') for entry in row.get('history', []))]
            if isinstance(row.get('review'), dict):
                bindings.append(row['review'].get('binding'))
            for binding in bindings:
                if isinstance(binding, dict) and 'local_design_sha256' in binding:
                    require(_known_design_binding(state, pid, binding, designs), 'paragraph binding version absent or corrupt: ' + pid)
    if state.get('document_id'):
        _texts(state, ('document_id', 'task_id', 'run_id'), 'document identity')
        require(state.get('manuscript_versions'), 'document identity requires a manuscript version')
        for index, record in enumerate(state.get('manuscript_versions', [])):
            value = record['value']
            require(value['document_id'] == state['document_id'] and value['task_id'] == state['task_id'] and
                    value['run_id'] == state['run_id'] and value['request_sha256'] == state['request_sha256'],
                    'manuscript revision belongs to another research series')
            require(value['parent_sha256'] == (state['manuscript_versions'][index - 1]['sha256'] if index else None),
                    'manuscript parent revision differs')
            raw = base64.b64decode(value['original_bytes'], validate=True)
            require(manuscript_hashes(raw) == value['hashes'], 'manuscript version bytes differ')
            for sid, source in value['sources'].items():
                require(source['sha256'] == sha(source['text']), 'manuscript source version differs: ' + sid)
            require(value['manuscript_sha256'] == value['hashes']['body_sha256'], 'manuscript identity hash differs')
            require(any(value['design_sha256'] == row['blueprint']['sha256'] and
                        value['design_snapshot_sha256'] == row['sha256'] for row in designs), 'manuscript design revision absent')
            require(value['metadata_sha256'] is None or value['metadata_sha256'] in
                    {row['sha256'] for row in state.get('metadata_versions', [])}, 'manuscript metadata revision absent')
    else:
        require(not state.get('manuscript_versions'), 'manuscript history requires a document identity')


class ParagraphRun:
    """Mutable run state with immutable contract and review generations."""

    def __init__(self, state):
        self.state = state
        self._checkpoint_path = None
        self._checkpoint_sha256 = None
        self._loaded_path = None

    @classmethod
    def create(cls, *, run_id, request, authority, author_id, operation, blueprint, specifications,
               sources, rules, execution_kind='single-agent-sequential', original_paragraphs=None,
               editable_ids=None, design_records=(), brief=None, composition_mode='legacy', import_options=None):
        require(operation in OPERATIONS, 'operation requires a registered writing route')
        require(execution_kind in EXECUTION_KINDS, 'execution kind missing')
        require(all(_text(x) for x in (run_id, request, authority, author_id)), 'run identity or authority missing')
        sources = normalize_sources(sources)
        if brief is not None:
            contract = seal_requirements(brief, sources)
            require(blueprint.get('requirements', contract) == contract, 'brief and blueprint requirements differ')
            blueprint = {**blueprint, 'requirements': contract}
        blueprint = seal_blueprint(blueprint, sources)
        if 'requirements' in blueprint:
            adopted = _verify_version(blueprint['requirements'])
            require(adopted['original_request'] == request and adopted['authority'] == authority,
                    'writing requirements change the original request or authority')
            require(blueprint['requirements']['revision'] == 1, 'new run requires first requirement revision')
        validate_rules(rules)
        ids = [p['paragraph_id'] for p in blueprint['paragraphs']]
        require([s.get('paragraph_id') for s in specifications] == ids, 'specification order or coverage differs')
        original = copy.deepcopy(original_paragraphs or {})
        require(set(original) <= set(ids) and all(_text(v) for v in original.values()), 'original paragraph map differs')
        require(composition_mode in ('legacy', 'detailed', 'import'), 'unknown sentence composition mode')
        require(composition_mode != 'import' or set(original) == set(ids), 'import requires every original paragraph')
        require(import_options is None or (composition_mode != 'legacy' and original and
                isinstance(import_options, dict)), 'import options require an annotated original')
        editable = set(ids if editable_ids is None else editable_ids)
        require(editable <= set(ids), 'edit scope contains another paragraph')
        if operation == 'econ-writing:revise':
            require(set(original) == set(ids), 'revision requires every original paragraph')
        if operation in ('econ-writing:translate', 'econ-writing:convert'):
            require(set(original) == set(ids), 'translation and conversion require every original paragraph')
        claimed = set()
        records = {}
        for spec in specifications:
            validate_specification(spec, blueprint, sources)
            props = set(spec['completion']['mandatory_claims'])
            require(not props & claimed, 'proposition assigned to multiple paragraph owners')
            claimed.update(props)
            pid = spec['paragraph_id']
            records[pid] = {'paragraph_id': pid, 'status': 'specified', 'spec': copy.deepcopy(spec),
                            'spec_sha256': content_hash(spec), 'text': original.get(pid),
                            'text_sha256': sha(original[pid]) if pid in original else None,
                            'writer': None, 'assignment': None, 'review': None, 'history': [],
                            'instruction_delivery': [], 'generation': 0, 'repair_count': 0, 'binding': None}
        state = {'schema_version': SCHEMA_VERSION, 'run_id': run_id, 'request': request, 'request_sha256': sha(request),
                 'authority': authority, 'author_id': author_id, 'operation': operation, 'blueprint': blueprint,
                 'sources': sources, 'rules': copy.deepcopy(rules), 'rules_sha256': content_hash(rules),
                 'execution_kind': execution_kind, 'original_paragraphs': original, 'editable_ids': sorted(editable),
                 'paragraphs': records, 'design_records': copy.deepcopy(list(design_records)), 'sections': {},
                 'argument_review': None,
                 'manuscript': None, 'events': [], 'lifecycle': 'active',
                 'publication_status': 'incomplete'}
        if composition_mode != 'legacy':
            units = _sentence_io()
            state['composition_mode'] = composition_mode
            state['sentence_annotations'] = (
                units.import_paragraphs({pid: original.get(pid, '') for pid in ids}, **(import_options or {}))
                if original else units.new_state(ids))
        run = cls(state)
        for pid in ids:
            run.source_ready(pid)
            if pid in original and (operation == 'econ-writing:revise' and pid not in editable):
                records[pid]['status'] = 'drafted'
                records[pid]['writer'] = {'execution_kind': 'preserved-original', 'worker_id': author_id,
                                         'original_sha256': sha(original[pid])}
                if 'requirements' in blueprint:
                    records[pid]['writer']['credited_author'] = _verify_version(blueprint['requirements']).get('credited_author')
                records[pid]['binding'] = run._binding(pid)
        return run

    def _active(self):
        require(self.state['lifecycle'] == 'active', 'paragraph run is not active')

    def _event(self, kind, ids, **details):
        row = {'sequence': len(self.state['events']) + 1, 'kind': kind, 'paragraph_ids': list(ids), **details}
        self.state['events'].append(row)
        if self._checkpoint_path is not None:
            self.save(self._checkpoint_path)
        return row

    def _bp(self, pid):
        return next(p for p in self.state['blueprint']['paragraphs'] if p['paragraph_id'] == pid)

    def _paragraph_ids(self):
        return [p['paragraph_id'] for p in self.state['blueprint']['paragraphs']]

    def _prerequisites(self, pid):
        return _paragraph_dependencies(self.state['blueprint'])[pid]

    def review_argument(self, host, observe):
        self._active()
        argument = _argument_io()
        structural = argument.validate_argument(self.state['blueprint']['argument_structure'], self.state['sources'])
        require(structural['valid'], 'argument semantic review failed: repair current structural source bindings first')
        adapter = _ArgumentHost(host, observe, self.state['execution_kind'], self.state['author_id'])
        result = argument.review_argument(self.state['blueprint']['argument_structure'], self.state['sources'], adapter,
            independent=self.state['execution_kind'] == 'independent-subagent',
            instructions=instruction_packet(self.state['request'], self.state['rules'], event='argument-review'))
        self.state['argument_review'] = result
        self._event('argument-reviewed' if result['valid'] else 'argument-review-failed', self.state['paragraphs'],
                    event_id=result['record']['event_id'])
        return copy.deepcopy(result)

    def _argument_review_current(self):
        result = self.state.get('argument_review')
        return (isinstance(result, dict) and result.get('valid') is True and
                result.get('argument_sha256') == _argument_io().argument_sha256(self.state['blueprint']['argument_structure']))

    def _archive_design(self):
        snapshot = _current_design(self.state)
        history = self.state.setdefault('design_history', [])
        if not history or history[-1] != snapshot:
            history.append(snapshot)

    def _binding(self, pid, *, review_version=False):
        row = self.state['paragraphs'][pid]
        source_ids = self._source_ids(pid)
        binding = {'paragraph_id': pid, 'spec_sha256': row['spec_sha256'],
                   'blueprint_sha256': self.state['blueprint']['sha256'], 'rules_sha256': self.state['rules_sha256'],
                   'request_sha256': self.state['request_sha256'],
                   'sources': {key: self.state['sources'][key]['sha256'] for key in sorted(source_ids)},
                   'dependencies': {key: self.state['paragraphs'][key]['text_sha256'] for key in self._prerequisites(pid)}}
        blueprint = self.state['blueprint']
        if 'requirements' in blueprint:
            binding.update(requirement_sha256=blueprint['requirements']['sha256'],
                           audience=audience_binding(blueprint['requirements']),
                           local_design_sha256=content_hash(_projection(blueprint, row['spec'], pid)),
                           requirement_ids=self._bp(pid).get('requirement_ids', []),
                           scope_ids=self._bp(pid).get('scope_ids', []),
                           proposition_ids=row['spec']['proposition_order'])
        if review_version:
            annotations = self.state.get('sentence_annotations')
            binding.update(design_snapshot_sha256=_current_design(self.state)['sha256'],
                           annotation_sha256=_sentence_io().state_hash(annotations) if annotations else None,
                           unit_generations={r['unit_id']: r['generation'] for r in self.compose_units(pid)['spans']}
                           if annotations else {})
        return binding

    def _binding_matches(self, pid, binding):
        current = self._binding(pid)
        if binding == current:
            return True
        if not isinstance(binding, dict) or 'local_design_sha256' not in current:
            return False
        if any(binding.get(k) != current[k] for k in ('paragraph_id', 'rules_sha256', 'request_sha256',
                                                       'sources', 'dependencies', 'local_design_sha256',
                                                       'requirement_ids', 'scope_ids', 'proposition_ids')):
            return False
        return _known_design_binding(self.state, pid, binding)

    def audience_diagnostics(self, paragraph_ids):
        requirements = self.state['blueprint'].get('requirements')
        if requirements is None:
            return {}
        return {**audience_binding(requirements),
                'explanation_reasons': {pid: self._bp(pid)['audience_explanation_reason']
                                        for pid in paragraph_ids if _text(self._bp(pid).get('audience_explanation_reason'))}}

    def contract_binding(self, paragraph_id):
        """Shared frozen requirement, audience, scope and proposition identity for sentence intent and review."""
        return copy.deepcopy(self._binding(paragraph_id))

    def binding_status(self, paragraph_id, binding):
        current = self._binding_matches(paragraph_id, binding)
        return {'current': current, 'known_version': current or _known_design_binding(self.state, paragraph_id, binding),
                'paragraph_id': paragraph_id, 'binding': self.contract_binding(paragraph_id)}

    def compose_units(self, paragraph_id, revision=None):
        """Restore the text and original-coordinate map of a paragraph's selected unit revision."""
        require('sentence_annotations' in self.state, 'sentence annotations are not enabled')
        return _sentence_io().compose(self.state['sentence_annotations'], paragraph_id, revision=revision)

    def unit_diagnostics(self, revision=None):
        """Report structural correspondence findings for the selected unit version."""
        require('sentence_annotations' in self.state, 'sentence annotations are not enabled')
        units = _sentence_io()
        return units.structure_diagnostics(units.current(self.state['sentence_annotations'], revision))

    def _record_writing_review(self, key, record, ids):
        """Append atomically through the existing checkpoint owner."""
        history = self.state.get('writing_review', {'diagnoses': [], 'proposals': []})
        if record in history[key]:
            return copy.deepcopy(record)
        old_state = copy.deepcopy(self.state)
        try:
            self.state['writing_review'] = {**history, key: history[key] + [copy.deepcopy(record)]}
            self._event('writing-' + key, ids, review_sha256=record['sha256'])
        except Exception:
            self.state = old_state
            raise
        return copy.deepcopy(record)

    def core_reading_view(self, paragraph_ids=None):
        """Readable core plus indispensable supporting evidence; no original text is edited."""
        annotations = self.state.get('sentence_annotations')
        require(annotations is not None, 'core view requires sentence annotations')
        ids = self._paragraph_ids() if paragraph_ids is None else list(paragraph_ids)
        graph = self.state['blueprint']['argument_structure']
        return {pid: _sentence_io().core_view(annotations, pid, graph=graph,
                  spec=self.state['paragraphs'][pid]['spec'], binding=self.contract_binding(pid)) for pid in ids}

    def freeze_writing_diagnosis(self, paragraph_ids=None, *, assessments=(), project=None,
                                path='manuscript.md', genre=None, outline=None, host=None, observe=None):
        """Freeze raw, mechanical candidates and explicit semantic judgments before repairs."""
        self._active()
        ids = self._paragraph_ids() if paragraph_ids is None else list(paragraph_ids)
        snapshot = _review_input(self, ids)
        text, spans, units = snapshot['text'], snapshot['spans'], snapshot['units']
        blueprint = self.state['blueprint']
        annotation_state = self.state['sentence_annotations']
        annotation_value = _sentence_io().current(annotation_state)
        slop = _prose_io()
        policy = _review_policy(self)
        project = project if isinstance(project, dict) else slop.resolve(project or Path.cwd())
        profile = self.state['rules']['profile']
        profile = profile if isinstance(profile, str) else None
        # The provider already owns display parsing and candidate/exemption rules.
        # CRLF/BOM normalization is resolved by the provider, not a second scan.
        report = slop.review_report(text, path, project, genre=genre, profile=profile, policy=policy)
        ledger = []
        by_uid = {span['unit_id']: span for span in spans}

        def emit(kind, target, reason, evidence):
            row = _seal_diagnosis(snapshot, kind, target, reason, evidence)
            if row not in ledger:
                ledger.append(row)

        def unit_target(uid):
            span = by_uid[uid]
            return _target(text, span['start'], span['end'])

        paragraph_targets = {}
        offset = 0
        for pid in ids:
            para = snapshot['paragraphs'][pid]
            paragraph_targets[pid] = _target(text, offset, offset + len(para))
            offset += len(para) + 2

        for candidate in report['candidates']:
            target = _target(text, candidate['raw_start'], candidate['raw_end'])
            require(target['quote'] == candidate['original_text'], 'common candidate quote differs from input')
            owners = _target_units(snapshot, target)
            pids = sorted({by_uid[ref['unit_id']]['paragraph_id'] for ref in owners})
            emit('expression', target, candidate['reason'], {
                'candidate': candidate, 'protected': _overlapping_protection(report, target),
                'bindings': {pid: snapshot['bindings'][pid] for pid in pids},
                'definition_refs': {pid: self.state['paragraphs'][pid]['spec']['terminology']['adopted_definitions']
                                    for pid in pids},
                'argument_node_ids': [self.state['paragraphs'][pid]['spec']['argument_node_id'] for pid in pids],
                'judgment': 'candidate'})

        # Use declared links and adopted graph nodes; a classifier's tag is not
        # evidence that the sentence actually establishes a proposition.
        core = self.core_reading_view(ids)
        paragraphs_review, requirement_units, claim_units = {}, {}, {}
        for pid in ids:
            spec = self.state['paragraphs'][pid]['spec']
            binding = snapshot['bindings'][pid]
            functions = core[pid]['diagnostics']
            paragraphs_review[pid] = {'function_diagnostics': functions, 'core': core[pid]}
            preceding = []
            prior_gains = {}
            for span in spans:
                if span['paragraph_id'] != pid or span['end'] <= span['start']:
                    continue
                uid = span['unit_id']
                unit = units[uid]
                annotation = unit.get('annotation') or {}
                target = unit_target(uid)
                intent = unit.get('intent') or {}
                intent_body = intent.get('intent', intent)
                for cid in unit['claim_ids']:
                    claim_units.setdefault(cid, []).append(uid)
                annotation_current = _sentence_io()._annotation_current(annotation_value, unit, binding)
                if annotation_current and annotation.get('label_status') == 'adopted':
                    for ref in annotation.get('requirements_refs', []):
                        requirement_units.setdefault(ref['requirement_id'], []).append(uid)
                    for cid in annotation.get('argument_node_ids', []):
                        claim_units.setdefault(cid, []).append(uid)
                if unit['kind'] != 'sentence':
                    if unit['kind'] == 'heading':
                        emit('heading', target, 'Compare heading information with the section claim and core text.',
                             {'planned_claim': self._bp(pid)['central_proposition'],
                              'section_core': {other: core[other] for other in ids
                                               if self._bp(other)['section_id'] == self._bp(pid)['section_id']},
                              'central_question': blueprint['central_question'],
                              'reader': blueprint['reader'], 'judgment': 'review-required'})
                    if not annotation_current:
                        emit('element-purpose', target, 'Record what this element contributes to the reader.',
                             {'kind': unit['kind'], 'judgment': 'candidate'})
                    continue
                if not intent_body or not _text(intent_body.get('reader_gain')):
                    emit('intent-increment', target, 'Reader gain or its recorded intent is absent.',
                         {'intent': intent, 'paragraph_claim': spec['central_proposition'], 'judgment': 'candidate'})
                else:
                    gain = ' '.join(intent_body['reader_gain'].casefold().split())
                    if gain in prior_gains:
                        emit('intent-increment', target, 'An earlier sentence declares the same reader gain.',
                             {'intent': intent, 'earlier': unit_target(prior_gains[gain]), 'judgment': 'candidate'})
                    prior_gains[gain] = uid
                    if 'intent' in intent:
                        check = _sentence_io().review_intent(intent_body, uid, preceding=preceding)
                        if check['candidates']:
                            emit('intent-increment', target, 'Reassess the increment and paragraph design.',
                                 {'intent_review': check, 'intent': intent, 'judgment': 'candidate'})
                    if unit.get('deviation'):
                        emit('intent-realization', target, 'Actual text has a recorded deviation from intent.',
                             {'intent': intent, 'deviation': unit['deviation'], 'judgment': 'candidate'})
                if not annotation_current:
                    emit('primary-role', target, 'Current sentence function has not been classified on this version.',
                         {'annotation': annotation, 'intent': intent, 'judgment': 'candidate'})
                else:
                    roles = annotation.get('roles', [])
                    if len(roles) >= 3:
                        exception = annotation.get('exception_reason')
                        emit('role-overload', target, 'Check whether the primary and subsidiary functions can be separated.',
                             {'roles': roles, 'intent': intent, 'exception_reason': exception,
                              'judgment': 'candidate'})
                    if intent_body.get('role') and roles and roles[0] != intent_body['role']:
                        emit('primary-role', target, 'Primary function differs from the recorded intent.',
                             {'roles': roles, 'intent': intent, 'judgment': 'candidate'})
                predecessor = preceding[-1] if preceding else None
                if predecessor is not None:
                    # Review the actual preceding proposition; do not infer
                    # causal validity or contrast solely from a conjunction.
                    import regulated_prose
                    usage = getattr(regulated_prose, '_USAGE', {})
                    markers = []
                    for language, patterns in usage.items():
                        for match in re.finditer(patterns['connective'], unit['text'], re.I):
                            marker = _target(text, span['start'] + match.start(), span['start'] + match.end())
                            if not _overlapping_protection(report, marker) and marker not in markers:
                                markers.append(marker)
                    emit('connection', target, 'Check the relation against the preceding and current propositions.',
                         {'previous': unit_target(predecessor['unit_id']), 'relation': annotation.get('relation'),
                          'connectives': markers, 'intent': intent, 'judgment': 'review-required'})
                preceding.append(unit)
                if blueprint.get('requirements') and not (annotation_current and annotation.get('requirements_refs')):
                    emit('requirement-coverage', target, 'Sentence has no current requirement link; inspect its contribution.',
                         {'unit_id': uid, 'judgment': 'candidate'})
            # Consume W09's function diagnostics, retaining their rationale.
            for item in functions:
                uid = item.get('unit_id')
                target = unit_target(uid) if uid in by_uid and by_uid[uid]['start'] < by_uid[uid]['end'] else paragraph_targets[pid]
                emit('core-necessity', target, item.get('reason') or item.get('code', 'Review core and supporting material.'),
                     {'function_diagnostic': item, 'judgment': 'candidate'})

        requirement_plan = requirement_coverage(blueprint)
        for pid in ids:
            for rid in self._bp(pid).get('requirement_ids', []):
                if rid not in requirement_plan['noncontent_requirements'] and not requirement_units.get(rid):
                    emit('requirement-coverage', paragraph_targets[pid],
                         'Required content has no adopted sentence or element correspondence.',
                         {'requirement_id': rid, 'judgment': 'candidate'})
            for cid in self.state['paragraphs'][pid]['spec']['completion']['mandatory_claims']:
                if not claim_units.get(cid):
                    emit('argument-coverage', paragraph_targets[pid],
                         'Mandatory proposition has no unit correspondence.',
                         {'claim_id': cid, 'judgment': 'candidate'})
        if set(ids) == set(self.state['paragraphs']):
            for rid in requirement_plan['missing_content_requirements']:
                emit('requirement-coverage', _target(text, 0, len(text)),
                     'Content requirement has no planned paragraph.', {'requirement_id': rid, 'judgment': 'candidate'})

        # Existing claim coverage identifies unregistered material with quantity,
        # inference, evidence and theoretical signals, independently of labels.
        import research_evidence
        claims = [{'id': cid, 'target': unit_target(uid)} for cid, owners in claim_units.items()
                  for uid in dict.fromkeys(owners) if by_uid[uid]['start'] < by_uid[uid]['end']]
        scopes = [unit_target(span['unit_id']) for span in spans
                  if span['kind'] == 'sentence' and span['end'] > span['start']]
        claim_coverage = research_evidence.claim_coverage(text, claims, {'spans': scopes})
        for item in claim_coverage['unregistered']:
            emit('argument-coverage', item['target'], 'Review the unregistered substantive claim.',
                 {**item, 'judgment': 'candidate'})

        # Paragraph word overlap is a retrieval cue only. The shared content
        # tokenizer masks protected markup and keeps academic terminology.
        previous = {}
        for pid in ids:
            row = paragraph_targets[pid]
            current_words = slop.content_words(row['quote'])
            for earlier, old_words in previous.items():
                ratio = len(current_words & old_words) / len(current_words) if current_words else 0
                repeated = ' '.join(row['quote'].split()) == ' '.join(paragraph_targets[earlier]['quote'].split())
                if repeated or len(current_words) >= 15 and ratio >= .4:
                    emit('repetition', row, 'Compare repeated wording with any new specification, population or result.',
                         {'earlier': paragraph_targets[earlier], 'shared_word_ratio': ratio,
                          'word_count': len(current_words), 'added_information': 'owner-judgment-required',
                          'judgment': 'candidate'})
            previous[pid] = current_words

        # Reverse outline remains the argument owner's semantic operation.
        manuscript_rows = [{'paragraph_id': pid, 'section_id': self._bp(pid)['section_id'],
                            'text': snapshot['paragraphs'][pid]} for pid in ids]
        if host is not None:
            require(observe is not None and outline is None, 'reverse outline needs a host observer or saved outline')
            adapter = _ArgumentHost(host, observe, self.state['execution_kind'], self.state['author_id'])
            outline = _argument_io().reverse_outline(manuscript_rows, adapter,
                instructions=instruction_packet(self.state['request'], self.state['rules'], event='reverse-outline'))
        if outline is None:
            prior = (self.state.get('manuscript') or {}).get('reverse_outline')
            if prior and prior.get('manuscript') == manuscript_rows:
                outline = prior
        if outline is not None:
            argument = _argument_io()
            require(outline.get('manuscript') == manuscript_rows and
                    outline.get('manuscript_sha256') == argument.sha256(manuscript_rows) and
                    outline.get('outline_sha256') == argument.sha256({k: v for k, v in outline.items()
                                                                     if k not in ('record', 'outline_sha256')}),
                    'reverse outline belongs to another or modified manuscript')
            require(len(outline['paragraphs']) == len(ids) and {row['paragraph_id'] for row in outline['paragraphs']} == set(ids),
                    'reverse outline paragraph coverage differs')
            for row in outline['paragraphs']:
                pid = row['paragraph_id']
                for span in row['text_spans']:
                    _span(span, snapshot['paragraphs'][pid], 'reverse outline')
                paragraphs_review[pid]['reverse_outline'] = row
                paragraphs_review[pid]['planned_claim'] = self._bp(pid)['central_proposition']

        for item in assessments:
            _fields(item, ('kind', 'target', 'reason', 'evidence'), 'semantic assessment')
            require(item['kind'] in WRITING_ASSESSMENTS and isinstance(item['evidence'], dict)
                    and not {'repair', 'replacement', 'options'} & (set(item) | set(item['evidence'])),
                    'invalid semantic diagnosis or premature repair')
            related_refs = []
            for related in item['evidence'].get('related_targets', []):
                _span(related, text, 'related diagnosis target')
                related_refs.extend(_target_units(snapshot, related))
            evidence = {**item['evidence'], 'judgment': 'reviewer'}
            if related_refs:
                evidence['related_unit_refs'] = list({row['unit_id']: row for row in related_refs}.values())
            require('related_unit_refs' not in item['evidence'] or
                    item['evidence']['related_unit_refs'] == evidence.get('related_unit_refs'),
                    'related diagnosis unit references differ')
            emit(item['kind'], item['target'], item['reason'], evidence)
        body = {'input': snapshot, 'candidates': ledger, 'prose_report': report,
                'prose_context': {'project_root': project.get('root'), 'project_source': project.get('source')},
                'coverage': {'requirements': requirement_plan, 'requirement_units': requirement_units,
                             'claim_units': claim_units, 'claims': claim_coverage},
                'paragraph_reviews': paragraphs_review, 'reverse_outline': outline}
        record = {**body, 'sha256': content_hash(body)}
        _validate_diagnosis(record)
        return self._record_writing_review('diagnoses', record, ids)

    def writing_diagnosis_current(self, record):
        """Historical reviews remain readable but cannot authorize a new repair of changed input."""
        try:
            _validate_diagnosis(record)
            if record['input'] != _review_input(self, record['input']['paragraph_ids']):
                return False
            report = record['prose_report']
            if report['rule_sha256'] != content_hash(_review_policy(self)):
                return False
            project = record.get('prose_context', {})
            root, source = project.get('project_root'), project.get('project_source')
            if root and Path(root).is_dir():
                if _prose_io().resolve(root, source)['sha256'] != report['lexicon']['sha256']:
                    return False
            elif source:
                return False
            return True
        except (ValueError, KeyError, TypeError, OSError):
            return False

    def record_writing_proposals(self, diagnosis_sha256, proposals):
        """Record separate, review-only options tied to a frozen and still current diagnosis."""
        self._active()
        diagnosis = next((row for row in self.state.get('writing_review', {}).get('diagnoses', [])
                          if row['sha256'] == diagnosis_sha256), None)
        require(diagnosis is not None and self.writing_diagnosis_current(diagnosis),
                'frozen diagnosis absent, stale or corrupt')
        body = {'diagnosis_sha256': diagnosis_sha256, 'proposals': copy.deepcopy(proposals)}
        record = {**body, 'sha256': content_hash(body)}
        _validate_proposals(record, diagnosis)
        return self._record_writing_review('proposals', record, diagnosis['input']['paragraph_ids'])

    def _append_review_event(self, event, **details):
        self._active()
        history = self.state.get('writing_review', {'diagnoses': [], 'proposals': []})
        events = history.get('events', [])
        record = _seal_review_event(events, {'event': event, 'recorded_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), **copy.deepcopy(details)})
        old_state = copy.deepcopy(self.state)
        try:
            self.state['writing_review'] = {**history, 'events': events + [record]}
            _verify_review_events(self.state)
            self._event('writing-review-event', [], review_sha256=record['sha256'], review_event=event)
        except Exception:
            self.state = old_state
            raise
        return copy.deepcopy(record)

    def review_target(self, kind, ident, generation=None):
        if generation is None:
            result = _current_review_target(self.state, kind, ident)
            require(result is not None, 'current review target absent')
            return result
        matches = [target for target, _ in _review_targets(self.state, kind, ident)
                   if target['generation'] == generation]
        require(matches and all(row == matches[0] for row in matches), 'target generation absent or ambiguous')
        return copy.deepcopy(matches[0])

    def record_comment(self, target, *, comment_id, reviewer_id, original, diagnostic_id, research_review=None):
        """Freeze comments on a sentence, requirement or paragraph design, never edit the original."""
        _target_value(self.state, target)
        if research_review is not None:
            _texts(research_review, ('review_sha256', 'finding_id'), 'research evidence review reference')
        # A W4 diagnostic ID is linked to its original unit generation. External
        # review IDs may instead refer to a human review or research review round.
        for record in self.state.get('writing_review', {}).get('diagnoses', []):
            for diagnostic in record['candidates']:
                if diagnostic['diagnosis_id'] == diagnostic_id:
                    require(target['kind'] == 'unit' and any(
                        ref['unit_id'] == target['id'] and ref['generation'] == target['generation']
                        for ref in diagnostic['unit_refs']), 'diagnostic belongs to another target generation')
        return self._append_review_event('comment', comment_id=comment_id, reviewer_id=reviewer_id,
                                         target=target, original=original, diagnostic_id=diagnostic_id,
                                         target_at_open=_current_review_target(self.state, target['kind'], target['id']),
                                         research_review=research_review)

    def comment_status(self, comment_id):
        result = _comment_projection(_review_events(self.state), comment_id)
        target = result['target']
        current = _current_review_target(self.state, target['kind'], target['id'])
        result['current'] = current == target
        if current is None:
            result['status'] = 'orphan'
        elif result['status'] in ('accepted', 'rejected', 'review-ready'):
            changed = (current != target if target['kind'] == 'unit' else
                       any(t['generation'] > target['generation'] and t['sha256'] != target['sha256']
                           for t, _ in _review_targets(self.state, target['kind'], target['id'])))
            if changed:
                result['status'] = 'reopened'
        events = _review_events(self.state)
        revision = next((r for r in reversed(events) if r['event'] == 'revision'
                         and r['comment_id'] == comment_id and r['acceptance_sha256'] == result['accepted_sha256']), None)
        if revision and revision['status'] == 'research-reassessment-required':
            result['status'] = 'reopened'
        elif revision and revision['after'] == current:
            rechecked = any(r['event'] == 'recheck' and r['revision_sha256'] == revision['sha256']
                            and r['design_sha256'] == _current_design(self.state)['sha256'] for r in events)
            result['status'] = 'accepted' if rechecked else 'reopened'
        return result

    def review_comment(self, comment_id, action, *, actor_id, expected_sha256, reason, authority,
                       proposal=None, target=None, evidence=None, learning_consent=False):
        require(action in REVIEW_ACTIONS, 'unknown comment action')
        current = self.comment_status(comment_id)
        if action in ('accept', 'reject', 'review-ready', 'propose'):
            require(current['current'], 'comment target is stale; migrate and re-review')
        if action == 'migrate':
            require(target == _current_review_target(self.state, target['kind'], target['id']),
                    'migration must name an active target generation')
        return self._append_review_event(action, comment_id=comment_id, actor_id=actor_id,
            expected_sha256=expected_sha256, reason=reason, authority=authority, proposal=proposal,
            target=target, target_at_action=_current_review_target(self.state, current['target']['kind'], current['target']['id']),
            evidence=_review_evidence(self.state, evidence) if evidence is not None else None,
            learning_consent=learning_consent)

    def editing_packet(self, *, project=None, genre=None, field=None):
        """Private version-fixed handoff to an editor, distinct from the public reader packet."""
        snapshot = _review_input(self, self._paragraph_ids())
        slop = _prose_io()
        resolved = project if isinstance(project, dict) else slop.resolve(project or Path.cwd())
        brief = self.state['blueprint'].get('requirements')
        path = (_sentence_io().current(self.state['sentence_annotations']).get('import_record') or {}).get('path', 'manuscript.md')
        report = slop.review_report(snapshot['text'], path, resolved, genre=genre, field=field,
                                    profile=self.state['rules']['profile'] if isinstance(self.state['rules']['profile'], str) else None,
                                    policy=_review_policy(self))
        unit_candidates = []
        for candidate in report['candidates']:
            target = _target(snapshot['text'], candidate['raw_start'], candidate['raw_end'])
            unit_candidates.append({'candidate_id': candidate['candidate_id'], 'span': target,
                                    'unit_refs': _target_units(snapshot, target), 'decision': 'pending',
                                    'reason': candidate['reason']})
        body = {**snapshot, 'reader': self.state['blueprint']['reader'],
                'purpose': self.state['blueprint']['purpose'], 'authority': self.state['authority'],
                'requirements': copy.deepcopy(brief), 'design': _current_design(self.state),
                'design_sha256': _current_design(self.state)['sha256'],
                'review_bindings': {pid: self._binding(pid, review_version=True) for pid in snapshot['paragraph_ids']},
                'manuscript_sha256': sha(snapshot['text']), 'sources': copy.deepcopy(self.state['sources']),
                'prose_report': report, 'unit_candidates': unit_candidates, 'genre': genre, 'field': field, 'path': path,
                'lexicon_project_root': str(resolved.get('root', Path.cwd())),
                'lexicon_source': resolved.get('source')}
        packet = {**body, 'sha256': content_hash(body)}
        if not any(r['event'] == 'editing-packet' and r['packet'] == packet for r in _review_events(self.state)):
            self._append_review_event('editing-packet', packet=packet)
        return packet

    def _check_editing_packet(self, packet):
        require(any(r['event'] == 'editing-packet' and r['packet'] == packet for r in _review_events(self.state)),
                'editing packet not frozen in review history')
        _verify_editing_packet(self.state, packet)
        current = _review_input(self, self._paragraph_ids())
        require(all(packet.get(key) == val for key, val in current.items()) and
                packet['design_sha256'] == _current_design(self.state)['sha256'] and
                packet['sources'] == self.state['sources'] and packet['manuscript_sha256'] == sha(current['text']),
                'editing packet is stale; renew diagnosis and comparison')
        require(packet['prose_report']['input_sha256'] == sha(current['text']) and
                packet['prose_report']['rule_sha256'] == content_hash(_review_policy(self)),
                'editing packet expression result differs')
        root = packet['lexicon_project_root']
        require(_prose_io().resolve(root, packet['lexicon_source'])['sha256'] ==
                packet['prose_report']['lexicon']['sha256'], 'editing packet dictionary changed')

    def apply_revision(self, comment_id, *, expected_sha256, packet, reason, authority,
                       restore_generation=None, automatic=False):
        """Apply an accepted edit through the existing unit transition, or return it for research review."""
        self._active()
        require(_text(reason) and _text(authority), 'revision reason and authority required')
        self._check_editing_packet(packet)
        comment = _comment_projection(_review_events(self.state), comment_id)
        require(comment['latest_sha256'] == expected_sha256 and comment['status'] == 'accepted',
                'revision requires the current accepted comment event')
        target = comment['target']
        require(target['kind'] == 'unit', 'requirement or design changes use the adopted design update')
        uid = target['id']
        before = self.review_target('unit', uid)
        annotations = self.state['sentence_annotations']
        value = _sentence_io().current(annotations)
        unit = value['units'][uid]
        require(unit['kind'] not in ('code', 'raw') and not value['order'].get(uid), 'revision requires one visible leaf unit')
        pid, _ = _sentence_io()._placement(value, uid)
        require(pid in self.state['editable_ids'], 'revision outside author edit scope')
        prior_revisions = [r for r in _review_events(self.state) if r['event'] == 'revision'
                           and r['comment_id'] == comment_id and r['status'] == 'applied']
        if restore_generation is None:
            require(before == target and not prior_revisions, 'accepted proposal no longer targets the current sentence')
            replacement = (comment['proposal'] or {}).get('replacement')
            require(isinstance(replacement, str), 'accepted comment has no sentence replacement')
        else:
            require(prior_revisions and prior_revisions[-1]['after'] == before,
                    'restoration must follow the recorded revision of the same unit')
            restoration = self.review_target('unit', uid, restore_generation)
            require(restoration['generation'] < before['generation'] and any(
                r['before'] == restoration and r['design_sha256'] == packet['design_sha256'] and
                self._binding_matches(pid, r['binding']) for r in prior_revisions),
                'restoration requires a recorded baseline under the current adopted design')
            replacement = _target_value(self.state, restoration)
        automatic_count = sum(r['event'] == 'revision' and r.get('automatic') and
                              r.get('status') == 'applied' and r['before']['id'] == uid
                              for r in _review_events(self.state))
        require(not automatic or automatic_count < 2 or restore_generation is not None,
                'automatic style repair limit reached; retain unresolved diagnoses')
        require(replacement != unit['text'], 'revision has no text change')
        import revision_diff
        import claim_record
        old, new = unit['text'], replacement
        new_unit = {**unit, 'text': new, 'generation': unit['generation'] + 1}
        def registered(row):
            return [{**{k: row[k] for k in ('unit_id', 'kind', 'text', 'generation', 'claim_ids', 'replaces')},
                     'start': 0, 'end': len(row['text']), 'paragraph_id': pid}]
        diff = revision_diff.compare_revisions(old, new, old_path=packet['path'], new_path=packet['path'],
                    old_units=registered(unit), new_units=registered(new_unit) if new else [])
        meaning = claim_record.review_revision_meaning(diff, old_annotations={uid: unit}, new_annotations={uid: new_unit} if new else {},
                    brief=self.state['blueprint'].get('requirements', {}).get('value'))
        # A change in adopted quantities, citation, population, polarity, actors,
        # identification or evidentiary certainty is a candidate for economic
        # reassessment rather than an automatic copyedit.
        substantive = [row for row in diff['candidates']
                       if row['kind'] in ('quantity', 'registered') or
                       (row['kind'] == 'protected' and ('citation' in row['subkind'] or row['severity'] == 'block'))]
        substantive.extend(row for row in meaning['candidates'] if row['subkind'] not in
                           ('wording', 'function', 'argument_position', 'unspecified_mechanism', 'actor_ambiguous', 'argument_link'))
        blocked = bool(substantive or meaning['contradictions'] or
                       (not new and (unit['claim_ids'] or unit['source_refs']))) and restore_generation is None
        basis_diff = None
        if restore_generation is not None:
            basis_diff = revision_diff.compare_revisions(replacement, new)
        old_state = copy.deepcopy(self.state)
        checkpoint = self._checkpoint_path
        self._checkpoint_path = None
        try:
            if not blocked:
                intent = unit.get('intent')
                if not new:
                    self.apply_unit_change({'op': 'retire', 'unit_ids': [uid], 'reason': reason,
                                            'authority': authority}, expected_sha256=_sentence_io().state_hash(annotations))
                elif unit['kind'] == 'sentence' and (self.state['composition_mode'] == 'detailed' or (intent and 'intent' in intent)):
                    old_intent = (intent or {}).get('intent', {})
                    versions = [v['value']['pending_intent'] for v in annotations['history']]
                    version = max((v['intent']['intent_version'] for v in versions if v and
                                   v['intent']['unit_id'] == uid), default=0)
                    declaration = {k: v for k, v in old_intent.items()
                                   if k not in ('unit_id', 'origin', 'binding', 'intent_version')}
                    declaration.update(reader_gain=declaration.get('reader_gain') or reason,
                                       claim_ids=unit['claim_ids'], source_refs=unit['source_refs'],
                                       depends_on=declaration.get('depends_on', []), intent_version=version + 1)
                    parent = _sentence_io()._parents(value)[uid]
                    sealed = self.freeze_sentence_intent(pid, uid, declaration,
                                expected_sha256=_sentence_io().state_hash(annotations), parent_id=parent)
                    self.accept_sentence(uid, new, intent_sha256=sealed['value']['pending_intent']['sha256'],
                        expected_sha256=sealed['sha256'], attributes=unit['attributes'], reason=reason, authority=authority)
                else:
                    self.apply_unit_change({'op': 'update', 'unit_id': uid, 'patch': {'text': new, 'intent': intent},
                                            'reason': reason, 'authority': authority},
                                           expected_sha256=_sentence_io().state_hash(annotations))
                if automatic and restore_generation is None:
                    self.state['paragraphs'][pid]['repair_count'] += 1
            else:
                self.invalidate('argument-change', [pid], reason='The accepted candidate changes a scientific claim; return to research review.')
            after = _current_review_target(self.state, 'unit', uid)
            event = self._append_review_event('revision', comment_id=comment_id, acceptance_sha256=comment['accepted_sha256'],
                comment_head_sha256=expected_sha256,
                before=before, after=after, paragraph_id=pid, proposed_text=new, diff=diff, meaning=meaning,
                research_candidates=substantive, packet_sha256=packet['sha256'],
                design_sha256=packet['design_sha256'], requirement_sha256=(packet['requirements'] or {}).get('sha256'),
                binding=packet['bindings'][pid], annotation_sha256=_sentence_io().state_hash(self.state['sentence_annotations']),
                original_intent=unit.get('intent'), original_tags=unit.get('annotation'),
                reason=reason, authority=authority, automatic=automatic, restore_generation=restore_generation,
                baseline_diff=basis_diff, status='research-reassessment-required' if blocked else 'applied')
            if checkpoint is not None:
                self.save(checkpoint)
            return event
        except Exception:
            self.state = old_state
            raise
        finally:
            self._checkpoint_path = checkpoint

    def record_recheck(self, revision_sha256, *, reviewer_id, reason, evidence):
        revision = next((r for r in _review_events(self.state) if r['sha256'] == revision_sha256
                         and r['event'] == 'revision'), None)
        require(revision is not None and revision['status'] == 'applied', 'recheck requires applied revision')
        require(revision['after'] == _current_review_target(self.state, 'unit', revision['before']['id']),
                'revision is no longer the current generation')
        require(revision['design_sha256'] == _current_design(self.state)['sha256'] and
                self._binding_matches(revision['paragraph_id'], revision['binding']),
                'adopted design or evidence changed; review against the new contract')
        _texts({'reviewer_id': reviewer_id, 'reason': reason}, ('reviewer_id', 'reason'), 'recheck')
        refs = _review_evidence(self.state, evidence)
        if revision['after'] is not None:
            require(any(ref.get('unit_id') == revision['after']['id'] and ref.get('generation') == revision['after']['generation']
                        for ref in refs), 'recheck needs the current edited unit as evidence')
        else:
            current = {r['unit_id']: r['generation'] for r in self.compose_units(revision['paragraph_id'])['spans']}
            require(any(current.get(ref.get('unit_id')) == ref.get('generation') and 'unit_id' in ref
                        for ref in refs), 'deletion recheck requires the remaining paragraph as evidence')
        import revision_diff
        import claim_record
        baseline = (self.review_target('unit', revision['before']['id'], revision['restore_generation'])
                    if revision['restore_generation'] is not None else revision['before'])
        original = _target_value(self.state, baseline)
        current_text = _target_value(self.state, revision['after']) if revision['after'] else ''
        editing = next(r['packet'] for r in _review_events(self.state) if r['event'] == 'editing-packet'
                       and r['packet']['sha256'] == revision['packet_sha256'])
        kind = editing['units'][baseline['id']]['kind']
        def registered(target, text):
            return [{'unit_id': target['id'], 'generation': target['generation'], 'kind': kind,
                     'start': 0, 'end': len(text)}] if target and text else []
        recheck_diff = revision_diff.compare_revisions(original, current_text, old_path=editing['path'],
            new_path=editing['path'], old_units=registered(baseline, original),
            new_units=registered(revision['after'], current_text))
        recheck_meaning = claim_record.review_revision_meaning(recheck_diff)
        return self._append_review_event('recheck', revision_sha256=revision_sha256, target=revision['after'],
            baseline=baseline, diff=recheck_diff, meaning=recheck_meaning,
            reviewer_id=reviewer_id, reason=reason, evidence=refs,
            design_sha256=_current_design(self.state)['sha256'], binding=self.contract_binding(revision['paragraph_id']))

    def revision_status(self):
        events = _review_events(self.state)
        revisions = [r for r in events if r['event'] == 'revision']
        rechecked = {r['revision_sha256'] for r in events if r['event'] == 'recheck'}
        comments = [self.comment_status(r['comment_id']) for r in events if r['event'] == 'comment']
        candidates = {}
        for event in events:
            if event['event'] == 'editing-packet':
                candidates.update({d['candidate_id']: d for d in event['packet']['unit_candidates']})
        for record in self.state.get('writing_review', {}).get('diagnoses', []):
            candidates.update({d['diagnosis_id']: d for d in record['candidates']})
        dispositions = {}
        for ident, candidate in candidates.items():
            attached = [c for c in comments if c['diagnostic_id'] == ident]
            reasons = [r['reason'] for r in events if r['event'] in ('accept', 'reject', 'respond', 'reopen')
                       and r['comment_id'] in {c['comment_id'] for c in attached}]
            dispositions[ident] = {'candidate': candidate, 'comments': attached,
                'reasons': reasons or [candidate['reason']], 'resolved': bool(attached) and
                all(c['status'] in ('accepted', 'rejected') for c in attached)}
        return {'candidate_dispositions': dispositions, 'revisions': [{**r, 'rechecked': r['sha256'] in rechecked and
                               _current_review_target(self.state, r['before']['kind'], r['before']['id']) == r['after'] and
                               r['design_sha256'] == _current_design(self.state)['sha256']} for r in revisions],
                'remaining_comments': [c for c in comments if c['status'] not in ('accepted', 'rejected')],
                'remaining_reader_findings': [r for r in self.reader_review_status() if r['status'] not in ('accepted', 'rejected')],
                'remaining_diagnosis_ids': [d['diagnosis_id'] for ledger in self.state.get('writing_review', {}).get('diagnoses', [])
                    for d in ledger['candidates'] if not any(c['diagnostic_id'] == d['diagnosis_id'] and
                     c['status'] in ('accepted', 'rejected') for c in comments)]}

    def reader_packet(self, *, prior_knowledge, public_unit_ids=None):
        require('sentence_annotations' in self.state, 'reader requires versioned sentence annotations')
        require(_text(prior_knowledge), 'reader knowledge baseline missing')
        revision = self.state['sentence_annotations']['history'][-1]['revision']
        selection = list(public_unit_ids) if public_unit_ids is not None else None
        if selection is not None:
            require(len(selection) == len(set(selection)), 'duplicate public unit ID')
        rows = _public_reader_units(self.state, revision, selection)
        require(selection is None or set(selection) == {row['unit_id'] for row in rows},
                'public selection includes an unavailable or private unit')
        body = {'prior_knowledge': prior_knowledge, 'units': rows, 'annotation_revision': revision,
                'public_unit_ids': selection, 'manuscript_sha256': content_hash(rows)}
        return {**body, 'sha256': content_hash(body)}

    def _reader_review(self, packet, findings, *, reviewer_id, execution_kind, execution=None):
        _validate_reader_packet(self.state, packet)
        require(packet == self.reader_packet(prior_knowledge=packet['prior_knowledge'],
                                           public_unit_ids=packet['public_unit_ids']), 'reader packet is stale')
        _validate_reader_findings(packet, findings)
        require(_text(reviewer_id), 'reader identity missing')
        prior = [r for r in _review_events(self.state) if r['event'] == 'reader-review']
        if prior:
            require(all(r['reviewer_id'] != reviewer_id for r in prior), 'repeat trial requires a new reader')
        return self._append_review_event('reader-review', packet=packet, findings=findings,
            reviewer_id=reviewer_id, execution_kind=execution_kind, execution=execution)

    def record_reader_review(self, packet, findings, *, reviewer_id):
        return self._reader_review(packet, findings, reviewer_id=reviewer_id, execution_kind='single-agent-sequential')

    def read_independently(self, host, observe, *, prior_knowledge, public_unit_ids=None, independent=False):
        packet = self.reader_packet(prior_knowledge=prior_knowledge, public_unit_ids=public_unit_ids)
        task = _task('writing:reader-review', packet, {'instruction': READER_INSTRUCTION})
        execution_kind = 'independent-subagent' if independent else 'single-agent-sequential'
        returned, record = invoke_host(host, task, observe, execution_kind=execution_kind, author_id=self.state['author_id'])
        require(set(returned) == {'packet_sha256', 'findings'} and returned['packet_sha256'] == packet['sha256'],
                'reader returned another packet')
        return self._reader_review(packet, returned['findings'], reviewer_id=record['worker_id'],
                                   execution_kind=execution_kind, execution=record)

    def decide_reader_finding(self, review_sha256, index, *, decision, reason, evidence, actor_id, authority):
        events = _review_events(self.state)
        review = next((r for r in events if r['event'] == 'reader-review' and r['sha256'] == review_sha256), None)
        require(review is not None and type(index) is int and 0 <= index < len(review['findings']),
                'reader finding absent')
        require(decision in ('accept', 'reject', 'research-review') and actor_id == self.state['author_id'] and
                _text(reason) and _text(authority), 'reader decision needs author, authority and reason')
        require(not any(r['event'] == 'reader-decision' and r['review_sha256'] == review_sha256 and r['index'] == index
                        for r in events), 'reader finding already decided')
        finding = review['findings'][index]
        target = self.review_target('unit', finding['unit_id'], finding['generation'])
        require(target == self.review_target('unit', finding['unit_id']), 'reader finding target changed; migrate or re-read')
        refs = _review_evidence(self.state, evidence)
        visible = {(r['unit_id'], r['generation']): r['text'] for r in review['packet']['units']}
        require(all('unit_id' not in ref or ref['quote'] in visible.get((ref['unit_id'], ref['generation']), '')
                    for ref in refs), 'reader reason must cite the public version or admitted source evidence')
        # The reader's proposed text is not evidence and does not authorize an edit;
        # use existing comments for approval, proposals and actual revision.
        checkpoint, old_state = self._checkpoint_path, copy.deepcopy(self.state)
        self._checkpoint_path = None
        try:
            if decision == 'research-review':
                unit = next(r for r in review['packet']['units'] if r['unit_id'] == finding['unit_id'])
                self.invalidate('argument-change', [unit['paragraph_id']], reason=reason)
            event = self._append_review_event('reader-decision', review_sha256=review_sha256, index=index,
                        decision=decision, reason=reason, evidence=refs, actor_id=actor_id, authority=authority)
            if checkpoint is not None:
                self.save(checkpoint)
            return event
        except Exception:
            self.state = old_state
            raise
        finally:
            self._checkpoint_path = checkpoint

    def reader_review_status(self):
        events = _review_events(self.state)
        decisions = {(r['review_sha256'], r['index']): r for r in events if r['event'] == 'reader-decision'}
        result = []
        for review in (r for r in events if r['event'] == 'reader-review'):
            for index, finding in enumerate(review['findings']):
                decision = decisions.get((review['sha256'], index))
                target = _current_review_target(self.state, 'unit', finding['unit_id'])
                status = {'accept': 'accepted', 'reject': 'rejected', 'research-review': 'research-review'}.get(
                    decision['decision'], 'open') if decision else 'open'
                if target is None:
                    status = 'orphan'
                elif target['generation'] != finding['generation']:
                    status = 'reopened'
                result.append({'review_sha256': review['sha256'], 'index': index,
                               'finding': copy.deepcopy(finding), 'decision': copy.deepcopy(decision), 'status': status})
        return result

    def reader_recheck_status(self):
        reviews = [r for r in _review_events(self.state) if r['event'] == 'reader-review']
        if len(reviews) != 1:
            return {'due': False, 'rounds': len(reviews), 'changed_sentence_ids': [],
                    'changed_paragraph_ids': [], 'structure_changed': False}
        prior = reviews[0]['packet']
        current = self.reader_packet(prior_knowledge=prior['prior_knowledge'])
        if prior['public_unit_ids'] is not None:
            selected = set(prior['public_unit_ids'])
            current['units'] = [r for r in current['units'] if r['unit_id'] in selected]
        old = {r['unit_id']: r for r in prior['units']}
        new = {r['unit_id']: r for r in current['units']}
        touched = {uid for uid in set(old) | set(new) if old.get(uid) != new.get(uid)}
        changed = {uid for uid in touched if (old.get(uid) or new.get(uid))['kind'] == 'sentence'}
        old_structure = [(r['paragraph_id'], r['unit_id']) for r in prior['units']]
        new_structure = [(r['paragraph_id'], r['unit_id']) for r in current['units']]
        moved = {uid for uid in set(old) & set(new) if old[uid]['paragraph_id'] != new[uid]['paragraph_id']}
        old_paragraphs = list(dict.fromkeys(pid for pid, _ in old_structure))
        new_paragraphs = list(dict.fromkeys(pid for pid, _ in new_structure))
        structure_changed = bool(moved or old_paragraphs != new_paragraphs or
                                 [uid for _, uid in old_structure if uid in new] !=
                                 [uid for _, uid in new_structure if uid in old])
        paragraphs = {r['paragraph_id'] for uid in touched for r in (old.get(uid), new.get(uid)) if r}
        return {'due': len(changed) >= 4 or structure_changed, 'rounds': len(reviews),
                'changed_sentence_ids': sorted(changed), 'changed_paragraph_ids': sorted(paragraphs),
                'structure_changed': structure_changed, 'previous_reader_id': reviews[0]['reviewer_id']}

    def second_reader_due(self):
        return self.reader_recheck_status()['due']

    def _approved_learning(self, comment_id):
        require(self.state.get('source_origin', 'own') == 'own',
                'received writing records cannot become personal correction examples')
        events = _review_events(self.state)
        comment = _comment_projection(events, comment_id)
        brief = self.state['blueprint'].get('requirements', {}).get('value', {})
        author = self.state['author_id']
        require(brief.get('credited_author') == author and comment['status'] == 'accepted'
                and comment['learning_consent'], 'learning requires explicit acceptance of own-author correction')
        return comment

    def approved_example(self, comment_id, *, db, before_form, after_form, reason, field, genre, lang, excluded_examples, protected_literals=()):
        comment = self._approved_learning(comment_id)
        event = next((r for r in reversed(_review_events(self.state)) if r['event'] == 'revision'
                      and r['comment_id'] == comment_id and r['status'] == 'applied'
                      and r['acceptance_sha256'] == comment['accepted_sha256'] and r['restore_generation'] is None), None)
        require(event is not None and event['after'] == _current_review_target(self.state, 'unit', event['before']['id']) and
                any(r['sha256'] == event['sha256'] and r['rechecked'] for r in self.revision_status()['revisions']),
                'learning requires applied and rechecked current correction')
        before = _target_value(self.state, event['before'])
        after = _target_value(self.state, event['after']) if event['after'] else ''
        path = Path(__file__).resolve().parents[1] / 'skills/econ-writing/scripts/exemplars.py'
        spec = importlib.util.spec_from_file_location('paragraph_exemplars', path)
        library = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(library)
        return library.register_approved_example(db, {
            'old_text': before, 'new_text': after, 'before_form': before_form, 'after_form': after_form,
            'reason': reason, 'field': field, 'genre': genre, 'lang': lang,
            'excluded_examples': excluded_examples, 'protected_literals': list(protected_literals), 'unit_id': event['before']['id'],
            'generation': event['before']['generation'], 'span': _target(before, 0, len(before))},
            approval={'author_id': self.state['author_id'], 'actor_id': self.state['author_id'],
                      'decision': 'accepted', 'comment_id': comment_id, 'event_sha256': comment['accepted_sha256'],
                      'ownership': 'own', 'learning_consent': True})

    def dictionary_candidate(self, comment_id, entry, *, approved, consent, project=None, genre=None, field=None):
        comment = self._approved_learning(comment_id)
        slop = _prose_io()
        proposal = slop.propose_lexicon_entry({'decision': 'adopted', 'entry': entry,
            'evidence': comment['accepted_sha256']}, approved=approved, consent=consent)
        target = comment['target']
        require(target['kind'] == 'unit', 'dictionary proposal requires an original sentence')
        original = _target_value(self.state, target)
        locations = [_target(original, start, end) for start, end in slop._term_matches(proposal, original)]
        require(locations, 'dictionary proposal does not match the approved original sentence')
        resolved = project if isinstance(project, dict) else slop.resolve(project or Path.cwd())
        packet = self.editing_packet(project=resolved, genre=genre, field=field)
        # Ask the existing dictionary owner to check the candidate in its actual
        # context, without writing it to the project dictionary or applying edits.
        view = slop.source_view(packet['text'], packet['path'])
        prospective = {**resolved, 'entries': [{**proposal, 'dictionary_source': 'approved-comment:' + comment_id,
                                                'entry_number': 1, 'line': None}]}
        check = slop.project_candidates(view.source, _review_policy(self), prospective,
                    spans=view.protected_spans, genre=genre, field=field, view=view)
        def bind(rows):
            result = []
            for row in rows:
                if 'start' in row and 'end' in row:
                    location = view.location(row['start'], row['end'])
                    span = _target(packet['text'], location['raw_start'], location['raw_end'])
                    row = {**row, 'span': span, 'unit_refs': _target_units(packet, span)}
                result.append(row)
            return result
        analysis = {**proposal, 'target': target, 'original_spans': locations,
                    'dictionary': packet['prose_report']['lexicon'],
                    'context_check': {'candidates': bind(check['candidates']), 'excluded': bind(check['excluded']),
                                      'diagnostics': check['diagnostics']}}
        self._append_review_event('dictionary-candidate', comment_id=comment_id,
            approval_sha256=comment['accepted_sha256'], target=target, packet_sha256=packet['sha256'], proposal=analysis)
        return analysis

    def sentence_unit_bindings(self):
        """Return the W1 placement contract by active unit ID without modifying sealed intents."""
        if 'sentence_annotations' not in self.state:
            return {}
        return {span['unit_id']: self.contract_binding(pid) for pid in self.state['paragraphs']
                for span in self.compose_units(pid)['spans']}

    def _check_sentence_intent(self, pid, intent):
        require(pid in self.state['editable_ids'], 'sentence intent is outside the authorized paragraph scope')
        require(intent.get('binding') == self._binding(pid), 'sentence intent depends on a different contract')
        require(all(self._current_draft(dep) for dep in self._prerequisites(pid)),
                'sentence intent requires completed paragraph dependencies')
        self._check_unit_references(pid, intent)

    def _check_unit_references(self, pid, unit):
        claims = {claim for row in self.state['paragraphs'].values()
                  for claim in row['spec']['completion']['mandatory_claims']}
        require(set(unit.get('claim_ids', [])) <= claims, 'sentence unit references an unadopted claim')
        for ref in unit.get('source_refs', []):
            sid = ref.get('source_id') if isinstance(ref, dict) else ref
            require(sid in self._source_ids(pid), 'sentence unit references an unbound source')
            if isinstance(ref, dict):
                require(ref.get('source_sha256', self.state['sources'][sid]['sha256']) ==
                        self.state['sources'][sid]['sha256'], 'sentence intent source version differs')
                if {'start', 'end', 'quote'} & set(ref):
                    _span(ref, self.state['sources'][sid]['text'], 'sentence intent source')

    def apply_unit_change(self, change, *, expected_sha256):
        """Apply a versioned unit transition through the existing state/checkpoint owner."""
        self._active()
        units = _sentence_io()
        require('sentence_annotations' in self.state, 'sentence annotations are not enabled')
        prior = self.state['sentence_annotations']
        if change.get('op') == 'annotate':
            value = units.current(prior)
            pid, _ = units._placement(value, change['unit_id'])
            require(pid in self.state['paragraphs'], 'annotation unit paragraph absent')
            change = copy.deepcopy(change)
            change['annotation'].setdefault('binding', self.contract_binding(pid))
        candidate = units.apply_change(prior, change, expected_sha256=expected_sha256)
        if candidate == prior:
            return copy.deepcopy(prior['history'][-1])
        before, after = units.current(prior), units.current(candidate)
        operation = change['op']
        if operation == 'annotate':
            units.validate_annotation_context(after, self.state['blueprint'], self.state['sources'],
                unit_ids=[change['unit_id']],
                bindings={pid: self.contract_binding(pid) for pid in self.state['paragraphs']})
        if operation == 'freeze-intent':
            pending = after['pending_intent']
            intent = pending['intent']
            pid = intent.get('binding', {}).get('paragraph_id')
            self._check_sentence_intent(pid, intent)
            parent = pending['parent_id']
            parents = units._parents(after)
            while parent in parents:
                parent = parents[parent]
            require(parent == pid, 'sentence intent placement differs from its paragraph contract')
            require(self.state['paragraphs'][pid]['status'] != 'assigned', 'paragraph already has an assigned writer')
        if operation == 'accept-sentence':
            intent = before['pending_intent']['intent']
            self._check_sentence_intent(intent['binding']['paragraph_id'], intent)
        receipt = candidate['history'][-1]
        affected = receipt['invalidation']['paragraph_ids']
        if operation != 'freeze-intent':
            changed = [pid for pid in affected if units.compose(prior, pid) != units.compose(candidate, pid)]
            require(set(changed) <= set(self.state['editable_ids']), 'unit change touches a retained paragraph')
            for pid in changed:
                for span in units.compose(candidate, pid)['spans']:
                    uid = span['unit_id']
                    row = after['units'][uid]
                    old_row = before['units'].get(uid)
                    if old_row is None or any(row[key] != old_row[key] for key in ('claim_ids', 'source_refs')):
                        self._check_unit_references(pid, row)
            # New AI text must consume a sealed intent; structural edits and existing
            # supplied material may be recorded without manufacturing prospective evidence.
            if operation in ('insert', 'update') and self.state['composition_mode'] == 'detailed':
                uid = change.get('unit_id') or change.get('unit', {}).get('unit_id')
                new_row = after['units'][uid]
                old_row = before['units'].get(uid)
                require(new_row['kind'] != 'sentence' or (old_row is not None and
                        old_row['text'] == new_row['text']), 'detailed sentence text requires a sealed intent')
            if operation == 'replace' and self.state['composition_mode'] == 'detailed':
                old_text = ''.join(before['units'][uid]['text'] + before['units'][uid]['separator']
                                   for uid in change['unit_ids'])
                new_text = ''.join(row['text'] + row.get('separator', '') for row in change['units'])
                if old_text != new_text:
                    require(_text(change.get('authority')) and all(
                        row['kind'] != 'sentence' or (row.get('intent') or {}).get('origin') in ('author-stated', 'reported')
                        for row in change['units']), 'new AI text in a split or merge requires a sealed intent')
            require(not any(self.state['paragraphs'][pid]['status'] == 'assigned' for pid in affected),
                    'unit change touches an assigned paragraph')
        # Invalidate and publish the entire transition in one existing checkpoint.
        old_state = copy.deepcopy(self.state)
        checkpoint = self._checkpoint_path
        self._checkpoint_path = None
        try:
            self.state['sentence_annotations'] = candidate
            if operation != 'freeze-intent' and affected:
                self.invalidate('text-regeneration', affected, reason=change.get('reason') or 'Unit revision changed.')
            self._event('sentence-annotation', affected, revision_sha256=receipt['sha256'],
                        operation=operation, unit_ids=receipt['invalidation']['unit_ids'])
            if checkpoint is not None:
                self.save(checkpoint)
        except Exception:
            self.state = old_state
            raise
        finally:
            self._checkpoint_path = checkpoint
        return copy.deepcopy(receipt)

    def freeze_sentence_intent(self, paragraph_id, unit_id, intent, *, expected_sha256, after_id=_UNSET,
                               review=None, parent_id=None):
        """Seal a decided communication purpose and W1 binding BEFORE sentence generation."""
        require(paragraph_id in self.state['paragraphs'], 'sentence intent paragraph absent')
        change = {'op': 'freeze-intent', 'intent': {**intent, 'unit_id': unit_id,
                  'origin': 'prospective', 'binding': self.contract_binding(paragraph_id)},
                  'parent_id': parent_id or paragraph_id}
        if after_id is not _UNSET:
            change['after_id'] = after_id
        if review is not None:
            change['review'] = review
        return self.apply_unit_change(change, expected_sha256=expected_sha256)

    def accept_sentence(self, unit_id, text, *, intent_sha256, expected_sha256, separator=_UNSET, deviation=None,
                        attributes=None, reason=None, authority=None):
        change = {'op': 'accept-sentence', 'unit_id': unit_id, 'text': text,
                  'intent_sha256': intent_sha256}
        if separator is not _UNSET:
            change['separator'] = separator
        if deviation is not None:
            change['deviation'] = deviation
        if attributes is not None:
            change['attributes'] = attributes
        if reason is not None:
            change['reason'] = reason
        if authority is not None:
            change['authority'] = authority
        return self.apply_unit_change(change, expected_sha256=expected_sha256)

    def cancel_sentence_intent(self, *, intent_sha256, expected_sha256, reason, authority):
        """Retain the abandoned intent and decision without manufacturing completed text."""
        return self.apply_unit_change({'op': 'cancel-intent', 'intent_sha256': intent_sha256,
                                       'reason': reason, 'authority': authority}, expected_sha256=expected_sha256)

    def _annotation_projection(self, pid):
        """Return the exact annotated draft; an unconsumed memo is not a draft."""
        annotations = self.state.get('sentence_annotations')
        if annotations is None:
            return None
        value = _sentence_io().current(annotations)
        require(value['pending_intent'] is None, 'finish the pending sentence intent first')
        part = self.compose_units(pid)
        require(_text(part['text']), 'paragraph has no finalized unit text: ' + pid)
        # The placement binding is renewed for the current paragraph assignment.
        # Keep the historical pre-writing binding and its status separately, notably
        # after a move or a change of sources, requirements or dependencies.
        part['intent_bindings'] = []
        for span in part['spans']:
            unit = value['units'][span['unit_id']]
            sealed = unit['intent']
            if sealed and 'intent' in sealed:
                deviation = unit.get('deviation') or {}
                scientific_fields = ('claim_ids', 'estimand', 'scope', 'polarity', 'identification', 'conditions', 'target')
                require(not any(isinstance(candidate, dict) and any(
                    key in candidate and key in sealed['intent'] and candidate[key] != sealed['intent'][key]
                    for key in scientific_fields)
                    for candidate in (deviation.get('observed'), deviation.get('next_intent'))),
                    'scientific deviation requires adoption of the revised claim and a renewed intent')
                binding = sealed['intent']['binding']
                part['intent_bindings'].append({'unit_id': span['unit_id'], 'intent_sha256': sealed['sha256'],
                    'writing_binding': binding, 'placement_binding': self.contract_binding(pid),
                    'writing_binding_current': self._binding_matches(pid, binding)})
        return part

    def _source_ids(self, pid):
        """Collect every source consumed by the paragraph's current contract."""
        row = self.state['paragraphs'][pid]
        requirements = self.state['blueprint'].get('requirements')
        experience = set(_verify_version(requirements).get('experience_source_ids', [])) if requirements else set()
        return ({item['source_id'] for item in row['spec']['required_content']} |
                set(row['spec']['writing']['source_references']) | set(self._bp(pid)['source_ids']) | experience)

    def _current_draft(self, pid):
        row = self.state['paragraphs'][pid]
        binding = row.get('binding')
        # Older saved runs keep this same binding in the review or assignment.
        if 'binding' not in row:
            binding = (row.get('review') or {}).get('binding')
            if binding is None:
                binding = (row.get('assignment') or {}).get('payload', {}).get('binding')
        annotations = self.state.get('sentence_annotations')
        return (row['status'] in ('drafted', 'locally-reviewed', 'integrated', 'globally-reviewed') and
                _text(row['text']) and row['text_sha256'] == sha(row['text']) and
                row['spec_sha256'] == content_hash(row['spec']) and self._binding_matches(pid, binding) and
                (annotations is None or self.compose_units(pid)['text'] == row['text']))

    def composition_context(self, paragraph_ids):
        """Retrieve selected completed prose and its current dependencies without mutation."""
        require(isinstance(paragraph_ids, (list, tuple)) and paragraph_ids and
                all(_text(pid) for pid in paragraph_ids) and len(paragraph_ids) == len(set(paragraph_ids)) and
                set(paragraph_ids) <= set(self.state['paragraphs']),
                'composition requires unique paragraph IDs from the saved run')
        blueprint = self.state['blueprint']
        require(blueprint['sha256'] == validate_blueprint(blueprint), 'composition blueprint differs')
        selected = set(paragraph_ids)
        argument = _argument_io()
        while True:
            node_ids = [self.state['paragraphs'][pid]['spec']['argument_node_id']
                        for pid in self.state['paragraphs'] if pid in selected]
            context = argument.composition_context(blueprint['argument_structure'], self.state['sources'],
                                                   list(dict.fromkeys(node_ids)))
            expanded = selected | {pid for node in context['nodes'] for pid in node['paragraph_ids']}
            expanded.update(dep for pid in selected for dep in self._prerequisites(pid))
            if expanded == selected:
                break
            selected = expanded
        paragraphs, source_ids = {}, set(context['sources'])
        for bp in blueprint['paragraphs']:
            pid = bp['paragraph_id']
            if pid not in selected:
                continue
            row = self.state['paragraphs'][pid]
            review = row.get('review')
            require(self._current_draft(pid),
                    'composition paragraph requires current completed dependencies: ' + pid)
            if self.state['execution_kind'] == 'independent-subagent':
                require(isinstance(review, dict) and review['result']['passed'] and
                        self._binding_matches(pid, review['binding']) and review['text_sha256'] == row['text_sha256'],
                        'selected independent paragraph review is not current: ' + pid)
            source_ids.update(self._source_ids(pid))
            paragraphs[pid] = {'text': row['text'], 'text_sha256': row['text_sha256'],
                               'status': row['status'], 'binding': copy.deepcopy(row.get('binding') or self._binding(pid)),
                               'specification': copy.deepcopy(row['spec'])}
        # Keep the original source/result metadata; the graph catalog adds defaults.
        sources = normalize_sources({sid: self.state['sources'][sid] for sid in sorted(source_ids)})
        context.pop('sources')
        return {'run_id': self.state['run_id'], 'request_sha256': self.state['request_sha256'],
                **({'requirements': copy.deepcopy(blueprint['requirements']),
                    'audience': audience_binding(blueprint['requirements'])} if 'requirements' in blueprint else {}),
                'blueprint_sha256': blueprint['sha256'], 'rules_sha256': self.state['rules_sha256'],
                'central_question': blueprint['central_question'], 'central_answer': blueprint['central_answer'],
                'contribution': blueprint['contribution'], 'reader': blueprint['reader'],
                'selected_paragraph_ids': list(paragraph_ids), 'paragraphs': paragraphs,
                'argument': context, 'sources': sources}

    def source_ready(self, pid):
        self._active()
        row = self.state['paragraphs'][pid]
        validate_specification(row['spec'], self.state['blueprint'], self.state['sources'])
        if row['status'] == 'specified':
            row['status'] = 'source-ready'
            self._event('source-ready', [pid], spec_sha256=row['spec_sha256'])

    def tasks(self, paragraph_id=None):
        self._active()
        _validate_storyline_order(self.state['blueprint'])
        result = []
        for bp in self.state['blueprint']['paragraphs']:
            if paragraph_id is not None and bp['paragraph_id'] != paragraph_id:
                continue
            pid, row = bp['paragraph_id'], self.state['paragraphs'][bp['paragraph_id']]
            if row['status'] != 'source-ready' or pid not in self.state['editable_ids']:
                continue
            if not all(self._current_draft(dep) for dep in self._prerequisites(pid)):
                continue
            annotation = None
            if 'sentence_annotations' in self.state:
                units = _sentence_io().current(self.state['sentence_annotations'])
                if units['pending_intent'] is not None or not _text(self.compose_units(pid)['text']):
                    continue
                annotation = self._annotation_projection(pid)
            packet = instruction_packet(self.state['request'], self.state['rules'], paragraph_id=pid, event='worker-start')
            payload = {'run_id': self.state['run_id'], 'original_request': self.state['request'], 'authority': self.state['authority'],
                       'operation': self.state['operation'], 'blueprint': self.state['blueprint'], 'specification': row['spec'],
                       'sources': {sid: self.state['sources'][sid] for sid in self._binding(pid)['sources']},
                       'neighbors': {neighbor: self.state['paragraphs'][neighbor]['text'] for neighbor in
                                     (row['spec']['relationships']['preceding_paragraph'], row['spec']['relationships']['following_paragraph'])
                                     if neighbor in self.state['paragraphs'] and self._current_draft(neighbor)},
                       'binding': self._binding(pid), 'original_text': self.state['original_paragraphs'].get(pid),
                       'required_return': {'paragraph_id': pid, 'text': 'Complete paragraph text', 'binding': self._binding(pid)}}
            if annotation is not None:
                payload['sentence_annotation'] = annotation
                payload['sentence_annotation_sha256'] = content_hash(annotation)
                payload['required_return']['text'] = annotation['text']
            if 'requirements' in self.state['blueprint']:
                payload['audience_review'] = audience_review(self.state['blueprint']['requirements'],
                    explanation_reasons=[self._bp(pid)['audience_explanation_reason']]
                    if _text(self._bp(pid).get('audience_explanation_reason')) else [])
            result.append(_task('writing:paragraph', payload, packet))
        return result

    def assign(self, task):
        self._active()
        if self.state['execution_kind'] == 'independent-subagent':
            require(self._argument_review_current(), 'selected independent argument review is required before assignment')
        pid = task['payload']['specification']['paragraph_id']
        row = self.state['paragraphs'][pid]
        require(row['status'] == 'source-ready', 'paragraph is not ready for assignment')
        require(task in self.tasks(paragraph_id=pid), 'assignment differs from current contract')
        row['assignment'] = copy.deepcopy(task)
        row['status'] = 'assigned'
        row['instruction_delivery'].append({'state': 'sent', 'instruction_sha256': content_hash(task['instruction_context']),
                                            'input_sha256': task['input_sha256']})
        self._event('assigned', [pid], input_sha256=task['input_sha256'])

    def accept_draft(self, pid, returned, observe):
        self._active()
        row = self.state['paragraphs'][pid]
        require(row['status'] == 'assigned' and row['assignment'], 'paragraph has no active assignment')
        task = row['assignment']
        require(task['payload']['binding'] == self._binding(pid), 'assignment dependencies changed')
        value, record = observed_return(task, returned, observe, execution_kind=self.state['execution_kind'], author_id=self.state['author_id'])
        require(value.get('paragraph_id') == pid and value.get('binding') == self._binding(pid), 'draft contract differs')
        require(_text(value.get('text')), 'writer returned no paragraph text')
        require(pid in self.state['editable_ids'], 'writer changed a retained paragraph')
        annotation = self._annotation_projection(pid)
        if annotation is not None:
            require(task['payload'].get('sentence_annotation_sha256') == content_hash(annotation) and
                    task['payload'].get('sentence_annotation') == annotation and value['text'] == annotation['text'],
                    'draft differs from finalized sentence annotation')
        row.update({'text': value['text'], 'text_sha256': sha(value['text']), 'writer': record,
                    'status': 'drafted', 'review': None, 'generation': row['generation'] + 1,
                    'binding': copy.deepcopy(value['binding'])})
        row['instruction_delivery'].append({'state': 'received', 'input_sha256': task['input_sha256'], 'event_id': record['event_id']})
        if value.get('read_instruction_sha256') == content_hash(task['instruction_context']):
            row['instruction_delivery'].append({'state': 'read', 'instruction_sha256': value['read_instruction_sha256'], 'event_id': record['event_id']})
        self._event('drafted', [pid], text_sha256=row['text_sha256'], event_id=record['event_id'])
        return copy.deepcopy(row)

    def write(self, host, observe, *, max_workers=1):
        self._active()
        if self.state['execution_kind'] == 'independent-subagent' and not self._argument_review_current():
            require(self.review_argument(host, observe)['valid'], 'argument semantic review failed')
        if any(row['status'] == 'assigned' for row in self.state['paragraphs'].values()):
            self.recover_assignments(host, observe)
        require(not any(row['status'] == 'assigned' for row in self.state['paragraphs'].values()),
                'host assignments are still running; restore their original responses before continuation')
        require(type(max_workers) is int and max_workers > 0, 'writer capacity must be positive')
        capacity = max_workers if self.state['execution_kind'] == 'independent-subagent' else 1
        retained = [pid for layer in _layers(_paragraph_dependencies(self.state['blueprint'])) for pid in layer
                    if pid not in self.state['editable_ids']]
        produced = []
        while True:
            for pid in retained:
                if self._current_draft(pid) or not all(self._current_draft(dep) for dep in self._prerequisites(pid)):
                    continue
                row = self.state['paragraphs'][pid]
                require(row['text'] == self.state['original_paragraphs'][pid], 'retained paragraph changed')
                validate_specification(row['spec'], self.state['blueprint'], self.state['sources'])
                row.update(status='drafted', binding=self._binding(pid))
            tasks = self.tasks()
            if not tasks:
                break
            for task in tasks:
                self.assign(task)
            def execute(task):
                return task['payload']['specification']['paragraph_id'], host(copy.deepcopy(task))
            with ThreadPoolExecutor(max_workers=capacity) as pool:
                futures = [pool.submit(execute, task) for task in tasks]
                failures = []
                for task, future in zip(tasks, futures):
                    pid = task['payload']['specification']['paragraph_id']
                    returned = None
                    try:
                        _, returned = future.result()
                        self.accept_draft(pid, returned, observe)
                        produced.append(pid)
                    except Exception as exc:
                        # A transport exception can occur after the worker starts.
                        # Retain that exact assignment until host recovery records
                        # its terminal result; only a matching terminal return may
                        # release it for another generation.
                        terminal = None
                        if isinstance(returned, dict) and _text(returned.get('event_id')):
                            try:
                                event = observe(returned['event_id'])
                                if (isinstance(event, dict) and event.get('status') == 'completed' and
                                        event.get('input_sha256') == task['input_sha256'] and
                                        event.get('worker_id') == returned.get('worker_id') and
                                        isinstance(returned.get('return_text'), str) and
                                        event.get('return_sha256') == sha(returned['return_text'])):
                                    terminal = event
                            except Exception:
                                # The preserved assignment is recovered by its input hash.
                                pass
                        if terminal is not None:
                            row = self.state['paragraphs'][pid]
                            row['history'].append({'kind': 'writer-invalid-return',
                                                   'assignment': copy.deepcopy(task),
                                                   'returned': copy.deepcopy(returned),
                                                   'host_observation': copy.deepcopy(terminal),
                                                   'error': str(exc)})
                            row['status'], row['assignment'] = 'source-ready', None
                        self._event('writer-failed' if terminal is not None else 'writer-recovery-required',
                                    [pid], error=str(exc), input_sha256=task['input_sha256'])
                        failures.append(exc)
                if failures:
                    raise ParagraphError('writer failed: ' + str(failures[0]))
        return produced

    def recover_assignments(self, host, observe):
        """Recover each pending original from the adapter's persisted host registry."""
        recover = getattr(host, 'recover', None)
        require(callable(recover), 'pending assignments require host.recover(task) or accept_draft with the original response')
        result = {'recovered': [], 'running': [], 'failed': []}
        for pid, row in self.state['paragraphs'].items():
            if row['status'] != 'assigned':
                continue
            task = row['assignment']
            receipt = recover(copy.deepcopy(task))
            _texts(receipt, ('event_id', 'status'), 'assignment recovery receipt')
            event = observe(receipt['event_id'])
            require(isinstance(event, dict) and event.get('input_sha256') == task['input_sha256'] and
                    event.get('status') == receipt['status'], 'recovery receipt differs from host event')
            if receipt['status'] == 'completed':
                returned = receipt.get('returned')
                require(isinstance(returned, dict) and returned.get('event_id') == receipt['event_id'], 'recovery original response missing')
                self.accept_draft(pid, returned, observe)
                result['recovered'].append(pid)
            elif receipt['status'] == 'failed':
                row['status'], row['assignment'] = 'source-ready', None
                self._event('writer-failed', [pid], event_id=receipt['event_id'], recovery=True)
                result['failed'].append(pid)
            else:
                require(receipt['status'] == 'running', 'recovery host status differs')
                result['running'].append(pid)
        return result

    def review(self, pid, host, observe):
        self._active()
        row = self.state['paragraphs'][pid]
        require(row['status'] in ('drafted', 'locally-reviewed') and row['text'], 'paragraph has no current draft')
        independent = self.state['execution_kind'] == 'independent-subagent'
        detailed = 'sentence_annotations' in self.state
        hits = scan_paragraph(row['text'], self.state['rules']['dictionary']) if independent and not detailed else []
        if detailed:
            require(self._current_draft(pid), 'detailed local review requires the current unit draft')
        binding = self._binding(pid)
        task = _task('writing:paragraph-review', {'paragraph_id': pid, 'text': row['text'], 'text_sha256': row['text_sha256'],
                     'specification': row['spec'], 'sources': self.state['sources'], 'binding': binding,
                     'required_checks': list(LOCAL_CHECKS) if independent else [], 'lexical_hits': hits,
                     **({'diagnosis_only': True, 'sentence_annotation': self._annotation_projection(pid),
                         'review_instruction': 'Check the adopted specification, sources, intent, roles, reader gain, '
                         'coverage and predecessor propositions. Diagnose problems against exact original spans. '
                         'Return paragraph_id, text_sha256, spec_sha256, binding, required checks, assessment and '
                         'findings with problem and span (no repair). Optional assessments give kind, target, reason '
                         'and original evidence. Repairs are requested only after the diagnosis is frozen.'}
                        if detailed else {} if independent else {'review_instruction':
                         'Assess this paragraph against its adopted specification and sources in one substantive review. '
                         'Return paragraph_id, text_sha256, spec_sha256, binding, a concrete assessment and findings. '
                         'Each remaining finding supplies its exact span, problem and repair.'}),
                     'original_text': self.state['original_paragraphs'].get(pid)},
                     instruction_packet(self.state['request'], self.state['rules'], paragraph_id=pid))
        value, record = invoke_host(host, task, observe, execution_kind=self.state['execution_kind'])
        if self.state['execution_kind'] == 'independent-subagent':
            require(record['worker_id'] != row['writer']['worker_id'], 'local independent reviewer is the paragraph writer')
        require(value.get('binding') == binding, 'local review input bindings differ')
        try:
            result = validate_local_review(value, row['spec'], row['text'], self.state['sources'], hits,
                                           independent=independent, diagnosis_only=detailed)
        except ParagraphError as exc:
            result = {'passed': False, 'structural_errors': [str(exc)], 'semantic_review_performed': True,
                      'lexical_hits': len(hits)}
        if detailed and not result.get('structural_errors'):
            assessments = list(value.get('assessments', []))
            assessments.extend({'kind': 'local-finding', 'target': finding['span'],
                                'reason': finding['problem'], 'evidence': {
                                    'check_id': finding.get('check_id'), 'local_review_event_id': record['event_id']}}
                               for finding in value['findings'])
            diagnosis = self.freeze_writing_diagnosis([pid], assessments=assessments)
            result['diagnosis_sha256'] = diagnosis['sha256']
            result['lexical_hits'] = diagnosis['prose_report']['candidate_count']
            if diagnosis['candidates']:
                task = _task('writing:paragraph-repair-options', {
                    'diagnosis': diagnosis,
                    'repair_instruction': 'Return diagnosis_sha256 and proposals for confirmed local findings '
                        '(optional for other candidates). Each uses diagnosis_id, 1–3 options (2–3 for headings), '
                        'recommended_index and recommendation_reason. Each option needs replacement (or null '
                        'for a plan), reason, and preservation: claim_ids, source_refs, meaning_changed=false. '
                        'Do not apply a replacement, strengthen causality or remove identifying assumptions.'},
                    instruction_packet(self.state['request'], self.state['rules'], paragraph_id=pid))
                proposal, proposal_execution = invoke_host(host, task, observe,
                    execution_kind=self.state['execution_kind'])
                require(proposal.get('diagnosis_sha256') == diagnosis['sha256'],
                        'repair host returned another diagnosis')
                required_ids = {item['diagnosis_id'] for item in diagnosis['candidates'] if item['kind'] == 'local-finding'}
                require(required_ids <= {item.get('diagnosis_id') for item in proposal['proposals']},
                        'repair options omit a confirmed local finding')
                ledger = self.record_writing_proposals(diagnosis['sha256'], proposal['proposals'])
                result.update(proposals_sha256=ledger['sha256'], proposal_execution=proposal_execution)
        if 'requirements' in self.state['blueprint']:
            result['audience_review'] = self.audience_diagnostics([pid])
        row['review'] = {'record': record, 'result': result, 'binding': binding, 'text_sha256': row['text_sha256']}
        row['status'] = 'locally-reviewed' if result['passed'] else 'drafted'
        row['instruction_delivery'].append({'state': 'checked', 'passed': result['passed'], 'event_id': record['event_id']})
        self._event('locally-reviewed' if result['passed'] else 'local-review-failed', [pid], event_id=record['event_id'])
        return copy.deepcopy(row['review'])

    def repair(self, pid, host, observe):
        row = self.state['paragraphs'][pid]
        require(row['review'] and not row['review']['result']['passed'], 'paragraph has no failed review to repair')
        require(pid in self.state['editable_ids'], 'repair is outside authorized paragraph scope')
        require('sentence_annotations' not in self.state,
                'annotated repair requires a unit revision and renewed paragraph assignment')
        findings = json.loads(row['review']['record']['return_text']).get('findings', [])
        findings += [{'check_id': 'evidence-correspondence', 'problem': error, 'repair': error}
                     for error in row['review']['result'].get('structural_errors', [])]
        self.invalidate('text-regeneration', [pid], reason='Repair the recorded paragraph findings.')
        row['status'] = 'source-ready'
        task = next(task for task in self.tasks() if task['payload']['specification']['paragraph_id'] == pid)
        task['payload']['repair_findings'] = findings
        task['payload']['prior_text'] = row['text']
        task['input_sha256'] = content_hash({key: value for key, value in task.items() if key != 'input_sha256'})
        row['assignment'] = task
        row['status'] = 'assigned'
        self.accept_draft(pid, host(copy.deepcopy(task)), observe)
        row['repair_count'] += 1
        return self.review(pid, host, observe)

    def _integration(self, ids, host, observe, *, section_id=None):
        self._active()
        _validate_storyline_order(self.state['blueprint'])
        independent = self.state['execution_kind'] == 'independent-subagent'
        require(all(self._current_draft(pid) for pid in ids), 'integration requires current source-bound paragraphs')
        annotations = self.state.get('sentence_annotations')
        if annotations is not None:
            require(_sentence_io().current(annotations)['pending_intent'] is None,
                    'integration requires all pending sentence intents to be consumed')
        if independent:
            require(all(self.state['paragraphs'][pid]['status'] in ('locally-reviewed', 'integrated') for pid in ids),
                    'selected independent integration requires locally reviewed paragraphs')
        texts = {pid: self.state['paragraphs'][pid]['text'] for pid in ids}
        hashes = {pid: sha(text) for pid, text in texts.items()}
        operation = 'writing:section-integrate' if section_id is not None else 'writing:manuscript-integrate'
        outline_record, outline, argument_comparison = None, None, None
        if section_id is None and independent:
            if not self._argument_review_current():
                require(self.review_argument(host, observe)['valid'], 'argument semantic review failed')
            argument = _argument_io()
            adapter = _ArgumentHost(host, observe, self.state['execution_kind'], self.state['author_id'])
            manuscript_rows = [{'paragraph_id': pid, 'section_id': self._bp(pid)['section_id'], 'text': texts[pid]} for pid in ids]
            outline = argument.reverse_outline(manuscript_rows, adapter,
                instructions=instruction_packet(self.state['request'], self.state['rules'], event='reverse-outline'))
            outline_record = outline['record']
            argument_comparison = argument.compare_outline(self.state['blueprint']['argument_structure'], outline,
                self.state['sources'], adapter,
                independent=True,
                instructions=instruction_packet(self.state['request'], self.state['rules'], event='argument-compare'))
            if not argument_comparison['valid']:
                result = {'status': 'failed', 'paragraph_ids': ids, 'paragraph_hashes': hashes,
                          'reverse_outline': outline, 'outline_execution': outline_record,
                          'argument_comparison': argument_comparison, 'findings': argument_comparison['findings']}
                self._event('argument-comparison-failed', ids, event_id=argument_comparison['record']['event_id'])
                self.state['manuscript'] = None
                return result
        task = _task(operation, {'blueprint': self.state['blueprint'], 'paragraphs': texts,
                     'specifications': {pid: self.state['paragraphs'][pid]['spec'] for pid in ids},
                     'sources': self.state['sources'], 'paragraph_hashes': hashes,
                     'section_id': section_id, 'reverse_outline': outline if section_id is None else None,
                     'argument_comparison': argument_comparison,
                     'required_checks': list(INTEGRATION_CHECKS if section_id is not None else GLOBAL_CHECKS) if independent else [],
                     **({} if independent else {'review_instruction':
                         'Complete one integrated substantive review of meaning, inference, source/result support, '
                         'paragraph connections and WRITING. Return the completed paragraphs and their joined text, '
                         'the supplied paragraph_hashes and any remaining concrete findings. Repair authorized wording '
                         'in this return. Preserve the adopted economic specification and uneditable passages.'
                         if annotations is None else
                         'Review the exact finalized paragraph units. Return the unchanged paragraphs and their joined '
                         'text, the supplied paragraph_hashes and any findings requiring a new unit revision.'})},
                     instruction_packet(self.state['request'], self.state['rules']))
        value, record = invoke_host(host, task, observe, execution_kind=self.state['execution_kind'])
        require(value.get('paragraph_hashes') == hashes, 'integration input changed')
        require(isinstance(value.get('paragraphs'), dict) and set(value['paragraphs']) == set(ids), 'integration changed paragraph coverage')
        require(all(_text(text) for text in value['paragraphs'].values()), 'integration removed a paragraph')
        manuscript = '\n\n'.join(value['paragraphs'][pid] for pid in ids)
        if not independent:
            require(value.get('text') == manuscript, 'integration text does not match its paragraph map')
            require(isinstance(value.get('findings'), list), 'integration findings missing')
        changed = [pid for pid in ids if value['paragraphs'][pid] != texts[pid]]
        if changed:
            require(annotations is None, 'integration edit requires a versioned unit change')
            require(set(changed) <= set(self.state['editable_ids']), 'integration changed retained text')
            self.invalidate('integration-edit', changed, reason='Integrator changed paragraph text.')
            for pid in changed:
                row = self.state['paragraphs'][pid]
                row.update({'text': value['paragraphs'][pid], 'text_sha256': sha(value['paragraphs'][pid]),
                            'status': 'drafted', 'writer': record, 'generation': row['generation'] + 1})
            if independent:
                for pid in changed:
                    self.state['paragraphs'][pid]['binding'] = self._binding(pid)
                return {'status': 'recheck-required', 'changed_paragraph_ids': changed, 'execution': record}
        if independent:
            require(value.get('text') == manuscript, 'integration text does not match its paragraph map')
            require(isinstance(value.get('findings'), list), 'integration findings missing')
            passed = _check_rows(value.get('checks'), INTEGRATION_CHECKS if section_id is not None else GLOBAL_CHECKS,
                                 manuscript, 'integration')
        else:
            passed = not value['findings']
        hashes = {pid: self.state['paragraphs'][pid]['text_sha256'] for pid in ids}
        result = {'status': 'integrated' if passed and not value['findings'] else 'failed',
                  'text': manuscript, 'sha256': sha(manuscript), 'paragraph_ids': ids, 'paragraph_hashes': hashes,
                  'execution': record, 'findings': value['findings']}
        if annotations is not None:
            result['unit_span_map'] = _unit_span_map(annotations, ids)
        if 'requirements' in self.state['blueprint']:
            result['audience_review'] = self.audience_diagnostics(ids)
        if result['status'] == 'integrated':
            for pid in ids:
                self.state['paragraphs'][pid]['status'] = 'integrated'
                self.state['paragraphs'][pid]['binding'] = self._binding(pid)
            if section_id is not None:
                self.state['sections'][section_id] = result
            else:
                if independent:
                    comparison = value.get('outline_comparison')
                    require(isinstance(comparison, list) and [r.get('paragraph_id') for r in comparison] == ids, 'outline comparison coverage differs')
                    for item in comparison:
                        _texts(item, ('assessment',), 'outline comparison')
                        pid = item['paragraph_id']
                        require(item.get('spec_sha256') == self.state['paragraphs'][pid]['spec_sha256'], 'outline comparison specification differs')
                        require(item.get('outline_sha256') == content_hash(outline), 'outline comparison source differs')
                        require(item.get('verdict') == 'pass', 'outline comparison failed')
                    result['reverse_outline'] = outline
                    result['outline_execution'] = outline_record
                    result['outline_comparison'] = comparison
                    result['argument_comparison'] = argument_comparison
                self.state['manuscript'] = result
        self._event(result['status'], ids, event_id=record['event_id'], section_id=section_id)
        return copy.deepcopy(result)

    def integrate_section(self, section_id, host, observe):
        ids = [p['paragraph_id'] for p in self.state['blueprint']['paragraphs'] if p['section_id'] == section_id]
        require(ids, 'section is absent')
        return self._integration(ids, host, observe, section_id=section_id)

    def integrate_manuscript(self, host, observe):
        sections = {p['section_id'] for p in self.state['blueprint']['paragraphs']}
        if self.state['execution_kind'] == 'independent-subagent':
            require(sections <= set(self.state['sections']), 'selected independent section integration missing')
        ids = [p['paragraph_id'] for p in self.state['blueprint']['paragraphs']]
        return self._integration(ids, host, observe)

    def invalidate(self, kind, paragraph_ids, *, reason):
        self._active()
        require(kind in ('text-regeneration', 'integration-edit', 'specification-change', 'source-change', 'rules-change', 'dependency-change', 'argument-change'), 'invalidation kind differs')
        affected = set(paragraph_ids)
        require(affected <= set(self.state['paragraphs']), 'invalidation paragraph absent')
        dependencies = _paragraph_dependencies(self.state['blueprint'])
        while True:
            expanded = affected | {pid for pid, predecessors in dependencies.items() if set(predecessors) & affected}
            if expanded == affected:
                break
            affected = expanded
        for pid in affected:
            row = self.state['paragraphs'][pid]
            row['history'].append({'kind': kind, 'reason': reason, 'text': row['text'], 'text_sha256': row['text_sha256'],
                                   'spec_sha256': row['spec_sha256'], 'writer': row['writer'], 'review': row['review'],
                                   'generation': row['generation'], 'repair_count': row['repair_count'],
                                   'binding': copy.deepcopy(row.get('binding'))})
            row['review'] = None
            row['assignment'] = None
            row['binding'] = None
            row['status'] = 'source-ready' if pid in self.state['editable_ids'] else 'specified'
        for key in list(self.state['sections']):
            if affected & set(self.state['sections'][key]['paragraph_ids']):
                del self.state['sections'][key]
        self.state['manuscript'] = None
        if kind in ('specification-change', 'source-change', 'rules-change', 'dependency-change', 'argument-change'):
            self.state['argument_review'] = None
        self.state['publication_status'] = 'incomplete'
        self._event('invalidated', sorted(affected), change_kind=kind, reason=reason)
        return sorted(affected)

    def update_sources(self, sources):
        sources = normalize_sources(sources)
        require(set(sources) == set(self.state['sources']), 'source-set changes require revised specifications')
        changed = {key for key in sources if sources[key]['sha256'] != self.state['sources'][key]['sha256']}
        # A corrected citation or result note leaves paragraphs valid but changes the integration's source binding.
        record_changed = {key for key in sources if sources[key] != self.state['sources'][key]}
        affected = [pid for pid in self.state['paragraphs'] if changed & self._source_ids(pid)]
        invalidated = self.invalidate('source-change', affected, reason='Source bytes changed.') if affected else []
        self.state['sources'] = sources
        if record_changed:
            # Argument and integration assignments consume the complete source
            # catalog.  Their original inputs change even when only another
            # paragraph owns the updated passage.  Local reviews retain their
            # narrower binding and remain reusable when it is unchanged.
            self.state['argument_review'] = None
            self.state['sections'] = {}
            self.state['manuscript'] = None
            self.state['publication_status'] = 'incomplete'
            for pid, row in self.state['paragraphs'].items():
                if pid not in invalidated and row['status'] in ('integrated', 'globally-reviewed'):
                    row['status'] = 'locally-reviewed' if row.get('review') else 'drafted'
        for pid in invalidated:
            row = self.state['paragraphs'][pid]
            try:
                validate_specification(row['spec'], self.state['blueprint'], sources)
            except ParagraphError:
                row['status'] = 'specified'
        self._event('sources-updated', invalidated, sources={key: value['sha256'] for key, value in sources.items()})
        return invalidated

    def update_rules(self, rules):
        validate_rules(rules)
        if content_hash(rules) == self.state['rules_sha256']:
            return []
        ids = self.invalidate('rules-change', self.state['paragraphs'], reason='Adopted rule bytes changed.')
        self.state['rules'] = copy.deepcopy(rules)
        self.state['rules_sha256'] = content_hash(rules)
        self._event('rules-updated', ids, rules_sha256=self.state['rules_sha256'])
        return ids

    def update_specification(self, spec):
        validate_specification(spec, self.state['blueprint'], self.state['sources'])
        pid = spec['paragraph_id']
        require(pid in self.state['editable_ids'], 'specification change outside authorized paragraph scope')
        claimed_elsewhere = {claim for key, row in self.state['paragraphs'].items() if key != pid
                             for claim in row['spec']['completion']['mandatory_claims']}
        require(not set(spec['completion']['mandatory_claims']) & claimed_elsewhere,
                'proposition assigned to multiple paragraph owners')
        if content_hash(spec) == self.state['paragraphs'][pid]['spec_sha256']:
            return []
        if 'requirements' in self.state['blueprint'] or self.state.get('document_id') or _review_events(self.state):
            self._archive_design()
        ids = self.invalidate('specification-change', [pid], reason='Paragraph contract changed.')
        self.state['paragraphs'][pid].update({'spec': copy.deepcopy(spec), 'spec_sha256': content_hash(spec), 'status': 'source-ready'})
        self._event('specification-updated', ids, spec_sha256=content_hash(spec))
        return ids

    def change_dependencies(self, pid, depends_on):
        require(pid in self.state['editable_ids'], 'dependency change outside authorized paragraph scope')
        blueprint = copy.deepcopy(self.state['blueprint'])
        target = next(p for p in blueprint['paragraphs'] if p['paragraph_id'] == pid)
        target['depends_on'] = list(depends_on)
        blueprint = seal_blueprint(blueprint)
        if blueprint['sha256'] == self.state['blueprint']['sha256']:
            return []
        if 'requirements' in blueprint or self.state.get('document_id'):
            self._archive_design()
        # A new global blueprint binds every local assessment to its revised graph.
        affected = self.invalidate('dependency-change', self.state['paragraphs'], reason='Blueprint dependency graph changed.')
        self.state['blueprint'] = blueprint
        self._event('dependencies-updated', affected, blueprint_sha256=blueprint['sha256'])
        return affected

    def update_dependencies(self, pid, depends_on):
        """Apply the documented dependency update while preserving the old entry point."""
        return self.change_dependencies(pid, depends_on)

    def update_blueprint(self, blueprint, specifications, *, summary=None, reason=None, unit_bindings=None):
        """Adopt a revised argument and contracts while retaining all manuscript bytes."""
        self._active()
        blueprint = seal_blueprint(blueprint, self.state['sources'])
        ids = [p['paragraph_id'] for p in blueprint['paragraphs']]
        require(ids == self._paragraph_ids() and [s.get('paragraph_id') for s in specifications] == ids,
                'blueprint update must retain the authorized paragraph set and order')
        claimed = set()
        for spec in specifications:
            validate_specification(spec, blueprint, self.state['sources'])
            props = set(spec['completion']['mandatory_claims'])
            require(not props & claimed, 'proposition assigned to multiple paragraph owners')
            claimed.update(props)
            if spec['paragraph_id'] not in self.state['editable_ids']:
                old = self.state['paragraphs'][spec['paragraph_id']]['spec']
                for field in ('central_proposition', 'required_content', 'scope'):
                    require(spec[field] == old[field], 'blueprint change alters retained paragraph content')
        if blueprint == self.state['blueprint'] and all(s == self.state['paragraphs'][s['paragraph_id']]['spec'] for s in specifications):
            return []
        if 'requirements' in blueprint or 'requirements' in self.state['blueprint']:
            bindings = self.sentence_unit_bindings()
            bindings.update(unit_bindings or {})
            return self._update_writing_design(blueprint, specifications, summary=summary, reason=reason,
                                               unit_bindings=bindings)
        if self.state.get('document_id'):
            self._archive_design()
        affected = self.invalidate('argument-change', ids, reason='Adopted argument and blueprint changed.')
        self.state['blueprint'] = blueprint
        for spec in specifications:
            row = self.state['paragraphs'][spec['paragraph_id']]
            row.update(spec=copy.deepcopy(spec), spec_sha256=content_hash(spec))
            if not row['text']:
                row['status'] = 'source-ready'
        self._event('blueprint-updated', affected, blueprint_sha256=blueprint['sha256'])
        return affected

    def _update_writing_design(self, blueprint, specifications, *, summary, reason, unit_bindings):
        old = self.state['blueprint']
        require('requirements' in old and 'requirements' in blueprint, 'cannot silently add or remove a versioned contract')
        require(_text(summary) and _text(reason) and '\n' not in summary, 'design revision requires summary and reason')
        _verify_writing_state(self.state)
        require(old['sha256'] == blueprint['sha256'] or old['version'] != blueprint['version'],
                'revised design requires a new version label')
        old_req, new_req = old['requirements'], blueprint['requirements']
        old_brief, new_brief = _verify_version(old_req), _verify_version(new_req)
        require(old_brief['original_request'] == new_brief['original_request'] and
                old_brief['authority'] == new_brief['authority'], 'requirement update changes original request or authority')
        if old_req != new_req:
            require(new_req['revision'] == old_req['revision'] + 1 and old_brief != new_brief,
                    'requirement update must append the next changed revision')
        old_by_id = _rows_by_id(old_brief.get('requirements', []), 'item_id', 'old requirements')
        new_by_id = _rows_by_id(new_brief.get('requirements', []), 'item_id', 'new requirements')
        changed_req = sorted(k for k in set(old_by_id) | set(new_by_id) if old_by_id.get(k) != new_by_id.get(k))
        specs = {spec['paragraph_id']: spec for spec in specifications}
        changed = [pid for pid, spec in specs.items()
                   if _projection(old, self.state['paragraphs'][pid]['spec'], pid) != _projection(blueprint, spec, pid)]
        graph_change = old['argument_structure'] != blueprint['argument_structure']
        if graph_change:
            changed = list(specs)
        scientific_fields = ('scope_items', 'evidence_constraints')
        scientific_spec_fields = ('central_proposition', 'required_content', 'scope', 'terminology', 'supporting_propositions')
        research_reassessment = (graph_change or any(old[k] != blueprint[k] for k in
            ('central_question', 'central_answer', 'definitions', 'quantities', 'conditions')) or
            any(old_brief.get(k) != new_brief.get(k) for k in scientific_fields) or
            any((old_by_id.get(k) or {}).get('kind') == 'content' or (new_by_id.get(k) or {}).get('kind') == 'content'
                for k in changed_req) or
            any(any(self.state['paragraphs'][pid]['spec'].get(k) != specs[pid].get(k) for k in scientific_spec_fields)
                for pid in specs))
        stale_units = []
        for uid, binding in unit_bindings.items():
            require(_text(uid) and isinstance(binding, dict) and binding.get('paragraph_id') in specs and
                    _known_design_binding(self.state, binding['paragraph_id'], binding), 'unit binding version is absent or corrupt: ' + uid)
            if not self._binding_matches(binding['paragraph_id'], binding):
                stale_units.append(uid)
        old_design_hash = _current_design(self.state)['sha256']
        self._archive_design()
        # Invalidate before replacing the design; defer checkpoint until the whole transition is complete.
        checkpoint = self._checkpoint_path
        self._checkpoint_path = None
        try:
            affected = self.invalidate('argument-change' if research_reassessment else 'specification-change',
                                       changed, reason=reason) if changed else []
            self.state['blueprint'] = blueprint
            for pid, spec in specs.items():
                self.state['paragraphs'][pid].update(spec=copy.deepcopy(spec), spec_sha256=content_hash(spec))
            self.state['sections'] = {}
            self.state['manuscript'] = None
            self.state['publication_status'] = 'incomplete'
            for pid, row in self.state['paragraphs'].items():
                if pid not in affected and row['status'] in ('integrated', 'globally-reviewed'):
                    row['status'] = 'locally-reviewed' if row.get('review') else 'drafted'
                if pid not in affected and row['status'] == 'assigned':
                    row['assignment'] = None
                    row['status'] = 'source-ready'
            result = {'affected_paragraph_ids': affected,
                      'affected_unit_ids': sorted(uid for uid, binding in unit_bindings.items()
                                                  if binding['paragraph_id'] in affected or uid in stale_units),
                      'stale_unit_ids': sorted(stale_units),
                      'changed_requirement_ids': changed_req, 'research_reassessment': research_reassessment,
                      'old_design_sha256': old['sha256'], 'design_sha256': blueprint['sha256'],
                      'old_design_snapshot_sha256': old_design_hash, 'design_snapshot_sha256': _current_design(self.state)['sha256'],
                      'old_requirement_sha256': old_req['sha256'], 'requirement_sha256': new_req['sha256']}
            self._event('writing-design-updated', affected, version_summary=summary, reason=reason, **result)
        finally:
            self._checkpoint_path = checkpoint
        if checkpoint is not None:
            self.save(checkpoint)
        return result

    def update_requirements(self, brief, blueprint, specifications, *, summary, reason, unit_bindings=None):
        previous = self.state['blueprint']['requirements']
        require(blueprint.get('requirements', previous) == previous, 'revised design refers to stale requirement version')
        if brief == previous['value']:
            candidate = previous
        else:
            candidate = seal_requirements(brief, self.state['sources'], revision=previous['revision'] + 1,
                                          summary=summary, reason=reason)
        design = {**blueprint, 'requirements': candidate}
        if design != self.state['blueprint']:
            require(design['version'] != self.state['blueprint']['version'], 'revised design requires a new version label')
        result = self.update_blueprint(design, specifications, summary=summary, reason=reason, unit_bindings=unit_bindings)
        if result == []:
            digest = self.state['blueprint']['sha256']
            snapshot = _current_design(self.state)['sha256']
            return {'affected_paragraph_ids': [], 'affected_unit_ids': [], 'stale_unit_ids': [], 'changed_requirement_ids': [],
                    'research_reassessment': False, 'old_design_sha256': digest, 'design_sha256': digest,
                    'old_design_snapshot_sha256': snapshot, 'design_snapshot_sha256': snapshot,
                    'old_requirement_sha256': previous['sha256'], 'requirement_sha256': previous['sha256']}
        return result

    def update_metadata(self, metadata, *, summary=None, reason=None):
        _validate_metadata(metadata)
        versions = self.state.setdefault('metadata_versions', [])
        if versions and versions[-1]['value'] == metadata:
            return copy.deepcopy(versions[-1])
        record = _versioned(metadata, len(versions) + 1, summary=summary, reason=reason)
        versions.append(record)
        self._event('metadata-updated', [], revision=record['revision'], metadata_sha256=record['sha256'],
                    version_summary=summary, reason=reason)
        return copy.deepcopy(record)

    def submission_metadata(self, *, blind=True, fields=None, revision=None):
        versions = self.state.get('metadata_versions', [])
        require(versions, 'no submission metadata')
        revision = len(versions) if revision is None else revision
        require(type(revision) is int and 0 < revision <= len(versions), 'metadata revision absent')
        record = versions[revision - 1]
        value = copy.deepcopy(_verify_version(record))
        chosen = set(METADATA_FIELDS if fields is None else fields)
        # Disclosure and preregistration can identify authors too; disclose only in explicitly nonblind output.
        if blind:
            chosen -= {'authors', 'acknowledgments', 'preregistration', 'disclosure'}
        return {key: item for key, item in value.items() if key in chosen}

    def record_manuscript(self, raw, *, task_id, document_id=None, summary=None, reason=None, parent_sha256=None):
        require(_text(task_id), 'research task identity required')
        existing_id = self.state.get('document_id')
        document_id = document_id or existing_id or content_hash([task_id, self.state['run_id'], self.state['request_sha256']])
        require(_text(document_id) and re.fullmatch(r'[A-Za-z0-9_-]+', document_id), 'invalid document ID')
        require(existing_id is None or (document_id == existing_id and task_id == self.state['task_id']),
                'manuscript belongs to another research series')
        versions = self.state.get('manuscript_versions', [])
        hashes = manuscript_hashes(raw)
        source_snapshot = copy.deepcopy(self.state['sources'])
        design_sha256 = _current_design(self.state)['sha256']
        metadata = self.state.get('metadata_versions', [])
        metadata_sha256 = metadata[-1]['sha256'] if metadata else None
        if (versions and versions[-1]['value']['hashes'] == hashes and versions[-1]['value']['sources'] == source_snapshot
                and versions[-1]['value']['design_snapshot_sha256'] == design_sha256
                and versions[-1]['value'].get('metadata_sha256') == metadata_sha256):
            require(parent_sha256 in (None, versions[-1]['sha256']), 'stale manuscript parent')
            return self.document_identity()
        require(parent_sha256 == (versions[-1]['sha256'] if versions else None), 'stale or absent manuscript parent')
        metadata = self.state.get('metadata_versions', [])
        record = _versioned({'document_id': document_id, 'task_id': task_id, 'run_id': self.state['run_id'],
            'request_sha256': self.state['request_sha256'], 'parent_sha256': parent_sha256,
            'manuscript_sha256': hashes['body_sha256'], 'hashes': hashes,
            'original_bytes': base64.b64encode(raw).decode('ascii'), 'sources': source_snapshot,
            'design_sha256': self.state['blueprint']['sha256'], 'design_snapshot_sha256': design_sha256,
            'metadata_sha256': metadata[-1]['sha256'] if metadata else None},
            len(versions) + 1, summary=summary, reason=reason)
        self.state.update(document_id=document_id, task_id=task_id, manuscript_versions=versions + [record])
        self._event('manuscript-version', [], revision=record['revision'], revision_sha256=record['sha256'],
                    version_summary=summary, reason=reason)
        return self.document_identity()

    def manuscript_snapshot(self, revision=None):
        """Return the hash-verified immutable revision, including raw original and admitted source copies."""
        versions = self.state.get('manuscript_versions', [])
        require(versions, 'no registered manuscript version')
        revision = len(versions) if revision is None else revision
        require(type(revision) is int and 0 < revision <= len(versions), 'manuscript revision absent')
        record = versions[revision - 1]
        _verify_version(record)
        return copy.deepcopy(record)

    def document_identity(self, revision=None):
        record = self.manuscript_snapshot(revision)
        revision = record['revision']
        value = record['value']
        return {'document_id': value['document_id'], 'run_id': value['run_id'], 'revision': revision,
                'manuscript_sha256': value['manuscript_sha256'], 'revision_sha256': record['sha256'],
                'hashes': copy.deepcopy(value['hashes']), 'task_id': value['task_id'],
                'request_sha256': value['request_sha256'], 'parent_sha256': value['parent_sha256'],
                'design_sha256': value['design_sha256'], 'design_snapshot_sha256': value['design_snapshot_sha256']}

    def _record_rows(self, revision=None, paragraph_ids=None, *, public=True, allow_incomplete=False):
        annotations = self.state.get('sentence_annotations')
        if annotations is None:
            require(revision in (None, 1), 'legacy paragraph record has no unit revision')
            ids = [p['paragraph_id'] for p in self.state['blueprint']['paragraphs']]
            value = None
        else:
            value = _sentence_io().current(annotations, revision)
            require(allow_incomplete or value['pending_intent'] is None, 'record output requires finalized units')
            ids = value['paragraph_ids']
        selected = set(ids if paragraph_ids is None else paragraph_ids)
        require(selected <= set(ids) and selected, 'record paragraph selection differs')
        rows = []
        source_format = _source_format(value or {})
        def walk(parent, pid, parent_id=None):
            for uid in value['order'].get(parent, []):
                unit = copy.deepcopy(value['units'][uid])
                if public and _private_attributes(unit['attributes']):
                    continue
                if public:
                    if unit.get('source_span'):
                        unit['source_span'] = {k: unit['source_span'][k] for k in
                                               ('start', 'end', 'byte_start', 'byte_end')}
                    original = unit['text']
                    unit['text'] = _public_unit_text(unit, source_format)
                    if original.strip() and not unit['text'].strip() and not value['order'].get(uid):
                        continue
                    unit['source_refs'] = [
                        ref if isinstance(ref, str) else {k: ref[k] for k in
                            ('source_id', 'source_sha256', 'start', 'end') if k in ref}
                        for ref in unit['source_refs']
                        if not _private_attributes(self.state['sources'].get(
                            ref if isinstance(ref, str) else ref['source_id'], {}))]
                unit.update(paragraph_id=pid, parent_id=parent_id)
                rows.append(unit)
                walk(uid, pid, uid)
        for pid in ids:
            if pid not in selected:
                continue
            if value is not None:
                walk(pid, pid)
            else:
                row = self.state['paragraphs'][pid]
                if allow_incomplete and row['text'] is None:
                    continue
                require(isinstance(row['text'], str), 'paragraph has no text: ' + pid)
                unit = dict(unit_id=pid, paragraph_id=pid, parent_id=None, kind='sentence',
                            text=row['text'], separator='', attributes={}, source_refs=[],
                            generation=max(1, row['generation']), source_span=None, intent=None)
                if public:
                    unit['text'] = _public_unit_text(unit, source_format)
                rows.append(unit)
        require(allow_incomplete or rows, 'record selection has no manuscript units')
        return rows, source_format

    def _check_config(self, genre=None, research_type=None, language=None, *, outlet=None, task=None, selection=None):
        prior = self.state.get('final_check_config', {})
        brief = (self.state['blueprint'].get('requirements') or {}).get('value', {})
        genre = genre or brief.get('genre') or prior.get('genre') or 'paper'
        adopted_ref = brief.get('template_ref')
        selection = selection or prior.get('selection')
        if adopted_ref and adopted_ref.get('source') == 'builtin' and (
                selection is None or selection.get('template_ref') != adopted_ref):
            choices = [research_type] if research_type else list(dict.fromkeys(
                [prior.get('research_type'), 'general', 'empirical', 'theory', 'econometrics']))
            for kind in filter(None, choices):
                try:
                    candidate = _genre_io().resolve_template(genre, kind)
                except ValueError:
                    continue
                if candidate['template_ref'] == adopted_ref:
                    selection = candidate
                    break
        research_type = research_type or (selection or {}).get('research_type') or prior.get('research_type') or 'general'
        language = language or prior.get('language') or next(iter(self.state['paragraphs'].values()))['spec']['writing']['language']
        constraints = check_outlet(self.state['blueprint']['requirements'])['constraints'] if brief else []
        if outlet is None:
            outlet = prior.get('outlet') or brief.get('outlet') or ('constraints' if constraints else None)
        if constraints or isinstance(outlet, dict):
            if isinstance(outlet, list):
                outlet = {'id': 'constraints', 'checks': [{'id': 'item-' + str(i), 'description': description}
                           for i, description in enumerate(outlet, 1)]}
            elif isinstance(outlet, str):
                outlet = {'id': outlet, 'checks': []}
            if isinstance(outlet, dict):
                outlet = copy.deepcopy(outlet)
                checks = [c for c in outlet.get('checks', []) if not c['id'].startswith('adopted-requirement-')]
                checks.extend({'id': 'adopted-requirement-' + sha(c)[:12], 'description': c}
                              for c in constraints)
                outlet['checks'] = checks
        if task is None:
            task = prior.get('task')
        if adopted_ref:
            require(selection is not None and selection.get('template_ref') == adopted_ref,
                    'final checks require the adopted template version')
        return dict(genre=genre, research_type=research_type, language=language, outlet=outlet,
                    task=task, selection=selection)

    @staticmethod
    def _check_candidates(selector, rows):
        patterns = {
            'reference': r'\\(?:cite\w*|ref|eqref|autoref)\b|@(?:[\w][\w:.-]*)|\b(?:Table|Figure|Appendix|Equation)\s+\w+|図\s*\d|表\s*\d',
            'estimate': r'\d|estimate|estimand|standard error|推定|標準誤差|識別',
            'appendix': r'appendix|supplement|付録|補論',
            'footnote': r'\[\^|\\footnote',
            'metadata': r'(?!)',
        }
        return [row for row in rows if selector in ('all', 'structure')
                or selector == row['kind'] or selector == 'table' and row['kind'] == 'figure'
                or selector in patterns and re.search(patterns[selector], row['text'], re.I)]

    def final_checklist(self, genre=None, research_type=None, language=None, *, outlet=None, task=None, selection=None):
        """Recompute all candidates; confirmations never override machine results."""
        config = self._check_config(genre, research_type, language, outlet=outlet, task=task, selection=selection)
        rows, source_format = self._record_rows(public=True)
        rendered = _genre_io().render_units(rows, source_format, source_format=source_format)
        body = rendered['text']
        body_sha256 = sha(body)
        findings = _genre_io().inspect_output(body, source_format)
        original_rows, _ = self._record_rows(public=False)
        original = _genre_io().render_units(original_rows, source_format, source_format=source_format)
        if original['text'] != body:
            findings.extend(_genre_io().inspect_output(original['text'], source_format))
        # Maintain the original genre placement/coverage verdict for marked documents.
        if _genre_io().MARKER.search(body):
            structure = _genre_io().inspect_structure(body, selection=config['selection'])
            if structure and not structure['pass']:
                findings.extend({'code': 'genre-structure', 'category': 'structure', 'detail': error}
                                for error in structure.get('errors', []))
                if structure.get('orphan_exhibits') or structure.get('unassigned_frames'):
                    findings.append({'code': 'genre-placements', 'category': 'structure'})
        checks = _genre_io().compose_checklist(**config)
        history = self.state.get('final_checks', [])
        metadata = (self.state.get('metadata_versions') or [{}])[-1].get('value', {})
        items = []
        for check in checks:
            selected = self._check_candidates(check['selector'], rows)
            pids = sorted({r['paragraph_id'] for r in selected})
            candidates = [{'candidate_id': r['unit_id'], 'unit_id': r['unit_id'], 'generation': r['generation'],
                           'paragraph_id': r['paragraph_id'], 'text': r['text']} for r in selected]
            # Individual dependency projections keep an author-order edit from
            # reopening estimates while an affected paragraph/source does reopen them.
            binding = {'check': check, 'candidates': candidates}
            if check['source'].startswith('template:') and config['selection']:
                binding['template_ref'] = config['selection']['template_ref']
            if 'body' in check['dependencies']:
                binding['body'] = (body_sha256 if check['selector'] in ('all', 'structure', 'metadata')
                                   else [(r['unit_id'], r['generation'], r['text'], r['separator']) for r in selected])
            if 'sources' in check['dependencies']:
                binding['sources'] = {sid: self.state['sources'][sid]['sha256'] for sid in
                                      sorted({sid for pid in pids for sid in self._source_ids(pid)})}
            if 'design' in check['dependencies']:
                binding['design'] = {pid: self._binding(pid).get('local_design_sha256',
                                      self.state['paragraphs'][pid]['spec_sha256']) for pid in pids}
            if 'metadata' in check['dependencies']:
                binding['metadata'] = metadata
            if 'rules' in check['dependencies']:
                binding['rules'] = self.state['rules_sha256']
            relevant = {'body': {'text-regeneration', 'integration-edit'},
                        'design': {'specification-change', 'dependency-change', 'argument-change'},
                        'sources': {'source-change'}, 'rules': {'rules-change'}}
            kinds = set().union(*(relevant.get(dep, set()) for dep in check['dependencies']))
            binding['invalidations'] = [e['sequence'] for e in self.state['events']
                                        if e['kind'] == 'invalidated' and e['change_kind'] in kinds
                                        and set(e['paragraph_ids']) & set(pids)]
            digest = content_hash(binding)
            saved = next((item for item in reversed(history) if item['check_id'] == check['check_id']), None)
            errors = []
            if check['mode'] == 'machine':
                errors = [f for f in findings if f.get('category', 'structure') == check['selector']]
                status = 'fail' if errors else 'pass'
            elif saved and saved['binding_sha256'] == digest and saved['candidates'] == [r['candidate_id'] for r in candidates]:
                status = 'fail' if any(d['decision'] in ('fail', 'unresolved') for d in saved['dispositions']) else 'pass'
            elif not candidates and not check['required']:
                status = 'not-applicable'
            else:
                status = 'stale' if saved else 'pending'
            items.append({**check, 'candidates': candidates, 'candidate_count': len(candidates),
                          'binding_sha256': digest, 'status': status, 'findings': errors,
                          'confirmation': copy.deepcopy(saved)})
        # Readiness is not a substitute for the existing integration gate.
        remaining = [r['check_id'] for r in items if (r['required'] or r['candidate_count'])
                     and r['status'] not in ('pass', 'not-applicable')]
        return {'configuration': config, 'body_sha256': body_sha256, 'items': items, 'remaining': remaining,
                'passed': not remaining and not findings, 'findings': findings}

    def confirm_final_check(self, check_id, *, checklist, dispositions, evidence):
        """Append coverage of exactly the observed candidates and their current binding."""
        self._active()
        require(_text(evidence), 'final check evidence missing (including zero candidates)')
        current = self.final_checklist(**checklist['configuration'])
        require(current == checklist, 'final checklist changed since inspection')
        item = next((r for r in current['items'] if r['check_id'] == check_id), None)
        require(item is not None and item['mode'] == 'human', 'only human final checks may be confirmed')
        ids = [r['candidate_id'] for r in item['candidates']]
        _check_dispositions(ids, dispositions)
        record = {'check_id': check_id, 'binding_sha256': item['binding_sha256'],
                  'body_sha256': current['body_sha256'], 'candidates': ids,
                  'candidate_versions': [{'unit_id': r['unit_id'], 'generation': r['generation'],
                                          'text_sha256': sha(r['text'])} for r in item['candidates']],
                  'dispositions': copy.deepcopy(dispositions),
                  'evidence': evidence, 'configuration': copy.deepcopy(current['configuration'])}
        record['sha256'] = content_hash(record)
        self.state['final_check_config'] = copy.deepcopy(current['configuration'])
        self.state.setdefault('final_checks', []).append(record)
        self._event('final-check-confirmed', [], check_id=check_id, check_sha256=record['sha256'])
        return copy.deepcopy(record)

    def revision_input_sha256(self):
        """R6 provider input is tied to the manuscript and its adopted contracts."""
        return content_hash({'body': self.state.get('manuscript', {}).get('sha256') if self.state.get('manuscript') else None,
                             'design': _current_design(self.state)['sha256'], 'rules': self.state['rules_sha256'],
                             'metadata': (self.state.get('metadata_versions') or [{}])[-1].get('sha256'),
                             'sources': {k: v['sha256'] for k, v in self.state['sources'].items()},
                             'units': _sentence_io().state_hash(self.state['sentence_annotations'])
                             if 'sentence_annotations' in self.state else None})

    def export_record(self, format_name, *, revision=None, paragraph_ids=None, mode='preview',
                      include_private=False, reviewer_comment_ids=(), revision_receipt_provider=None):
        require(mode in ('preview', 'release'), 'record export mode differs')
        require(format_name in ('markdown', 'quarto', 'latex', 'jsonl'), 'record export format differs')
        _verify_writing_state(self.state)
        reference_findings = _check_record_references(self)
        require(not any(r['severity'] == 'error' for r in reference_findings), 'record contains invalid current references')
        public_rows, source_format = self._record_rows(revision, paragraph_ids, public=True)
        output = _genre_io().render_units(public_rows, source_format if format_name == 'jsonl' else format_name,
                                          source_format=source_format)
        # Check source before transformation, then the produced syntax.
        source = _genre_io().render_units(public_rows, source_format, source_format=source_format)
        original_rows, _ = self._record_rows(revision, paragraph_ids, public=False)
        original = _genre_io().render_units(original_rows, source_format, source_format=source_format)
        issues = _genre_io().inspect_output(original['text'], source_format)
        issues += _genre_io().inspect_output(source['text'], source_format)
        issues += _genre_io().inspect_output(output['text'], source_format if format_name == 'jsonl' else format_name)
        excerpt_findings = []
        if paragraph_ids is not None and issues:
            full_rows, _ = self._record_rows(revision, public=True)
            full = _genre_io().render_units(full_rows, source_format, source_format=source_format)
            if not _genre_io().inspect_output(full['text'], source_format):
                excerpt_codes = {'missing-label', 'missing-footnote', 'unreferenced-footnote'}
                excerpt_findings = [i for i in issues if i['code'] in excerpt_codes]
                issues = [i for i in issues if i['code'] not in excerpt_codes]
        require(not issues, 'record output structure differs: ' + json.dumps(issues, ensure_ascii=False))
        spans = output['spans']
        if format_name == 'jsonl':
            parts, spans, chars, bytes_ = [], [], 0, 0
            for row in public_rows:
                public = {key: row.get(key) for key in ('unit_id', 'generation', 'kind', 'paragraph_id', 'parent_id',
                           'text', 'separator', 'source_span', 'source_refs', 'claim_ids')}
                public['attributes'] = {key: row['attributes'][key] for key in
                    ('label', 'level', 'exhibit_id', 'saved_result_id', 'ordered', 'inline', 'footnote_refs')
                    if key in row['attributes']}
                line = canonical(public).decode() + '\n'
                spans.append({'unit_id': row['unit_id'], 'generation': row['generation'], 'start': chars,
                              'end': chars + len(line), 'byte_start': bytes_, 'byte_end': bytes_ + len(line.encode()),
                              'source_span': row.get('source_span')})
                parts.append(line)
                chars += len(line)
                bytes_ += len(line.encode())
            output['text'] = ''.join(parts)
        current_revision = len(self.state.get('sentence_annotations', {}).get('history', [])) or 1
        checklist = self.final_checklist()
        remaining = list(checklist['remaining'])
        if revision not in (None, current_revision) or paragraph_ids is not None:
            remaining.append('selected-version-needs-review')
        publication = None
        if mode == 'release':
            require(not reference_findings, 'release requires review of stale unit annotations')
            require(revision in (None, current_revision) and paragraph_ids is None, 'release requires the current whole manuscript')
            require(checklist['passed'], 'release final checklist failed or pending')
            packet = self.packet(revision_receipt_provider=revision_receipt_provider)
            publication = validate_packet(packet, self.state['manuscript']['text'])
            require(publication['valid'], 'publication packet failed: ' + '; '.join(publication['issues']))
        report = {'body_sha256': sha(source['text']), 'output_sha256': sha(output['text']), 'format': format_name,
                  'revision': revision or current_revision, 'mode': mode, 'remaining': remaining,
                  'spans': spans, 'references': output['references'], 'publication': publication,
                  'excerpt_findings': excerpt_findings}
        # Private checklist evidence and candidate text never go to the public sidecar.
        report['reference_findings'] = [{k: v for k, v in f.items() if k != 'message'} for f in reference_findings]
        report['checklist'] = [{'check_id': r['check_id'], 'mode': r['mode'], 'status': r['status'],
                                'candidate_count': r['candidate_count']} for r in checklist['items']]
        result = {'text': output['text'], 'spans': spans, 'references': output['references'], 'report': report}
        if include_private:
            import csv
            import io
            rows, _ = self._record_rows(revision, paragraph_ids, public=False)
            stream = io.StringIO()
            writer = csv.writer(stream, delimiter='\t', lineterminator='\n')
            writer.writerow(['unit_id', 'generation', 'paragraph_id', 'text', 'intent', 'evidence', 'dispositions'])
            comments = [self.comment_status(e['comment_id']) for e in _review_events(self.state) if e['event'] == 'comment']
            diagnostics = [d for record in self.state.get('writing_review', {}).get('diagnoses', [])
                           for d in record['candidates']]
            for row in rows:
                decisions = [c for c in comments if c['target']['id'] == row['unit_id']]
                decisions += [d for d in diagnostics if any(ref['unit_id'] == row['unit_id']
                              for ref in d['unit_refs'])]
                decisions += [c for c in self.state.get('final_checks', []) if row['unit_id'] in c['candidates']]
                writer.writerow([row['unit_id'], row['generation'], row['paragraph_id'], row['text'],
                                 canonical(row.get('intent')).decode(), canonical(row.get('source_refs', [])).decode(),
                                 canonical(decisions).decode()])
            result['private'] = stream.getvalue()
        if reviewer_comment_ids:
            _unique_texts(list(reviewer_comment_ids), 'approved reviewer comment IDs')
            approved = []
            for cid in reviewer_comment_ids:
                status = self.comment_status(cid)
                require(status['status'] == 'accepted', 'reviewer response requires a current accepted comment')
                acceptance = next(e for e in _review_events(self.state) if e['sha256'] == status['accepted_sha256'])
                approved.append({'comment_id': cid, 'target': _current_review_target(
                    self.state, status['target']['kind'], status['target']['id']), 'reason': acceptance['reason']})
            result['reviewer'] = ''.join(canonical(r).decode() + '\n' for r in approved)
        return result

    def writing_bundle_record(self, *, revision, unit_revision, paragraph_ids, allow_sources,
                              author_id, authority, reuse, reviewer_comment_ids=()):
        """Project an expressly approved, registered manuscript revision for peer review.

        The projection is not a resumable checkpoint: no original source bodies,
        private intentions, requests, design bodies or review histories travel.
        File selection, inventory and restoration belong to reproduction.py.
        """
        _verify_writing_state(self.state)
        require(type(revision) is int and revision > 0 and type(unit_revision) is int and unit_revision > 0,
                'select both manuscript and unit revisions explicitly')
        require(_text(authority) and reuse in WRITING_REUSE, 'explicit sharing authority and reuse permission required')
        selected = _unique_texts(paragraph_ids, 'shared paragraph IDs')
        permitted = _unique_texts(allow_sources, 'approved source IDs')
        require(selected, 'explicit manuscript paragraph scope required')
        snapshot = self.manuscript_snapshot(revision)
        registered = snapshot['value']
        design = next(d for d in _design_versions(self.state) if d['sha256'] == registered['design_snapshot_sha256'])
        brief = design['blueprint'].get('requirements', {}).get('value', {})
        require(author_id == brief.get('credited_author', self.state['author_id']),
                'sharing author differs from the registered credited author')
        specs = design['specifications']
        require(selected <= set(specs), 'paragraph outside registered manuscript scope')
        original_rows, fmt = self._record_rows(unit_revision, public=False)
        original = _genre_io().render_units(original_rows, fmt, source_format=fmt)['text']
        require(manuscript_hashes(original.encode())['body_sha256'] == registered['manuscript_sha256'],
                'selected unit revision differs from the registered manuscript revision')
        annotations = self.state.get('sentence_annotations')
        unit_hash = (annotations['history'][unit_revision - 1]['sha256'] if annotations
                     else content_hash(original_rows))
        source_catalog = registered['sources']
        in_scope = set(brief.get('experience_source_ids', []))
        for para in design['blueprint']['paragraphs']:
            pid = para['paragraph_id']
            if pid in selected:
                in_scope.update(para['source_ids'])
                in_scope.update(item['source_id'] for item in specs[pid]['required_content'])
                in_scope.update(specs[pid]['writing']['source_references'])
        require(permitted <= set(source_catalog) & in_scope,
                'approved source is absent or outside the selected manuscript scope')
        require(all(not _private_attributes(source_catalog[sid]) and
                    not _private_attributes(self.state['sources'].get(sid, {})) for sid in permitted),
                'a private source cannot be included in a writing bundle')
        sources = {sid: source_catalog[sid]['sha256'] for sid in allow_sources}
        exported = self.export_record(fmt, revision=unit_revision, paragraph_ids=paragraph_ids)
        public_rows, _ = self._record_rows(unit_revision, paragraph_ids, public=True)
        raw_by_id = {row['unit_id']: row for row in original_rows}
        units = []
        for row in public_rows:
            raw = raw_by_id[row['unit_id']]
            # A selected historical source must still match the exact source version
            # referenced by that unit. Other sources and their locations are omitted.
            referenced = {}
            for ref in raw['source_refs']:
                sid = ref if isinstance(ref, str) else ref['source_id']
                if sid in sources:
                    if isinstance(ref, dict):
                        require(ref.get('source_sha256', sources[sid]) == sources[sid],
                                'unit references another approved source version')
                    referenced[sid] = sources[sid]
            public = {key: row[key] for key in ('unit_id', 'generation', 'kind', 'paragraph_id',
                       'parent_id', 'text', 'separator')}
            public['source_span'] = row.get('source_span')
            attrs = row['attributes']
            # Only rendering attributes and approved exhibit/result identifiers.
            public['attributes'] = {k: attrs[k] for k in ('label', 'level', 'ordered', 'inline', 'footnote_refs')
                                    if k in attrs and attrs[k] is not None}
            if row['kind'] == 'display-math' and not row['text'] and not row.get('source_span'):
                public['attributes']['body'] = attrs['body']
            for key, source_key, id_key in (('exhibit_id', 'display_item', 'id'),
                                           ('saved_result_id', 'research_result', 'result_id')):
                if attrs.get(key) and any(source_catalog[sid].get(source_key, {}).get(id_key) == attrs[key]
                                        for sid in sources):
                    public['attributes'][key] = attrs[key]
            public['source_refs'] = [{'source_id': sid, 'source_sha256': digest} for sid, digest in referenced.items()]
            units.append(public)
        ids = list(dict.fromkeys(row['paragraph_id'] for row in units))
        require(set(ids) == selected, 'selected paragraph has no shareable body')
        responses = []
        if reviewer_comment_ids:
            _unique_texts(list(reviewer_comment_ids), 'approved reviewer response IDs')
            # Reuse W6's accepted-comment export rather than exposing W5 history.
            review_export = self.export_record(fmt, revision=unit_revision, paragraph_ids=paragraph_ids,
                                               reviewer_comment_ids=reviewer_comment_ids)
            for line in review_export['reviewer'].splitlines():
                response = json.loads(line)
                target = response['target']
                require(target['kind'] == 'unit' and any(
                    row['unit_id'] == target['id'] and row['generation'] == target['generation']
                    and sha(row['text']) == target['sha256'] for row in units),
                    'reviewer response target is absent from the selected public unit revision')
                responses.append({'comment_id': response['comment_id'], 'unit_id': target['id'],
                                  'generation': target['generation'], 'reason': response['reason']})
        body = exported['text']
        record = {'schema_version': WRITING_BUNDLE_VERSION, 'source_origin': 'shared',
                  'document_id': registered['document_id'], 'revision': revision,
                  'revision_sha256': snapshot['sha256'], 'unit_revision': unit_revision,
                  'unit_revision_sha256': unit_hash, 'author_id': author_id, 'authority': authority,
                  'reuse': reuse, 'format': fmt, 'body_sha256': sha(body),
                  'paragraph_ids': ids, 'sources': sources, 'units': units,
                  'reviewer_responses': responses}
        validate_writing_bundle_record(record, body)
        return record, body

    def packet(self, *, target='message://final', text=None, compact=None, revision_receipt_provider=None):
        require(self.state['manuscript'] is not None, 'global integration missing')
        if 'sentence_annotations' in self.state:
            require(_sentence_io().current(self.state['sentence_annotations'])['pending_intent'] is None,
                    'publication requires consumption of the pending sentence intent')
            _verify_writing_state(self.state)
        manuscript = self.state['manuscript']['text']
        require(text is None or text == manuscript, 'candidate differs from integrated manuscript')
        result = copy.deepcopy(self.state)
        result['target'] = target
        result['candidate_sha256'] = sha(manuscript)
        result['publication_status'] = 'integrated'
        if 'final_check_config' in self.state:
            checklist = self.final_checklist()
            require(checklist['passed'], 'final checklist failed or pending')
        if revision_receipt_provider is not None:
            digest = self.revision_input_sha256()
            receipt = revision_receipt_provider(digest)
            _verify_revision_receipt(receipt, digest)
            result['revision_receipt'] = copy.deepcopy(receipt)
        result['packet_sha256'] = content_hash(result)
        if compact is True or (compact is None and len(canonical(result)) > 8 * 1024 * 1024):
            return compact_packet(result)
        return result

    def save(self, path):
        path = Path(path).absolute()
        path.parent.mkdir(parents=True, exist_ok=True)
        require(not path.is_symlink(), 'state path is a symlink')
        _verify_writing_state(self.state)
        value = {'sha256': content_hash(self.state), 'state': self.state}
        with _state_io().locked(path):
            if path.exists():
                prior = json.loads(path.read_text(encoding='utf-8'))
                require(prior.get('sha256') == content_hash(prior.get('state')), 'existing state checksum differs')
                expected = self._checkpoint_sha256 if self._loaded_path == path else None
                require(prior['sha256'] == value['sha256'] or prior['sha256'] == expected,
                        'state changed since load; refuse stale overwrite')
                for key in ('design_history', 'manuscript_versions', 'metadata_versions', 'final_checks'):
                    history = prior['state'].get(key, [])
                    require(self.state.get(key, [])[:len(history)] == history, 'immutable history overwritten: ' + key + '; restore the original history and append new records after it')
                for key in ('diagnoses', 'proposals', 'events'):
                    reviews = prior['state'].get('writing_review', {}).get(key, [])
                    require(self.state.get('writing_review', {}).get(key, [])[:len(reviews)] == reviews,
                            'immutable writing review history overwritten: ' + key)
                if 'sentence_annotations' in prior['state']:
                    history = prior['state']['sentence_annotations']['history']
                    require(self.state.get('composition_mode') == prior['state']['composition_mode'] and
                            self.state.get('sentence_annotations', {}).get('history', [])[:len(history)] == history,
                            'immutable sentence annotation history overwritten')
                if 'requirements' in prior['state']['blueprint'] or prior['state'].get('document_id'):
                    previous_design = _current_design(prior['state'])
                    require(previous_design == _current_design(self.state) or
                            previous_design in self.state.get('design_history', []),
                            'prior design must be retained before an update')
                if prior['state'].get('document_id'):
                    require(self.state.get('document_id') == prior['state']['document_id'] and
                            self.state.get('task_id') == prior['state']['task_id'], 'document series overwritten')
            if not path.exists() or prior['sha256'] != value['sha256']:
                _atomic_save(path, canonical(value))
            self._checkpoint_path = path
            self._loaded_path = path
            self._checkpoint_sha256 = value['sha256']

    @classmethod
    def load(cls, path, *, resume=True):
        path = Path(path).absolute()
        require(path.is_file() and not path.is_symlink(), 'state file missing or symlink')
        value = _state_io().gate.parse_json(path.read_bytes())
        run = cls._from_checkpoint(value)
        state = run.state
        run._checkpoint_path = path if resume else None
        run._checkpoint_sha256 = value['sha256']
        run._loaded_path = path
        if resume:
            run._event('resumed', state['paragraphs'], instruction_context=instruction_packet(state['request'], state['rules'], event='task-resume'))
        return run

    @classmethod
    def _from_checkpoint(cls, value):
        """Validate checkpoint content without resumption or temporary writes."""
        require(isinstance(value, dict) and set(value) == {'state', 'sha256'}
                and isinstance(value['state'], dict) and value['sha256'] == content_hash(value['state']),
                'state envelope or checksum differs')
        state = value['state']
        require(type(state.get('schema_version')) is int and state['schema_version'] == SCHEMA_VERSION, 'state schema differs')
        require(state['request_sha256'] == sha(state['request']), 'restored original request differs')
        require(state['rules_sha256'] == validate_rules(state['rules']), 'restored rules differ')
        require(state['blueprint']['sha256'] == validate_blueprint(state['blueprint'], current_order=False),
                'restored blueprint differs')
        normalize_sources(state['sources'])
        for pid, row in state['paragraphs'].items():
            require(row['status'] in STATES and row['spec_sha256'] == content_hash(row['spec']), 'restored specification differs')
            validate_specification(row['spec'], state['blueprint'])
            require(row['text_sha256'] == (sha(row['text']) if row['text'] else None), 'restored paragraph text differs')
            if row.get('writer') and row['writer'].get('execution_kind') != 'preserved-original':
                validate_execution_record(row['writer'], execution_kind=state['execution_kind'], author_id=state['author_id'])
            if row.get('review'):
                validate_execution_record(row['review']['record'], execution_kind=state['execution_kind'])
        _verify_writing_state(state)
        return cls(state)


# Index contains references only. ParagraphRun owns the manuscript and version history.
WRITING_INDEX = 'work/writing/index.json'


def _private_path(root, relative):
    relative = _state_io().relative(root, relative, exists=False)
    require(Path(relative).parts[0] == 'work', 'writing records must be inside project work/')
    for candidate in (relative, Path(relative).with_suffix('.lock').as_posix()):
        _state_io().relative(root, candidate, exists=False)
        checked = subprocess.run(['git', '-C', str(root), 'check-ignore', '-q', '--', candidate], capture_output=True)
        require(checked.returncode == 0, 'writing record path is not git-ignored: ' + candidate)
    return root / relative


def _document_path(root, document_id):
    require(_text(document_id) and re.fullmatch(r'[A-Za-z0-9_-]+', document_id), 'invalid document ID')
    return _private_path(root, 'work/writing/' + document_id + '/paragraph-state.json')


@contextmanager
def _index_lock(path):
    """state.locked is nonblocking; retry briefly on independent concurrent writers."""
    for attempt in range(100):
        lock = _state_io().locked(path)
        try:
            lock.__enter__()
        except ValueError as exc:
            if 'State writer active' not in str(exc) or attempt == 99:
                raise
            time.sleep(.02)
        else:
            break
    try:
        yield
    finally:
        lock.__exit__(None, None, None)


def _read_document_index(path):
    if not path.exists():
        return {}
    value = json.loads(path.read_text(encoding='utf-8'))
    require(isinstance(value, dict), 'writing index must be an object')
    records = value.get('records')
    require(isinstance(records, dict) and value.get('sha256') == content_hash(records), 'writing index checksum differs')
    paths = set()
    for docid, row in records.items():
        require(isinstance(row, dict) and set(row) == {'document_id', 'relative_path', 'run_id', 'revision', 'manuscript_sha256'},
                'writing index entry fields differ')
        _texts(row, ('document_id', 'relative_path', 'run_id', 'manuscript_sha256'), 'writing index')
        require(docid == row['document_id'] and row['relative_path'] not in paths and
                type(row['revision']) is int and row['revision'] > 0, 'writing index identity conflict')
        paths.add(row['relative_path'])
    return records


def _write_document_index(path, records):
    _atomic_save(path, canonical({'records': records, 'sha256': content_hash(records)}))


def list_documents(root):
    root = Path(root).resolve(strict=True)
    path = _private_path(root, WRITING_INDEX)
    records = _read_document_index(path)
    for row in records.values():
        _state_io().relative(root, row['relative_path'], exists=False)
        _document_path(root, row['document_id'])
    return list(copy.deepcopy(records).values())


def _registered_document(root, document_id):
    root = Path(root).resolve(strict=True)
    path = _private_path(root, WRITING_INDEX)
    entry = _read_document_index(path).get(document_id)
    require(entry is not None, 'document is not registered')
    run = ParagraphRun.load(_document_path(root, document_id), resume=False)
    identity = run.document_identity(entry['revision'])
    require(all(identity[key] == entry[key] for key in ('document_id', 'run_id', 'revision', 'manuscript_sha256')),
            'registered identity differs from saved revision')
    return entry, run


def open_document(root, document_id, *, resume=False):
    _, run = _registered_document(root, document_id)
    if resume:
        run._checkpoint_path = run._loaded_path
        run._event('resumed', run.state['paragraphs'], instruction_context=instruction_packet(
            run.state['request'], run.state['rules'], event='task-resume'))
    return run


def register_document(root, manuscript_path, run, *, task_id, document_id=None, expected=None,
                      summary=None, reason=None):
    """Register or advance an explicit private writing record; compare index entry under lock.

    A failed index replace leaves the previous referenced revision valid in the same run.
    Rename uses the same identity plus the exact previously observed entry.
    """
    root = Path(root).resolve(strict=True)
    relative = _state_io().relative(root, manuscript_path)
    index = _private_path(root, WRITING_INDEX)
    with _index_lock(index):
        records = _read_document_index(index)
        by_path = next((row for row in records.values() if row['relative_path'] == relative), None)
        docid = document_id or run.state.get('document_id') or (by_path or {}).get('document_id') or content_hash([task_id, run.state['run_id'], run.state['request_sha256']])
        previous = records.get(docid)
        require(by_path is None or by_path['document_id'] == docid, 'manuscript path belongs to another document')
        path = _document_path(root, docid)
        received = root / 'work/writing-received'
        require(not received.is_symlink() and (not received.exists() or
                (received.is_dir() and not any(p.name.casefold() == docid.casefold() for p in received.iterdir()))),
                'document ID belongs to a received writing record')
        require(not (root / relative).is_relative_to(index.parent), 'manuscript path is a private writing record')
        raw = (root / relative).read_bytes()
        if path.exists():
            saved = ParagraphRun.load(path, resume=False)
            require(saved.state['run_id'] == run.state['run_id'] and saved.state['request_sha256'] == run.state['request_sha256']
                    and saved.state['task_id'] == task_id, 'document ID belongs to another research series')
            if previous:
                old_identity = saved.document_identity(previous['revision'])
                require(old_identity['manuscript_sha256'] == previous['manuscript_sha256'], 'registered version differs')
                if (previous['relative_path'] == relative and old_identity['hashes'] == manuscript_hashes(raw)
                        and saved.state['manuscript_versions'][previous['revision'] - 1]['value']['sources'] == run.state['sources']
                        and saved.state['manuscript_versions'][previous['revision'] - 1]['value']['design_snapshot_sha256'] == _current_design(run.state)['sha256']
                        and saved.state['manuscript_versions'][previous['revision'] - 1]['value'].get('metadata_sha256')
                        == (run.state['metadata_versions'][-1]['sha256'] if run.state.get('metadata_versions') else None)
                        and (expected is None or expected == previous)):
                    return copy.deepcopy(previous)
                require(expected == previous, 'registration changed since read; supply current index entry')
            else:
                require(expected is None, 'document is no longer registered')
            # Reuse the persisted owner; never replace newer history with an old in-memory run.
            if run._loaded_path == path and run._checkpoint_sha256 == saved._checkpoint_sha256:
                require(run.state.get('manuscript_versions') == saved.state.get('manuscript_versions'),
                        'registration must advance from saved manuscript history')
            else:
                require(run.state['sources'] == saved.state['sources'] and
                        _current_design(run.state)['sha256'] == _current_design(saved.state)['sha256'],
                        'reload the saved writing record before advancing it')
                run = saved
        else:
            require(previous is None and expected is None, 'registered document state missing or stale')
        parent = run.document_identity()['revision_sha256'] if run.state.get('manuscript_versions') else None
        # No auto-checkpoint before index lock and all conflict checks.
        run._checkpoint_path = None
        identity = run.record_manuscript(raw, task_id=task_id, document_id=docid,
                                         parent_sha256=parent, summary=summary, reason=reason)
        run.save(path)
        require((root / relative).read_bytes() == raw, 'manuscript changed during registration')
        entry = {key: identity[key] for key in ('document_id', 'run_id', 'revision', 'manuscript_sha256')}
        entry['relative_path'] = relative
        records[docid] = entry
        _write_document_index(index, records)
        return copy.deepcopy(entry)


def unregister_document(root, document_id, *, expected):
    """Unlink an index entry with CAS; retain manuscript and every version."""
    root = Path(root).resolve(strict=True)
    index = _private_path(root, WRITING_INDEX)
    with _index_lock(index):
        records = _read_document_index(index)
        require(document_id in records and records[document_id] == expected, 'registration changed since read')
        del records[document_id]
        _write_document_index(index, records)


def document_catalog_reference(root, document_id):
    """Return the existing task/catalog-style path and content version reference."""
    root = Path(root).resolve(strict=True)
    entry, run = _registered_document(root, document_id)
    identity = run.document_identity(entry['revision'])
    path = _document_path(root, document_id).relative_to(root).as_posix()
    return {**identity, 'id': document_id, 'kind': 'writing-record', 'path': path,
            'content_version': identity['revision_sha256'],
            'source_reference': {'path': path, 'keys': ['state', 'manuscript_versions', entry['revision'] - 1],
                                 'content_version': identity['revision_sha256']}}


def save_draft(root, relative_path, raw, revision, *, edit_target=None, expected_bytes_sha256=None):
    """Write a distinct draft-rN by default; edit original only when explicitly bound."""
    root = Path(root).resolve(strict=True)
    relative = _state_io().relative(root, relative_path)
    path = root / relative
    manuscript_hashes(raw)
    require(type(revision) is int and revision > 0, 'invalid draft revision')
    if edit_target is None:
        output = path.with_name(path.stem + '-draft-r' + str(revision) + path.suffix)
        # Publish a complete file without replacing an existing draft.
        _atomic_save(output, raw, exclusive=True)
    else:
        require(_state_io().relative(root, edit_target) == relative and
                sha(path.read_bytes()) == expected_bytes_sha256, 'explicit edit target or original version differs')
        with _state_io().locked(path):
            require(sha(path.read_bytes()) == expected_bytes_sha256, 'edit target changed')
            _atomic_save(path, raw)
        output = path
    return {'relative_path': output.relative_to(root).as_posix(), **manuscript_hashes(raw)}


def validate_packet(packet, candidate_text=None, text_artifacts=None, *, observe=None):
    """Record artifact-bound diagnostics consumed by the native whole-candidate gate."""
    issues = []
    submitted_packet = packet
    try:
        require(isinstance(packet, dict), 'paragraph packet must be an object')
        packet = unpack_packet(packet)
        require(packet.get('operation') in OPERATIONS, 'paragraph packet operation differs')
        require(packet['request_sha256'] == sha(packet['request']), 'packet original request differs')
        require(packet['rules_sha256'] == validate_rules(packet['rules']), 'packet rules differ')
        blueprint = packet['blueprint']
        sources = normalize_sources(packet['sources'])
        require(blueprint['sha256'] == validate_blueprint(blueprint, sources), 'packet blueprint differs')
        _verify_writing_state(packet, observe=observe)
        if 'final_check_config' in packet:
            require(ParagraphRun(packet).final_checklist()['passed'], 'packet final checklist failed or pending')
        if 'revision_receipt' in packet:
            _verify_revision_receipt(packet['revision_receipt'], ParagraphRun(packet).revision_input_sha256())
        ids = [p['paragraph_id'] for p in blueprint['paragraphs']]
        require(set(ids) == set(packet['paragraphs']), 'packet paragraph coverage differs')
        execution_kind = packet['execution_kind']
        require(execution_kind in EXECUTION_KINDS, 'packet execution kind differs')
        if execution_kind == 'single-agent-sequential':
            run = ParagraphRun(packet)
            for pid in ids:
                row = packet['paragraphs'][pid]
                require(row['status'] == 'integrated' and run._current_draft(pid),
                        'integrated paragraph binding differs: ' + pid)
                validate_specification(row['spec'], blueprint, sources)
                writer = row['writer']
                if writer.get('execution_kind') == 'preserved-original':
                    require(pid not in packet['editable_ids'] and row['text'] == packet['original_paragraphs'][pid]
                            and writer.get('original_sha256') == row['text_sha256'], 'preserved original differs')
                else:
                    original = validate_execution_record(writer, execution_kind=execution_kind, observe=observe)
                    task, _ = _record_parts(writer)
                    if task['operation'] == 'writing:paragraph':
                        require(original.get('paragraph_id') == pid and original.get('text') == row['text'],
                                'paragraph differs from its writer return')
                    else:
                        require(task['operation'] in ('writing:section-integrate', 'writing:manuscript-integrate')
                                and original.get('paragraphs', {}).get(pid) == row['text'],
                                'paragraph differs from its integration return')
                if pid not in packet['editable_ids']:
                    require(row['text'] == packet['original_paragraphs'][pid], 'retained paragraph changed')
            texts = {pid: packet['paragraphs'][pid]['text'] for pid in ids}
            manuscript = '\n\n'.join(texts.values())
            integration = packet['manuscript']
            require(integration['status'] == 'integrated' and integration['text'] == manuscript and
                    integration['sha256'] == packet['candidate_sha256'] == sha(manuscript),
                    'integrated manuscript differs')
            original = validate_execution_record(integration['execution'], execution_kind=execution_kind, observe=observe)
            task, _ = _record_parts(integration['execution'])
            payload = task['payload']
            require(task['operation'] == 'writing:manuscript-integrate' and payload['blueprint'] == blueprint and
                    payload['sources'] == sources and payload['specifications'] ==
                    {pid: packet['paragraphs'][pid]['spec'] for pid in ids},
                    'integration source or specification binding differs')
            require(task['instruction_context'] == instruction_packet(packet['request'], packet['rules']),
                    'integration instructions differ')
            require(set(payload['paragraphs']) == set(ids) and payload['paragraph_hashes'] ==
                    {pid: sha(text) for pid, text in payload['paragraphs'].items()} and
                    original.get('paragraph_hashes') == payload['paragraph_hashes'],
                    'integration input paragraphs differ')
            require(original.get('paragraphs') == texts and original.get('text') == manuscript and
                    original.get('findings') == [], 'integrated return differs or has remaining findings')
            target = packet['target']
            require(target == 'message://final' or target.startswith('artifact://'), 'paragraph target is invalid')
            target_text = candidate_text if target == 'message://final' else (text_artifacts or {}).get(target[len('artifact://'):])
            if isinstance(target_text, bytes):
                target_text = target_text.decode('utf-8')
            require(target_text == manuscript, 'candidate target differs from integrated text')
            return {'valid': True, 'issues': [], 'paragraph_count': len(ids),
                    'bundle_sha256': content_hash(submitted_packet),
                    'execution_assurance': 'host-observed' if observe is not None else 'stored-record-consistent'}
        argument = _argument_io()
        argument_record = packet['argument_review']['record']
        argument_review = argument.review_argument(blueprint['argument_structure'], sources,
            _RecordedArgumentHost(argument_record, execution_kind, packet['author_id'], observe),
            independent=True,
            instructions=instruction_packet(packet['request'], packet['rules'], event='argument-review'))
        require(argument_review['valid'] and argument_review['argument_sha256'] == packet['argument_review']['argument_sha256'],
                'adopted argument review failed or differs')
        run = ParagraphRun(copy.deepcopy(packet))
        claimed = set()
        for pid in ids:
            row = packet['paragraphs'][pid]
            require(row['status'] in ('integrated', 'globally-reviewed'), 'paragraph integration incomplete: ' + pid)
            require(row['spec_sha256'] == validate_specification(row['spec'], blueprint, sources), 'paragraph specification differs')
            claims = set(row['spec']['completion']['mandatory_claims'])
            require(not claimed & claims, 'proposition assigned to multiple paragraph owners')
            claimed.update(claims)
            require(row['text_sha256'] == sha(row['text']), 'paragraph text differs')
            writer = row['writer']
            if writer.get('execution_kind') == 'preserved-original':
                require(pid not in packet['editable_ids'] and row['text'] == packet['original_paragraphs'][pid] and
                        writer.get('original_sha256') == sha(row['text']), 'preserved original writer record differs')
            else:
                original_draft = validate_execution_record(writer, execution_kind=execution_kind,
                                                           author_id=packet['author_id'], observe=observe)
                writer_task, _ = _record_parts(writer)
                if writer_task['operation'] == 'writing:paragraph':
                    require(original_draft.get('paragraph_id') == pid and original_draft.get('text') == row['text'],
                            'paragraph draft differs from writer original return')
                else:
                    require(writer_task['operation'] in ('writing:section-integrate', 'writing:manuscript-integrate') and
                            original_draft.get('paragraphs', {}).get(pid) == row['text'],
                            'paragraph edit differs from integrator original return')
            require(row['review'] and run._binding_matches(pid, row['review']['binding']), 'paragraph review binding differs')
            review = row['review']['record']
            original_review = validate_execution_record(review, execution_kind=execution_kind, observe=observe)
            review_task, _ = _record_parts(review)
            payload = review_task['payload']
            require(review_task['operation'] == 'writing:paragraph-review' and payload.get('text') == row['text'] and
                    content_hash(payload.get('specification')) == row['review']['binding']['spec_sha256'] and
                    payload.get('binding') == row['review']['binding'],
                    'local review assignment differs from current paragraph')
            require(review_task['instruction_context'] == instruction_packet(packet['request'], packet['rules'], paragraph_id=pid),
                    'local reviewer did not receive the adopted instructions')
            require(all(payload['sources'].get(sid) == sources[sid] for sid in run._binding(pid)['sources']),
                    'local review source assignment differs')
            if execution_kind == 'independent-subagent':
                require(review['worker_id'] != writer['worker_id'], 'local independent reviewer is the paragraph writer')
            require(original_review.get('binding') == row['review']['binding'], 'local original review binding differs')
            result = validate_local_review(original_review, payload['specification'], row['text'], sources,
                                           [] if payload.get('diagnosis_only') else
                                           scan_paragraph(row['text'], packet['rules']['dictionary']),
                                           diagnosis_only=payload.get('diagnosis_only', False))
            require(result['passed'], 'paragraph local review failed: ' + pid)
            if pid not in packet['editable_ids']:
                require(row['text'] == packet['original_paragraphs'][pid], 'retained paragraph changed')
        manuscript = '\n\n'.join(packet['paragraphs'][pid]['text'] for pid in ids)
        require(packet['manuscript']['text'] == manuscript and packet['manuscript']['sha256'] == sha(manuscript), 'manuscript differs from paragraph assembly')
        require(packet['candidate_sha256'] == sha(manuscript), 'packet candidate binding differs')
        expected_sections = {p['section_id'] for p in blueprint['paragraphs']}
        require(set(packet['sections']) == expected_sections, 'section integration coverage differs')
        for section_id, integration in list(packet['sections'].items()) + [(None, packet['manuscript'])]:
            section_ids = [p['paragraph_id'] for p in blueprint['paragraphs'] if section_id is None or p['section_id'] == section_id]
            section_texts = {pid: packet['paragraphs'][pid]['text'] for pid in section_ids}
            section_hashes = {pid: sha(text) for pid, text in section_texts.items()}
            section_text = '\n\n'.join(section_texts.values())
            record = integration['execution']
            original = validate_execution_record(record, execution_kind=execution_kind, observe=observe)
            integration_task, _ = _record_parts(record)
            expected_payload = {'blueprint': blueprint, 'paragraphs': section_texts,
                'specifications': {pid: packet['paragraphs'][pid]['spec'] for pid in section_ids},
                'sources': sources, 'paragraph_hashes': section_hashes, 'section_id': section_id,
                'reverse_outline': packet['manuscript']['reverse_outline'] if section_id is None else None,
                'argument_comparison': packet['manuscript']['argument_comparison'] if section_id is None else None,
                'required_checks': list(GLOBAL_CHECKS if section_id is None else INTEGRATION_CHECKS)}
            expected_task = _task('writing:manuscript-integrate' if section_id is None else 'writing:section-integrate',
                                  expected_payload, instruction_packet(packet['request'], packet['rules']))
            require(integration_task == expected_task,
                    'integration assignment differs from current blueprint or text')
            require(original.get('paragraphs') == section_texts and original.get('paragraph_hashes') == section_hashes,
                    'integration original paragraph mapping differs')
            require(original.get('text') == section_text and integration.get('text') == section_text, 'integration original text differs')
            require(_check_rows(original.get('checks'), INTEGRATION_CHECKS if section_id is not None else GLOBAL_CHECKS,
                                section_text, 'integration') and original.get('findings') == [], 'integration review failed')
        outline_record = packet['manuscript']['outline_execution']
        manuscript_rows = [{'paragraph_id': pid, 'section_id': run._bp(pid)['section_id'],
                            'text': packet['paragraphs'][pid]['text']} for pid in ids]
        outline = argument.reverse_outline(manuscript_rows,
            _RecordedArgumentHost(outline_record, execution_kind, packet['author_id'], observe),
            instructions=instruction_packet(packet['request'], packet['rules'], event='reverse-outline'))
        require(outline == packet['manuscript']['reverse_outline'], 'outline differs from original return')
        comparison_record = packet['manuscript']['argument_comparison']['record']
        comparison = argument.compare_outline(blueprint['argument_structure'], outline, sources,
            _RecordedArgumentHost(comparison_record, execution_kind, packet['author_id'], observe),
            independent=True,
            instructions=instruction_packet(packet['request'], packet['rules'], event='argument-compare'))
        require(comparison['valid'] and comparison == packet['manuscript']['argument_comparison'],
                'reverse argument comparison differs or failed')
        final_original = validate_execution_record(packet['manuscript']['execution'], execution_kind=execution_kind, observe=observe)
        comparison_rows = final_original.get('outline_comparison')
        require(isinstance(comparison_rows, list) and [r.get('paragraph_id') for r in comparison_rows] == ids,
                'outline paragraph comparison coverage differs')
        for row in comparison_rows:
            require(_text(row.get('assessment')) and row.get('verdict') == 'pass' and
                    row.get('spec_sha256') == packet['paragraphs'][row['paragraph_id']]['spec_sha256'] and
                    row.get('outline_sha256') == content_hash(outline), 'outline paragraph comparison differs or failed')
        target = packet['target']
        if target == 'message://final':
            target_text = candidate_text
        else:
            require(target.startswith('artifact://'), 'paragraph target is invalid')
            target_text = (text_artifacts or {}).get(target[len('artifact://'):])
        if isinstance(target_text, bytes):
            target_text = target_text.decode('utf-8')
        require(isinstance(target_text, str) and target_text == manuscript, 'candidate target differs from integrated text')
    except (ParagraphError, ValueError, KeyError, TypeError, AttributeError, ImportError) as exc:
        issues.append(str(exc))
    return {'valid': not issues, 'issues': issues, 'paragraph_count': len(packet.get('paragraphs', {})) if isinstance(packet, dict) else 0,
            'bundle_sha256': content_hash(submitted_packet),
            'execution_assurance': 'host-observed' if observe is not None else 'stored-record-consistent'}


def load_host_adapter(path):
    """Load an explicitly selected adapter implementing callback and observation."""
    path = Path(path).resolve()
    require(path.is_file(), 'host adapter file is absent')
    spec = importlib.util.spec_from_file_location('paragraph_host_adapter', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    factory = getattr(module, 'create_host', None)
    host = factory() if callable(factory) else getattr(module, 'host', None)
    observer = getattr(host, 'observe', None) or getattr(module, 'observe', None)
    require(callable(host) and callable(observer), 'adapter must expose a callable host and observe(event_id)')
    return host, observer


def execute_operation(run, operation, host, observe, *, paragraph_id=None, section_id=None, max_workers=1, repair_limit=0):
    """Run an authorized stage through the supplied actual host adapter."""
    require(type(repair_limit) is int and repair_limit >= 0, 'repair limit must be nonnegative')
    if operation == 'argument-review':
        return run.review_argument(host, observe)
    if operation == 'write':
        written = run.write(host, observe, max_workers=max_workers)
        pending = [pid for pid in run.state['editable_ids'] if not run._current_draft(pid)]
        return {'status': 'recheck-required' if pending else 'completed', 'written_paragraph_ids': written,
                'pending_paragraph_ids': pending}
    if operation == 'repair':
        require(paragraph_id in run.state['paragraphs'], 'repair requires a paragraph id')
        return run.repair(paragraph_id, host, observe)
    if operation == 'section-integrate':
        return run.integrate_section(section_id, host, observe)
    if operation == 'manuscript-integrate':
        return run.integrate_manuscript(host, observe)
    require(operation in ('review', 'full'), 'paragraph execution operation differs')
    if operation == 'full':
        run.write(host, observe, max_workers=max_workers)
        if run.state['execution_kind'] == 'single-agent-sequential' and 'sentence_annotations' not in run.state:
            return run.state['manuscript'] or run.integrate_manuscript(host, observe)
    ids = [paragraph_id] if paragraph_id is not None else run._paragraph_ids()
    require(set(ids) <= set(run.state['paragraphs']), 'review paragraph absent')
    reviews = {}
    for pid in ids:
        row = run.state['paragraphs'][pid]
        saved_review = row.get('review')
        diagnosis_hash = (saved_review or {}).get('result', {}).get('diagnosis_sha256')
        current_diagnosis = next((record for record in run.state.get('writing_review', {}).get('diagnoses', [])
                                  if record['sha256'] == diagnosis_hash), None)
        if (saved_review and saved_review['result']['passed'] and run._binding_matches(pid, saved_review['binding'])
                and (diagnosis_hash is None or (current_diagnosis is not None and run.writing_diagnosis_current(current_diagnosis)))):
            review = copy.deepcopy(saved_review)
        else:
            review = run.review(pid, host, observe)
        for _ in range(repair_limit):
            if review['result']['passed'] or 'sentence_annotations' in run.state:
                break
            review = run.repair(pid, host, observe)
        reviews[pid] = review
    result = {'status': 'locally-reviewed' if all(row['result']['passed'] for row in reviews.values()) else 'failed',
              'reviews': reviews}
    if operation == 'review' or result['status'] == 'failed':
        return result
    for section in run.state['blueprint']['sections']:
        sid = section['section_id']
        if sid not in run.state['sections']:
            integration = run.integrate_section(sid, host, observe)
            if integration['status'] != 'integrated':
                return integration
    return run.state['manuscript'] or run.integrate_manuscript(host, observe)


def _record_finding(path, version, rule_id, message, *, severity='error', unit_id=None, generation=None):
    return {'path': str(path), 'unit_id': unit_id, 'generation': generation, 'rule_id': rule_id,
            'severity': severity, 'format_version': version, 'message': message}


def check_record(path, *, raw=None):
    """Read the original checkpoint and return machine-readable integrity findings."""
    version = None
    findings = []
    path = Path(path)
    try:
        if raw is None:
            require(path.is_file() and not path.is_symlink(), 'record input missing or symlink')
            raw = path.read_bytes()
    except (OSError, ValueError) as exc:
        findings.append(_record_finding(path, version, 'input', str(exc)))
        return {'valid': False, 'format_version': version, 'findings': findings, 'exit_code': 2}
    try:
        value = _state_io().gate.parse_json(raw)
        require(isinstance(value, dict) and set(value) == {'state', 'sha256'}, 'state envelope differs')
        state = value['state']
        version = state.get('schema_version')
        version = version if type(version) is int else None
        require(value['sha256'] == content_hash(state), 'state checksum differs')
        if type(version) is not int or version not in (0, SCHEMA_VERSION):
            findings.append(_record_finding(path, version, 'unsupported-schema', 'unsupported record schema: supply --state with schema version 0 or 1; '
                                            '`paragraph.py record migrate --state OLD --output NEW` converts version 0'))
            return {'valid': False, 'format_version': version, 'findings': findings, 'exit_code': 2}
        if version == 0:
            findings.append(_record_finding(path, version, 'historical-schema', 'legacy record requires migration: run '
                                            '`paragraph.py record migrate --state OLD --output NEW`',
                                            severity='warning'))
            # Validate the same-layout historical envelope in memory.
            state['schema_version'] = SCHEMA_VERSION
            value = {'state': state, 'sha256': content_hash(state)}
        run = ParagraphRun._from_checkpoint(value)
        for row in _check_record_references(run):
            findings.append(_record_finding(path, version, **row))
        rows, source_format = run._record_rows(public=False, allow_incomplete=True)
        rendered = _genre_io().render_units(rows, source_format, source_format=source_format) if rows else {'text': '', 'spans': []}
        for issue in _genre_io().inspect_output(rendered['text'], source_format):
            span = next((r for r in reversed(rendered['spans']) if r['start'] <= issue.get('start', -1) < r['end']), {})
            findings.append(_record_finding(path, version, issue['code'], json.dumps(issue, ensure_ascii=False),
                                            unit_id=span.get('unit_id'), generation=span.get('generation')))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, ImportError) as exc:
        findings.append(_record_finding(path, version, 'record-integrity', str(exc)))
    valid = not any(row['severity'] == 'error' for row in findings)
    return {'valid': valid, 'format_version': version, 'findings': findings, 'exit_code': 0 if valid else 1}


def _record_outputs(state_path, outputs):
    """Prepare all bytes first; on a failed replacement restore prior files."""
    paths = [Path(path).absolute() for path, _ in outputs]
    require(len({p.resolve() for p in paths}) == len(paths) and
            all(p.resolve() != Path(state_path).resolve() for p in paths), 'record output paths must be distinct from input')
    for p in paths:
        require(not p.is_symlink() and (not p.exists() or p.is_file()), 'record output target is not a regular file: ' + str(p))
    prior = {p: p.read_bytes() if p.exists() else None for p in paths}
    written = []
    try:
        for p, (_, raw) in zip(paths, outputs):
            _atomic_save(p, raw)
            written.append(p)
    except (OSError, ValueError):
        for p in reversed(written):
            if prior[p] is None:
                p.unlink()
            else:
                _atomic_save(p, prior[p])
        raise


def _record_command(args):
    try:
        if args.action == 'check':
            result = check_record(args.state)
        elif args.action == 'migrate':
            require(args.state.is_file() and not args.state.is_symlink(), 'record input missing or symlink')
            raw = args.state.read_bytes()
            result = check_record(args.state, raw=raw)
            require(result['valid'] and result['format_version'] == 0, 'migration requires a valid historical schema-0 record')
            state = _state_io().gate.parse_json(raw)['state']
            state['schema_version'] = SCHEMA_VERSION
            migrated = canonical({'state': state, 'sha256': content_hash(state)})
            output = args.output.absolute()
            require(output.resolve() != args.state.resolve() and not os.path.lexists(output),
                    'migration output must be a new path distinct from the original')
            require(not any(p.is_symlink() for p in output.parents), 'migration output has a symlink parent')
            require(args.state.read_bytes() == raw, 'original record changed during migration')
            _atomic_save(output, migrated, exclusive=True)
            result = {'valid': True, 'format_version': SCHEMA_VERSION, 'original_sha256': sha(raw),
                      'output_sha256': sha(migrated), 'findings': [], 'exit_code': 0}
        else:
            run = ParagraphRun.load(args.state, resume=False)
            exported = run.export_record(args.format, revision=args.revision, paragraph_ids=args.paragraph_id,
                                         mode=args.mode, include_private=bool(args.private_output),
                                         reviewer_comment_ids=args.reviewer_comment_id)
            require(bool(args.reviewer_output) == bool(args.reviewer_comment_id),
                    'reviewer output requires explicitly authorized comment IDs and destination')
            report = args.report or args.output.with_name(args.output.name + '.report.json')
            outputs = [(report, canonical(exported['report']))]
            if args.private_output:
                outputs.append((args.private_output, exported['private'].encode()))
            if args.reviewer_output:
                outputs.append((args.reviewer_output, exported['reviewer'].encode()))
            outputs.append((args.output, exported['text'].encode()))
            _record_outputs(args.state, outputs)
            result = {'valid': True, 'format_version': SCHEMA_VERSION, 'findings': [], 'exit_code': 0,
                      'output_sha256': exported['report']['output_sha256'], 'report': str(report)}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError) as exc:
        code = 2 if isinstance(exc, OSError) else 1
        result = {'valid': False, 'format_version': SCHEMA_VERSION, 'exit_code': code,
                  'findings': [_record_finding(args.state, SCHEMA_VERSION, 'record-' + args.action, str(exc))]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result['exit_code']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    check = sub.add_parser('check-packet')
    check.add_argument('--packet', type=Path, required=True)
    check.add_argument('--candidate', type=Path, required=True)
    tasks = sub.add_parser('tasks')
    tasks.add_argument('--state', type=Path, required=True)
    tasks.add_argument('--output', type=Path, required=True)
    resume = sub.add_parser('resume')
    resume.add_argument('--state', type=Path, required=True)
    create = sub.add_parser('create')
    create.add_argument('--input', type=Path, required=True, help='JSON keyword arguments for ParagraphRun.create')
    create.add_argument('--state', type=Path, required=True)
    design = sub.add_parser('design')
    for key in ('brief', 'sources', 'rules', 'host', 'output'):
        design.add_argument('--' + key, type=Path, required=True)
    design.add_argument('--author-id', required=True)
    design.add_argument('--execution-kind', choices=EXECUTION_KINDS, default='single-agent-sequential')
    design.add_argument('--reuse-state', type=Path)
    design.add_argument('--reuse-paragraph', action='append', default=[], help='Completed body paragraph; repeat to select several')
    execute = sub.add_parser('execute')
    execute.add_argument('--state', type=Path, required=True)
    execute.add_argument('--host', type=Path, required=True)
    execute.add_argument('--operation', choices=('argument-review', 'write', 'review', 'repair', 'section-integrate', 'manuscript-integrate', 'full'), required=True)
    execute.add_argument('--paragraph-id')
    execute.add_argument('--section-id')
    execute.add_argument('--max-workers', type=int, default=1)
    execute.add_argument('--repair-limit', type=int, default=0)
    execute.add_argument('--output', type=Path)
    update = sub.add_parser('update')
    update.add_argument('--state', type=Path, required=True)
    update.add_argument('--kind', choices=('sources', 'rules', 'specification', 'blueprint', 'dependencies', 'requirements', 'metadata'), required=True)
    update.add_argument('--input', type=Path, required=True)
    packet = sub.add_parser('packet')
    packet.add_argument('--state', type=Path, required=True)
    packet.add_argument('--target', default='message://final')
    packet.add_argument('--output', type=Path, required=True)
    registry = sub.add_parser('documents')
    registry.add_argument('--root', type=Path, required=True)
    registry.add_argument('--action', choices=('register', 'list', 'unregister', 'identity'), required=True)
    registry.add_argument('--state', type=Path)
    registry.add_argument('--manuscript')
    registry.add_argument('--task-id')
    registry.add_argument('--document-id')
    registry.add_argument('--expected', type=Path, help='Previously read index entry JSON')
    registry.add_argument('--summary')
    registry.add_argument('--reason')
    core = sub.add_parser('core-view')
    core.add_argument('--state', type=Path, required=True)
    core.add_argument('--paragraph-id', action='append')
    record = sub.add_parser('record', help='Check, export or migrate a writing checkpoint without resuming')
    actions = record.add_subparsers(dest='action', required=True)
    for action in ('check', 'export', 'migrate'):
        command = actions.add_parser(action)
        command.add_argument('--state', type=Path, required=True)
        if action != 'check':
            command.add_argument('--output', type=Path, required=True)
        if action == 'export':
            command.add_argument('--format', choices=('markdown', 'quarto', 'latex', 'jsonl'), required=True)
            command.add_argument('--revision', type=int)
            command.add_argument('--paragraph-id', action='append')
            command.add_argument('--mode', choices=('preview', 'release'), default='preview')
            command.add_argument('--report', type=Path)
            command.add_argument('--private-output', type=Path)
            command.add_argument('--reviewer-output', type=Path)
            command.add_argument('--reviewer-comment-id', action='append', default=[])
    args = parser.parse_args(argv)
    if args.command == 'record':
        return _record_command(args)
    if args.command == 'core-view':
        run = ParagraphRun.load(args.state, resume=False)
        print(json.dumps(run.core_reading_view(args.paragraph_id), ensure_ascii=False, indent=2))
        return 0
    if args.command == 'documents':
        expected = json.loads(args.expected.read_text(encoding='utf-8')) if args.expected else None
        if args.action == 'list':
            result = list_documents(args.root)
        elif args.action == 'register':
            require(args.state and args.manuscript and args.task_id, 'registration requires state, manuscript and task ID')
            result = register_document(args.root, args.manuscript, ParagraphRun.load(args.state, resume=False),
                                       task_id=args.task_id, document_id=args.document_id, expected=expected,
                                       summary=args.summary, reason=args.reason)
        elif args.action == 'unregister':
            unregister_document(args.root, args.document_id, expected=expected)
            result = {'unregistered': args.document_id}
        else:
            result = document_catalog_reference(args.root, args.document_id)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == 'check-packet':
        result = validate_packet(json.loads(args.packet.read_text()), args.candidate.read_text())
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result['valid'] else 1
    if args.command == 'design':
        host, observe = load_host_adapter(args.host)
        brief, sources, rules = [json.loads(path.read_text(encoding='utf-8')) for path in (args.brief, args.sources, args.rules)]
        require(not args.reuse_state or args.output.resolve() != args.reuse_state.resolve(),
                'design output must preserve the reused state')
        completed_run = ParagraphRun.load(args.reuse_state, resume=False) if args.reuse_state else None
        blueprint = generate_blueprint(brief, sources, rules, host, observe,
                                      execution_kind=args.execution_kind, author_id=args.author_id,
                                      completed_run=completed_run, paragraph_ids=args.reuse_paragraph)
        sources = blueprint['sources']
        specifications = generate_specifications(blueprint['blueprint'], sources, rules, host, observe,
                            request=brief['original_request'], authority=brief['authority'],
                            execution_kind=args.execution_kind, author_id=args.author_id,
                            completed_run=completed_run, paragraph_ids=args.reuse_paragraph, brief=brief)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(canonical({'blueprint': blueprint['blueprint'], 'specifications': specifications['specifications'],
                                          'sources': sources, 'design_records': [blueprint['execution'], specifications['execution']]}))
        print(json.dumps({'status': 'specified', 'output': str(args.output)}))
        return 0
    if args.command == 'create':
        run = ParagraphRun.create(**json.loads(args.input.read_text(encoding='utf-8')))
        run.save(args.state)
        print(json.dumps({'run_id': run.state['run_id'], 'state': str(args.state)}))
        return 0
    run = ParagraphRun.load(args.state)
    if args.command == 'tasks':
        args.output.parent.mkdir(parents=True, exist_ok=True)
        tasks = run.tasks()
        args.output.write_bytes(canonical(tasks))
        print(json.dumps({'task_count': len(tasks), 'output': str(args.output)}))
    elif args.command == 'resume':
        run.save(args.state)
        print(json.dumps({'run_id': run.state['run_id'], 'paragraphs': {k: v['status'] for k, v in run.state['paragraphs'].items()},
                          'instruction_context': instruction_packet(run.state['request'], run.state['rules'], event='task-resume')}, ensure_ascii=False))
    elif args.command == 'execute':
        host, observe = load_host_adapter(args.host)
        try:
            result = execute_operation(run, args.operation, host, observe, paragraph_id=args.paragraph_id,
                                       section_id=args.section_id, max_workers=args.max_workers, repair_limit=args.repair_limit)
        finally:
            run.save(args.state)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(canonical(result))
        status = result.get('status', 'completed')
        print(json.dumps({'operation': args.operation, 'status': status, 'state': str(args.state),
                          }, ensure_ascii=False))
        return 1 if status in ('failed', 'recheck-required') or result.get('valid') is False else 0
    elif args.command == 'update':
        value = json.loads(args.input.read_text(encoding='utf-8'))
        methods = {'sources': run.update_sources, 'rules': run.update_rules, 'specification': run.update_specification}
        if args.kind == 'blueprint':
            affected = run.update_blueprint(value['blueprint'], value['specifications'], summary=value.get('summary'),
                                            reason=value.get('reason'), unit_bindings=value.get('unit_bindings'))
        elif args.kind == 'requirements':
            affected = run.update_requirements(value['brief'], value['blueprint'], value['specifications'],
                summary=value['summary'], reason=value['reason'], unit_bindings=value.get('unit_bindings'))
        elif args.kind == 'metadata':
            affected = run.update_metadata(value['metadata'], summary=value.get('summary'), reason=value.get('reason'))
        elif args.kind == 'dependencies':
            affected = run.update_dependencies(value['paragraph_id'], value['depends_on'])
        else:
            affected = methods[args.kind](value)
        run.save(args.state)
        print(json.dumps({**(affected if isinstance(affected, dict) else {'affected_paragraph_ids': affected}), 'state': str(args.state)}))
    elif args.command == 'packet':
        args.output.parent.mkdir(parents=True, exist_ok=True)
        result = run.packet(target=args.target, compact=True)
        args.output.write_bytes(canonical(result))
        print(json.dumps({'packet': str(args.output), 'candidate_sha256': result['candidate_sha256']}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

