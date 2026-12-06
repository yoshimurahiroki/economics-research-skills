#!/usr/bin/env python3
"""Lossless manuscript differences and a deterministic match of units between versions."""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from difflib import Match, SequenceMatcher
from functools import lru_cache
import json
from pathlib import Path
import re
import sys

import slop

FORMAT_VERSION = '1.0'
LINE = re.compile(r'[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$')
CONDITION = re.compile(r'識別|仮定|場合に限|条件|対象に限|平行トレンド|除外制約|限界|'
                       r'\b(?:assum(?:e[sd]?|ing|ptions?)|only if|conditional|parallel trends|compliers|'
                       r'exclusion restriction|provided that|limitation)\b', re.I)


def location(view, start, end):
    """Raw character positions are authoritative, including BOM and CRLF."""
    result = view.location(*view.normalized_span(start, end))
    result.update(raw_start=start, raw_end=end)
    return result


@lru_cache(maxsize=4096)
def _cached_words(text):
    return frozenset(slop.content_words(text))


def words(text):
    return _cached_words(text) if len(text) <= 2048 else frozenset(slop.content_words(text))


class ExactMatcher(SequenceMatcher):
    """Index long repeated ranges without changing reference tie-breaking.

    The suffix automaton stores each substring's earliest end in the new
    sequence. The longest common contiguous match is selected by length,
    then earliest old start, then earliest new start, as in SequenceMatcher
    with no junk and autojunk disabled. Its normal block recursion is reused.
    """
    def find_longest_match(self, alo=0, ahi=None, blo=0, bhi=None):
        ahi = len(self.a) if ahi is None else ahi
        bhi = len(self.b) if bhi is None else bhi
        if (ahi-alo)*(bhi-blo) <= 1_000_000 or min(ahi-alo, bhi-blo) < 64:
            return super().find_longest_match(alo, ahi, blo, bhi)
        transitions, links, lengths, ends = [{}], [-1], [0], [bhi]
        last = 0
        for j in range(blo, bhi):
            token = self.b[j]
            node = len(links)
            transitions.append({})
            links.append(0)
            lengths.append(lengths[last]+1)
            ends.append(j)
            parent = last
            while parent >= 0 and token not in transitions[parent]:
                transitions[parent][token] = node
                parent = links[parent]
            if parent >= 0:
                q = transitions[parent][token]
                if lengths[parent]+1 == lengths[q]:
                    links[node] = q
                else:
                    clone = len(links)
                    transitions.append(transitions[q].copy())
                    links.append(links[q])
                    lengths.append(lengths[parent]+1)
                    ends.append(bhi)
                    while parent >= 0 and transitions[parent].get(token) == q:
                        transitions[parent][token] = clone
                        parent = links[parent]
                    links[q] = links[node] = clone
            last = node
        for q in sorted(range(1, len(links)), key=lengths.__getitem__, reverse=True):
            parent = links[q]
            ends[parent] = min(ends[parent], ends[q])
        q, size = 0, 0
        best = Match(alo, blo, 0)
        for i in range(alo, ahi):
            token = self.a[i]
            while q and token not in transitions[q]:
                q = links[q]
                size = lengths[q]
            if token in transitions[q]:
                q = transitions[q][token]
                size += 1
                match = Match(i-size+1, ends[q]-size+1, size)
                if (-match.size, match.a, match.b) < (-best.size, best.a, best.b):
                    best = match
            else:
                q, size = 0, 0
        return best


