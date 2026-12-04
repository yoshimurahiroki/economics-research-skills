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
# Internal helpers (native_baseline, revision_diff, claim_record) import by module name in both modes.
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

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


_FINGERPRINTS = {}


def cached_rows(lang, text, masked, policy):
    key = repr(policy['allowlist'])
    if key not in _FINGERPRINTS:
        fingerprint = hashlib.sha256()
        for value in (slop.protected_spans, slop.token_end, slop.masked_prose, slop.sentences,
                      slop.style_tokens, slop.english_lemma):
            fingerprint.update(inspect.getsource(value).encode())
        fingerprint.update(repr((sorted(slop.EN_FUNCTION), slop.BREAKS.pattern, slop.TOKEN.pattern,
                                 policy['allowlist'])).encode())
        _FINGERPRINTS[key] = fingerprint.hexdigest()[:12]
    # The rows come from the masked text, so its protected spans are part of the key.
    digest = hashlib.sha256(text.encode() + b'\0' + masked.encode()).hexdigest()
    path = CACHE / f'pos-{_FINGERPRINTS[key]}' / lang / digest[:24]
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


# The academic comparison is separate from rule adoption and uses the same
# inspectors as review. Nothing here calls update or rewrites a corpus.
def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _candidate_locations(report):
    result = defaultdict(list)
    for hit in report['candidates']:
        # A span matched by several rules is one finding; its breakdown lists every rule.
        for rule_id in sorted({row['rule_id'] for row in hit.get('breakdown', ())} | {hit['rule_id']}):
            result[rule_id].append([hit['raw_start'], hit['raw_end']])
    return dict(result)


def _comparison_summary(documents):
    result = {}
    observed_rules = {rid for row in documents for key in [row['labels'], *row['detectors'].values()] for rid in key}
    for method in ('regex', 'old', 'new'):
        rule_counts = {rid: Counter() for rid in sorted(observed_rules)}
        mistakes = []
        for row in documents:
            hits = row['detectors'][method]
            for rid, locations in hits.items():
                rule_counts[rid]['candidates'] += len(locations)
            for rid, expected in row['labels'].items():
                locations = hits.get(rid, [])
                present = bool(locations)
                cell = ('tp' if expected else 'fp') if present else ('fn' if expected else 'tn')
                rule_counts[rid][cell] += 1
                if cell in ('fp', 'fn'):
                    mistakes.append(dict(id=row['id'], rule_id=rid, error=cell, locations=locations))
        rule_counts = {rid: dict(counts) for rid, counts in rule_counts.items()}
        for counts in rule_counts.values():
            counts.setdefault('candidates', 0)
            total = sum(counts.get(k, 0) for k in ('tp', 'fp', 'fn', 'tn'))
            if total:
                counts.update({k: counts.get(k, 0) for k in ('tp', 'fp', 'fn', 'tn')})
                counts['labeled_documents'] = total
                counts['precision'] = _ratio(counts['tp'], counts['tp'] + counts['fp'])
                counts['recall'] = _ratio(counts['tp'], counts['tp'] + counts['fn'])
        totals = Counter()
        for counts in rule_counts.values():
            for key in ('candidates', 'tp', 'fp', 'fn', 'tn', 'labeled_documents'):
                totals[key] += counts.get(key, 0)
        scores = None if not totals['labeled_documents'] else {
            'labeled_document_rules': totals['labeled_documents'],
            **{k: totals[k] for k in ('tp', 'fp', 'fn', 'tn')},
            'precision': _ratio(totals['tp'], totals['tp'] + totals['fp']),
            'recall': _ratio(totals['tp'], totals['tp'] + totals['fn']),
        }
        chars = sum(row['denominator']['visible_chars'] for row in documents)
        result[method] = dict(documents=len(documents), visible_chars=chars,
                              candidates=totals['candidates'], candidates_per_1000_chars=_ratio(1000 * totals['candidates'], chars),
                              per_rule=rule_counts, labeled_scores=scores, mistakes=mistakes)
    return result


def revision_observations(original, revised):
    from revision_diff import compare_revisions
    from claim_record import review_revision_meaning
    comparison = compare_revisions(original['text'], revised['text'], genre=revised['genre'],
                                   old_path=original.get('path', 'draft.md'), new_path=revised.get('path', 'draft.md'))
    meaning = review_revision_meaning(comparison)

    def compact(hit):
        # Keep candidate IDs, categories and coordinates; don't copy private wording.
        def location(value):
            if isinstance(value, list):
                return [location(item) for item in value]
            if isinstance(value, dict):
                return {k: value[k] for k in ('raw_start', 'raw_end', 'line', 'column') if k in value}
            return None
        return {**{k: hit[k] for k in ('id', 'kind', 'subkind', 'severity', 'basis', 'fields') if k in hit},
                **{side: location(hit.get(side)) for side in ('old', 'new')}}

    artifacts = comparison['artifacts']
    quantities = artifacts['quantities']['candidates']
    protections = artifacts['protected']['candidates']
    claims = meaning['candidates']
    return dict(original=original['id'], revised=revised['id'], inputs=comparison['inputs'],
                relation='matched-generation' if revised['variant'] == 'blacklist' else 'revision',
                changed=bool(comparison['hunks']), hunks=len(comparison['hunks']),
                quantity_candidates=[compact(h) for h in quantities],
                citation_and_protection_candidates=[compact(h) for h in protections],
                claim_candidates=[compact(h) for h in claims],
                structure_candidates=[compact(h) for h in comparison['candidates'] if h['kind'] == 'structure'],
                meaning_checks=[{'old_ids': pair['old_ids'], 'new_ids': pair['new_ids'],
                                 'dimensions': {key: value['status'] for key, value in pair['meaning'].items()}}
                                for pair in meaning['comparisons']],
                unresolved=len(meaning['unresolved']),
                assessment='human judgment required')


