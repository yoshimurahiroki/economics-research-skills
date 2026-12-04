"""Versioned sentence and block annotations for ParagraphRun.

Transactions return a new JSON value. ParagraphRun retains the checkpoint,
lock and manuscript contract; this module owns units, order and intent.
"""
from __future__ import annotations

import copy
import hashlib
import json
from functools import lru_cache
from pathlib import Path

KINDS = ('sentence', 'heading', 'display-math', 'table', 'figure', 'code',
         'quote', 'list', 'footnote', 'raw')
CONTAINERS = ('quote', 'list', 'footnote', 'raw')
IMPORT_ORIGINS = ('reported', 'inferred', 'author-stated', 'unknown')
SEMANTIC_FIELDS = ('actor', 'subject', 'outcome', 'target', 'polarity', 'conditions',
                   'scope', 'certainty', 'quantities', 'function', 'evidence', 'role',
                   'proposition', 'propositions', 'estimand', 'identification')
INTENT_FIELDS = ('unit_id', 'reader_gain', 'claim_ids', 'source_refs', 'depends_on',
                 'intent_version', 'origin', 'binding', *SEMANTIC_FIELDS)


class AnnotationError(ValueError):
    """A unit, revision or annotation contract differs."""


def require(condition, message):
    if not condition:
        raise AnnotationError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def sha(value):
    return hashlib.sha256(value.encode('utf-8') if isinstance(value, str) else value).hexdigest()


def digest(value):
    return sha(canonical(value))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _ids(values, label):
    require(isinstance(values, list) and all(_text(x) for x in values)
            and len(set(values)) == len(values), 'invalid or duplicate ' + label)
    return values


def _source_ids(refs):
    require(isinstance(refs, list), 'source_refs must be a list')
    ids = [ref if isinstance(ref, str) else ref.get('source_id') if isinstance(ref, dict) else None
           for ref in refs]
    require(all(_text(x) for x in ids) and len({digest(ref) for ref in refs}) == len(refs),
            'invalid or duplicate source reference')
    return set(ids)


def _intent_body(intent):
    require(isinstance(intent, dict) and set(intent) <= set(INTENT_FIELDS)
            and set(INTENT_FIELDS[:8]) <= set(intent), 'intent fields differ')
    require(intent['origin'] == 'prospective' and _text(intent['unit_id']) and
            _text(intent['reader_gain']) and type(intent['intent_version']) is int and
            intent['intent_version'] >= 1 and isinstance(intent['binding'], dict),
            'invalid prospective intent')
    _ids(intent['claim_ids'], 'intent claim IDs')
    _ids(intent['depends_on'], 'intent dependencies')
    _source_ids(intent['source_refs'])
    require(intent['unit_id'] not in intent['depends_on'], 'self-dependent intent')


def review_intent(intent, target_id, *, preceding=()):
    """Mechanical candidates; incremental reader value requires author judgment."""
    _intent_body(intent)
    candidates = []
    if len(intent['claim_ids']) > 1 or (isinstance(intent.get('propositions'), list)
                                       and len(intent['propositions']) > 1):
        candidates.append('multiple-propositions')
    gain = ' '.join(intent['reader_gain'].split()).casefold()
    for unit in preceding:
        previous = unit.get('intent')
        if previous and 'intent' in previous:
            old_gain = previous['intent']['reader_gain']
            if ' '.join(old_gain.split()).casefold() == gain:
                candidates.append('repeated-reader-gain')
                break
    return {'valid': True, 'target_id': target_id, 'reason': 'reader gain declared',
            'candidates': candidates}


def _sealed_intent(record):
    require(isinstance(record, dict) and set(record) ==
            {'intent', 'sha256', 'parent_id', 'after_id', 'revision', 'review'},
            'sealed intent fields differ')
    require(record['sha256'] == digest({k: v for k, v in record.items() if k != 'sha256'}),
            'intent checksum differs')
    _intent_body(record['intent'])
    require(_text(record['parent_id']) and (record['after_id'] is None or _text(record['after_id']))
            and type(record['revision']) is int and record['revision'] >= 1, 'invalid intent placement')
    review = record['review']
    require(isinstance(review, dict) and review.get('valid') is True and
            set(review) <= {'valid', 'target_id', 'reason', 'candidates'} and
            _text(review.get('target_id')) and _text(review.get('reason')), 'intent review absent or failed')
    if 'candidates' in review:
        _ids(review['candidates'], 'intent review candidates')


def _unit(row, *, new=False):
    require(isinstance(row, dict) and _text(row.get('unit_id')) and row.get('kind') in KINDS,
            'unit ID or kind differs')
    require(set(row) <= {'unit_id', 'kind', 'generation', 'text', 'separator', 'attributes',
                         'claim_ids', 'source_refs', 'intent', 'replaces', 'replaced_by',
                         'tombstone', 'source_span', 'deviation', 'annotation'}, 'unknown unit field')
    require(type(row.get('generation')) is int and row['generation'] >= 1
            and isinstance(row.get('text'), str) and isinstance(row.get('separator'), str)
            and isinstance(row.get('attributes'), dict), 'invalid unit generation or text')
    if row['kind'] == 'sentence':
        require(_text(row['text']), 'sentence body is empty')
    _ids(row.get('claim_ids'), 'claim IDs')
    _source_ids(row.get('source_refs'))
    _ids(row.get('replaces'), 'replaces IDs')
    _ids(row.get('replaced_by'), 'replaced_by IDs')
    require(row['unit_id'] not in row['replaces'] + row['replaced_by'], 'self-replacement')
    require(not new or 'annotation' not in row, 'classify units in a versioned annotate operation')
    intent = row.get('intent')
    if intent is not None:
        require(isinstance(intent, dict), 'invalid intent annotation')
        if 'intent' in intent:
            require(not new, 'prospective intent must be consumed through accept-sentence')
            _sealed_intent(intent)
            require(intent['intent']['unit_id'] == row['unit_id'], 'intent belongs to another unit')
            require(row['claim_ids'] == intent['intent']['claim_ids'] and
                    row['source_refs'] == intent['intent']['source_refs'],
                    'unit claim/source references differ from prospective intent')
            if row.get('deviation') is not None:
                _deviation(row['deviation'], intent, row['text'])
        else:
            require(intent.get('origin') in IMPORT_ORIGINS, 'external intent cannot be prospective')
    if row.get('source_span') is not None:
        span = row['source_span']
        require(isinstance(span, dict) and all(type(span.get(k)) is int for k in
                ('start', 'end', 'byte_start', 'byte_end')) and
                0 <= span['start'] <= span['end'] and 0 <= span['byte_start'] <= span['byte_end'],
                'invalid original span')
    tombstone = row.get('tombstone')
    if tombstone is not None:
        require(not new and isinstance(tombstone, dict) and _text(tombstone.get('reason')) and
                (tombstone.get('authority') is None or _text(tombstone['authority'])) and
                type(tombstone.get('revision')) is int and tombstone['revision'] >= 1, 'invalid tombstone')
        _ids(tombstone.get('dropped_claim_ids'), 'dropped claim IDs')
        _ids(tombstone.get('dropped_source_ids'), 'dropped source IDs')


def _new_unit(row):
    require(isinstance(row, dict), 'new unit must be an object')
    unit = {'generation': 1, 'text': '', 'separator': '', 'claim_ids': [], 'source_refs': [],
            'attributes': {}, 'intent': None, 'replaces': [], 'replaced_by': [], 'tombstone': None,
            **copy.deepcopy(row)}
    require(unit['generation'] == 1 and not unit['replaces'] and not unit['replaced_by']
            and unit['tombstone'] is None, 'new unit cannot supply earlier generations or lineage')
    _unit(unit, new=True)
    return unit


def _parents(value):
    parents = {}
    units = value['units']
    roots = value['paragraph_ids']
    require(isinstance(value['order'], dict) and set(roots) <= set(value['order']),
            'paragraph order missing')
    for parent, children in value['order'].items():
        require(parent in roots or (parent in units and units[parent]['kind'] in CONTAINERS
                                    and units[parent]['tombstone'] is None), 'unknown or retired container')
        _ids(children, 'ordered units')
        for child in children:
            require(child in units and units[child]['tombstone'] is None and child not in parents,
                    'unknown, retired or multiply owned unit')
            parents[child] = parent
    require(set(parents) == {uid for uid, row in units.items() if row['tombstone'] is None},
            'active unit has no parent')
    for child in parents:
        chain = {child}
        while child in parents:
            child = parents[child]
            require(child not in chain, 'cyclic unit containment')
            chain.add(child)
        require(child in roots, 'unit has no paragraph ancestor')
    return parents


def _validate_value(value):
    fields = {'paragraph_ids', 'units', 'order', 'order_generation', 'pending_intent', 'import_record'}
    require(isinstance(value, dict) and fields <= set(value) <= fields | {'vocabulary'},
            'annotation state fields differ')
    roots = set(_ids(value['paragraph_ids'], 'paragraph IDs'))
    units = value['units']
    require(isinstance(units, dict) and not roots & set(units) and
            type(value['order_generation']) is int and value['order_generation'] >= 1,
            'invalid units or order generation')
    for uid, row in units.items():
        _unit(row)
        require(uid == row['unit_id'], 'unit ID does not match its key')
        for other in row['replaces']:
            require(other in units and uid in units[other]['replaced_by'] and
                    units[other]['tombstone'] is not None, 'replacement predecessor differs')
        for other in row['replaced_by']:
            require(other in units and uid in units[other]['replaces'] and
                    row['tombstone'] is not None, 'replacement successor differs')
    visited = set()
    def visit(uid, stack):
        require(uid not in stack, 'cyclic unit lineage')
        if uid not in visited:
            for other in units[uid]['replaced_by']:
                visit(other, stack | {uid})
            visited.add(uid)
    for uid in units:
        visit(uid, set())
    parents = _parents(value)
    vocabulary = value.get('vocabulary', {})
    _validate_vocabulary(vocabulary)
    for row in units.values():
        if 'annotation' in row:
            _validate_annotation(row, vocabulary)
    dependencies = {}
    for uid, unit in units.items():
        if unit['tombstone'] is None and unit['intent'] and 'intent' in unit['intent']:
            deps = unit['intent']['intent']['depends_on']
            require(set(deps) <= set(units), 'unknown intent dependency')
            dependencies[uid] = deps
    visiting, done = set(), set()
    def check_dependencies(uid):
        require(uid not in visiting, 'cyclic sentence intent dependencies')
        if uid not in done:
            visiting.add(uid)
            for dep in dependencies.get(uid, []):
                check_dependencies(dep)
            visiting.remove(uid)
            done.add(uid)
    for uid in dependencies:
        check_dependencies(uid)
    if value['pending_intent'] is not None:
        record = value['pending_intent']
        _sealed_intent(record)
        uid = record['intent']['unit_id']
        require(uid not in roots and (uid not in units or units[uid]['tombstone'] is None),
                'pending intent names a retired or paragraph ID')
        parent, anchor = record['parent_id'], record['after_id']
        require(parent in value['order'] and (anchor is None or anchor in value['order'][parent]),
                'pending placement no longer current')
        require(uid not in units or parents[uid] == parent, 'pending unit parent differs')
        require(all(dep in units and units[dep]['tombstone'] is None for dep in record['intent']['depends_on']),
                'pending intent dependency no longer current')
    validate_structure(value)