def full_hunks(old_view, new_view, *, indexed=True):
    """All non-equal line opcodes, with complete character opcodes in each hunk."""
    left, right = old_view.raw, new_view.raw
    a, b = ([m.group() for m in LINE.finditer(text)] for text in (left, right))
    offsets = []
    for lines in (a, b):
        starts = [0]
        for line in lines:
            starts.append(starts[-1] + len(line))
        offsets.append(starts)
    hunks = []
    if left == right:
        return hunks
    block_ends = [[row['raw_end'] for row in view.blocks] for view in (old_view, new_view)]
    def hunk_place(view, side, start, end, first, last):
        blocks = []
        for index in range(bisect_right(block_ends[side], start), len(view.blocks)):
            block = view.blocks[index]
            if block['raw_start'] >= end:
                break
            blocks.append({key: block[key] for key in ('kind', 'section', 'line', 'end_line', 'raw_start', 'raw_end')})
        return {**location(view, start, end), 'line_range': [first+1,last+1],
                'blocks': blocks, 'text': view.raw[start:end]}
    matcher = ExactMatcher if indexed else SequenceMatcher
    for op, i, j, k, l in matcher(None, a, b, autojunk=False).get_opcodes():
        if op == 'equal':
            continue
        x, y = offsets[0][i], offsets[0][j]
        u, v = offsets[1][k], offsets[1][l]
        old, new = left[x:y], right[u:v]
        chars = [{'op': action, 'old_start': x + p, 'old_end': x + q,
                  'new_start': u + r, 'new_end': u + s, 'old': old[p:q], 'new': new[r:s]}
                 for action, p, q, r, s in matcher(None, old, new, autojunk=False).get_opcodes()]
        hunks.append({'id': f'h{len(hunks)+1}', 'op': op,
                      'old': hunk_place(old_view, 0, x, y, i, j),
                      'new': hunk_place(new_view, 1, u, v, k, l),
                      'characters': chars, 'added_words': sorted(words(new) - words(old)),
                      'removed_words': sorted(words(old) - words(new))})
    return hunks


def unified_patch(hunks):
    """Zero-context unified patch with explicit missing-final-newline markers."""
    parts = ['--- old\n', '+++ new\n']
    def range_text(place):
        start, end = place['line_range']
        count = end - start
        return str(start) if count == 1 else f'{start if count else start-1},{count}'
    for hunk in hunks:
        parts.append(f"@@ -{range_text(hunk['old'])} +{range_text(hunk['new'])} @@\n")
        for side, prefix in (('old', '-'), ('new', '+')):
            for match in LINE.finditer(hunk[side]['text']):
                line = match.group()
                parts.append(prefix + line)
                if not line.endswith(('\n', '\r')):
                    parts.append('\n\\ No newline at end of file\n')
    return ''.join(parts) if hunks else ''


def apply_hunks(original, hunks, *, reverse=False):
    """Apply the serialized patch, validating every replaced original range."""
    source, target = ('new', 'old') if reverse else ('old', 'new')
    chunks, cursor = [], 0
    for hunk in hunks:
        before, after = hunk[source], hunk[target]
        start, end = before['raw_start'], before['raw_end']
        if not cursor <= start <= end <= len(original) or original[start:end] != before['text']:
            raise ValueError('patch range does not match input')
        chunks.extend((original[cursor:start], after['text']))
        cursor = end
    return ''.join(chunks) + original[cursor:]


def heading_level(block, view):
    raw = view.raw[block['raw_start']:block['raw_end']].lstrip()
    if match := re.match(r'(#{1,6})\s', raw):
        return len(match[1])
    if match := re.match(r'\\(chapter|section|subsection|subsubsection|paragraph|frametitle)\b', raw):
        return ['chapter', 'section', 'subsection', 'subsubsection', 'paragraph', 'frametitle'].index(match[1])+1
    rest = view.raw[block['raw_end']:]
    return 1 if rest.lstrip().startswith('=') else 2


