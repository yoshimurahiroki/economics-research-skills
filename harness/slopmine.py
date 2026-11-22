#!/usr/bin/env python3
"""Mine recurring constructions with a consistent regulated meaning.

Update uses the saved AI examples and retains adopted rules. Check compiles the
dictionary and enforces the saved ceiling on curated model documents.
"""
import argparse
import glob
import hashlib
import inspect
import json
import os
import pickle
import re
import sys
import tempfile
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from . import slop
else:
    import slop

ROOT = Path(os.environ.get('ERS_SLOP_ROOT') or Path(__file__).resolve().parents[1])
DATA = Path(os.environ.get('ERS_SLOP_DATA') or ROOT)
RULES = ROOT / 'quality/slop_rules.json'
MODELS = ROOT / 'skills/econ-writing/references/models'
STATE = ROOT / 'quality/slop_state.json'
CACHE = ROOT / '.cache/slopmine'
AI_GLOB = 'data/AIslop/*.md'

MIN_DOCUMENT_SHARE = 0.10
MIN_SINGLE_DOCUMENT_SHARE = 0.15
MIN_TOPICS = 3
MAX_GENERATED = 250
ENABLED = {
    'ja': frozenset(('contiguous', 'frame')),
    'en': frozenset(('contiguous', 'sentence-ordered', 'sentence-unordered', 'frame',
                     'clause-opening', 'sentence-opening')),
}


def split_language(text):
    """{lang: text} by paragraph; code fences, math and tables removed."""
    text = re.sub(r'```.*?```|\$\$.*?\$\$|\$[^$\n]+\$|\\\[.*?\\\]', ' ', text, flags=re.S)
    out = defaultdict(list)
    for para in re.split(r'\n\s*\n', text):
        para = '\n'.join(line for line in para.splitlines() if not line.lstrip().startswith('|'))
        if para.strip():
            out[slop.lang_of(para)].append(para)
    return {lang: '\n\n'.join(paras) for lang, paras in out.items()}


def topic_of(path):
    stem = re.sub(r'\s*\(\d+\)$', '', Path(path).stem.lower())
    parts = [p for p in re.split(r'[_\s]+', stem)
             if p not in ('ja', 'en', 'jp', 'bilingual', '20slides', 'slides', '20', 'columns', 'meeting')
             and not p.isdigit()]
    return '_'.join(parts[:2])