def benchmark(corpus, old_policy, new_policy, *, project=None):
    """Compare one fixed set under supplied policy snapshots and simple regexes."""
    import native_baseline as baseline
    if project is None:
        with tempfile.TemporaryDirectory() as root:
            return benchmark(corpus, old_policy, new_policy, project=slop.resolve(root))
    records = baseline.validate_corpus(corpus)
    patterns = corpus.get('regex', {})
    if not isinstance(patterns, dict) or not patterns or any(not isinstance(p, str) or not p for p in patterns.values()):
        raise ValueError('declare nonempty simple regex patterns by rule ID')
    regex = {rid: re.compile(pattern, re.I) for rid, pattern in patterns.items()}
    policies = {'old': slop.delivery_policy(old_policy), 'new': slop.delivery_policy(new_policy)}
    rules = set(regex)
    for policy in policies.values():
        rules.update(rule['id'] for rule in policy['rules'])
        rules.update(policy.get('japanese_prose', {}).get('academic_review', {}).get('rules', {}))
    documents, groups, revisions = [], defaultdict(list), []
    originals = {row['group']: row for row in records if row.get('variant') == 'raw'}
    for row in records:
        if not set(row.get('labels', {})) <= rules:
            raise ValueError(f"{row['id']}: label references an unknown rule")
        text, path, genre = row['text'], row.get('path', 'draft.md'), row['genre']
        # Denominator is measured once under the current shared display parser;
        # the naive regex intentionally scans raw text without context/exemptions.
        reports = {name: slop.review_report(text, path, project, genre=genre, policy=policy)
                   for name, policy in policies.items()}
        for report in reports.values():
            if any(hit.get('severity') == 'error' for hit in report['diagnostics'] + report['lexicon']['diagnostics']):
                raise ValueError(f"{row['id']}: review could not complete")
        matches = {rid: [list(m.span()) for m in pattern.finditer(text)] for rid, pattern in regex.items()}
        detectors = {'regex': {rid: loc for rid, loc in matches.items() if loc},
                     **{key: _candidate_locations(report) for key, report in reports.items()}}
        variant = row.get('variant', 'standalone')
        generation = row.get('generation')
        if generation and generation.get('method') == 'model':
            generation = {k: v for k, v in generation.items() if k not in ('prompt', 'task')} | {
                'prompt_sha256': baseline.digest(generation['prompt']), 'task_sha256': baseline.digest(generation['task'])}
        doc = dict(id=row['id'], source_kind=row['source_kind'], split=row['split'], source=row['source'],
                   topic=row['topic'], genre=genre, style=row['style'], variant=variant, group=row.get('group'),
                   input_sha256=baseline.digest(text), generation=generation,
                   denominator={'documents': 1, 'visible_chars': reports['new']['metrics']['visible_chars']},
                   decoration={k: reports['new']['metrics'][k] for k in ('bold', 'list_lines')},
                   detectors=detectors, labels=row.get('labels', {}), label_reviewer=row.get('label_reviewer'),
                   annotations={axis: row.get('annotations', {}).get(axis) for axis in baseline.ANNOTATIONS})
        documents.append(doc)
        groups[(row['source_kind'], row['split'], variant)].append(doc)
        if variant in ('blacklist', 'old', 'new'):
            revisions.append(revision_observations(originals[row['group']], row))
    # The counts and annotations are separate, and never pooled across origin or split.
    summary = [dict(source_kind=kind, split=split, variant=variant, detectors=_comparison_summary(rows),
                    annotations={axis: dict(Counter((row['annotations'][axis] or {}).get('status', 'not-reviewed')
                                                    for row in rows)) for axis in baseline.ANNOTATIONS})
               for (kind, split, variant), rows in sorted(groups.items())]
    engines = ('native_baseline.py', 'slopmine.py', 'slop.py', 'local_checks.py', 'revision_diff.py',
               'claim_record.py', 'research_artifacts.py', 'japanese_check.py', 'genre_structures.py',
               '../registry/genre_structures.json')
    return dict(format_version=1, visibility='private', corpus_version=corpus['version'],
                corpus_sha256=baseline.json_digest(corpus), regex_sha256=baseline.json_digest(patterns),
                policies={name: dict(version=policy['version'], sha256=baseline.json_digest(policy))
                          for name, policy in (('old', old_policy), ('new', new_policy))},
                engine_sha256={name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                               for name in engines},
                lexicon={key: project[key] for key in ('version', 'sha256', 'base_sha256', 'project_sha256')},
                native_reference=baseline.saved_statistics(), documents=documents, summary=summary,
                revisions=revisions, limits=[
                    'Old and new policy snapshots run with the same current engine; not a historical executable replay.',
                    'Regex scans raw source; denominator is a single current visible-character count for all methods.',
                    'Labels are document-rule presence, not exhaustive occurrence or span labels. Unlabeled rules are not scored.',
                    'A detector without an implemented rule predicts no candidate; zero-denominator scores are null.',
                    'Counts and decoration are observations, not quality scores. No claim of semantic equivalence follows from zero candidates.',
                    'Human and constructed documents, train and heldout, and generation arms remain separate.',
                    'Human data must be permissioned; this comparison does not verify the permission or source itself.',
                    'Only supplied UTF-8 documents and supported source-view formats are compared; OCR, scientific validity and reader comprehension are not machine-validated.',
                    'Publication guard detects exact normalized hashes of selected units, not paraphrases or arbitrary substrings.',
                ])