def document_units(view, registered=()):
    """Project displayed sentences and headings to source locations.

    Registered unit/paragraph/claim/section IDs with verified raw spans replace
    unregistered overlapping units. Claim markers refer to the preceding sentence.
    """
    units = []
    for block in view.blocks:
        if block['kind'] not in ('body', 'list', 'heading'):
            continue
        text = block['display']
        spans = [(0, len(text.rstrip()), text.strip(), False)] if block['kind'] == 'heading' else slop.sentence_spans(text)
        for start, end, sentence, _ in spans:
            if not sentence:
                continue
            a, b = view.original_span(block['display_start']+start, block['display_start']+end)
            units.append(dict(location(view, a, b), text=sentence,
                              kind='heading' if block['kind']=='heading' else 'sentence',
                              level=heading_level(block, view) if block['kind']=='heading' else None,
                              ids=[], role=None))
    from claim_record import MULTI_MARKER
    ends = [unit['raw_end'] for unit in units]
    for marker in MULTI_MARKER.finditer(view.raw):
        pos = bisect_right(ends, marker.start())-1
        if pos >= 0 and units[pos]['kind']=='sentence':
            if not view.raw[ends[pos]:marker.start()].strip():
                units[pos]['ids'].extend(key.strip() for key in marker[1].split(',') if key.strip())
    explicit = []
    for row in registered:
        stable_id = next((row[key] for key in ('unit_id', 'sentence_id', 'id', 'claim_id',
                                               'paragraph_id', 'section_id') if row.get(key)), None)
        identifiers = list(dict.fromkeys(([stable_id] if stable_id else []) + list(row.get('ids', ()))))
        span = row.get('source_span', row)
        start, end = span.get('raw_start', span.get('start')), span.get('raw_end', span.get('end'))
        if not identifiers or not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= len(view.raw):
            raise ValueError('registered revision unit requires an ID and a valid raw span')
        raw = view.raw[start:end]
        if 'text' in row and row['text'] != raw:
            raise ValueError('registered revision unit text differs from raw span')
        explicit.append(dict(location(view, start, end), text=raw, ids=identifiers,
                             kind=row.get('kind', 'sentence'), level=row.get('level'),
                             role=row.get('role'), generation=row.get('generation'),
                             predecessors=row.get('replaces', []),
                             claim_ids=row.get('claim_ids', []), paragraph_id=row.get('paragraph_id')))
    explicit.sort(key=lambda r: r['raw_start'])
    if any(a['raw_end'] > b['raw_start'] for a, b in zip(explicit, explicit[1:])):
        raise ValueError('registered revision units overlap')
    explicit_ends = [row['raw_end'] for row in explicit]
    def overlaps(unit):
        index = bisect_right(explicit_ends, unit['raw_start'])
        return index < len(explicit) and explicit[index]['raw_start'] < unit['raw_end']
    units = [unit for unit in units if not overlaps(unit)]
    units.extend(explicit)
    units.sort(key=lambda row: row['raw_start'])
    for i, unit in enumerate(units):
        unit['index'] = i
        unit['ids'] = sorted(set(unit['ids']))
    return units


def normalized(text):
    return ' '.join(text.split())


def similarity(a, b):
    a, b = normalized(a), normalized(b)
    if a == b:
        return 1.0
    return max(slop.content_overlap(words(a), words(b)),
               SequenceMatcher(None, a, b, autojunk=False).ratio())