def _record(value, prior, operation, invalidation):
    record = {'revision': len(prior) + 1, 'parent_sha256': prior[-1]['sha256'] if prior else None,
              'operation': copy.deepcopy(operation), 'operation_sha256': digest(operation),
              'invalidation': invalidation, 'value': value}
    return {**record, 'sha256': digest(record)}


def new_state(paragraph_ids, *, units=(), order=None, import_record=None):
    rows = {}
    for raw in units:
        row = _new_unit(raw)
        require(row['unit_id'] not in rows, 'unit ID already used')
        rows[row['unit_id']] = row
    value = {'paragraph_ids': list(paragraph_ids), 'units': rows,
             'order': copy.deepcopy(order) if order is not None else {pid: [] for pid in paragraph_ids},
             'order_generation': 1, 'pending_intent': None, 'import_record': copy.deepcopy(import_record)}
    _validate_value(value)
    if import_record is not None:
        validate_import(value)
    return {'history': [_record(value, [], {'op': 'initialize'}, {'unit_ids': [], 'paragraph_ids': []})]}


def current(state, revision=None):
    history = state['history']
    require(revision is None or (type(revision) is int and 1 <= revision <= len(history)),
            'annotation revision absent')
    return copy.deepcopy(history[-1 if revision is None else revision - 1]['value'])


def state_hash(state):
    return state['history'][-1]['sha256']


def validate_state(state):
    require(isinstance(state, dict) and set(state) == {'history'} and
            isinstance(state['history'], list) and state['history'], 'annotation history missing')
    previous = None
    intent_versions = {}
    for index, row in enumerate(state['history'], 1):
        require(isinstance(row, dict) and set(row) ==
                {'revision', 'parent_sha256', 'operation', 'operation_sha256', 'invalidation', 'value', 'sha256'}
                and row['revision'] == index and row['parent_sha256'] == (previous['sha256'] if previous else None)
                and row['operation_sha256'] == digest(row['operation'])
                and row['sha256'] == digest({k: v for k, v in row.items() if k != 'sha256'}),
                'annotation history checksum or generation differs')
        value = row['value']
        _validate_value(value)
        invalidation = row['invalidation']
        require(isinstance(invalidation, dict) and set(invalidation) == {'unit_ids', 'paragraph_ids'}
                and set(_ids(invalidation['unit_ids'], 'affected units')) <= set(value['units'])
                and set(_ids(invalidation['paragraph_ids'], 'affected paragraphs')) <= set(value['paragraph_ids']),
                'invalidation names an unknown unit or paragraph')
        if previous:
            old = previous['value']
            pending, prior_pending = value['pending_intent'], old['pending_intent']
            _validate_change(row['operation'])
            op = row['operation'].get('op')
            if op in ('annotate', 'register-vocabulary'):
                expected = copy.deepcopy(old)
                if op == 'annotate':
                    _annotate(expected, row['operation'])
                else:
                    _register_vocabulary(expected, row['operation']['entries'])
                require(value == expected, 'classification transition differs from operation')
            else:
                require(value.get('vocabulary') == old.get('vocabulary'), 'vocabulary changed without registration')
                require(all(unit.get('annotation') == old['units'].get(uid, {}).get('annotation')
                            for uid, unit in value['units'].items()),
                        'classification changed without annotation operation')
            if pending is not None:
                require(op == 'freeze-intent' and prior_pending is None and pending['revision'] == index
                        and pending['intent'] == row['operation']['intent']
                        and value['units'] == old['units'] and value['order'] == old['order'],
                        'invalid pending intent transition')
                uid = pending['intent']['unit_id']
                version = pending['intent']['intent_version']
                require(version == intent_versions.get(uid, 0) + 1, 'intent history generation differs')
                intent_versions[uid] = version
            require(op != 'freeze-intent' or pending is not None, 'freeze did not seal an intent')
            if prior_pending is not None:
                require(pending is None and op in ('accept-sentence', 'cancel-intent')
                        and row['operation']['intent_sha256'] == prior_pending['sha256'],
                        'pending intent was not consumed or canceled')
                if op == 'accept-sentence':
                    uid = prior_pending['intent']['unit_id']
                    accepted = value['units'].get(uid, {})
                    require(accepted.get('intent') == prior_pending and
                            accepted.get('text') == row['operation'].get('text') and
                            accepted.get('deviation') == row['operation'].get('deviation'),
                            'consumed intent not bound to accepted sentence')
                else:
                    require(value['units'] == old['units'] and value['order'] == old['order']
                            and _text(row['operation'].get('reason')) and _text(row['operation'].get('authority')),
                            'canceled intent must retain the manuscript')
            require(op not in ('accept-sentence', 'cancel-intent') or prior_pending is not None,
                    'accept/cancel without frozen intent')
            if op == 'move':
                require(value['units'] == old['units'], 'move modified a unit generation')
                expected = copy.deepcopy(old)
                uid, parent = row['operation']['unit_id'], row['operation']['parent_id']
                expected['order'][_parents(expected)[uid]].remove(uid)
                _place(expected, uid, parent, _anchor(expected, parent, row['operation']))
                require(expected['order'] == value['order'], 'move differs from requested placement')
            require(value['paragraph_ids'] == old['paragraph_ids'] and value['import_record'] == old['import_record']
                    and set(old['units']) <= set(value['units']), 'annotation identity or history overwritten')
            require(value['order_generation'] == old['order_generation'] + (value['order'] != old['order']),
                    'order generation differs')
            for uid, before in old['units'].items():
                after = value['units'][uid]
                content = lambda u: {k: v for k, v in u.items() if k not in
                                     ('generation', 'replaced_by', 'tombstone')}
                require(after['generation'] == before['generation'] + (content(before) != content(after)),
                        'unit generation differs: ' + uid)
                if before['tombstone'] is not None:
                    require(before == after, 'retired unit overwritten')
            for uid in set(value['units']) - set(old['units']):
                require(value['units'][uid]['generation'] == 1, 'new unit generation differs')
            # A new prospective record can only come from the immediately preceding pending event.
            for uid, unit in value['units'].items():
                prior = old['units'].get(uid, {}).get('intent')
                intent = unit['intent']
                if isinstance(intent, dict) and 'intent' in intent and intent != prior:
                    require(intent == old['pending_intent'] and value['pending_intent'] is None,
                            'prospective intent was not previously sealed')
        else:
            require(row['operation'] == {'op': 'initialize'} and 'vocabulary' not in value and
                    value['order_generation'] == 1 and value['pending_intent'] is None and
                    all(u['generation'] == 1 and u['tombstone'] is None and not u['replaces'] and
                        not u['replaced_by'] and 'annotation' not in u and not (u['intent'] and 'intent' in u['intent'])
                        for u in value['units'].values()), 'invalid first annotation revision')
            if value['import_record'] is not None:
                validate_import(value)
        previous = row
    return state_hash(state)


def _place(value, uid, parent, after):
    require(parent in value['order'], 'unknown placement parent')
    siblings = value['order'][parent]
    require(after is None or after in siblings, 'placement anchor is not a current sibling')
    siblings.insert(0 if after is None else siblings.index(after) + 1, uid)


def _anchor(value, parent, change):
    require(parent in value['order'], 'unknown placement parent')
    siblings = value['order'][parent]
    return change.get('after_id', siblings[-1] if siblings else None)


def _active(value, uid):
    row = value['units'].get(uid)
    require(row is not None and row['tombstone'] is None, 'unit not current: ' + str(uid))
    return row


def _add(value, row):
    unit = _new_unit(row)
    uid = unit['unit_id']
    require(uid not in value['units'] and uid not in value['paragraph_ids'], 'unit ID already used')
    value['units'][uid] = unit
    if unit['kind'] in CONTAINERS:
        value['order'][uid] = []
    return unit


def _loss(before, after, value, change):
    claims = set(before['claim_ids']) - set(after['claim_ids'])
    sources = _source_ids(before['source_refs']) - _source_ids(after['source_refs'])
    if claims or sources:
        require(_text(change.get('reason')), 'lost claim/source references require a reason')
        others = [u for u in value['units'].values() if u['unit_id'] != before['unit_id']
                  and u['tombstone'] is None]
        remaining_claims = set().union(*(set(u['claim_ids']) for u in others))
        remaining_sources = set().union(*(_source_ids(u['source_refs']) for u in others))
        require((not claims - remaining_claims and not sources - remaining_sources)
                or _text(change.get('authority')), 'sole claim/source removal requires an alternative or author decision')
    return sorted(claims), sorted(sources)


def _invalidation(before, after, touched):
    touched = set(touched)
    # A container move changes the placement of its descendants as well.
    for value in (before, after):
        frontier = list(touched)
        while frontier:
            for child in value['order'].get(frontier.pop(), []):
                if child not in touched:
                    touched.add(child)
                    frontier.append(child)
    affected, paragraphs = set(touched), set()
    for value in (before, after):
        parents = _parents(value)
        for uid in touched:
            node = uid
            while node in parents:
                parent = parents[node]
                siblings = value['order'][parent]
                index = siblings.index(node)
                affected.update(siblings[max(0, index - 1):index + 2])
                if parent in value['paragraph_ids']:
                    paragraphs.add(parent)
                else:
                    affected.add(parent)
                node = parent
        dependents = set(touched)
        while True:
            expanded = dependents | {uid for uid, row in value['units'].items() if uid in parents
                        and ((row['intent'] and 'intent' in row['intent']
                              and set(row['intent']['intent']['depends_on']) & dependents)
                             or (row.get('annotation') and
                                 (set(row['annotation']['depends_on']) |
                                  {row['annotation'].get('predecessor_id')}) & dependents))}
            if expanded == dependents:
                break
            dependents = expanded
        for uid in dependents - touched:
            affected.add(uid)
            node = uid
            while node in parents:
                node = parents[node]
            if node in value['paragraph_ids']:
                paragraphs.add(node)
    return {'unit_ids': sorted(affected), 'paragraph_ids': sorted(paragraphs)}