def ai_documents():
    """[(id, topic, split, {lang: text})], deduplicated by content."""
    docs, seen = [], set()
    for path in sorted(glob.glob(str(DATA / AI_GLOB))):
        raw = Path(path).read_text(encoding='utf-8', errors='replace')
        digest = hashlib.sha256(raw.encode()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        split = 'heldout' if int(digest[:8], 16) % 3 == 0 else 'train'
        docs.append((digest[:12], topic_of(path), split, split_language(raw)))
    terra = ROOT / 'quality/ai_parallel_corpus.jsonl'
    if terra.exists():
        joined = defaultdict(list)
        for line in terra.read_text(encoding='utf-8').splitlines():
            record = json.loads(line)
            if record.get('output'):
                joined[record.get('brief', {}).get('language') or slop.lang_of(record['output'])].append(record['output'])
        docs.append(('terra', 'terra', 'train', {lang: '\n\n'.join(parts) for lang, parts in joined.items()}))
    return docs


def cached_rows(lang, text, masked, policy):
    fingerprint = hashlib.sha256()
    for value in (slop.protected_spans, slop.token_end, slop.masked_prose, slop.sentences,
                  slop.style_tokens, slop.english_lemma):
        fingerprint.update(inspect.getsource(value).encode())
    fingerprint.update(repr((sorted(slop.EN_FUNCTION), slop.BREAKS.pattern, slop.TOKEN.pattern,
                             policy['allowlist'])).encode())
    digest = hashlib.sha256(text.encode()).hexdigest()
    path = CACHE / f'pos-{fingerprint.hexdigest()[:12]}' / lang / digest[:24]
    if path.exists():
        return pickle.loads(path.read_bytes())
    rows = [(start, end, tuple(slop.style_tokens(lang, masked[start:end])))
            for start, end, _ in slop.sentences(masked)]
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        pickle.dump(rows, stream)
    os.replace(stream.name, path)
    return rows


def propose(lang, documents, kinds):
    topics = defaultdict(set)
    frequencies = Counter()
    forms = defaultdict(set)
    for _, topic, _, _, rows in documents:
        found = set()
        for _, _, tokens in rows:
            for lemma, surface, tag, _, _ in tokens:
                if tag in slop.CONTENT or tag == 'f':
                    forms[lemma].add(surface)
            found.update(key for key, _, _ in slop.style_features(lang, tokens, kinds))
        frequencies.update(found)
        for key in found:
            topics[key].add(topic)
    return {key: rule_for(lang, key, forms) for key in sorted(frequencies)
            if frequencies[key] >= MIN_DOCUMENT_SHARE * len(documents)
            and len(topics[key]) >= MIN_TOPICS}


def word_regex(lang, surfaces):
    words = '|'.join(re.escape(s) for s in sorted(surfaces, key=lambda s: (-len(s), s)))
    word = f'(?:{words})' if len(surfaces) > 1 else words
    return rf'\b{word}\b' if lang == 'en' else word


def rule_for(lang, key, forms):
    kind, *parts = key
    stop = '。．！？.!?' if lang == 'ja' else '.!?。．！？'
    gap = f'[^{stop}]*?'
    sep = r'\s*' if lang == 'ja' else r'\s+'

    def atom(lemma):
        if lemma.startswith('@'):
            return (rf'[^{stop}]{{1,24}}?' if lang == 'ja'
                    else r"\b[A-Za-z]+(?:['’-][A-Za-z]+)*\b")
        return word_regex(lang, forms[lemma] or {lemma})

    if kind == 'contiguous':
        pattern = sep.join(word_regex(lang, {word}) for word in parts)
    elif kind in slop.PAIR_KINDS:
        a, b = map(atom, parts[-2:])
        pattern = a + gap + b
        if kind == 'sentence-unordered':
            pattern = f'(?:{pattern}|{b + gap + a})'
    elif kind == 'frame':
        bound = 120 if lang == 'ja' else 80
        a, b = (sep.join(map(atom, anchor)) for anchor in parts)
        pattern = a + f'[^{stop}]{{1,{bound}}}?' + b
    else:
        pattern = sep.join(map(atom, parts))
    encoded = json.dumps(key, ensure_ascii=False, separators=(',', ':'))
    return {'id': f'gen-{lang}-{hashlib.sha1(encoded.encode()).hexdigest()[:10]}',
            'language': lang, 'kind': 'ai-' + kind, 'action': 'flag',
            'pattern': pattern, 'feature': list(key)}


def as_bits(indices):
    if not indices:
        return 0
    bits = bytearray(max(indices) // 8 + 1)
    for i in indices:
        bits[i // 8] |= 1 << (i % 8)
    return int.from_bytes(bits, 'little')


def rank_rules(hits):
    """Rank candidates by new sentence coverage, with ties broken by rule ID."""
    remaining = [(rid, as_bits(rows)) for rid, rows in sorted(hits.items())]
    covered = 0
    for _ in range(min(MAX_GENERATED, len(remaining))):
        index = max(range(len(remaining)), key=lambda i: (remaining[i][1] & ~covered).bit_count())
        rid, matches = remaining.pop(index)
        if not matches & ~covered:
            break
        covered |= matches
        yield rid


def mine_language(lang, ai, policy, kinds):
    documents = []
    for doc, topic, split, texts in ai:
        if split == 'train' and (source := texts.get(lang)):
            masked = slop.masked_prose(source, policy)
            documents.append((doc, topic, source, masked, cached_rows(lang, source, masked, policy)))
    if not documents:
        return []
    candidates = propose(lang, documents, kinds)
    compiled = slop.compiled_styles(candidates.values())
    index = slop.style_index(compiled)
    semantic_policy = {**policy, 'rules': [rule for rule in policy['rules']
                                          if rule['language'] == lang and 'category' in rule
                                          and 'feature' not in rule]}
    hits, by_document, meanings = (defaultdict(set) for _ in range(3))
    offset = 0
    for doc, topic, source, masked, rows in documents:
        starts = [row[0] for row in rows]
        spans_by_sentence = defaultdict(list)
        for rule, match in slop.prose_matches(source, semantic_policy, 'flag'):
            start, end = slop.match_span(rule, match)
            spans_by_sentence[bisect_right(starts, start) - 1].append((start, end, rule['category']))
        for i, (start, end, tokens) in enumerate(rows):
            if slop.lang_of(masked[start:end]) != lang:
                continue
            for rule, match in slop.style_matches(source, start, lang, tokens,
                                                  compiled, index, kinds):
                rid = rule['id']
                categories = {category for a, b, category in spans_by_sentence[i]
                              if match.start() <= a and b <= match.end()}
                meanings[rid].update(categories or {None})
                hits[rid].add(offset + i)
                by_document[rid].add((doc, topic))
        offset += len(rows)

    eligible = {}
    for key, rule in candidates.items():
        rid = rule['id']
        categories = meanings[rid]
        if len(categories) != 1 or None in categories:
            continue
        document_count = len(by_document[rid])
        topic_count = len({topic for _, topic in by_document[rid]})
        single_word = key[0] == 'contiguous' and len(key) == 2
        min_share = MIN_SINGLE_DOCUMENT_SHARE if single_word else MIN_DOCUMENT_SHARE
        if document_count < min_share * len(documents) or topic_count < MIN_TOPICS:
            continue
        rule['category'] = next(iter(categories))
        rule['note'] = (f'{len(hits[rid])} AI sentences in {document_count}/{len(documents)} AI documents'
                        f' across {topic_count} topics')
        eligible[rid] = hits[rid]
    by_id = {rule['id']: rule for rule in candidates.values()}
    return [by_id[rid] for rid in rank_rules(eligible)]


def models_block(policy):
    paths = sorted(p for p in MODELS.iterdir() if p.suffix in ('.md', '.tex', '.qmd'))
    counted = [rule for rule in policy['rules'] if rule['action'] == 'flag' and 'category' not in rule]
    return sum(slop.count(paths, policy={**policy, 'rules': counted})['by_rule'].values())


def command_update(args):
    policy = json.loads(RULES.read_text(encoding='utf-8'))
    state = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
    ai = ai_documents()
    if not any(doc != 'terra' for doc, *_ in ai):
        sys.exit(f'slopmine: no AI documents found under {DATA / AI_GLOB}')
    hand = [rule for rule in policy['rules'] if not rule['id'].startswith(('gen-', 'lex-'))]
    adopted = {rule['id']: rule for rule in policy['rules'] if rule['id'].startswith('gen-') and 'category' in rule}
    generated = []
    for lang, kinds in ENABLED.items():
        generated.extend(mine_language(lang, ai, policy, kinds))
    if not args.no_apply:
        model_limit = state['models_block'] if 'models_block' in state else models_block(policy)
        adopted = {**{rule['id']: rule for rule in generated}, **adopted}
        policy['rules'] = hand + [adopted[rid] for rid in sorted(adopted)]
        model_hits = models_block(policy)
        if model_hits > model_limit:
            sys.exit(f'slopmine: curated models gained slop hits ({model_hits} > {model_limit})')
        RULES.write_text(json.dumps(policy, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        STATE.write_text(json.dumps({'models_block': model_hits}, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'generated': len(generated)}))


def command_check(args):
    policy = json.loads(RULES.read_text(encoding='utf-8'))
    for rule in policy['rules']:
        re.compile(rule['pattern'])
    stale = [r['id'] for r in policy['rules'] if r['id'].startswith('lex-')]
    if stale or not STATE.exists():
        sys.exit(f"slopmine: {len(stale)} retired lex- rules; state {'present' if STATE.exists() else 'missing'}")
    state = json.loads(STATE.read_text(encoding='utf-8'))
    current = models_block(policy)
    if current > state.get('models_block', current):
        sys.exit(f"slopmine: curated models gained slop hits ({current} > {state['models_block']})")
    print(json.dumps({'rules': len(policy['rules']), 'generated': sum(r['id'].startswith('gen-') for r in policy['rules']),
                      'models_block': current}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    update = sub.add_parser('update')
    update.add_argument('--no-apply', action='store_true', help='mine candidates without writing the policy or state')
    sub.add_parser('check')
    args = parser.parse_args()
    {'update': command_update, 'check': command_check}[args.command](args)


if __name__ == '__main__':
    main()