def correspond_units(old, new, *, indexed=True):
    """IDs first; no ID is guessed for a registered but unmatched unit.

    Section and text indexes accelerate exact matching. Word/character similarity
    supplies tentative correspondences only; no result asserts semantic identity.
    """
    remaining = [set(range(len(old))), set(range(len(new)))]
    pairs = []

    def add(a, b, basis, score):
        a, b = sorted(a), sorted(b)
        remaining[0].difference_update(a)
        remaining[1].difference_update(b)
        relation = ('added' if not a else 'removed' if not b else
                    'split' if len(b)>1 and len(a)==1 else 'merged' if len(a)>1 and len(b)==1 else
                    'grouped' if len(a)>1 or len(b)>1 else 'one_to_one')
        pairs.append(dict(old_indices=a, new_indices=b, relation=relation,
                          basis=basis, confidence=round(score, 6)))

    # Connected components of common stable IDs also represent split and merge.
    by_id = defaultdict(lambda: [set(), set()])
    for side, records in enumerate((old, new)):
        for i, row in enumerate(records):
            for key in row['ids'] + (row.get('predecessors', []) if side == 1 else []):
                by_id[key][side].add(i)
    # A bipartite index lets a stable ID or explicit predecessor join only
    # the relevant units, even for a long registered appendix.
    linked = [defaultdict(set), defaultdict(set)]
    for a, b in by_id.values():
        if a and b:
            for i in a:
                linked[0][i].update(b)
            for j in b:
                linked[1][j].update(a)
    for i in sorted(linked[0]):
        if i not in remaining[0]:
            continue
        members = [set(), set()]
        pending = [(0, i)]
        while pending:
            side, index = pending.pop()
            if index in members[side]:
                continue
            members[side].add(index)
            pending.extend((1-side, j) for j in linked[side][index])
        add(*members, 'stable_id', 1.0)
    eligible = lambda side, i: not (old if side==0 else new)[i]['ids']
    section_index, text_index = defaultdict(list), defaultdict(list)
    for j, row in enumerate(new):
        key = (row['kind'], normalized(row['text']))
        section_index[(*key, row['section'])].append(j)
        text_index[key].append(j)
    for i in sorted(remaining[0]):
        if not eligible(0, i):
            continue
        row = old[i]
        key = (row['kind'], normalized(row['text']))
        if indexed:
            def nearest(pool):
                pos = bisect_left(pool, i)
                left, right = pos-1, pos
                while left >= 0 or right < len(pool):
                    if right == len(pool) or left >= 0 and i-pool[left] <= pool[right]-i:
                        j = pool[left]
                        left -= 1
                    else:
                        j = pool[right]
                        right += 1
                    if j in remaining[1] and eligible(1, j):
                        return j
                return None
            j = nearest(section_index[(*key, row['section'])])
            if j is None:
                j = nearest(text_index[key])
        else:
            choices = [j for j in sorted(remaining[1]) if eligible(1, j)
                       and (new[j]['kind'], normalized(new[j]['text'])) == key]
            j = min(choices, key=lambda j: (new[j]['section'] != row['section'], abs(i-j), j)) if choices else None
        if j is not None:
            add([i], [j], 'exact_display', 1.0)
    # Bounded contiguous groups permit segmentation changes without consuming an
    # already exact or registered match. Match high-confidence groups before fuzzy pairs.
    for flip in (False, True):
        single, many = (new, old) if flip else (old, new)
        s, m = (1, 0) if flip else (0, 1)
        for i in sorted(remaining[s]):
            if i not in remaining[s] or not eligible(s, i) or single[i]['kind'] != 'sentence':
                continue
            best = None
            for j in sorted(remaining[m]):
                if not eligible(m, j) or many[j]['kind'] != 'sentence':
                    continue
                for size in (2, 3):
                    group = list(range(j, j+size))
                    if not all(k in remaining[m] and eligible(m, k) and many[k]['kind']=='sentence'
                               and many[k]['section']==many[j]['section'] for k in group):
                        break
                    text = ' '.join(many[k]['text'] for k in group)
                    score = similarity(single[i]['text'], text)
                    individual = max(similarity(single[i]['text'], many[k]['text']) for k in group)
                    rank = (score, many[j]['section']==single[i]['section'], -abs(j-i), -j)
                    if score >= .78 and score >= individual+.08 and (best is None or rank > best[0]):
                        best = (rank, group)
            if best:
                add(best[1] if flip else [i], [i] if flip else best[1], 'combined_display', best[0][0])
    # Greedy matching uses lexical overlap, same section and nearby exact matches
    # as tie-breakers, including moved headings and moved rewritten sentences.
    proposals = []
    anchor_pairs = {(p['old_indices'][0], p['new_indices'][0]) for p in pairs
                    if len(p['old_indices']) == len(p['new_indices']) == 1}
    for i in sorted(remaining[0]):
        if not eligible(0, i):
            continue
        for j in sorted(remaining[1]):
            if not eligible(1, j) or old[i]['kind'] != new[j]['kind']:
                continue
            score = similarity(old[i]['text'], new[j]['text'])
            if score >= .65:
                neighbor = sum((x, y) in anchor_pairs for x in (i-1, i+1) for y in (j-1, j+1))
                proposals.append((score, old[i]['section']==new[j]['section'], neighbor, -abs(i-j), -i, -j))
    for score, _, _, _, i, j in sorted(proposals, reverse=True):
        i, j = -i, -j
        if i in remaining[0] and j in remaining[1]:
            add([i], [j], 'display_similarity', score)
    # If a single local replacement has weaker lexical overlap, preserve it
    # as an explicitly low-confidence pairing instead of silently equating it.
    for i in sorted(remaining[0]):
        if not eligible(0, i):
            continue
        alternatives = [j for j in remaining[1] if eligible(1, j)
                        and old[i]['kind'] == new[j]['kind'] and old[i]['section'] == new[j]['section']]
        if len(alternatives) == 1:
            j = alternatives[0]
            reverse = [k for k in remaining[0] if eligible(0, k)
                       and old[k]['kind'] == new[j]['kind'] and old[k]['section'] == new[j]['section']]
            score = similarity(old[i]['text'], new[j]['text'])
            if len(reverse) == 1 and score >= .35:
                add([i], [j], 'local_replacement', score)
    for side in (0, 1):
        for i in sorted(remaining[side]):
            add([i] if side==0 else [], [i] if side==1 else [], 'unmatched', 0.0)
    # Crossing correspondences mark reordering, rather than merely different line numbers.
    matched = [p for p in pairs if p['old_indices'] and p['new_indices']]
    ordered = sorted(matched, key=lambda p:p['old_indices'][0])
    maximum = -1
    prefix = []
    for p in ordered:
        prefix.append(maximum)
        maximum = max(maximum, p['new_indices'][-1])
    minimum = len(new)
    for i in range(len(ordered)-1, -1, -1):
        p = ordered[i]
        a, b = p['old_indices'], p['new_indices']
        p['moved'] = prefix[i] > b[0] or minimum < b[-1] or old[a[0]]['section'] != new[b[0]]['section']
        if p['moved'] and p['relation']=='one_to_one':
            p['relation'] = 'moved'
        minimum = min(minimum, b[0])
    for p in pairs:
        p.setdefault('moved', False)
    return sorted(pairs, key=lambda p:(p['old_indices'] or [len(old)], p['new_indices']))