def _deviation(value, sealed, text):
    require(isinstance(value, dict) and {'intended', 'observed', 'span', 'reason', 'authority',
            'next_intent'} <= set(value) and _text(value['reason']) and _text(value['authority']),
            'deviation requires intended/observed/span/reason/authority/next_intent')
    intent = sealed['intent']
    # Free-text characterizations are author observations rather than a
    # mechanical equivalence judgment. A structured copy must agree exactly.
    require(_text(value['intended']) or value['intended'] == intent, 'deviation differs from frozen intent')
    span = value['span']
    require(isinstance(span, dict) and type(span.get('start')) is int and type(span.get('end')) is int
            and 0 <= span['start'] < span['end'] <= len(text) and
            span.get('quote') == text[span['start']:span['end']], 'deviation span differs from sentence')
    require(isinstance(value['observed'], (dict, str)) and bool(value['observed']) and
            (value['next_intent'] is None or isinstance(value['next_intent'], (dict, str))),
            'invalid observed or next intent')
    for candidate in (value['observed'], value['next_intent']):
        if isinstance(candidate, dict) and any(k in candidate and k in intent and candidate[k] != intent[k]
                for k in ('claim_ids', 'estimand', 'scope', 'polarity', 'identification', 'conditions', 'target')):
            require(_text(value.get('claim_update')), 'changed adopted claim/identification requires upstream claim update')


def _validate_change(change):
    require(isinstance(change, dict), 'annotation change must be an object')
    required, optional = {
        'annotate': (('unit_id', 'annotation'), ()),
        'register-vocabulary': (('entries',), ()),
        'insert': (('unit', 'parent_id'), ('after_id',)),
        'update': (('unit_id', 'patch'), ('reason', 'authority')),
        'move': (('unit_id', 'parent_id'), ('after_id',)),
        'replace': (('unit_ids', 'units', 'reason'), ('parent_id', 'after_id', 'authority')),
        'retire': (('unit_ids', 'reason'), ('authority',)),
        'freeze-intent': (('intent',), ('parent_id', 'after_id', 'review')),
        'cancel-intent': (('intent_sha256', 'reason', 'authority'), ()),
        'accept-sentence': (('unit_id', 'intent_sha256', 'text'), ('separator', 'attributes', 'deviation', 'reason', 'authority')),
    }.get(change.get('op'), (None, None))
    require(required is not None, 'unknown annotation change: ' + str(change.get('op')))
    require(set(required) <= set(change) and set(change) <= {'op', *required, *optional},
            'annotation change fields differ')
    for key in ('unit_id', 'parent_id', 'reason', 'authority'):
        require(key not in change or _text(change[key]), 'invalid annotation ' + key)
    require('after_id' not in change or change['after_id'] is None or _text(change['after_id']),
            'invalid placement anchor')
    if 'intent_sha256' in change:
        require(isinstance(change['intent_sha256'], str) and len(change['intent_sha256']) == 64,
                'invalid intent checksum')
    if 'review' in change:
        require(isinstance(change['review'], dict), 'review must be an object')


def apply_change(state, change, *, expected_sha256):
    """Compare current revision, then append one atomic transaction; retry exact last operation."""
    validate_state(state)
    last = state['history'][-1]
    require(isinstance(change, dict), 'annotation change must be an object')
    _validate_change(change)
    if expected_sha256 != last['sha256']:
        require(expected_sha256 == last['parent_sha256'] and change == last['operation'] and
                digest(change) == last['operation_sha256'],
                'annotation revision changed; restore current version before retry')
        return copy.deepcopy(state)
    before = current(state)
    value = copy.deepcopy(before)
    units = value['units']
    op = change.get('op')
    pending = value['pending_intent']
    revision = last['revision'] + 1
    require(pending is None or op in ('accept-sentence', 'cancel-intent'), 'pending intent must be consumed first')
    touched = set()
    if op == 'annotate':
        _annotate(value, change)
        touched.add(change['unit_id'])
    elif op == 'register-vocabulary':
        _register_vocabulary(value, change['entries'])
        touched.update(uid for uid, row in units.items() if row['tombstone'] is None and 'annotation' in row
                       and _annotation_current(before, row) and not _annotation_current(value, row))
    elif op == 'insert':
        row = _add(value, change['unit'])
        uid, parent = row['unit_id'], change['parent_id']
        _place(value, uid, parent, _anchor(value, parent, change))
        touched.add(uid)
    elif op == 'update':
        uid = change['unit_id']
        row = _active(value, uid)
        patch = change['patch']
        require(isinstance(patch, dict) and set(patch) <=
                {'text', 'separator', 'attributes', 'claim_ids', 'source_refs', 'intent', 'deviation'},
                'unit update changes identity or history')
        if row['intent'] and 'intent' in row['intent']:
            require(all(patch.get(key, row.get(key)) == row.get(key)
                        for key in ('text', 'intent', 'deviation')),
                    'prospective sentence text and deviation require a renewed sealed intent')
        edited = {**row, **copy.deepcopy(patch), 'generation': row['generation'] + 1}
        if edited['text'] != row['text']:
            edited.pop('source_span', None)
        if any(edited[k] != row[k] for k in ('text', 'claim_ids', 'source_refs')):
            if 'intent' not in patch:
                edited['intent'] = None
            if 'deviation' not in patch:
                edited.pop('deviation', None)
        require(not edited['intent'] or 'intent' not in edited['intent'] or edited['intent'] == row['intent'],
                'prospective intent must be consumed through accept-sentence')
        require(edited['text'] == row['text'] or not edited['intent'] or 'intent' not in edited['intent'],
                'new sentence text requires a new prospective intent')
        _unit(edited)
        _loss(row, edited, value, change)
        require({k: v for k, v in edited.items() if k != 'generation'} !=
                {k: v for k, v in row.items() if k != 'generation'}, 'unit update has no change')
        units[uid] = edited
        touched.add(uid)
    elif op == 'move':
        uid, parent = change['unit_id'], change['parent_id']
        _active(value, uid)
        old_parent = _parents(value)[uid]
        value['order'][old_parent].remove(uid)
        _place(value, uid, parent, _anchor(value, parent, change))
        touched.add(uid)
    elif op in ('replace', 'retire'):
        ids = _ids(change['unit_ids'], 'retiring IDs')
        require(ids and _text(change.get('reason')), 'retirement requires units and a reason')
        old_rows = [_active(value, uid) for uid in ids]
        parents = _parents(value)
        require(not any(value['order'].get(uid) for uid in ids), 'container children must be reassigned first')
        parent = change.get('parent_id', parents[ids[0]])
        require(parent in value['order'] and parent not in ids, 'replacement parent differs')
        anchor = change.get('after_id')
        if 'after_id' not in change and parents[ids[0]] == parent:
            preceding = value['order'][parent][:value['order'][parent].index(ids[0])]
            anchor = next((uid for uid in reversed(preceding) if uid not in ids), None)
        successors = []
        if op == 'replace':
            require(isinstance(change.get('units'), list) and change['units'], 'replacement successors missing')
            successors = [_add(value, row) for row in change['units']]
        for uid in ids:
            value['order'][parents[uid]].remove(uid)
            value['order'].pop(uid, None)
        for row in successors:
            row['replaces'] = list(ids)
            _place(value, row['unit_id'], parent, anchor)
            anchor = row['unit_id']
        inherited = {'claim_ids': sorted({cid for row in successors for cid in row['claim_ids']}),
                     'source_refs': sorted({sid for row in successors for sid in _source_ids(row['source_refs'])})}
        # Mark all predecessors retired before checking coverage so simultaneous removals
        # cannot cite one another as their remaining evidence.
        for old in old_rows:
            old['tombstone'] = {'reason': change['reason'], 'authority': change.get('authority'),
                                'revision': revision, 'dropped_claim_ids': [], 'dropped_source_ids': []}
            old['replaced_by'] = [row['unit_id'] for row in successors]
        for old in old_rows:
            claims, sources = _loss(old, inherited, value, change)
            old['tombstone'].update(dropped_claim_ids=claims, dropped_source_ids=sources)
        touched.update(ids + [row['unit_id'] for row in successors])
    elif op == 'freeze-intent':
        intent = copy.deepcopy(change['intent'])
        _intent_body(intent)
        uid = intent['unit_id']
        require(uid not in value['paragraph_ids'], 'unit ID collides with paragraph')
        if uid in units:
            row = _active(value, uid)
            require(row['kind'] == 'sentence', 'prospective intent requires a sentence')
            parent = _parents(value)[uid]
            require(change.get('parent_id', parent) == parent and 'after_id' not in change,
                    'move existing units in a separate order change')
            siblings = value['order'][parent]
            index = siblings.index(uid)
            anchor = siblings[index - 1] if index else None
            # An earlier prospective generation may survive an intervening imported edit.
        else:
            parent = change.get('parent_id')
            anchor = _anchor(value, parent, change)
        versions = [r['value']['pending_intent'] for r in state['history']]
        version = max((i['intent']['intent_version'] for i in versions if i and i['intent']['unit_id'] == uid), default=0)
        require(intent['intent_version'] == version + 1, 'intent version is not next')
        require(all(dep in units and units[dep]['tombstone'] is None for dep in intent['depends_on']),
                'intent dependency is not current')
        siblings = value['order'][parent]
        preceding = [units[other] for other in siblings[:siblings.index(anchor) + 1]] if anchor else []
        review = review_intent(intent, parent, preceding=preceding)
        if 'review' in change:
            supplied = copy.deepcopy(change['review'])
            candidates = _ids(supplied.pop('candidates', []), 'supplied intent review candidates')
            review.update(supplied)
            review['candidates'] = list(dict.fromkeys(review['candidates'] + candidates))
        record = {'intent': intent, 'parent_id': parent, 'after_id': anchor, 'revision': revision, 'review': review}
        record['sha256'] = digest(record)
        _sealed_intent(record)
        value['pending_intent'] = record
    elif op == 'cancel-intent':
        require(pending is not None and change.get('intent_sha256') == pending['sha256'] and
                _text(change.get('reason')) and _text(change.get('authority')), 'cancellation requires current intent, reason and authority')
        value['pending_intent'] = None
    elif op == 'accept-sentence':
        require(pending is not None and change.get('intent_sha256') == pending['sha256'] and
                change.get('unit_id') == pending['intent']['unit_id'], 'sentence requires current unconsumed intent')
        uid, intent = change['unit_id'], pending['intent']
        require(_text(change.get('text')), 'accepted sentence is empty')
        data = {'unit_id': uid, 'kind': 'sentence', 'text': change['text'], 'claim_ids': intent['claim_ids'],
                'source_refs': intent['source_refs'], 'attributes': copy.deepcopy(change.get('attributes', {}))}
        if uid in units:
            old = _active(value, uid)
            row = {**old, **data, 'generation': old['generation'] + 1,
                   'separator': change.get('separator', old['separator']), 'intent': pending}
            row.pop('source_span', None)
            row.pop('deviation', None)
            _loss(old, row, value, {**change.get('deviation', {}), **change})
            units[uid] = row
        else:
            row = _add(value, {**data, 'separator': change.get('separator', '')})
            row['intent'] = pending
            _place(value, uid, pending['parent_id'], pending['after_id'])
        if 'deviation' in change:
            _deviation(change['deviation'], pending, row['text'])
            row['deviation'] = copy.deepcopy(change['deviation'])
        value['pending_intent'] = None
        touched.add(uid)
    else:
        raise AnnotationError('unknown annotation change: ' + str(op))
    if value['order'] != before['order']:
        value['order_generation'] += 1
    _validate_value(value)
    invalidation = _invalidation(before, value, touched)
    result = {'history': [*copy.deepcopy(state['history']), _record(value, state['history'], change, invalidation)]}
    validate_state(result)
    return result