def ai_corpus_reference(policy):
    """Explicitly reuse the existing miner, without admitting heldout rows or applying candidates."""
    docs = ai_documents()
    counts = Counter(split for _, _, split, _ in docs)
    train = [row for row in docs if row[2] == 'train']
    candidates = {lang: mine_language(lang, train, policy, kinds) for lang, kinds in ENABLED.items()}
    return {'documents_by_split': dict(counts), 'candidate_counts': {k: len(v) for k, v in candidates.items()},
            'candidate_ids': {k: [rule['id'] for rule in v] for k, v in candidates.items()},
            'training_only': True, 'applied': False, 'source_kind': 'constructed', 'comparable_to_benchmark': False}


def _load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _save_benchmark(path, result):
    target = Path(path).resolve()
    if target.is_relative_to(ROOT.resolve()):
        raise ValueError('benchmark outputs belong outside the ERS repository (in work/)')
    with target.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write('\n')


def command_benchmark(args):
    import shlex
    policy = _load_json(args.current_policy)
    report = benchmark(_load_json(args.corpus), _load_json(args.baseline_policy), policy)
    report['reproduce'] = shlex.join([sys.executable, *sys.argv])
    report['reproduction_note'] = 'Run from the same directory using the saved inputs, with a fresh --output path.'
    report['input_paths'] = {'corpus': str(Path(args.corpus).resolve()),
                             'old': str(Path(args.baseline_policy).resolve()), 'new': str(Path(args.current_policy).resolve())}
    if args.ai_reference:
        report['ai_reference'] = ai_corpus_reference(policy)
    _save_benchmark(args.output, report)
    print(json.dumps({'documents': len(report['documents']), 'revisions': len(report['revisions']), 'output': args.output}))


def command_benchmark_plan(args):
    from native_baseline import comparison_plan
    _save_benchmark(args.output, comparison_plan(**_load_json(args.config)))


def command_holdout_hashes(args):
    from native_baseline import holdout_hashes
    _save_benchmark(args.output, holdout_hashes(_load_json(args.corpus)))


def command_guard(args):
    from native_baseline import publication_overlaps
    hits = publication_overlaps(_load_json(args.hashes), args.paths)
    print(json.dumps({'overlaps': hits}, ensure_ascii=False))
    if hits:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    update = sub.add_parser('update')
    update.add_argument('--no-apply', action='store_true', help='mine candidates without writing the policy or state')
    sub.add_parser('check')
    evaluate = sub.add_parser('benchmark', help='compare saved academic documents without changing rules')
    evaluate.add_argument('corpus')
    evaluate.add_argument('--baseline-policy', required=True)
    evaluate.add_argument('--current-policy', default=str(RULES))
    evaluate.add_argument('--output', required=True)
    evaluate.add_argument('--ai-reference', action='store_true')
    plan = sub.add_parser('benchmark-plan', help='prepare matched generation inputs (no model call)')
    plan.add_argument('config')
    plan.add_argument('--output', required=True)
    hashes = sub.add_parser('holdout-hashes', help='export only normalized heldout hashes')
    hashes.add_argument('corpus')
    hashes.add_argument('--output', required=True)
    guard = sub.add_parser('guard', help='compare public candidates against heldout hashes')
    guard.add_argument('hashes')
    guard.add_argument('paths', nargs='+')
    args = parser.parse_args()
    commands = {'update': command_update, 'check': command_check, 'benchmark': command_benchmark,
                'benchmark-plan': command_benchmark_plan, 'holdout-hashes': command_holdout_hashes, 'guard': command_guard}
    commands[args.command](args)


if __name__ == '__main__':
    main()