def structure(view, units):
    headings = [dict(row) for row in units if row['kind']=='heading']
    parents = []
    for heading in headings:
        level = heading['level'] or 1
        while parents and parents[-1]['level'] >= level:
            parents.pop()
        heading['parent_index'] = parents[-1]['index'] if parents else None
        parents.append(dict(heading, level=level))
    return {'paragraphs': sum(block['kind']=='body' for block in view.blocks),
            'list_items': sum(block['kind']=='list' and bool(slop.local_checks_module()._LIST.match(
                view.source[block['start']:block['end']])) for block in view.blocks),
            'sentences': sum(row['kind']=='sentence' for row in units),
            'headings': headings}


def candidate(kind, subkind, basis, old=None, new=None, severity='review', **details):
    return dict(kind=kind, subkind=subkind, basis=basis, old=old, new=new, severity=severity, **details)


def intersects(place, hunk):
    if not place or 'raw_start' not in place:
        return False
    a, b, x, y = place['raw_start'], place['raw_end'], hunk['raw_start'], hunk['raw_end']
    return max(a, x) < min(b, y) or x==y and a <= x <= b or a==b and x <= a <= y


def compare_revisions(original, revised, *, old_path='draft.md', new_path='draft.md',
                      old_units=(), new_units=(), required_ids=(), summary=False,
                      contract=None, genre=None, profile=None, intended_conversion=False,
                      indexed=True, **artifact_options):
    """Compare UTF-8 strings or bytes. JSON hunks contain private original text."""
    views = [slop.source_view(data, path, genre=genre) for data, path in
             ((original, old_path), (revised, new_path))]
    old_view, new_view = views
    old, new = (document_units(view, units) for view, units in zip(views, (old_units, new_units)))
    hunks = full_hunks(*views, indexed=indexed)
    pairs = correspond_units(old, new, indexed=indexed)
    candidates = []
    for pair in pairs:
        a, b = [[records[i] for i in pair[key]] for records, key in
                ((old, 'old_indices'), (new, 'new_indices'))]
        pair.update(old=a, new=b)
        if a and not b:
            row = a[0]
            required = bool(set(row['ids'] + row.get('claim_ids', [])) & set(required_ids))
            subkind = ('required_claim_removed' if required else 'heading_removed' if row['kind']=='heading'
                       else 'condition_removed' if CONDITION.search(row['text']) or row['role']=='condition'
                       else 'sentence_removed')
            candidates.append(candidate('structure', subkind, 'unmatched_unit', old=row,
                                        severity='review' if required or not summary else 'info',
                                        intended_summary=bool(summary and not required)))
        if b and not a and b[0]['kind']=='heading':
            candidates.append(candidate('structure', 'heading_added', 'unmatched_heading', new=b[0]))
        if a and b:
            old_claims = {key for row in a for key in row['ids'] + row.get('claim_ids', [])}
            new_claims = {key for row in b for key in row['ids'] + row.get('claim_ids', []) + row.get('predecessors', [])}
            lost_required = sorted((old_claims - new_claims) & set(required_ids))
            if lost_required:
                candidates.append(candidate('structure', 'required_claim_removed', 'registered_id_missing', a[0], b[0],
                                            missing_ids=lost_required))
            if pair['basis']=='local_replacement':
                candidates.append(candidate('structure', 'low_confidence_correspondence', 'local_replacement', a[0], b[0],
                                            confidence=pair['confidence']))
            left, right = ' '.join(row['text'] for row in a), ' '.join(row['text'] for row in b)
            if left != right:
                pair.update(added_words=sorted(words(right)-words(left)), removed_words=sorted(words(left)-words(right)))
                if CONDITION.search(left) and not CONDITION.search(right):
                    candidates.append(candidate('structure', 'condition_changed', 'condition_marker_removed', a[0], b[0]))
            if a[0]['kind']=='heading' and a[0]['level'] != b[0]['level']:
                candidates.append(candidate('structure', 'heading_level', 'heading_level_changed', a[0], b[0]))
    structures = [structure(view, units) for view, units in zip(views, (old, new))]
    structure_delta = {key: structures[1][key]-structures[0][key] for key in ('paragraphs','list_items','sentences')}
    structure_delta['headings'] = len(structures[1]['headings'])-len(structures[0]['headings'])
    from research_artifacts import compare_revision_artifacts
    artifacts = compare_revision_artifacts(old_view.raw, new_view.raw, contract=contract,
                                           old_view=old_view, new_view=new_view, **artifact_options)
    candidates.extend(artifacts['candidates'])
    report = {'format_version': FORMAT_VERSION, 'execution_status': 'ok',
              'visibility': 'private', 'inputs': {'old': old_view.raw_sha256, 'new': new_view.raw_sha256},
              'hunks': hunks, 'unified_diff': unified_patch(hunks), 'correspondence': pairs,
              'section_correspondence': [pair for pair in pairs if any(
                  row['kind']=='heading' for row in pair['old']+pair['new'])],
              'structure': dict(zip(('old','new'), structures)), 'structure_delta': structure_delta,
              'artifacts': artifacts}
    if genre is not None and profile is not None:
        from regulated_prose import compare_revision_metrics
        metrics = compare_revision_metrics(old_view.raw, new_view.raw, genre=genre, profile=profile,
                                           old_path=old_path, new_path=new_path, old_view=old_view,
                                           new_view=new_view, intended_conversion=intended_conversion)
        report['metrics'] = metrics
        candidates.extend(metrics['candidates'])
    for i, row in enumerate(candidates, 1):
        row['id'] = f'c{i}'
        row['hunk_ids'] = [h['id'] for h in hunks if any(intersects(row.get(side), h[side]) for side in ('old','new'))]
        row['range_refs'] = [[side, place['raw_start'], place['raw_end']] for side in ('old','new')
                             if (place := row.get(side)) and 'raw_start' in place]
    counts = Counter(row['severity'] for row in candidates)
    kinds = Counter(row['kind'] for row in candidates)
    report.update(candidates=candidates, counts=dict(sorted(counts.items())), kind_counts=dict(sorted(kinds.items())),
                  candidate_count=len(candidates),
                  status='no_change' if not hunks else 'changed' if candidates else 'changed_no_candidate')
    return report