def compose(state, paragraph_id, revision=None):
    """Restore exact unit text, separators and character/UTF-8 spans for the requested version."""
    value = current(state, revision)
    require(paragraph_id in value['paragraph_ids'], 'paragraph absent in annotation state')
    parts, spans = [], []
    offset = byte_offset = 0

    def append(text):
        nonlocal offset, byte_offset
        parts.append(text)
        offset += len(text)
        byte_offset += len(text.encode('utf-8'))

    def render(uid):
        row = value['units'][uid]
        span = {'unit_id': uid, 'generation': row['generation'], 'kind': row['kind'],
                'start': offset, 'byte_start': byte_offset}
        spans.append(span)
        append(row['text'])
        for child in value['order'].get(uid, []):
            render(child)
        span.update(end=offset, byte_end=byte_offset)
        append(row['separator'])
    for uid in value['order'][paragraph_id]:
        render(uid)
    return {'text': ''.join(parts), 'spans': spans}


import re

# Imported units retain the source syntax, not a lossy display rendering.
# R1 provides the block layout and protection intervals; W2 adds sentence
# boundaries, structure identities and provenance without changing the source.
_IMPORT_ORIGINS = {'reported', 'inferred', 'author-stated', 'unknown'}
_OPAQUE = {'backticks', 'code', 'fence', 'math', 'dollars', 'quantity', 'url',
           'doi', 'citation', 'link_metadata', 'footnote_ref', 'html_tag',
           'html_comment', 'html_code', 'tex_hidden', 'tex_comment', 'tex_footnote'}
_NOTE_OPAQUE = _OPAQUE - {'footnote_ref', 'tex_footnote', 'citation'}
_SENTENCE_END = '.!?。！？'
_OPEN = {'(': ')', '（': '）', '[': ']', '［': '］', '{': '}', '｛': '｝',
         '「': '」', '『': '』', '【': '】', '“': '”', '‘': '’', '«': '»', '"': '"', "'": "'"}
_ABBREVIATION = re.compile(
    r'\b(?:e\.g|i\.e|et al|cf|vs|etc|Dr|Mr|Mrs|Ms|Prof|Fig|Eq|No|Vol|pp|p|St|Inc|Ltd|[A-Z])\.$', re.I)
_ALWAYS_CONTINUES = re.compile(r'(?i)^(?:e\.g|i\.e|cf|vs|Dr|Mr|Mrs|Ms|Prof|Fig|Eq|No|Vol|St|p|[A-Z])\.$')
_NOTE_REF = re.compile(r'(?<!\\)\[\^([^\]\r\n]+)\](?!:)|\\footnotemark(?:\[([^\]]+)\])?')
_NOTE_DEF = re.compile(r'(?m)^[ \t]{0,3}\[\^([^\]\r\n]+)\]:')
_LIST_MARKER = re.compile(r'(?m)^[ \t]*(?:[-+*]|\d+[.)])[ \t]+|^[ \t]*\\item(?:\[[^\]]*\])?[ \t]*')


def _source_view(raw, path, policy=None):
    # paragraph.py is usable both as a package and a standalone CLI.
    import importlib.util
    from pathlib import Path
    module = getattr(_source_view, '_module', None)
    if module is None:
        spec = importlib.util.spec_from_file_location('ers_annotation_checks', Path(__file__).with_name('local_checks.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _source_view._module = module
    return module.source_view(raw, path, policy or {'version': '1', 'rules': [], 'allowlist': []})


def _opaque_ranges(view, kinds):
    return [(row['raw_start'], row['raw_end'], row['reason']) for row in view.protected_ranges
            if row['reason'] in kinds]


def _sentence_ranges(view, left, right):
    """Split only at raw-source sentence boundaries outside protected syntax.

    Delimiter balance covers Japanese quotations, parentheses and English
    quotes; R1 recognizes formula, citation, code and URL intervals.
    """
    raw = view.raw
    opaque = {}
    for a, b, reason in _opaque_ranges(view, _OPAQUE):
        if left <= a < right:
            previous = opaque.get(a, (0, ''))
            if b > previous[0]:
                opaque[a] = (b, reason)
    start = i = left
    marker = _LIST_MARKER.match(raw, left, right) or _NOTE_DEF.match(raw, left, right)
    if marker:
        i = marker.end()
    stack = []
    while i < right:
        if i in opaque:
            i = min(right, opaque[i][0])
            continue
        c = raw[i]
        if c == '\\' and i + 1 < right and raw[i + 1] in _OPEN:
            i += 2
            continue
        apostrophe = (c in ("'", '’') and i > left and raw[i - 1].isalnum() and
                      (not stack or stack[-1] != c or (i + 1 < right and raw[i + 1].isalnum())))
        if stack and c == stack[-1] and not apostrophe:
            stack.pop()
        elif c in _OPEN and not apostrophe:
            stack.append(_OPEN[c])
        if c not in _SENTENCE_END:
            i += 1
            continue
        if c == '.':
            abbreviation = _ABBREVIATION.search(raw[max(start, i - 12):i + 1])
            following = raw[i + 1:right].lstrip()
            terminal = not following or following[0].isupper()
            if ((i > left and i + 1 < right and raw[i - 1].isdigit() and raw[i + 1].isdigit())
                or (abbreviation and (_ALWAYS_CONTINUES.fullmatch(abbreviation.group()) or not terminal))
                or (i + 2 < right and raw[i + 1].isalpha() and raw[i + 2] == '.')):
                i += 1
                continue
        end = i + 1
        while end < right and raw[end] in _SENTENCE_END:
            end += 1
        closing = list(stack)
        while end < right and closing and raw[end] == closing[-1]:
            closing.pop()
            end += 1
        if closing:
            i = end if not stack else i + 1
            continue
        # Japanese quotations followed by a particle belong to the surrounding
        # sentence, rather than ending the sentence at the quotation mark.
        if stack and end < right and raw[end] in 'とがをにはのもへで':
            i += 1
            continue
        # Keep attached markup, closers and inline footnote references together.
        while end < right:
            if raw[end] in '*_~' or raw[end] in ')]}）］｝」』】':
                end += 1
            elif end in opaque and opaque[end][1] in ('footnote_ref', 'citation', 'tex_hidden', 'html_tag'):
                end = min(right, opaque[end][0])
            else:
                attachment = end
                while attachment < right and raw[attachment] in ' \t':
                    attachment += 1
                if attachment in opaque and opaque[attachment][1] in ('footnote_ref', 'citation'):
                    end = min(right, opaque[attachment][0])
                else:
                    break
        separator_end = end
        while separator_end < right and raw[separator_end].isspace():
            separator_end += 1
        yield start, end, separator_end
        i = start = separator_end
        stack.clear()
    if start < right:
        end = right
        while end > start and raw[end - 1].isspace():
            end -= 1
        yield start, end, right


def _span_record(text, start, end, offsets=None):
    if offsets is None:
        offsets = [0]
        for c in text:
            offsets.append(offsets[-1] + len(c.encode('utf-8')))
    return {'start': start, 'end': end, 'byte_start': offsets[start], 'byte_end': offsets[end]}


def _footnote_refs(view, left, right):
    blocked = _opaque_ranges(view, _NOTE_OPAQUE)
    refs = []
    for m in _NOTE_REF.finditer(view.raw, left, right):
        if not any(a <= m.start() < b for a, b, _ in blocked):
            # An unnumbered TeX mark has no stable explicit label.
            refs.append(m.group(1) or m.group(2) or 'tex-unlabelled')
    return refs


def _block_attrs(kind, text, *, inline_label=None):
    label = re.search(r'\\label\{([^{}]+)\}|\{#([^}\s]+)', text)
    label = (label.group(1) or label.group(2)) if label else None
    if kind == 'heading':
        m = re.match(r'\s*(#{1,6})\s|\s*\\(chapter|section|subsection|subsubsection|paragraph)\*?\b', text)
        level = (len(m.group(1)) if m and m.group(1) else
                 {'chapter': 1, 'section': 2, 'subsection': 3, 'subsubsection': 4, 'paragraph': 5}.get(m.group(2), 1)
                 if m else (2 if re.search(r'(?m)^-+\s*$', text) else 1))
        return {'level': level}
    if kind in ('table', 'figure'):
        return {'exhibit_id': label, 'saved_result_id': None}
    if kind == 'display-math':
        body = re.sub(r'^\s*\\begin\{[^{}]+\}|\\end\{[^{}]+\}\s*$', '', text)
        body = re.sub(r'^\s*(?:\$\$|\\\[)|(?:\$\$|\\\])\s*$', '', body)
        body = re.sub(r'\\label\{[^{}]+\}', '', body).strip()
        return {'label': label, 'body': body or text}
    if kind == 'code':
        return {'artifact_sha256': sha(text)}
    if kind == 'list':
        return {'ordered': bool(re.match(r'\s*\d+[.)]', text))}
    if kind == 'footnote':
        m = _NOTE_DEF.search(text)
        latex = re.match(r'\\footnotetext\[([^\]]+)\]', text)
        return {'label': m.group(1) if m else latex.group(1) if latex else inline_label or 'tex-unlabelled',
                'inline': text.startswith('\\footnote{') or bool(re.match(r'\\footnote\[[^\]]+\]\{', text))}
    return {}


class _ImportBuilder:
    def __init__(self, units, order, pid, raw, path, policy):
        self.units, self.order, self.pid = units, order, pid
        self.view = _source_view(raw, path, policy)
        self.raw = self.view.raw
        self.offsets = [0]
        for c in self.raw:
            self.offsets.append(self.offsets[-1] + len(c.encode('utf-8')))
        self.order[pid] = []

    def add(self, parent, kind, start, end, sep_end, *, attributes=None, container=False):
        index = len(self.units) + 1
        # Identifiers are allocated once; subsequent W06 edits never infer
        # an ID from a byte offset or display order.
        unit_id = f'u-import-{index}'
        while unit_id in self.order or any(row['unit_id'] == unit_id for row in self.units):
            index += 1
            unit_id = f'u-import-{index}'
        unit = {'unit_id': unit_id, 'kind': kind, 'text': '' if container else self.raw[start:end],
                'separator': self.raw[end:sep_end],
                'source_span': _span_record(self.raw, start, end, self.offsets),
                'attributes': attributes or {}}
        if kind == 'sentence':
            unit['intent'] = {'origin': 'unknown'}
        self.units.append(unit)
        self.order[parent].append(unit_id)
        if container:
            self.order[unit_id] = []
        return unit_id

    def sentences(self, parent, left, right, attrs=None):
        for start, end, sep_end in _sentence_ranges(self.view, left, right):
            unit_attrs = dict(attrs or {})
            if refs := _footnote_refs(self.view, start, end):
                unit_attrs['footnote_refs'] = refs
            kind = 'sentence' if self.raw[start:end].strip() else 'raw'
            self.add(parent, kind, start, end, sep_end, attributes=unit_attrs)

    def block(self, kind, left, right):
        raw = self.raw
        end = right
        while end > left and raw[end - 1].isspace():
            end -= 1
        if kind == 'body':
            # Preserve inline TeX footnote syntax as its own block rather than
            # putting its explanatory sentence into the surrounding prose.
            footnotes = [(a, b) for a, b, reason in _opaque_ranges(self.view, {'tex_footnote'})
                         if left <= a and b <= right and not raw[a:b].startswith('\\footnotemark')]
            cursor = left
            for a, b in footnotes:
                if cursor < a:
                    self.sentences(self.pid, cursor, a)
                self.block('footnote', a, b)
                cursor = b
            if cursor < right:
                self.sentences(self.pid, cursor, right)
            return
        kind = {'equation': 'display-math', 'heading-marker': 'heading'}.get(kind, kind)
        if kind not in {'heading', 'display-math', 'table', 'figure', 'code', 'quote', 'list', 'footnote'}:
            kind = 'raw'
        attrs = _block_attrs(kind, raw[left:end], inline_label=f'tex-inline-{len(self.units)+1}')
        container = kind in {'quote', 'list', 'footnote'}
        uid = self.add(self.pid, kind, left, end, right, attributes=attrs, container=container)
        if kind == 'list':
            markers = [m.start() for m in _LIST_MARKER.finditer(raw, left, end)]
            points = sorted({left, end, *markers})
            for item, (a, b) in enumerate(zip(points, points[1:]), 1):
                self.sentences(uid, a, b, {'list_item_id': f'{uid}-item-{item}'})
        elif container:
            if kind == 'footnote':
                # Retain the note's syntax on the container while allowing
                # independent sentence generations for the explanatory text.
                prefix = re.match(r'\\footnote(?:text)?(?:\[[^\]]*\])?\{|[ \t]{0,3}\[\^[^\]\r\n]+\]:[ \t]*',
                                  raw[left:end])
                if prefix:
                    tail = end - 1 if prefix.group().endswith('{') and raw[end - 1:end] == '}' else end
                    start = left + prefix.end()
                    self.units[-1]['text'] = raw[left:start]
                    if start < tail:
                        self.sentences(uid, start, tail)
                    if tail < end:
                        self.add(uid, 'raw', tail, end, end)
                else:
                    self.sentences(uid, left, end)
            else:
                self.sentences(uid, left, end)

    def run(self):
        raw = self.raw
        blocks = [(b['raw_start'], b['raw_end'], b['kind']) for b in self.view.blocks]
        # Setext heading marker and consecutive lines of a list belong together.
        merged = []
        for a, b, kind in blocks:
            if merged and merged[-1][1] == a and ((kind == 'list' and merged[-1][2] == 'list') or
                    (kind == 'heading-marker' and merged[-1][2] == 'heading')):
                merged[-1] = merged[-1][0], b, merged[-1][2]
            elif kind == 'footnote':
                points = sorted({a, b, *(m.start() for m in _NOTE_DEF.finditer(raw, a, b))})
                merged.extend((x, y, kind) for x, y in zip(points, points[1:]))
            else:
                merged.append((a, b, kind))
        # R1 treats an image as markup; in the unit structure identify complete
        # standalone image blocks and LaTeX figure environments explicitly.
        figure = re.compile(r'(?ms)^[ \t]*\\begin\{figure\*?\}.*?\\end\{figure\*?\}[^\n]*\n?|'
                            r'(?m:^[ \t]*!\[[^\]\r\n]*\]\([^\n]+\)[^\n]*\n?)')
        figures = [m.span() for m in figure.finditer(raw)
                   if not any(a <= m.start() < b and kind == 'code' for a, b, kind in merged)]
        for left, right in figures:
            new = []
            for a, b, kind in merged:
                if b <= left or a >= right:
                    new.append((a, b, kind))
                else:
                    if a < left:
                        new.append((a, left, kind))
                    if b > right:
                        new.append((right, b, kind))
            merged = sorted([*new, (left, right, 'figure')])
        cursor = 0
        for a, b, kind in merged:
            if a > cursor:
                self.add(self.pid, 'raw', cursor, a, a)
            self.block(kind, a, b)
            cursor = b
        if cursor < len(raw):
            self.add(self.pid, 'raw', cursor, len(raw), len(raw))
        return self.view.raw_sha256


def _metadata_row(row, *, report=False):
    require(isinstance(row, dict), 'import provenance must be an object')
    origin = row.get('origin')
    require(origin in _IMPORT_ORIGINS, 'invalid import origin; prospective is reserved for prior intent')
    confidence = row.get('confidence')
    require(confidence is None or (isinstance(confidence, str) and bool(confidence.strip())) or
            (type(confidence) in (int, float) and 0 <= confidence <= 1), 'invalid import confidence')
    reporter = row.get('reporter')
    require(origin == 'unknown' or (isinstance(reporter, str) and bool(reporter.strip())),
            'import provenance requires a reporter')
    require(isinstance(row.get('text'), str) or (not report and origin == 'unknown' and row.get('text') is None),
            'import provenance requires text')
    if report:
        require(isinstance(row.get('paragraph_id'), str) and bool(row['paragraph_id']) and bool(row['text'].strip()) and
                isinstance(row.get('intent', {}), dict), 'invalid report source or intent')
        fields = set(SEMANTIC_FIELDS) | {'reader_gain', 'claim_ids', 'source_refs', 'depends_on', 'purpose'}
        intent = row.get('intent', {})
        require(set(intent) <= fields, 'import intent contains non-purpose fields')
        for key in ('claim_ids', 'depends_on'):
            if key in intent:
                _ids(intent[key], 'reported ' + key)
        if 'source_refs' in intent:
            _source_ids(intent['source_refs'])
        if 'observed' in row and isinstance(row['observed'], dict):
            require(set(row['observed']) <= fields, 'observed record contains non-purpose fields')
        allowed = {'paragraph_id', 'text', 'origin', 'reporter', 'confidence', 'intent', 'observed',
                   'exact_span_match', 'source_span', 'unit_ids'}
    else:
        require(isinstance(row.get('id'), str) and bool(row['id']), 'invalid imported requirement ID')
        allowed = {'id', 'text', 'origin', 'reporter', 'confidence'}
    require(set(row) <= allowed, 'unknown import provenance field')
    return copy.deepcopy(row)


def _attach_reports(units, order, paragraphs, reports):
    by_id = {unit['unit_id']: unit for unit in units}
    rows, diagnostics, by_unit = [], [], {}
    for index, supplied in enumerate(reports):
        row = _metadata_row(supplied, report=True)
        pid = row['paragraph_id']
        require(pid in paragraphs, 'report refers to an unknown paragraph')
        raw = paragraphs[pid]
        quote = row['text']
        candidates = [m.start() for m in re.finditer(re.escape(quote), raw)]
        exact = len(candidates) == 1
        row.update(exact_span_match=exact, source_span=None, unit_ids=[])
        if exact:
            start = candidates[0]
            end = start + len(quote)
            row['source_span'] = _span_record(raw, start, end)
            def match(parent):
                for uid in order[parent]:
                    unit = by_id[uid]
                    span = unit['source_span']
                    if uid in order:
                        match(uid)
                    elif unit['kind'] != 'raw' and span['start'] < end and start < span['end']:
                        row['unit_ids'].append(uid)
            match(pid)
            if len(row['unit_ids']) == 1:
                uid = row['unit_ids'][0]
                unit = by_id[uid]
                if unit['kind'] == 'sentence' and unit['source_span'] == row['source_span']:
                    by_unit.setdefault(uid, []).append(index)
                else:
                    diagnostics.append({'code': 'report-partial-span', 'unit_id': uid, 'report_index': index})
            else:
                # Retain exact substring and its intersecting unit IDs. A
                # report spanning several units (or syntax only) does not
                # establish the intent of any complete sentence.
                diagnostics.append({'code': 'report-multi-unit-span' if row['unit_ids'] else 'report-no-unit-span',
                                    'unit_id': None, 'report_index': index})
            if 'observed' in row and row['observed'] != row.get('intent'):
                diagnostics.append({'code': 'report-intent-mismatch', 'unit_id': None, 'report_index': index})
        else:
            diagnostics.append({'code': 'report-text-mismatch', 'unit_id': None, 'report_index': index,
                                'reason': 'ambiguous' if candidates else 'not-found'})
        rows.append(row)
    for uid, indices in by_unit.items():
        if len(indices) == 1:
            index = indices[0]
            row = rows[index]
            if by_id[uid]['kind'] == 'sentence':
                by_id[uid]['intent'] = {'origin': row['origin'], 'reporter': row.get('reporter'),
                                        'confidence': row.get('confidence'), 'details': row.get('intent', {}),
                                        'report_index': index}
        else:
            diagnostics.append({'code': 'report-intent-conflict', 'unit_id': uid, 'report_indices': indices})
    return rows, diagnostics


def import_paragraphs(original_paragraphs, *, path='manuscript.md', reports=(), requirements=(), policy=None):
    """Import an existing source mapping without inventing prior author intent."""
    require(isinstance(original_paragraphs, dict) and bool(original_paragraphs), 'import requires a paragraph mapping')
    require(isinstance(path, str) and bool(path), 'import path missing')
    paragraphs = {}
    units, order, manifest = [], {pid: [] for pid in original_paragraphs}, {}
    for pid, raw in original_paragraphs.items():
        require(isinstance(raw, (str, bytes)) and isinstance(pid, str) and bool(pid), 'invalid imported paragraph')
        text = raw.decode('utf-8') if isinstance(raw, bytes) else raw
        paragraphs[pid] = text
        builder = _ImportBuilder(units, order, pid, text, path, policy)
        manifest[pid] = {'raw_sha256': builder.run(), 'byte_count': len(text.encode('utf-8'))}
    report_rows, diagnostics = _attach_reports(units, order, paragraphs, reports)
    requirement_rows = [_metadata_row(row) for row in requirements]
    require(len({row['id'] for row in requirement_rows}) == len(requirement_rows), 'duplicate imported requirement ID')
    record = {'path': path, 'paragraphs': manifest, 'reports': report_rows, 'requirements': requirement_rows,
              'diagnostics': diagnostics}
    diagnostics.extend(structure_diagnostics({'units': {row['unit_id']: row for row in units}, 'order': order,
                                               'paragraph_ids': list(paragraphs), 'import_record': record}))
    return new_state(list(paragraphs), units=units, order=order, import_record=record)


def import_manuscript(raw, *, path='manuscript.md', paragraph_id='p1', reports=(), requirements=(), policy=None):
    if paragraph_id is not None:
        paragraphs = {paragraph_id: raw}
    else:
        view = _source_view(raw, path, policy)
        text = view.raw
        # Each R1 body or structural block gets a paragraph identity. Store
        # intervening blank lines with the preceding paragraph, retaining the
        # whole manuscript on concatenation.
        starts = [0, *(block['raw_start'] for block in view.blocks[1:]), len(text)]
        paragraphs = {f'p{index}': text[a:b] for index, (a, b) in enumerate(zip(starts, starts[1:]), 1)}
        if not paragraphs:
            paragraphs = {'p1': text}
    return import_paragraphs(paragraphs, path=path, reports=reports, requirements=requirements, policy=policy)


def validate_structure(value):
    """Validate per-kind metadata; current order and lineage are checked by the core."""
    units, order = value['units'], value['order']
    list_items = set()
    for uid, unit in units.items():
        kind, attrs = unit['kind'], unit['attributes']
        require(isinstance(attrs, dict), 'invalid block attributes: ' + uid)
        for key in ('label', 'exhibit_id', 'saved_result_id', 'list_item_id'):
            if key in attrs:
                require(attrs[key] is None or (isinstance(attrs[key], str) and bool(attrs[key].strip())),
                        'invalid ' + key + ': ' + uid)
        if kind == 'heading':
            require(type(attrs.get('level')) is int and 1 <= attrs['level'] <= 6, 'invalid heading level: ' + uid)
        if kind == 'display-math':
            require(isinstance(attrs.get('body'), str) and bool(attrs['body'].strip()), 'missing formula body: ' + uid)
        if kind in ('table', 'figure'):
            require(attrs.get('exhibit_id') or attrs.get('saved_result_id') or
                    (value.get('import_record') is not None and unit.get('source_span') is not None),
                    'figure/table requires exhibit or saved result ID: ' + uid)
        if kind == 'quote':
            require(unit['source_refs'] or (value.get('import_record') is not None and unit.get('source_span') is not None),
                    'quote requires a source reference: ' + uid)
        if kind == 'code':
            require(isinstance(attrs.get('artifact_sha256'), str) and
                    re.fullmatch(r'[0-9a-f]{64}', attrs['artifact_sha256']) is not None, 'invalid code artifact hash: ' + uid)
        if kind == 'list':
            require(type(attrs.get('ordered')) is bool, 'missing list ordering: ' + uid)
        if kind == 'footnote':
            require(isinstance(attrs.get('label'), str) and bool(attrs['label'].strip()), 'missing footnote label: ' + uid)
            require(type(attrs.get('inline', False)) is bool, 'invalid inline footnote flag: ' + uid)
        if 'footnote_refs' in attrs:
            require(isinstance(attrs['footnote_refs'], list) and all(isinstance(x, str) and x.strip() for x in attrs['footnote_refs']),
                    'invalid footnote references: ' + uid)
        if uid in order and kind == 'list':
            seen, previous = set(), None
            for child in order[uid]:
                item = units[child]['attributes'].get('list_item_id')
                require(isinstance(item, str) and bool(item), 'list child lacks item ID: ' + child)
                if item != previous:
                    require(item not in seen and item not in list_items, 'list item is duplicated or noncontiguous: ' + child)
                    seen.add(item)
                    list_items.add(item)
                    previous = item


def structure_diagnostics(value):
    """Return footnote correspondence findings without modifying a source."""
    units, order = value['units'], value['order']
    labels, refs, diagnostics = {}, {}, []
    seen = []
    def walk(parent):
        for uid in order.get(parent, []):
            seen.append(uid)
            walk(uid)
    for pid in value['paragraph_ids']:
        walk(pid)
    for position, uid in enumerate(seen):
        unit = units[uid]
        attrs = unit['attributes']
        if unit['kind'] == 'footnote':
            label = attrs['label']
            if label in labels:
                diagnostics.append({'code': 'duplicate-footnote', 'unit_id': uid, 'label': label})
            else:
                labels[label] = (position, uid)
            if attrs.get('inline'):
                refs.setdefault(label, []).append((position, uid))
        if unit['kind'] not in {'code', 'display-math'}:
            declared = attrs.get('footnote_refs')
            text = unit['text']
            actual = []
            if _NOTE_REF.search(text):
                path = (value.get('import_record') or {}).get('path', 'manuscript.md')
                view = _source_view(text, path)
                actual = _footnote_refs(view, 0, len(text))
            # The text decides: a reference deleted from the text leaves its note unreferenced.
            if declared is not None and declared != actual:
                diagnostics.append({'code': 'footnote-reference-mismatch', 'unit_id': uid,
                                    'declared': declared, 'observed': actual})
            for label in actual:
                refs.setdefault(label, []).append((position, uid))
    for label, occurrences in refs.items():
        if label not in labels:
            diagnostics.append({'code': 'missing-footnote', 'unit_id': occurrences[0][1], 'label': label})
        elif labels[label][0] < occurrences[0][0]:
            diagnostics.append({'code': 'footnote-before-reference', 'unit_id': labels[label][1], 'label': label})
        if len(occurrences) > 1:
            diagnostics.append({'code': 'duplicate-footnote-reference', 'unit_id': occurrences[1][1], 'label': label})
    for label, (_, uid) in labels.items():
        if label not in refs:
            diagnostics.append({'code': 'unreferenced-footnote', 'unit_id': uid, 'label': label})
    return diagnostics


def validate_import(value):
    """Verify the initial imported version against its immutable raw byte identity."""
    record = value.get('import_record')
    require(isinstance(record, dict) and set(record) == {'path', 'paragraphs', 'reports', 'requirements', 'diagnostics'},
            'invalid imported manuscript record')
    require(set(record['paragraphs']) == set(value['paragraph_ids']), 'imported paragraph coverage differs')
    units, order = value['units'], value['order']
    for row in record['requirements']:
        _metadata_row(row)
    for row in record['reports']:
        _metadata_row(row, report=True)
    raw_paragraphs = {}
    for pid, manifest in record['paragraphs'].items():
        chars, bytes_count = 0, 0
        pieces = []
        def walk(parent):
            nonlocal chars, bytes_count
            for uid in order.get(parent, []):
                unit = units[uid]
                start, byte_start = chars, bytes_count
                text = unit['text']
                pieces.append(text)
                chars += len(text)
                bytes_count += len(text.encode('utf-8'))
                walk(uid)
                require(unit.get('source_span') == {'start': start, 'end': chars, 'byte_start': byte_start,
                                                    'byte_end': bytes_count}, 'import source span differs: ' + uid)
                separator = unit['separator']
                pieces.append(separator)
                chars += len(separator)
                bytes_count += len(separator.encode('utf-8'))
        walk(pid)
        text = ''.join(pieces)
        require(sha(text) == manifest['raw_sha256'] and bytes_count == manifest['byte_count'],
                'imported source bytes differ: ' + pid)
        raw_paragraphs[pid] = text
    # Reconstruct all external assertions from the exact immutable source,
    # including their matched unit IDs and mismatch diagnostics.
    replay = [copy.deepcopy(unit) for unit in units.values()]
    for unit in replay:
        if unit['kind'] == 'sentence':
            unit['intent'] = {'origin': 'unknown'}
    reports, diagnostics = _attach_reports(replay, order, raw_paragraphs, record['reports'])
    diagnostics.extend(structure_diagnostics(value))
    require(reports == record['reports'] and diagnostics == record['diagnostics'],
            'imported report correspondence or diagnostics differ')
    for row in replay:
        if row['kind'] == 'sentence':
            require(row['intent'] == units[row['unit_id']]['intent'], 'imported intent provenance differs')


# W4: classification is a versioned judgment about a unit, not the scientific
# validity of its claims. The existing paragraph schema owns the default words.
_CLASSIFICATION_FIELDS = {'importance', 'label_status', 'reason', 'reviewed_version',
                          'source_refs', 'depends_on'}
_SENTENCE_FIELDS = {'relation', 'roles', 'techniques', 'predecessor_id', 'paragraph_ref',
                    'requirements_refs', 'argument_node_ids'}
_ELEMENT_FIELDS = {'kind', 'reader_gain', 'claim_ids'}
_NECESSITIES = {'identification', 'population', 'uncertainty', 'institution', 'equilibrium'}
_HASH = re.compile(r'[0-9a-f]{64}')


@lru_cache(maxsize=1)
def _default_vocabulary():
    schema = json.loads(Path(__file__).with_name('paragraph.schema.json').read_text(encoding='utf-8'))
    return schema['$defs']['AnnotationVocabulary']['x-entries']


def _validate_vocabulary(entries):
    require(isinstance(entries, dict), 'project vocabulary must be an object')
    for key, entry in entries.items():
        require(isinstance(key, str) and re.fullmatch(r'project:[A-Za-z0-9][A-Za-z0-9_.:-]*', key),
                'project vocabulary requires a project namespace')
        require(isinstance(entry, dict) and set(entry) ==
                {'category', 'definition', 'origin_kind', 'source_ref', 'reviewed_version'},
                'project word metadata differs')
        require(entry['category'] in ('relation', 'role', 'technique') and
                entry['origin_kind'] in ('ers', 'primary', 'secondary', 'project', 'private') and
                all(_text(entry[k]) for k in ('definition', 'source_ref', 'reviewed_version')),
                'project word lacks definition, origin, source or reviewed version')


def _vocabulary(entries):
    result = copy.deepcopy(_default_vocabulary())
    for term, metadata in entries.items():
        result[metadata['category']][term] = copy.deepcopy(metadata)
    return result


def vocabulary_snapshot(state=None, revision=None):
    """The defaults and project entries for one immutable annotation revision."""
    entries = {} if state is None else current(state, revision).get('vocabulary', {})
    return _vocabulary(entries)


def _register_vocabulary(value, entries):
    _validate_vocabulary(entries)
    require(bool(entries), 'empty vocabulary registration')
    updated = copy.deepcopy(value.get('vocabulary', {}))
    for term, entry in entries.items():
        if term in updated:
            require(entry['category'] == updated[term]['category'], 'project term category differs')
            require(entry != updated[term] and entry['reviewed_version'] != updated[term]['reviewed_version'],
                    'replacement project definition requires a new reviewed version')
        updated[term] = copy.deepcopy(entry)
    value['vocabulary'] = updated


def _valid_hash(value):
    return isinstance(value, str) and _HASH.fullmatch(value) is not None


def _validate_annotation(row, entries):
    a = row['annotation']
    common = _CLASSIFICATION_FIELDS
    sentence = row['kind'] == 'sentence'
    required = common | (_SENTENCE_FIELDS if sentence else _ELEMENT_FIELDS)
    allowed = required | {'necessity', 'context_sha256', 'binding'} | (
        {'estimate'} if sentence else {'result_ref', 'exhibit_ref', 'paragraph_ref',
                                      'requirements_refs', 'argument_node_ids'})
    require(isinstance(a, dict) and required <= set(a) <= allowed, 'annotation fields differ')
    require(a['importance'] in ('core', 'supporting') and a['label_status'] in
            ('adopted', 'proposed', 'unknown') and _text(a['reason']) and
            type(a['reviewed_version']) is int and 1 <= a['reviewed_version'] <= row['generation'] and
            _valid_hash(a.get('context_sha256')), 'annotation type, status, importance or version differs')
    _source_ids(a['source_refs'])
    require(row['unit_id'] not in _ids(a['depends_on'], 'annotation dependencies'),
            'annotation cannot depend on its own unit')
    require(set(_ids(a.get('necessity', []), 'necessity tags')) <= _NECESSITIES,
            'unknown indispensable economic condition')
    if 'binding' in a:
        require(isinstance(a['binding'], dict), 'invalid annotation contract binding')
    if 'paragraph_ref' in a:
        ref = a['paragraph_ref']
        require(isinstance(ref, dict) and set(ref) == {'paragraph_id', 'blueprint_sha256'} and
                _text(ref['paragraph_id']) and _valid_hash(ref['blueprint_sha256']), 'invalid paragraph reference')
    if 'requirements_refs' in a:
        reqs = a['requirements_refs']
        require(isinstance(reqs, list) and all(isinstance(r, dict) and
                set(r) == {'requirement_id', 'requirements_sha256'} and _text(r['requirement_id']) and
                _valid_hash(r['requirements_sha256']) for r in reqs), 'invalid requirement references')
        _ids([r['requirement_id'] for r in reqs], 'annotation requirement IDs')
    _ids(a.get('argument_node_ids', []), 'annotation argument node IDs')
    if sentence:
        vocab = _vocabulary(entries)
        relation = a['relation']
        require((relation is None and a['label_status'] == 'unknown') or
                (_text(relation) and relation in vocab['relation']), 'unknown closed relation')
        roles = _ids(a['roles'], 'sentence roles')
        require((roles or a['label_status'] == 'unknown') and set(roles) <= set(vocab['role']),
                'unknown closed role or missing role')
        _ids(a['techniques'], 'sentence techniques')
        require(a['predecessor_id'] is None or (_text(a['predecessor_id']) and
                a['predecessor_id'] != row['unit_id']), 'invalid predecessor reference')
        if 'estimate' in roles or 'estimate' in a:
            estimate = a.get('estimate')
            require(isinstance(estimate, dict) and {'result_id', 'target', 'unit'} <= set(estimate) <=
                    {'result_id', 'target', 'unit', 'statistic_id', 'value'} and
                    all(_text(estimate[k]) for k in ('result_id', 'target', 'unit')) and
                    ('statistic_id' not in estimate or _text(estimate['statistic_id'])),
                    'estimate role requires a saved result, target and unit')
    else:
        require(a['kind'] == row['kind'] and _text(a['reader_gain']), 'element kind or reader gain differs')
        _ids(a['claim_ids'], 'element claim IDs')
        for field in ('result_ref', 'exhibit_ref'):
            require(field not in a or _text(a[field]), 'invalid element ' + field)
        if row['kind'] in ('table', 'figure'):
            require(a.get('result_ref') or a.get('exhibit_ref'), 'display annotation requires adopted result or exhibit')


def _ordered(value, pid):
    ids = []
    def walk(parent):
        for uid in value['order'].get(parent, []):
            ids.append(uid)
            walk(uid)
    walk(pid)
    return ids


def _placement(value, uid):
    parents = _parents(value)
    if uid not in parents:
        return None, None
    pid = uid
    while pid in parents:
        pid = parents[pid]
    ordered = _ordered(value, pid)
    predecessor = next((other for other in reversed(ordered[:ordered.index(uid)])
                        if value['units'][other]['kind'] == 'sentence'), None)
    return pid, predecessor


def _context_fingerprint(value, row):
    a = row['annotation']
    uid = row['unit_id']
    pid, predecessor = _placement(value, uid)
    refs = set(a['depends_on']) | ({predecessor} if predecessor else set())
    def substance(other):
        return {k: v for k, v in value['units'].get(other, {}).items()
                if k not in ('annotation', 'generation')}
    vocabulary = _vocabulary(value.get('vocabulary', {}))
    words = [('importance', a['importance'])]
    if row['kind'] == 'sentence':
        words += [('relation', a['relation'])] + [('role', x) for x in a['roles']] + [
            ('technique', x) for x in a['techniques']]
    return digest({'paragraph': pid, 'parent': _parents(value).get(uid), 'predecessor': predecessor,
                   'related_units': {other: substance(other) for other in sorted(refs)},
                   'vocabulary': [vocabulary[category].get(term) for category, term in words]})


def _annotation_current(value, row, binding=None):
    a = row.get('annotation')
    if not a or row['tombstone'] is not None:
        return False
    pid, predecessor = _placement(value, row['unit_id'])
    ref = a.get('paragraph_ref', {})
    return (a['reviewed_version'] == row['generation'] and
            a['context_sha256'] == _context_fingerprint(value, row) and
            (not ref or ref['paragraph_id'] == pid) and
            (row['kind'] != 'sentence' or a['predecessor_id'] ==
             (None if a['relation'] == 'paragraph_start' else predecessor)) and
            (binding is None or
             (a.get('binding', binding) == binding and
              ref.get('blueprint_sha256', binding['blueprint_sha256']) == binding['blueprint_sha256'] and
              all(r['requirements_sha256'] == binding.get('requirement_sha256')
                  for r in a.get('requirements_refs', [])))))


def _annotate(value, change):
    uid = change['unit_id']
    old = _active(value, uid)
    row = copy.deepcopy(old)
    a = copy.deepcopy(change['annotation'])
    require(isinstance(a, dict) and 'context_sha256' not in a, 'annotation context is computed from current units')
    require(a.get('reviewed_version') == old['generation'] + 1, 'annotation reviewed generation differs')
    row['generation'] += 1
    row['annotation'] = a
    # Check structural types before looking up any contextual fields.
    a['context_sha256'] = '0' * 64
    _validate_annotation(row, value.get('vocabulary', {}))
    pid, predecessor = _placement(value, uid)
    require('paragraph_ref' not in a or a['paragraph_ref']['paragraph_id'] == pid,
            'annotation paragraph differs from unit placement')
    require(all(dep in value['units'] and value['units'][dep]['tombstone'] is None
                for dep in a['depends_on']), 'annotation dependency is not current')
    for ref, attr in (('result_ref', 'saved_result_id'), ('exhibit_ref', 'exhibit_id')):
        if a.get(ref) and row['attributes'].get(attr):
            require(a[ref] == row['attributes'][attr], 'display annotation differs from unit ' + attr)
    if row['kind'] == 'sentence':
        require(a['predecessor_id'] == (None if a['relation'] == 'paragraph_start' else predecessor),
                'annotation predecessor differs from current unit order')
        require((a['relation'] == 'paragraph_start') == (predecessor is None) or a['relation'] is None,
                'paragraph start relation differs from placement')
    a['context_sha256'] = _context_fingerprint(value, row)
    value['units'][uid] = row


def validate_annotation_context(value, blueprint, sources, *, unit_ids=None, bindings=None,
                                composition_context=None):
    """Resolve references through the existing W1 design and adopted result/source owners."""
    checked = []
    paragraphs = {row['paragraph_id']: row for row in blueprint['paragraphs']}
    graph = blueprint['argument_structure']
    nodes = {row['node_id'] for row in graph['nodes']}
    requirements = blueprint.get('requirements') or {}
    req_ids = {row['item_id'] for row in requirements.get('value', {}).get('requirements', [])}
    catalog = {**(composition_context or {}).get('sources', {}), **sources}
    results = {s['research_result']['result_id']: (sid, s['research_result']) for sid, s in catalog.items()
               if isinstance(s.get('research_result'), dict) and 'result_id' in s['research_result']}
    exhibits = {s['display_item']['id']: (sid, s['display_item']) for sid, s in catalog.items()
                if isinstance(s.get('display_item'), dict) and 'id' in s['display_item']}
    for uid in value['units'] if unit_ids is None else unit_ids:
        row = _active(value, uid) if unit_ids is not None else value['units'][uid]
        a = row.get('annotation')
        if not a or row['tombstone'] is not None:
            continue
        pid, _ = _placement(value, uid)
        binding = (bindings or {}).get(pid, (bindings or {}).get(uid))
        require(_annotation_current(value, row, binding), 'annotation references a stale unit/context version')
        require(pid in paragraphs, 'annotation paragraph is not in adopted blueprint')
        if 'paragraph_ref' in a:
            require(a['paragraph_ref']['blueprint_sha256'] == blueprint['sha256'],
                    'annotation blueprint version differs')
        for ref in a.get('requirements_refs', []):
            require(ref['requirements_sha256'] == requirements.get('sha256') and
                    ref['requirement_id'] in req_ids and
                    ref['requirement_id'] in paragraphs[pid].get('requirement_ids', []),
                    'annotation references an unknown or unassigned requirement/version')
        require(set(a.get('argument_node_ids', [])) <= nodes, 'unknown argument node reference')
        if 'claim_ids' in a:
            require(set(a['claim_ids']) <= set(row['claim_ids']) | nodes,
                    'element references an unbound claim')
        for ref in a['source_refs']:
            sid = ref if isinstance(ref, str) else ref['source_id']
            require(sid in catalog and (not binding or sid in binding['sources']),
                    'annotation references an unbound source')
            if isinstance(ref, dict):
                source = catalog[sid]
                require(ref.get('source_sha256', source['sha256']) == source['sha256'],
                        'annotation source version differs')
                if {'start', 'end', 'quote'} & set(ref):
                    start, end = ref.get('start'), ref.get('end')
                    require(type(start) is int and type(end) is int and 0 <= start < end <= len(source['text'])
                            and ref.get('quote') == source['text'][start:end], 'annotation source quote differs')
        estimate = a.get('estimate')
        if estimate:
            require(estimate['result_id'] in results, 'estimate references unknown saved result')
            sid, result = results[estimate['result_id']]
            require(not binding or sid in binding['sources'], 'estimate result source is not bound to paragraph')
            targets = [result.get('definitions', {}).get(k) for k in ('population', 'estimand', 'sample')]
            require(estimate['target'] in targets, 'estimate target differs from saved result')
            matches = {key: stat for key, stat in result.get('statistics', {}).items()
                       if stat.get('unit') == estimate['unit'] and
                       ('statistic_id' not in estimate or key == estimate['statistic_id']) and
                       ('value' not in estimate or estimate['value'] == stat.get('value'))}
            require(len(matches) == 1, 'estimate unit, value or statistic absent or ambiguous in saved result')
        if a.get('result_ref'):
            require(a['result_ref'] in results, 'display references unknown saved result')
            require(not binding or results[a['result_ref']][0] in binding['sources'],
                    'display result source is not bound to paragraph')
        if a.get('exhibit_ref'):
            require(a['exhibit_ref'] in exhibits, 'display references unknown adopted exhibit')
            sid, exhibit = exhibits[a['exhibit_ref']]
            require(not binding or sid in binding['sources'], 'display source is not bound to paragraph')
            if a.get('result_ref'):
                require(a['result_ref'] in exhibit['result_ids'], 'display and saved result differ')
        checked.append(uid)
    return checked


def _core_parts(value, pid, graph, spec, binding):
    ids = _ordered(value, pid)
    rows = value['units']
    keep, reasons, diagnostics = set(), {}, []
    def retain(uid, reason):
        keep.add(uid)
        reasons.setdefault(uid, []).append(reason)
    def finding(code, uid, reason, **details):
        diagnostics.append({'code': code, 'unit_id': uid, 'reason': reason, **details})
    vocab = _vocabulary(value.get('vocabulary', {}))
    current_ids, declared_core, supporting = set(), [], []
    for uid in ids:
        row = rows[uid]
        a = row.get('annotation')
        if not _annotation_current(value, row, binding):
            retain(uid, 'classification absent or stale')
            finding('stale-annotation' if a else 'unclassified-unit', uid, 'Classification requires review.')
            continue
        current_ids.add(uid)
        if a['label_status'] != 'adopted':
            retain(uid, 'classification not adopted')
        if a['importance'] == 'core':
            declared_core.append(uid)
            retain(uid, 'declared core')
        else:
            supporting.append(uid)
        if a.get('necessity'):
            retain(uid, 'indispensable condition: ' + ', '.join(a['necessity']))
        if row['kind'] == 'sentence':
            if set(a['roles']) & {'assumption', 'identification', 'definition', 'estimate', 'evidence'}:
                retain(uid, 'assumption, identification, definition, estimate or evidence')
            if len(a['roles']) >= 3:
                finding('multiple-roles', uid, 'Consider separating functions without losing their conditions.',
                        roles=a['roles'])
            unknown = [word for word in a['techniques'] if word not in vocab['technique']]
            if unknown:
                finding('unknown-technique', uid, 'Technique is open vocabulary; review or register its definition.',
                        techniques=unknown)
        if row['kind'] != 'sentence' and (a.get('result_ref') or a.get('exhibit_ref')):
            retain(uid, 'saved result display')
        intent = row.get('intent') or {}
        intent = intent.get('intent', intent)
        if any(intent.get(key) for key in ('conditions', 'scope', 'identification', 'certainty')):
            retain(uid, 'intent records a scientific condition, scope, identification or certainty')
    # Preserve unique proposition/source coverage and graph prerequisite nodes.
    mandatory = set((spec or {}).get('completion', {}).get('mandatory_claims', []))
    needed_nodes = {node['node_id'] for node in (graph or {}).get('nodes', [])
                    if pid in node.get('paragraph_ids', [])}
    graph_rows = {node['node_id']: node for node in (graph or {}).get('nodes', [])}
    pending = list(needed_nodes)
    while pending:
        target = pending.pop()
        node = graph_rows.get(target, {})
        predecessors = set(node.get('child_ids', [])) | {d['from'] for d in (graph or {}).get('dependencies', [])
            if d['to'] == target and d.get('effect') != 'reference' and
            d['relation'].strip().casefold() not in {'related', 'alternative', 'alternative_under'}}
        pending.extend(predecessors - needed_nodes)
        needed_nodes.update(predecessors)
    needed_sources = set()
    for nid in needed_nodes:
        node = graph_rows.get(nid, {})
        references = node.get('source_refs', []) + node.get('causal_basis', []) + [
            q['source_ref'] for q in node.get('quantities', [])]
        needed_sources.update(ref['source_id'] for ref in references)
    needed_sources.update(r.get('source_id') for r in (spec or {}).get('required_content', []))
    for uid in ids:
        row, a = rows[uid], rows[uid].get('annotation') or {}
        if set(row['claim_ids'] + a.get('claim_ids', [])) & mandatory or (
                set(a.get('argument_node_ids', []) + a.get('claim_ids', [])) & needed_nodes):
            retain(uid, 'mandatory proposition or argument prerequisite')
        if (set(_source_ids(row['source_refs'])) | set(_source_ids(a.get('source_refs', [])))) & needed_sources:
            retain(uid, 'adopted evidence reference')
    for requirement in sorted(mandatory):
        if not any(requirement in rows[uid]['claim_ids'] +
                   rows[uid].get('annotation', {}).get('claim_ids', []) for uid in ids):
            finding('missing-prerequisite', None, 'Mandatory proposition is not mapped to a unit.',
                    claim_id=requirement)
    # A reading view must not remove the last trace of a claim or a source,
    # even if the reviewer labelled it supporting and no graph was supplied.
    def unit_refs(uid):
        row = rows[uid]
        a = row.get('annotation', {})
        return ({('claim', x) for x in row['claim_ids'] + a.get('claim_ids', [])} |
                {('source-reference', digest(ref)) for ref in row['source_refs'] + a.get('source_refs', [])} |
                {('requirement', ref['requirement_id']) for ref in a.get('requirements_refs', [])})
    referenced = set().union(*(unit_refs(uid) for uid in ids))
    covered = set().union(*(unit_refs(uid) for uid in keep))
    for uid in ids:
        extra = unit_refs(uid) & (referenced - covered)
        if uid not in keep and extra:
            retain(uid, 'retains unique claim/source/requirement coverage')
            covered.update(extra)
    # A core's dependencies and any parent structure must survive compression.
    parents = _parents(value)
    pending = [uid for uid in ids if uid in keep]
    while pending:
        uid = pending.pop()
        row = rows[uid]
        intent = row.get('intent') or {}
        intent = intent.get('intent', intent)
        refs = set((row.get('annotation') or {}).get('depends_on', [])) | set(intent.get('depends_on', []))
        if parents.get(uid) in rows:
            refs.add(parents[uid])
        if row['kind'] != 'sentence':
            refs.update(value['order'].get(uid, []))
        for dep in sorted(refs):
            if dep not in rows or rows[dep]['tombstone'] is not None:
                finding('missing-prerequisite', uid, 'Required dependent unit is absent.', dependency=dep)
            elif dep in ids and dep not in keep:
                retain(dep, 'needed by retained unit ' + uid)
                pending.append(dep)
            elif dep not in ids:
                finding('external-prerequisite', uid, 'Retain referenced unit in its own paragraph.', dependency=dep)
    if current_ids and not declared_core:
        finding('no-core', None, 'No unit is classified as core; check the paragraph claim.')
    if len(supporting) > len(declared_core):
        finding('supporting-heavy', None, 'Review reader burden and necessity; ratio is not a pass/fail rule.',
                core_count=len(declared_core), supporting_count=len(supporting))
    for uid in supporting:
        finding('supporting-necessity', uid, '; '.join(reasons.get(uid, ['Consider necessity to the reader.'])),
                retained=uid in keep)
    return ids, keep, reasons, diagnostics, len(declared_core), len(supporting)


def core_view(state, paragraph_id, graph=None, spec=None, revision=None, *, binding=None):
    """A conservative reading projection, never an edit or necessity verdict."""
    value = current(state, revision)
    require(paragraph_id in value['paragraph_ids'], 'core view paragraph absent')
    ids, keep, reasons, diagnostics, core_count, supporting_count = _core_parts(
        value, paragraph_id, graph, spec, binding)
    def render(parent):
        return ''.join(value['units'][uid]['text'] + render(uid) + value['units'][uid]['separator']
                       for uid in value['order'].get(parent, []) if uid in keep)
    return {'text': render(paragraph_id), 'retained_unit_ids': [uid for uid in ids if uid in keep],
            'omitted_unit_ids': [uid for uid in ids if uid not in keep], 'retention_reasons': reasons,
            'diagnostics': diagnostics, 'core_count': core_count, 'supporting_count': supporting_count,
            'interpretation': 'reader-burden-candidate; scientific necessity requires owner judgment'}


def function_diagnostics(state, paragraph_id, graph=None, spec=None, revision=None, *, binding=None):
    """Classifications, dependency and reader-burden candidates, no automatic rewriting."""
    return core_view(state, paragraph_id, graph, spec, revision, binding=binding)['diagnostics']