def format_report(report):
    """Human-readable full patch, with contact locations masked in display."""
    from local_checks import merge_intervals
    masked = {side: merge_intervals((span['raw_start'], span['raw_end']) for span in spans)
              for side, spans in report['artifacts']['protected']['masked_ranges'].items()}

    def mask(text, start, side):
        for left, right in reversed(masked[side]):
            a, b = max(0, left-start), min(len(text), right-start)
            if a < b:
                text = text[:a] + '[masked]' + text[b:]
        return text

    def section_name(place, side):
        section = place['section']
        for heading in report['structure'][side]['headings']:
            if any(left < heading['raw_end'] and right > heading['raw_start'] for left, right in masked[side]):
                if heading['section'] and (section == heading['section'] or section.startswith(heading['section']+' / ')):
                    return '[masked]'
        return section

    lines = [f"status: {report['status']}", f"candidates: {report['candidate_count']}"]
    for hunk in report['hunks']:
        lines.append(f"@@ {hunk['id']} {hunk['op']} {hunk['old']['line_range']} -> {hunk['new']['line_range']} @@")
        for side in ('old', 'new'):
            place = hunk[side]
            text = mask(place['text'], place['raw_start'], side)
            lines.append(f"{side} [{section_name(place, side)}; {place['block_kind']}] {text!r}")
            if len(place['blocks']) > 1:
                lines.extend(f"  {block['line']}–{block['end_line']} [{section_name(block, side)}; {block['kind']}]"
                             for block in place['blocks'])
        for char in hunk['characters']:
            if char['op'] != 'equal':
                before = mask(char['old'], char['old_start'], 'old')
                after = mask(char['new'], char['new_start'], 'new')
                lines.append(f"  {char['op']} {before!r} -> {after!r}")
        if not any(left < hunk[side]['raw_end'] and right > hunk[side]['raw_start']
                   for side in ('old', 'new') for left, right in masked[side]):
            lines.append(f"  words -{hunk['removed_words']} +{hunk['added_words']}")
    for row in report['candidates']:
        lines.append(f"{row['id']} {row['severity']} {row['kind']}/{row['subkind']} {row['hunk_ids']} ({row['basis']})")
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old', type=Path)
    parser.add_argument('new', type=Path)
    parser.add_argument('--json', action='store_true', help='Private, lossless JSON')
    parser.add_argument('--genre')
    parser.add_argument('--profile')
    parser.add_argument('--contract', type=Path)
    parser.add_argument('--summary', action='store_true')
    parser.add_argument('--fail-on', action='append', choices=('none','review','block','meaning-risk'))
    args = parser.parse_args(argv)
    try:
        data = [path.read_bytes() for path in (args.old, args.new)]
        contract = json.loads(args.contract.read_text(encoding='utf-8')) if args.contract else None
        report = compare_revisions(*data, old_path=args.old, new_path=args.new, contract=contract,
                                   genre=args.genre, profile=args.profile, summary=args.summary)
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        print(json.dumps({'format_version': FORMAT_VERSION, 'execution_status': 'input_error',
                          'error_type': type(exc).__name__}), file=sys.stderr)
        return 2
    except Exception as exc:
        print(json.dumps({'format_version': FORMAT_VERSION, 'execution_status': 'execution_error',
                          'error_type': type(exc).__name__}), file=sys.stderr)
        return 3
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else format_report(report))
    levels = set(args.fail_on or ())
    return int(any(row['severity']=='block' and levels & {'block','review','meaning-risk'} or
                   row['severity']=='review' and ('review' in levels or
                   'meaning-risk' in levels and row['kind'] not in ('style','format','metrics'))
                   for row in report['candidates']))


if __name__ == '__main__':
    raise SystemExit(main())
