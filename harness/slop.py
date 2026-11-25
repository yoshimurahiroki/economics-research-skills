#!/usr/bin/env python3
"""Fix dictionary-named slop and count remaining prose and code findings."""
import argparse
import ast
import builtins
import dis
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import symtable
import tempfile
import tokenize
import unicodedata
from collections import Counter
from bisect import bisect_right
from functools import lru_cache
from itertools import chain
from types import CodeType


HERE = Path(__file__).resolve().parent
PROSE = {'.md', '.tex', '.qmd', '.txt'}
CODE = {'.py': 'code-py', '.r': 'code-r', '.sql': 'code-sql'}
ARTIFACTS = PROSE - {'.txt'}
TOKEN = re.compile(
    r'(?P<header>\A\ufeff?---[ \t]*\r?\n)'
    r'|(?P<fence>^[ \t]*(?:`{3,}|~{3,}))'
    r'|(?P<block_quote>^[ \t]*>[^\n]*(?:\n[ \t]*>[^\n]*)*)'
    r'|(?P<quarto>^[ \t]*#\|[^\n]*)'
    r'|(?P<shortcode>\{\{(?:<[^\n]*?>|%[^\n]*?%)\}\})'
    r'|(?P<claim_marker><!--[ \t]*c:[^\n]*?-->)'
    r'|(?P<url>(?:[a-z][a-z0-9+.-]*://|www\.|mailto:)[^\s<>"“”‘’「」『』、。！？]+|\]\()'
    r'|(?P<backticks>`+)'
    r'|(?P<citation>[（(](?:[A-Z][\w’.-]+|[一-鿿]{1,12})(?:[ \t]+[\w&.’-]+)*[,， \t]+(?:19|20)\d{2}[a-z]?(?:[,，;； \t]+[^()（）\r\n]{1,60})?[)）]'
    r'|\[(?:\d+(?:[–,-]\d+)*|@[\w:.+-]+(?:;[ \t]*@[\w:.+-]+)*)\])'
    r'|(?P<dollars>(?<!\\)\${1,2})'
    r'|(?P<tex>\\(?:[a-zA-Z@]+\*?|[^\r\n]))'
    r'|(?P<identifier>(?<![A-Za-z0-9_])(?-i:[A-Za-z_][A-Za-z0-9_]*(?:[./][A-Za-z0-9_]+)+'
    r'|[A-Za-z0-9]*_[A-Za-z0-9_]+|[a-z]+[A-Z][A-Za-z0-9]*|[A-Z][a-z]+[A-Z][A-Za-z0-9]*'
    r'|[A-Z]{2,}[a-z][A-Za-z0-9]*)(?![A-Za-z0-9_]))'
    r'|(?P<quote>[“‘「『«‹"]|(?<!\w)\x27)'
    r'|(?P<quantity>(?<![0-9A-Za-z_])(?:[$¥￥€£][ \t]*[−+-]?\d[\d,.]*\d|[$¥￥€£][ \t]*[−+-]?\d'
    r'|[−+-]?\d(?:[\d,]*\d)?(?:[.．]\d+)?[ \t]*(?:万億円|兆円|億円|万円|円|銭|万人|千人|人|件|個|'
    r'年度|年|か月|ヶ月|月|週間|週|日|時間|分|秒|倍|割|万|億|兆|[%％‰‱]|°[CF]|'
    r'(?:percentage points?|basis points?|bps|pp|USD|EUR|JPY|GBP|yen|dollars?|euros?|pounds?|'
    r'millions?|billions?|trillions?|km|cm|mm|kg|mg|ms|kWh|MWh|GWh|ha|m²|m³|hours?|years?|months?|'
    r'weeks?|days?|minutes?|seconds?)(?![0-9A-Za-z_]))))',
    re.MULTILINE | re.IGNORECASE,
)
ENVIRONMENT = re.compile(
    r'\\begin[ \t]*\{((?:align(?:at|ed|edat)?|array|displaymath|eqnarray|equation|flalign|gather(?:ed)?|'
    r'math|multline|split|cases|[bpvBV]?matrix|verbatim|Verbatim|lstlisting|minted)\*?)\}'
)
QUOTES = {'“': '”', '‘': '’', '「': '」', '『': '』', '«': '»', '‹': '›', '"': '"', "'": "'"}


def inspect_source(path, source, policy):
    scanner = next(path for path in (HERE / 'local_checks.py', HERE / 'LOCAL_CHECKS.py') if path.is_file())
    spec = importlib.util.spec_from_file_location('ers_slop_inspector', scanner)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    remaining = [rule for rule in policy['rules'] if 'feature' not in rule or rule['action'] == 'review']
    exemptions = prose_exemptions(source, policy, inspect=True)
    return [hit for hit in module.scan({path.name: source.encode('utf-8')},
                                      {**policy, 'rules': remaining}, inspect=True)
            if not is_exempt(exemptions.get(hit['rule_id'], ()), hit['start'], hit['end'])]


@lru_cache(maxsize=1)
def dictionary():
    source = next(path for path in (HERE.parent / 'quality/slop_rules.json', HERE / 'slop_rules.json')
                  if path.is_file())
    policy = json.loads(source.read_text(encoding='utf-8'))
    if os.environ.get('ERS_SLOP_HAND_ONLY') == '1':      # fixed tests cover hand rules; slopmine measures gen- rules
        policy['rules'] = [rule for rule in policy['rules'] if not rule['id'].startswith('gen-')]
    return policy


def delivery_policy(policy=None):
    policy = dictionary() if policy is None else policy
    return {**policy, 'sourced_block_quotes': True, 'rules': [
        {key: value for key, value in rule.items() if key not in ('delivery_only', 'base_pattern')}
        | {'action': rule.get('delivery_action', rule['action'])}
        for rule in policy['rules']
    ]}


def group_end(source, start):
    """End of a balanced TeX group or Markdown destination."""
    pairs = {'{': '}', '[': ']', '(': ')'}
    opener = source[start]
    stack = [pairs[opener]]
    for token in re.compile(r'\\.|[{}\[\]()]').finditer(source, start + 1):
        char = token.group()
        if char == stack[-1]:
            stack.pop()
            if not stack:
                return token.end()
        elif char == opener or char == '{' and opener == '[':
            stack.append(pairs[char])
    return start


def tex_end(source, start, end):
    command = source[start:end]
    if command in (r'\[', r'\('):
        closer = r'\]' if command == r'\[' else r'\)'
        close = source.find(closer, end)
        return close + len(closer) if close >= 0 else end
    environment = ENVIRONMENT.match(source, start)
    if environment:
        closer = re.compile(r'\\end[ \t]*\{' + re.escape(environment[1]) + r'\}')
        close = closer.search(source, environment.end())
        if close:
            return close.end()
    if command in (r'\verb', r'\verb*') and end < len(source) and not source[end].isspace():
        close = source.find(source[end], end + 1)
        if close >= 0 and '\n' not in source[end:close]:
            return close + 1
    while True:
        gap = re.compile(r'[ \t]*(?:\r?\n[ \t]*)?').match(source, end)
        start = gap.end()
        if source[start:start + 1] not in ('{', '['):
            return end
        close = group_end(source, start)
        if close == start:
            return end
        end = close


def token_end(source, token):
    start, end = token.span()
    value, kind = token.group(), token.lastgroup
    if kind == 'header':
        close = re.compile(r'^(?:---|\.\.\.)[ \t]*\r?$', re.M).search(source, end)
        return close.end() if close else start
    if kind == 'fence':
        fence = value.lstrip()
        close = re.compile(r'^[ \t]*' + fence[0] + '{' + str(len(fence)) + r',}[ \t]*\r?$', re.M)
        newline = source.find('\n', end)
        match = close.search(source, newline + 1) if newline >= 0 else None
        return match.end() if match else len(source)
    if kind == 'backticks':
        close = re.compile(r'(?<!\x60)' + value + r'(?!\x60)|' + (r"''" if len(value) == 2 else r'(?!)'))
        match = close.search(source, end)
        return match.end() if match else start
    if kind == 'dollars':
        if len(value) == 2:
            match = re.compile(r'(?<!\\)\$\$').search(source, end)
        elif source[end:end + 1] and not source[end].isspace():
            newline = source.find('\n', end)
            match = re.compile(r'(?<![\s\\$])\$(?![\d$])').search(
                source, end, newline if newline >= 0 else len(source))
        else:
            match = None
        if match:
            return match.end()
        amount = re.compile(r'\$[ \t]*[−+-]?\d(?:[\d,]*\d)?(?:\.\d+)?').match(source, start)
        return amount.end() if amount else start
    if kind == 'tex':
        return tex_end(source, start, end)
    if kind == 'quote':
        closer = re.escape(QUOTES[value])
        if value in ("'", '"'):
            # An ASCII single quote closing a quotation cannot be an apostrophe.
            close = re.compile(r'(?<!\\)' + closer + (r'(?!\w)' if value == "'" else ''))
        else:
            close = re.compile(closer)
        match = close.search(source, end)
        return match.end() if match else start
    if kind == 'url' and value == '](':
        return group_end(source, end - 1)
    return end


def protected_spans(source, policy):
    spans = []
    cursor = 0
    while token := TOKEN.search(source, cursor):
        end = token_end(source, token)
        if token.lastgroup == 'block_quote' and policy.get('sourced_block_quotes'):
            after = re.match(r'\n(?:[ \t]*\n)?([^\n]+)', source[end:])
            attribution = after[1] if after else ''
            locator = r'https?://|\[@[\w:.-]+\]|(?:出典|Source)[:：]\s*\S'
            if not re.search(locator, token.group() + '\n' + attribution, re.I):
                cursor = token.start() + token.group().find('>') + 1
                continue
        if end > token.start():
            spans.append((token.start(), end))
        cursor = max(end, token.end())
    for entry in policy['allowlist']:
        spans.extend(match.span() for match in re.finditer(entry['pattern'], source, re.I))
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def prose_pieces(source, policy):
    return prose_regions(source, protected_spans(source, policy))


def prose_regions(source, spans):
    edges = [0] + [edge for span in spans for edge in span] + [len(source)]
    return [(start, end) for start, end in zip(edges[::2], edges[1::2]) if start < end]


JA_CHAR = re.compile(r'[぀-ヿ一-鿿]')
CLAUSE_END = {'ja': '、，,；;：:', 'en': ',;:'}
EN_TOKEN = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*|\d+|[^\w\s]")
EN_FUNCTION = set("""
a an the of to in on for by with as at from and or but not no nor is are was were be been
being it its this that these those there their they them we our which who whom whose what when where why how
than then so such can could may might will would should do does did have has had into about between through
across only also more most less very each any all some other same both either if while because whether one
rather merely just even however although yet therefore instead thus
""".split())
CONTENT = frozenset('nvarc')
FRAME_WORDS = {
    'ja': set('だけ で は ない なく ず なくて である も の が に しか なく こと もの ことに より こそ では でも'.split()),
    'en': set('not no only but also rather than merely just instead while although yet it is both either or nor even'.split()),
}
BREAKS = re.compile(r'\n[ \t\r]*\n+|[。．！？.!?]+')
DB_BREAKS = re.compile(r'\n[ \t\r]*\n+|\n|[。．！？.!?]+')
BULLET_BREAKS = re.compile(BREAKS.pattern + r'|\n(?=[ \t]*(?:[-*+]\s|\\item\b))')


def lang_of(text):
    letters = sum(ch.isalpha() for ch in text) or 1
    return 'ja' if len(JA_CHAR.findall(text)) / letters > 0.3 else 'en'


def sentences(source, *, database=False):
    """Yield prose sentence spans and mark the first sentence of each paragraph."""
    start, opening = 0, True
    for stop in (DB_BREAKS if database else BULLET_BREAKS).finditer(source):
        if any(ch.isalpha() for ch in source[start:stop.start()]):
            end = stop.start() if stop[0].startswith('\n') else stop.end()
            yield start, end, opening
            opening = False
        if stop[0].count('\n') >= 2:
            opening = True
        start = stop.end()
    if any(ch.isalpha() for ch in source[start:]):
        yield start, len(source), opening


@lru_cache(maxsize=1)
def japanese_tokenizer():
    from sudachipy import dictionary, tokenizer
    return dictionary.Dictionary().create(), tokenizer.Tokenizer.SplitMode.C


@lru_cache(maxsize=1)
def english_tagger():
    import nltk
    nltk.data.path.insert(0, str(HERE.parent / '.cache/nltk_data'))
    try:
        return nltk.PerceptronTagger()
    except LookupError as exc:
        raise LookupError(f'{exc}\nRun make lexicon-deps from the repository root to install the English POS model.') from exc


def english_lemma(word, tag):
    if tag in ('NNS', 'VBZ') and len(word) > 3 and word.endswith('s'):
        if word.endswith('ies'):
            return word[:-3] + 'y'
        if word.endswith(('sses', 'shes', 'ches', 'xes', 'zzes', 'oes')):
            return word[:-2]
        if not word.endswith(('ss', 'us', 'is')):
            return word[:-1]
    return word


def style_tokens(lang, text):
    """Tokens as (lemma, surface, coarse POS, start, end), relative to the sentence."""
    if lang == 'ja':
        tagger, mode = japanese_tokenizer()
        for chunk in re.finditer(r'[^\n]{1,4000}', text):
            for token in tagger.tokenize(chunk[0], mode):
                surface = token.surface()
                pos = token.part_of_speech()
                if pos[0] == '空白':
                    continue
                if surface in CLAUSE_END[lang]:
                    tag = 'b'
                elif pos[1] in ('固有名詞', '数詞') or any(ch.isdigit() for ch in surface):
                    tag = 'x'
                else:
                    tag = {'名詞': 'n', '動詞': 'v', '形容詞': 'a', '形状詞': 'a', '副詞': 'r',
                           '助詞': 'f', '助動詞': 'f', '連体詞': 'a', '接続詞': 'f',
                           '代名詞': 'f', '接頭辞': 'c', '接尾辞': 'c'}.get(pos[0], 'x')
                lemma = token.dictionary_form() if tag in CONTENT else surface
                yield lemma, surface, tag, chunk.start() + token.begin(), chunk.start() + token.end()
    else:
        words = list(EN_TOKEN.finditer(text))
        for match, (word, pos) in zip(words, english_tagger().tag([m[0] for m in words])):
            surface = word.lower()
            if word in CLAUSE_END[lang]:
                tag = 'b'
            elif not word[0].isalpha() or pos.startswith('NNP') or word.isupper() and len(word) > 1:
                tag = 'x'
            elif surface in EN_FUNCTION or pos in ('CC', 'DT', 'EX', 'IN', 'MD', 'PDT', 'PRP', 'PRP$',
                                                   'TO', 'WDT', 'WP', 'WP$', 'WRB'):
                tag = 'f'
            else:
                tag = {'N': 'n', 'V': 'v', 'J': 'a', 'R': 'r'}.get(pos[0], 'c')
            yield english_lemma(surface, pos) if tag in CONTENT else surface, surface, tag, *match.span()


def fenced_prose(source):
    def spans():
        cursor = 0
        while match := TOKEN.search(source, cursor):
            end = token_end(source, match)
            if match.lastgroup in {'fence', 'header'} and end > match.start():
                yield match.start(), end
            cursor = max(end, match.end())
    return mask_spans(source, spans())


def masked_prose(source, policy):
    """Mask protected spans in place so token and regex offsets refer to the same source."""
    return mask_spans(source, protected_spans(source, policy))


def mask_spans(source, spans):
    parts, previous = [], 0
    for start, end in spans:
        parts.append(source[previous:start])
        parts.append(re.sub(r'[^\r\n]', ' ', source[start:end]))
        previous = end
    parts.append(source[previous:])
    return ''.join(parts)


PAIR_KINDS = frozenset(('sentence-ordered', 'sentence-unordered'))


def clauses(tokens):
    start = 0
    for end, token in enumerate(tokens):
        if token[2] == 'b':
            if start < end:
                yield start, end
            start = end + 1
    if start < len(tokens):
        yield start, len(tokens)


def template_keys(kind, tokens, i, j):
    window = tokens[i:j + 1]
    if len(window) != 3 or any(t[2] not in CONTENT | {'f'} for t in window):
        return
    atoms = tuple(t[0] for t in window)
    yield (kind, *atoms), i, j
    for k, token in enumerate(window):
        if token[2] in CONTENT and sum(t[2] == 'f' for t in window) >= 1:
            yield (kind, *atoms[:k], '@' + token[2], *atoms[k + 1:]), i, j


def frame_anchors(lang, tokens):
    """Two anchors of one to three words, with at least one function word per anchor."""
    for i, token in enumerate(tokens):
        if token[1] not in FRAME_WORDS[lang]:
            continue
        yield (token[0],), i, i
        for j in range(i - 2, i + 1):
            end = j + 1 if j >= i - 1 else j + 2
            if j < 0 or end >= len(tokens) or not j <= i <= end:
                continue
            span = tokens[j:end + 1]
            if all(t[2] in CONTENT | {'f'} for t in span) and (
                    all(t[2] == 'f' or t[1] in FRAME_WORDS[lang] for t in span) or span[-1][2] == 'f'):
                yield tuple(t[0] for t in span), j, end
        if i + 2 < len(tokens):
            span = tokens[i:i + 3]
            if all(t[2] == 'f' or t[1] in FRAME_WORDS[lang] for t in span):
                yield tuple(t[0] for t in span), i, i + 2


def contiguous_keys(lang, tokens):
    high = 6 if lang == 'ja' else 5
    for i, token in enumerate(tokens):
        if token[2] not in CONTENT:
            continue
        words = []
        has_style_word = False
        for j in range(i, min(i + high, len(tokens))):
            _, surface, tag, _, _ = tokens[j]
            if tag not in CONTENT and tag != 'f':
                break
            words.append(surface)
            has_style_word |= tag in 'varc'
            if has_style_word and (j > i or len(surface) >= (2 if lang == 'ja' else 5)):
                yield ('contiguous', *words), i, j


def style_features(lang, tokens, kinds, wanted=None):
    """Yield (rule key, first token index, last token index) for the requested constructions."""
    n = len(tokens)
    if not n:
        return
    if 'contiguous' in kinds:
        yield from contiguous_keys(lang, tokens)
    if 'sentence-opening' in kinds:
        yield from template_keys('sentence-opening', tokens, 0, 2) if n >= 3 else ()
    if 'frame' in kinds:
        anchors = sorted(set(frame_anchors(lang, tokens)), key=lambda x: (x[1], x[2], x[0]))
        bound = 120 if lang == 'ja' else 80
        for a, i, end in anchors:
            if wanted is not None and a not in wanted['frame']:
                continue
            for b, start, j in anchors:
                gap = tokens[start][3] - tokens[end][4]
                if gap > bound:
                    break
                if start > end + 1 and (wanted is None or b in wanted['frame'][a]):
                    yield ('frame', a, b), i, j
    ordered = 'sentence-ordered' in kinds
    unordered = 'sentence-unordered' in kinds
    if ordered or unordered:
        content = [(i, t[0]) for i, t in enumerate(tokens) if t[2] in CONTENT]
        order_index = wanted['sentence-ordered'] if wanted is not None else {}
        unordered_index = wanted['sentence-unordered'] if wanted is not None else {}
        for slot, (i, a) in enumerate(content):
            forward = order_index.get(a, ())
            either = unordered_index.get(a, ())
            if wanted is not None and not (forward or either):
                continue
            for j, b in content[slot + 1:]:
                if a == b:
                    continue
                if ordered and (wanted is None or b in forward):
                    yield ('sentence-ordered', a, b), i, j
                if unordered and (wanted is None or b in either):
                    yield ('sentence-unordered', *sorted((a, b))), i, j
    if 'clause-opening' in kinds:
        for start, end in clauses(tokens):
            if end - start >= 3:
                yield from template_keys('clause-opening', tokens, start, start + 2)


def style_index(keys):
    index = {kind: {} for kind in ('sentence-ordered', 'sentence-unordered', 'frame')}
    for kind, *parts in keys:
        if kind in index:
            a, b = parts
            neighbors = index[kind]
            neighbors.setdefault(a, set()).add(b)
            if kind == 'sentence-unordered':
                neighbors.setdefault(b, set()).add(a)
    return index


def style_key(rule):
    return tuple(tuple(x) if isinstance(x, list) else x for x in rule['feature'])


def regex_flags(lang):
    return re.I | (re.ASCII if lang == 'en' else 0)


def compiled_styles(rules):
    return {style_key(rule): (rule, re.compile(rule['pattern'], regex_flags(rule['language'])))
            for rule in rules if 'feature' in rule}


def style_matches(source, start, lang, tokens, rules, index, kinds):
    seen = set()
    for key, left, right in style_features(lang, tokens, kinds, index):
        entry = rules.get(key)
        if entry is None or key in seen:
            continue
        rule, pattern = entry
        match = pattern.fullmatch(source, start + tokens[left][3], start + tokens[right][4])
        if match:
            seen.add(key)
            yield rule, match


def match_span(rule, match):
    return match.span(rule.get('group', 0))


READING_TOPIC = re.compile(r'(?:文章|原文|テキスト|文献|書物|小説|新聞)(?:の読み方|を読|の読解)')


def text_reading_context(source, start):
    line_start = source.rfind('\n', 0, start) + 1
    line_end = source.find('\n', start)
    line = source[line_start: None if line_end < 0 else line_end]
    if READING_TOPIC.search(line):
        return True
    deeper = 7
    for heading in reversed(list(re.finditer(r'(?m)^(#{1,6})[ \t]+(.+)$', source[:line_start]))):
        level = len(heading[1])
        if level < deeper:
            if READING_TOPIC.search(heading[2]):
                return True
            deeper = level
    return False


def semantic_matches(source, rules, spans):
    """Match constructions in source text, validating the marked interval against ERS protections."""
    ends = [end for _, end in spans]
    boundaries = None
    hits = []
    for rule in rules:
        lang = rule['language']
        pattern = re.compile(rule['pattern'], regex_flags(lang))
        for match in pattern.finditer(source):
            start, end = match_span(rule, match)
            index = bisect_right(ends, start)
            if index < len(spans) and spans[index][0] < end:
                continue
            if rule.get('sentence_start'):
                left = source[source.rfind('\n', 0, start) + 1:start]
                if not re.search(r'(?:^|[.!?。．！？])[ \t]*(?:(?:[-*+]|\d+[.)]|#{1,6})[ \t]+)?$', left):
                    continue
            if lang == 'ja':
                if boundaries is None:
                    boundaries = set()
                    names = set()
                    tagger, mode = japanese_tokenizer()
                    for left, right in prose_regions(source, spans):
                        for chunk in re.finditer(r'[^\n。．！？]{1,4000}', source[left:right]):
                            offset = left + chunk.start()
                            for token in tagger.tokenize(chunk[0], mode):
                                a, b = offset + token.begin(), offset + token.end()
                                boundaries.update((a, b))
                                if token.part_of_speech()[1] == '固有名詞':
                                    names.add((a, b))
                # A comma or sentence stop can be part of a deletable opener.
                word_end = start + len(source[start:end].rstrip(' \t。、，,．.！!'))
                if start not in boundaries or word_end not in boundaries or (start, word_end) in names:
                    continue
            hits.append((rule, match, start, end))
    specific_starts, specific_ends = [], []
    for start, end in sorted((a, b) for rule, _, a, b in hits if rule['category'] != 'negation'):
        if not specific_ends or end > specific_ends[-1]:
            specific_starts.append(start)
            specific_ends.append(end)
    for rule, match, start, end in hits:
        index = bisect_right(specific_starts, start) - 1
        if rule['category'] == 'negation' and index >= 0 and end <= specific_ends[index]:
            continue
        yield rule, match


@lru_cache(maxsize=1)
def whitelist():
    paths = (HERE.parent / 'quality/lexicon_whitelist.json', HERE / 'lexicon_whitelist.json')
    path = next((path for path in paths if path.is_file()), None)
    return tuple(json.loads(path.read_text(encoding='utf-8'))) if path else ()


@lru_cache(maxsize=1)
def whitelist_patterns():
    patterns = {}
    for entry in whitelist():
        patterns.setdefault(entry['rule'], []).append(re.compile(entry['pattern'], re.I))
    return patterns


def prose_exemptions(source, policy, *, inspect=False):
    registered = whitelist_patterns()
    patterns = {rule['id']: registered[rule['id']] for rule in policy['rules']
                if rule['id'] in registered
                and (rule['action'] == 'flag' or rule.get('delivery_action') == 'flag')}
    if inspect:
        patterns.update({rule['id']: (re.compile(rule['review_exempt'], re.I),)
                         for rule in policy['rules'] if rule['action'] == 'review' and 'review_exempt' in rule})
    if not patterns:
        return {}
    exemptions = {}
    for left, _, sentence, _ in sentence_spans(source):
        for rule, regexes in patterns.items():
            for regex in regexes:
                for match in regex.finditer(sentence):
                    start, end = match.span('hit' if 'hit' in regex.groupindex else 0)
                    if 0 <= start < end:
                        exemptions.setdefault(rule, []).append((left + start, left + end))
    return exemptions


def is_exempt(spans, start, end):
    return any(left <= start and end <= right for left, right in spans)


def prose_matches(source, policy, action=None, *, spans=None):
    exemptions = prose_exemptions(source, policy)
    for rule, match in lexicon_matches(source, policy, action, spans=spans):
        if not is_exempt(exemptions.get(rule['id'], ()), *match_span(rule, match)):
            yield rule, match


def lexicon_matches(source, policy, action=None, *, spans=None):
    if spans is None:
        spans = protected_spans(source, policy)
    pieces = prose_regions(source, spans)
    contextual = {'ja': [], 'en': []}
    semantic = []
    for rule in policy['rules']:
        if (rule.get('delivery_only') or rule['language'].startswith('code-')
                or action is not None and action != rule['action']):
            continue
        if 'base_pattern' in rule:
            rule = {**rule, 'pattern': rule['base_pattern']}
        if 'feature' in rule:
            contextual[rule['language']].append(rule)
            continue
        if 'category' in rule:
            semantic.append(rule)
            continue
        pattern = re.compile(rule['pattern'], regex_flags(rule['language']))
        for start, end in pieces:
            for match in pattern.finditer(source, start, end):
                if rule['id'] != 'ja-reading-method-calque' or not text_reading_context(source, match.start()):
                    yield rule, match
    yield from semantic_matches(source, semantic, spans)
    if any(contextual.values()):
        masked = mask_spans(source, spans)
        styles = {lang: compiled_styles(rules) for lang, rules in contextual.items() if rules}
        indices = {lang: style_index(rules) for lang, rules in styles.items()}
        kinds = {lang: {key[0] for key in rules} for lang, rules in styles.items()}
        for start, end, _ in sentences(masked):
            text = masked[start:end]
            lang = lang_of(text)
            if lang in styles:
                yield from style_matches(source, start, lang, tuple(style_tokens(lang, text)),
                                         styles[lang], indices[lang], kinds[lang])


def prose_problems(source, policy=None):
    policy = delivery_policy() if policy is None else policy
    return [{**row(rule['id'], line_number(source, left), source[left:right]),
             **({'advice': rule['advice']} if 'advice' in rule else {})}
            for rule, match in prose_matches(source, policy)
            if rule['action'] in ('flag', 'replace', 'delete')
            for left, right in [match_span(rule, match)]]


def reply_structure(source, prompt):
    visible = fenced_prose(source)
    prose = [(i, line.strip()) for i, line in enumerate(visible.splitlines(), 1)
             if line.strip() and not line.lstrip().startswith(('#', '|', '>'))]
    if not prose:
        return []
    first_number, first_line = prose[0]
    first = re.split(r'[。！？!?]|\.(?=\s|$)', first_line, maxsplit=1)[0]
    lead = prose[-1][0]
    for index in range(len(prose) - 1, 0, -1):
        if prose[index][0] - prose[index - 1][0] > 1:
            break
        lead = prose[index - 1][0]
    last = ' '.join(line for number, line in prose if number >= lead)
    previous = ' '.join(line for number, line in prose if number < lead)
    def grams(text):
        normalized = re.sub(r'[^\w]', '', text.casefold())
        return {normalized[i:i + 3] for i in range(len(normalized) - 2)}
    def overlap(text, other):
        active = grams(text)
        return len(active) >= 12 and len(active & grams(other)) / len(active) >= .8
    problems = []
    if re.match(r'ご質問は|質問の趣旨は|you (?:asked|are asking)\b|the question is whether\b', first, re.I) or (
            not re.search(r'\d|採用|増え|減る|を選ぶ|recommend|adopt|fell|rose', first, re.I)
            and overlap(first, prompt[:250])):
        problems.append(('reply-restatement', first_number, first))
    if re.match(r'まとめると|要するに|結論をまとめると|in summary\b|to sum up\b', last, re.I) or (
            previous and overlap(last, previous)
            and set(re.findall(r'\d+(?:\.\d+)?', last)) <= set(re.findall(r'\d+(?:\.\d+)?', previous))):
        problems.append(('reply-recap', lead, last))
    return [row(rule, number, passage) for rule, number, passage in problems]


ENDING_RUN = 3


def ending_form(sentence):
    """Sentence-final ending of a Japanese sentence, as its surface form.

    Verb and auxiliary endings use the last two morphemes (した, ている, である, される); a noun ending
    (体言止め) is one form. Two sentences share an ending when these forms are equal.
    """
    tagger, mode = japanese_tokenizer()
    tokens = [token for token in tagger.tokenize(sentence, mode) if token.part_of_speech()[0] not in ('補助記号', '空白')]
    if not tokens:
        return None
    last, pos = tokens[-1], tokens[-1].part_of_speech()
    if pos[0] in ('名詞', '代名詞') or (pos[0] == '接尾辞' and pos[1].startswith('名詞')):
        return '体言止め'
    if pos[0] not in ('動詞', '助動詞', '形容詞'):
        return None
    surfaces = [token.surface() for token in tokens]
    if surfaces[-1] == 'です' or surfaces[-2:] == ['でし', 'た']:
        return '〜' + ''.join(surfaces[-2:]) if surfaces[-1] == 'た' else '〜です'
    if 'ます' in surfaces[-1:] or 'まし' in surfaces[-2:] or 'ませ' in surfaces[-2:]:
        start = max(0, len(tokens) - 3)
        while start < len(tokens) - 1 and tokens[start].part_of_speech()[0] not in ('動詞', '助動詞'):
            start += 1
        return '〜' + ''.join(surfaces[start:])
    tail = [token for token in tokens[-2:] if token.part_of_speech()[0] in ('動詞', '助動詞', '助詞', '形容詞', '接尾辞')]
    return '〜' + ''.join(token.surface() for token in tail if token.part_of_speech()[0] != '動詞' or token is last)


LABELLED = re.compile(r'^[^：]{1,14}：')
POLITE_END = re.compile(r'(?:です|でした|ます|ました|ません|ませんでした|でしょう|ましょう)$')
READ_CALQUE = re.compile(
    r'(?:か|かどうか)を読(?:む|み取る|み直す|んだ|みます|みました)'
    r'|(?:前提|対応|関係|傾向|意味|構造|変化|動き|差|寄与|仕様|条件|状態|含意)(?:を|も)読(?:む|み取る|み直す|んだ|み、|みます|みました)'
    r'|読み先|読み口|読み筋'
    r'|(?:が|も)返(?:る|り|った|ります|りました)'
    r'|(?:エラー|値|結果|応答|区間|集約|残差|係数|数値)を返(?:す|し|した|します)'
    r'|(?:引数|設定|入力|仕様|値|列|出力|ID|データ|条件|パス|ファイル|係数|重み)を渡(?:す|し|した|します)'
    r'|(?:を|が)引け(?:る|ます)'
    r'|\s→\s|[^\s|]→[^\s|]')
CALQUE_ADVICE = (
    'ファイルは「読み込む」、値は「取得する」、資料は「参照する」と書く。'
    '類似点や相違点は「確かめる」、結果は「解釈する」と書く。'
    '応答や結果の出力には「出力する」か「得られる」を使う。'
    '値を指定する操作は「与える」、記録を追加する操作は「登録する」と書く。'
    '検索には「調べる」を使い、文中の「→」は前後の関係を表す文に直す。'
)


def read_calques(source, *, include_lists=False, include_bullets=True, list_exempt=None):
    """Flag literal translations of English verbs and arrows in Japanese prose."""
    visible = masked_prose(source, {'allowlist': [], 'sourced_block_quotes': True})
    found = []
    settings = dictionary()['japanese_prose']
    interpretation = re.compile(settings['interpretation_calque'])
    literal_reading = re.compile(settings['literal_reading'])
    example_heading = settings['example_column']
    example_column = None
    for number, line in enumerate(visible.splitlines(), 1):
        if list_exempt and list_exempt(number):
            continue
        content = line.lstrip()
        if content.startswith('|'):
            cells = content[1:].split('|')
            headings = [cell.strip() for cell in cells]
            if example_heading in headings:
                example_column = headings.index(example_heading)
        else:
            cells = [content]
            example_column = None
        if content.startswith(('>', '<!--')):
            continue
        if bullet := BULLET.match(content):
            if not include_bullets:
                continue
            cells = [bullet[2]]
        elif not include_lists and (content.startswith(('#', '|', '-', '*', '+'))
                                    or re.match(r'\d+[.)]\s', content)):
            continue
        for index, cell in enumerate(cells):
            for sentence in re.split(r'[。．！？|]', cell):
                if len(JA_CHAR.findall(sentence)) < 4:
                    continue
                matches = list(READ_CALQUE.finditer(sentence))
                if index != example_column and not literal_reading.search(sentence):
                    matches.extend(interpretation.finditer(sentence))
                for match in matches:
                    found.append(row('ja-read-calque', number, f'「{match[0]}」：{sentence.strip()[:60]}。'))
    return found


def plain_sentences(source):
    """Find plain-style Japanese sentences in a polite-style report."""
    return [row('ja-plain-in-report', number, sentence[-40:] + '。')
            for paragraph in ja_paragraphs(source, minimum=4) for number, sentence in paragraph
            if not POLITE_END.search(re.sub(r'[）)」』】`*\s]+$', '', sentence))]


def ja_paragraphs(source, minimum=8, *, terminated=False):
    """Japanese prose paragraphs as lists of (line, sentence); lists, tables, headings and quotes end a paragraph."""
    visible = fenced_prose(source)
    paragraph = []
    for number, line in enumerate(visible.splitlines(), 1):
        text = line.strip()
        if not text or text.startswith(('#', '|', '>', '-', '*', '+', '<!--')) or re.match(r'\d+[.)]\s', text):
            if paragraph:
                yield paragraph
            paragraph = []
            continue
        sentences = re.split(r'[。．！？]', text)
        for sentence in sentences[:-1] if terminated else sentences:
            sentence = sentence.strip()
            if len(re.findall(r'[ぁ-んァ-ヶ一-龠]', sentence)) >= minimum:
                paragraph.append((number, sentence))
    if paragraph:
        yield paragraph


def ending_runs(source, run=ENDING_RUN):
    """Japanese paragraphs where `run` or more consecutive sentences share the same ending."""
    return repeated_endings(ja_paragraphs(source), run)


def repeated_endings(groups, run):
    found = []
    for paragraph in groups:
        previous, length = None, 0
        for number, sentence in paragraph:
            form = ending_form(sentence)
            length = length + 1 if form and form == previous else 1
            previous = form
            if form and length >= run:
                found.append(row('ja-ending-run', number, f'{form}×{length}：{sentence[-40:]}。'))
    return found


BULLET = re.compile(r'^([ \t]*)(?:[-*+][ \t]+|\\item(?:\[[^\]\n]*\])?[ \t]+)(\S.*)')
COMMENT = re.compile(r'<!--.*?-->', re.S)
SLIDE_SOURCE = re.compile(
    r'(?m)^(?:[ \t]*(?:<!--|%)\s+ers-(?:reading|structure)\s+\{[^\n]*'
    r'"genre"\s*:\s*"(?:reading_deck|research_meeting|short_talk|seminar)"'
    r'|\\documentclass(?:\[[^\]\n]*\])?\{beamer\}|format:\s*(?:beamer|revealjs)\b)'
)


def bullet_lists(source):
    """Yield the lead and item lines of consecutive Markdown or TeX bullets."""
    visible = COMMENT.sub(lambda match: mask_spans(match[0], [(0, len(match[0]))]), fenced_prose(source))
    lead, groups = '', []
    for number, raw in enumerate(visible.splitlines(), 1):
        line = raw.strip()
        if match := BULLET.match(raw):
            width = len(match[1].expandtabs(4))
            while groups and width < groups[-1][0]:
                _, parent, items = groups.pop()
                yield parent, items
            if not groups or width > groups[-1][0]:
                parent = groups[-1][2][-1][1] if groups else lead
                groups.append((width, parent, []))
            groups[-1][2].append((number, match[2].rstrip()))
        elif not line or line == r'\begin{itemize}':
            continue
        elif (groups and not line.startswith(('\\', '#', '|', '>'))
              and len(raw[:len(raw) - len(raw.lstrip(' \t'))].expandtabs(4)) > groups[-1][0]):
            items = groups[-1][2]
            first, item = items[-1]
            items[-1] = first, item + ' ' + line
        else:
            for _, parent, items in reversed(groups):
                yield parent, items
            groups.clear()
            lead = '' if line.startswith(('#', '|', '>', '\\', '![', ':::')) else line
    for _, parent, items in reversed(groups):
        yield parent, items


def bullet_has_claim(text, *, allow_measure=True):
    tagger, mode = japanese_tokenizer()
    settings = dictionary()['japanese_prose']['list_item']
    tokens = [token for token in tagger.tokenize(text, mode) if token.part_of_speech()[0] not in settings['skip']]
    if not tokens:
        return False
    has_subject = any(token.surface() in settings['subject'] and token.part_of_speech()[0] == settings['particle']
                      for token in tokens)
    end = tokens[-1].part_of_speech()[0]
    if has_subject and end in settings['predicate']:
        return True
    if not allow_measure or end not in settings['nominal']:
        return False
    measured = (any(hit.lastgroup == 'quantity' for hit in TOKEN.finditer(text))
                or any(token.surface() in settings['fraction'] for token in tokens)
                or any(left.part_of_speech()[1] == settings['numeral']
                       and right.part_of_speech()[1] == settings['counter']
                       for left, right in zip(tokens, tokens[1:])))
    return measured


def bullet_rhythm(source, *, exempt=None):
    """Check Japanese prose lists and compare the final form of their items."""
    found = []
    policy_brief = source.startswith('## Page 1 | Decision\n')
    for lead, items in bullet_lists(source):
        if not any(lang_of(text) == 'ja' for _, text in items) or (exempt and exempt(items[0][0])):
            continue
        if all(re.match(r'[A-Z][\w.-]*\d (?:So what|Why so):', text) for _, text in items):
            continue
        if policy_brief and all(re.search(r' — [+-\u2212]\s*(?:\d|\.\d)', text) for _, text in items):
            policy_brief = False
            continue
        number, first = items[0]
        if len(items) < 3:
            found.append(row('ja-list-length', number, first))
        lead_body = re.sub(SENTENCE_END.pattern + r'$|[:\uff1a]$', '', lead)
        if (lead_body == lead or not any(ch.isalpha() for ch in lead_body)
                or (lang_of(lead_body) == 'ja' and not bullet_has_claim(lead_body, allow_measure=False))):
            found.append(row('ja-list-lead', number, first))
        endings = []
        for line, text in items:
            if lang_of(text) != 'ja':
                endings.append((line, ''))
                continue
            sentences = [(line, re.sub(SENTENCE_END.pattern + '$', '', sentence))
                         for _, _, sentence, _ in sentence_spans(text)]
            if not all(bullet_has_claim(sentence) for _, sentence in sentences):
                found.append(row('ja-list-item', line, text))
            found.extend(repeated_endings([sentences], ENDING_RUN))
            endings.append(sentences[-1])
        found.extend(repeated_endings([endings], ENDING_RUN))
    return found


def opening_subject(sentence, settings):
    tagger, mode = japanese_tokenizer()
    phrase = []
    sentence = re.sub(settings['opening_transition'], '', sentence)
    for token in tagger.tokenize(sentence, mode):
        surface, tag = token.surface(), token.part_of_speech()[0]
        if surface in settings['opening_subject'] and tag == settings['opening_particle'] and phrase:
            return ''.join(phrase) + surface
        if tag == settings['opening_space']:
            continue
        if not phrase and (tag == settings['opening_connective'] or surface in settings['opening_punctuation']):
            continue
        if tag in settings['opening_nominals'] or (phrase and surface in settings['opening_modifiers']):
            phrase.append(surface)
        else:
            return None
    return None


def opening_runs(source, run=ENDING_RUN):
    """Flag consecutive Japanese sentences that open with the same subject phrase."""
    visible = masked_prose(source, {'allowlist': [], 'sourced_block_quotes': True})
    found = []
    settings = dictionary()['japanese_prose']
    for paragraph in ja_paragraphs(visible, minimum=4):
        previous, length = None, 0
        for number, sentence in paragraph:
            phrase = opening_subject(sentence, settings)
            length = length + 1 if phrase and phrase == previous else 1
            previous = phrase
            if phrase and length >= run:
                found.append(row('ja-opening-run', number, f'{phrase}×{length}：{sentence[:40]}。'))
    return found


NOUN_CHAIN = 8
SHORT_SENTENCE = 30
THIN_SENTENCE = 20
THIN_LABEL = 40
THIN_LABELS = '結論|理由|原因|要点|結果|答え|目的|特徴|違い|ポイント|意味|効果|問い'
THIN_END = re.compile(r'[るたすだいうくぐぬぶむつ]$')
THIN_COPULA = re.compile(rf'(?:{THIN_LABELS})(?:は|とは)[、，,]?.*(?:である|です|だ)$')
THIN_ADVICE = 'Give the sentence its reason, size or condition in one clause, or set parallel items as a bullet list.'


def noun_chains(source, limit=NOUN_CHAIN, *, list_exempt=None):
    """Flag runs of at least `limit` nouns, affixes and list separators (「・」「、」「／」) outside code."""
    tagger, mode = japanese_tokenizer()
    found = []
    visible = masked_prose(source, {'allowlist': [], 'sourced_block_quotes': True})
    items = (((line, sentence) for _, _, sentence, _ in sentence_spans(text))
             for _, group in bullet_lists(visible) for line, text in group
             if lang_of(text) == 'ja' and not (list_exempt and list_exempt(line)))
    for paragraph in chain(ja_paragraphs(visible), items):
        for number, sentence in paragraph:
            run = longest = 0
            for token in tagger.tokenize(sentence, mode):
                pos = token.part_of_speech()
                if pos[0] in ('名詞', '接尾辞', '接頭辞') or token.surface() in ('・', '、', '／'):
                    run += 1
                    longest = max(longest, run)
                else:
                    run = 0
            if longest >= limit:
                found.append(row('ja-noun-chain', number, f'名詞{longest}語：{sentence[:60]}。'))
    return found


def short_runs(source, limit=SHORT_SENTENCE, run=3):
    """Japanese paragraphs with `run` consecutive sentences of `limit` characters or fewer."""
    found = []
    for paragraph in ja_paragraphs(source, minimum=4):
        length = 0
        for number, sentence in paragraph:
            length = length + 1 if len(sentence) <= limit else 0
            if length >= run:
                found.append(row('ja-short-run', number, f'{limit}字以下×{length}：{sentence}。'))
    return found


def thin_sentences(source, limit=THIN_SENTENCE, label=THIN_LABEL):
    """Flag short predicate sentences and labelled copulas without a numeral."""
    found = []
    tagger, mode = japanese_tokenizer()
    for paragraph in ja_paragraphs(source, minimum=1, terminated=True):
        for number, sentence in paragraph:
            size = len(sentence)
            if size > label or not THIN_END.search(sentence) or re.search(r'\d', sentence):
                continue
            if size > limit and not THIN_COPULA.fullmatch(sentence):
                continue
            tags = [token.part_of_speech() for token in tagger.tokenize(sentence, mode)]
            if tags[-1][0] in ('動詞', '助動詞', '形容詞', '形状詞') and all(tag[1] != '数詞' for tag in tags):
                found.append(dict(row('ja-thin-sentence', number, f'{size}字：{sentence}。'), advice=THIN_ADVICE))
    return found


LONG_SENTENCE = 90
NO_CHAIN = 5
NOUN_NO = re.compile(r'(?<=[一-龠ァ-ヶー0-9A-Za-z）)])の(?=[一-龠ァ-ヶA-Za-z0-9（(])')
KOTO_DE_ARU = re.compile(r'^[^，、]{0,30}?[はが][，、].{30,}こと(?:である|です)$')
OPENING_SHARE = 0.4
OPENING_SECTION = 5


def prose_sentences(source, *, list_exempt=None):
    """(section, line, sentence) for every Japanese prose or bullet sentence; headings, tables, quotes and code stay out."""
    visible = masked_prose(source, {'allowlist': [], 'sourced_block_quotes': True})
    section = 0
    for number, line in enumerate(visible.splitlines(), 1):
        text = line.strip()
        if text.startswith('#'):
            section += 1
            continue
        if not text or text.startswith(('|', '>', '<!--', '$$', '!')) or (list_exempt and list_exempt(number)):
            continue
        text = re.sub(r'^(?:[-*+]|\d+[.)])[ \t]+', '', text)
        text = re.sub(r'^\*\*[^*\n]*\*\*[ \t]*', '', text)
        for sentence in re.split(r'[。．！？]', text):
            sentence = sentence.strip()
            if len(re.findall(r'[ぁ-んァ-ヶ一-龠]', sentence)) >= 8:
                yield section, number, sentence


def long_sentences(source, limit=LONG_SENTENCE, *, list_exempt=None):
    """Flag Japanese sentences longer than `limit` characters."""
    sizes = [(number, sentence, len(re.sub(r'\s', '', sentence)))
             for _, number, sentence in prose_sentences(source, list_exempt=list_exempt)]
    return [row('ja-long-sentence', number, f'{size}字：{sentence[:40]}。') for number, sentence, size in sizes if size > limit]


def no_chains(source, limit=NO_CHAIN, *, list_exempt=None):
    """Flag Japanese sentences that join `limit` or more noun phrases with の."""
    return [row('ja-no-chain', number, f'の{len(NOUN_NO.findall(sentence))}回：{sentence[:50]}。')
            for _, number, sentence in prose_sentences(source, list_exempt=list_exempt)
            if len(NOUN_NO.findall(sentence)) >= limit]


def koto_de_aru(source, *, list_exempt=None):
    """Flag a topic plus a long clause closed by 「ことである」."""
    return [row('ja-koto-de-aru', number, sentence[:50] + '。')
            for _, number, sentence in prose_sentences(source, list_exempt=list_exempt) if KOTO_DE_ARU.match(sentence)]


LABEL_TOPIC = re.compile(r'^(?:[^，、。]{0,10}[のな])?(?:論点|問題|課題|目的|意義|狙い|焦点|争点|要点|結論|理由|原因|特徴|違い|意味|主張)(?:は|とは)[，、]')


def label_topics(source, *, list_exempt=None):
    """Flag a sentence whose subject is a label such as 論点 or 理由 and whose predicate restates the content."""
    return [row('ja-label-topic', number, sentence[:50] + '。')
            for _, number, sentence in prose_sentences(source, list_exempt=list_exempt)
            if LABEL_TOPIC.match(sentence) and not (len(sentence) <= THIN_LABEL and THIN_COPULA.fullmatch(sentence))]


def opening_share(source, share=OPENING_SHARE, size=OPENING_SECTION, *, list_exempt=None):
    """Flag a section whose sentences open with one subject phrase in `share` or more of its sentences."""
    settings = dictionary()['japanese_prose']
    sections = {}
    for section, number, sentence in prose_sentences(source, list_exempt=list_exempt):
        sections.setdefault(section, []).append((number, sentence))
    found = []
    for group in sections.values():
        if len(group) < size:
            continue
        phrases = [opening_subject(sentence, settings) for _, sentence in group]
        top = Counter(phrase for phrase in phrases if phrase).most_common(1)
        if top and top[0][1] / len(group) >= share and top[0][1] >= 3:
            number = next(number for (number, _), phrase in zip(group, phrases) if phrase == top[0][0])
            found.append(row('ja-opening-share', number, f'{top[0][0]}で始まる文が{len(group)}文中{top[0][1]}文。'))
    return found


ENDING_SENTENCES = 20
COPULA_SHARE = 0.08
PAST_SHARE = 0.08
POLITE_END = re.compile(r'(?:です|ます|でした|ました|ません|でしょう)$')
COPULAR_END = re.compile(r'(?:である|であった|となる|となった|にある|に当たる|に当たった)$')
PAST_END = re.compile(r'(?:た|だった)$')


def ending_balance(source, size=ENDING_SENTENCES, *, list_exempt=None):
    """Flag a research document in である style that has too few copular or past-form sentence endings."""
    sentences = [sentence for _, _, sentence in prose_sentences(source, list_exempt=list_exempt)]
    if (len(sentences) < size or sum(bool(POLITE_END.search(s)) for s in sentences) / len(sentences) >= 0.15
            or sum(bool(LABELLED.match(s)) for s in sentences) / len(sentences) >= 0.3):
        return []
    found = []
    for name, pattern, share in (('ja-ending-copula', COPULAR_END, COPULA_SHARE), ('ja-ending-past', PAST_END, PAST_SHARE)):
        count = sum(bool(pattern.search(s)) for s in sentences)
        if count / len(sentences) < share:
            found.append(row(name, 1, f'{len(sentences)}文中{count}文（{count / len(sentences):.0%}）が該当。'))
    return found


GENRE_DOCUMENT = re.compile(r'(?m)^\s*(?:<!--|%)\s+ers-(?:reading(?:-exemplar)?|structure)\s+\{')
AUTHOR_OPENING = re.compile(r'^著者(?:ら)?は')
CONNECTIVE_OPENING = re.compile(
    r'^(?:したがって|ここで|例えば|たとえば|以上|まず|そこで|すなわち|特に|とくに|そのため|つまり|このため|その結果|次に'
    r'|ところが|他方|逆に|このように|こうして|これに対して|これに対し|最後に|そして|ほかに|いずれも)[，、]?')
PASSIVE_END = re.compile(r'(?:れる|られる|れた|られた|れて|られて|れない)$')
# Shares in 51,000 sentences of Japanese economists' plain-style prose (quality/native_baseline.json): an opening of
# the authors as subject 0.01%, an opening connective 9% (the connectives that the lexicon leaves open), a passive
# ending 6.4%. The limits sit at a fraction of those rates.
AUTHOR_OPENING_MAX = 0.10
CONNECTIVE_OPENING_MIN = 0.03
PASSIVE_END_MIN = 0.02


def native_style(source, size=ENDING_SENTENCES, *, list_exempt=None):
    """Flag the English-shaped composition of a Japanese research document against native economists' prose."""
    sentences = [sentence for _, _, sentence in prose_sentences(source, list_exempt=list_exempt)]
    if (len(sentences) < size or sum(bool(POLITE_END.search(s)) for s in sentences) / len(sentences) >= 0.15
            or sum(bool(LABELLED.match(s)) for s in sentences) / len(sentences) >= 0.3):
        return []
    total, found = len(sentences), []
    authors = sum(bool(AUTHOR_OPENING.search(s)) for s in sentences)
    if authors / total > AUTHOR_OPENING_MAX:
        found.append(row('ja-author-subject', 1, f'{total}文中{authors}文（{authors / total:.0%}）が「著者は」で始まる。'))
    connectives = sum(bool(CONNECTIVE_OPENING.search(s)) for s in sentences)
    if connectives / total < CONNECTIVE_OPENING_MIN:
        found.append(row('ja-connective-share', 1, f'{total}文中{connectives}文（{connectives / total:.0%}）が接続語で始まる。'))
    passives = sum(bool(PASSIVE_END.search(s)) for s in sentences)
    if passives / total < PASSIVE_END_MIN:
        found.append(row('ja-passive-share', 1, f'{total}文中{passives}文（{passives / total:.0%}）が受け身で終わる。'))
    return found


def da_endings(source):
    """Flag the sentence-final copula in Japanese research prose."""
    visible = masked_prose(source, {'allowlist': [], 'sourced_block_quotes': True})
    tagger, mode = japanese_tokenizer()
    return [row('ja-da-ending', number, sentence[-40:] + '。')
            for paragraph in ja_paragraphs(visible, minimum=2) for number, sentence in paragraph
            if sentence.endswith('だ') and tagger.tokenize(sentence, mode)[-1].part_of_speech()[4] == '助動詞-ダ']


def ja_rhythm(source, *, list_exempt=None, slide_lists=False, thin_source=None):
    """Run the Japanese rhythm and calque checks for prose."""
    found = (ending_runs(source) + noun_chains(source, list_exempt=list_exempt) + short_runs(source)
             + read_calques(source, list_exempt=list_exempt)
             + da_endings(source) + opening_runs(source)
             + thin_sentences(source if thin_source is None else thin_source)
             + long_sentences(source, list_exempt=list_exempt) + no_chains(source, list_exempt=list_exempt)
             + koto_de_aru(source, list_exempt=list_exempt) + label_topics(source, list_exempt=list_exempt)
             + opening_share(source, list_exempt=list_exempt))
    if not slide_lists:
        found.extend(bullet_rhythm(source, exempt=list_exempt))
    if not slide_lists and GENRE_DOCUMENT.search(source):
        # Composition shares describe a research document of a registered genre, not generated reports or dashboards.
        found.extend(ending_balance(source, list_exempt=list_exempt) + native_style(source, list_exempt=list_exempt))
    advice = dictionary()['japanese_prose']['advice']
    return [dict(hit, advice=advice[hit['rule']]) if hit['rule'] in advice else hit for hit in found]


def delivery_rhythm(source, path):
    slide_lists = bool(SLIDE_SOURCE.search(source))
    thin_source = None
    if Path(path).suffix.lower() == '.tex':
        source = re.sub(r'(?m)^([ \t]*)\\item(?:\[[^\]\n]*\])?[ \t]+', r'\1- ', source)
        spans, thin_spans = [], []
        for start, end in protected_spans(source, {'allowlist': [], 'sourced_block_quotes': True}):
            if source[start:end] == r'\end{itemize}':
                continue
            token = TOKEN.match(source, start)
            quantity = token and token.lastgroup == 'quantity'
            # Keep quantities and inline math visible to the thin-sentence check.
            if not quantity and not (token and token[0] in ('$', r'\(')):
                thin_spans.append((start, end))
            if quantity and BULLET.match(source[source.rfind('\n', 0, start) + 1:]):
                continue
            spans.append((start, end))
        thin_source = mask_spans(source, thin_spans)
        source = mask_spans(source, spans)
    return [dict(hit, advice=hit.get('advice', CALQUE_ADVICE if hit['rule'] == 'ja-read-calque'
                                     else 'runtime/WRITING.md#3-expression-rules'))
            for hit in ja_rhythm(source, slide_lists=slide_lists, thin_source=thin_source)] if JA_CHAR.search(source) else []


def row(rule, line, text):
    return {'rule': rule, 'line': line, 'text': text}


def line_number(source, offset):
    return source.count('\n', 0, offset) + 1


def apply_edits(source, edits):
    parts, fixed, cursor = [], [], 0
    for start, end, rule, after in sorted(edits, key=lambda item: (item[0], -item[1], item[2])):
        if start < cursor:
            continue
        before = source[start:end]
        if before == after:
            continue
        parts.extend((source[cursor:start], after))
        fixed.append({'rule': rule, 'before': before, 'after': after})
        cursor = end
    parts.append(source[cursor:])
    return ''.join(parts), fixed


def lexical_delete(source, start, end, lang, stop, separator):
    """Find the deletion span and capitalization for a clause opener."""
    line_start = source.rfind('\n', 0, start) + 1
    left = source[line_start:start]
    boundary = re.search(r'(?:^|([.!?;:,。．！？；：、，]))[ \t]*(?:[-*+] +|\d+[.)] +)?$', left)
    if boundary is None:
        return None
    tail = (r'[ \t]*[,、，][ \t]*' if separator == 'comma' else r'[ \t]*')
    first = re.compile(tail + (r'(?=[A-Za-z])' if lang == 'en' else r'(?=[ぁ-ゖァ-ヺ一-鿿])'))
    match = first.match(source, end, stop)
    if not match:
        return None
    end = match.end()
    after = ''
    if lang == 'en' and boundary[1] not in (';', ':', ','):
        if source[end].islower():
            after = source[end].upper()
            end += 1
    return end, after


def lexical_replace(source, match, rule):
    lang = rule['language']
    for before, after in rule['contexts']:
        if lang == 'en':
            left = r'\b' + r'[ \t]+'.join(map(re.escape, before.split())) + r'[ \t]+$' if before else r'(?<![A-Za-z])[ \t]*$'
            right = r'[ \t]+' + r'[ \t]+'.join(map(re.escape, after.split())) + r'\b' if after else r'(?![ \t]+[A-Za-z])'
        else:
            left = re.escape(before) + '$' if before else r'(?<![ぁ-ゖァ-ヺー々〆〇㐀-䶿一-鿿])$'
            right = re.escape(after) if after else r'(?![ぁ-ゖァ-ヺー々〆〇㐀-䶿一-鿿])'
        prefix = source[max(0, match.start() - len(before) - 32):match.start()]
        if not before and lang == 'en' and re.search(r'[A-Za-z][ \t]+$', prefix):
            continue
        if re.search(left, prefix, re.I) and re.compile(right, re.I).match(source, match.end(), match.endpos):
            replacement = rule['replacement']
            if lang == 'en' and match.group()[0].isupper():
                replacement = replacement[0].upper() + replacement[1:]
            return replacement
    return None


def prose_edits(source, policy, action, *, matches=None):
    for rule, match in prose_matches(source, policy, action) if matches is None else matches:
        if rule['action'] != action:
            continue
        start, end = match_span(rule, match)
        if 'separator' in rule:
            edit = lexical_delete(source, start, end, rule['language'], match.endpos, rule['separator'])
            if edit is not None:
                yield start, edit[0], rule['id'], edit[1]
            continue
        if 'contexts' in rule:
            after = lexical_replace(source, match, rule)
            if after is not None:
                yield start, end, rule['id'], after
            continue
        after = match.expand(rule['replacement']) if action == 'replace' else ''
        if (rule['id'] == 'en-summary-opener' or rule.get('capitalize')) and source[end:end + 1].islower():
            after = source[end].upper()
            end += 1
        yield start, end, rule['id'], after


def python_undefined(source, path, tree):
    if ruff := shutil.which('ruff'):
        result = subprocess.run([ruff, 'check', '--isolated', '--select', 'F821,F823', '--output-format',
                                 'json', '--stdin-filename', str(path), '-'],
                                input=source, text=True, capture_output=True)
        if result.returncode not in (0, 1):
            raise ValueError(result.stderr.strip())
        for hit in json.loads(result.stdout):
            yield 'py-undefined-name', hit['location']['row'], hit['message']
        return

    # The compiler resolves closures and marks global/class namespace reads.
    # Use its instruction positions while symtable supplies module bindings.
    table = symtable.symtable(source, str(path), 'exec')
    names = set(dir(builtins)) | {'__file__', '__path__', '__package__', '__loader__', '__spec__', '__cached__'}
    names.update(symbol.get_name() for symbol in table.get_symbols()
                 if symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace())
    if any(isinstance(node, ast.ImportFrom) and any(name.name == '*' for name in node.names) for node in tree.body):
        return
    pending = [compile(tree, str(path), 'exec', dont_inherit=True)]
    scopes = []
    while pending:
        code = pending.pop()
        instructions = list(dis.get_instructions(code))
        scopes.append(instructions)
        pending.extend(value for value in code.co_consts if isinstance(value, CodeType))
        names.update(op.argval for op in instructions if op.opname == 'STORE_GLOBAL')
    for instructions in scopes:
        local = {op.argval for op in instructions if op.opname == 'STORE_NAME'} | {'__annotations__'}
        for op in instructions:
            if op.opname in ('LOAD_GLOBAL', 'LOAD_NAME') and op.argval not in names \
                    and not (op.opname == 'LOAD_NAME' and op.argval in local):
                yield 'py-undefined-name', op.positions.lineno or 1, f'Undefined name {op.argval!r}'


def python_findings(source, path):
    try:
        tree = ast.parse(source, filename=str(path))
        compile(tree, str(path), 'exec', dont_inherit=True)
    except SyntaxError as error:
        return [('py-syntax', error.lineno or 1, error.msg)], []

    candidates = []
    for node in ast.walk(tree):
        for _, suite in ast.iter_fields(node):
            if isinstance(suite, list):
                returned = False
                for child in suite:
                    if returned and isinstance(child, ast.Pass):
                        candidates.append(('py-unreachable-pass', child.lineno))
                    returned = returned or isinstance(child, ast.Return)
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    candidates.extend(('py-todo-placeholder', token.start[0]) for token in tokens if token.type == tokenize.COMMENT)
    return list(python_undefined(source, path, tree)), candidates


def r_findings(source, path):
    script = ('d <- utils::getParseData(parse(file=commandArgs(TRUE)[1], keep.source=TRUE, encoding="UTF-8")); '
              'cat(d$line1[d$token == "COMMENT"], sep="\\n")')
    try:
        result = subprocess.run(['Rscript', '--vanilla', '-e', script, str(path.resolve())],
                                text=True, capture_output=True, env={**os.environ, 'LANGUAGE': 'C'})
    except FileNotFoundError as error:
        raise ValueError('R syntax checking requires Rscript on PATH.') from error
    if result.returncode:
        location = re.search(r':(\d+):\d+:', result.stderr)
        return [('r-syntax', int(location[1]) if location else 1, result.stderr.strip())], []
    return [], [('r-todo-placeholder', int(line)) for line in result.stdout.split() if line.isdigit()]


SQL_TOKEN = re.compile(r"""--[^\r\n]*|/\*|'(?:''|\\.|[^'])*'|"(?:""|[^"])*"|\$(?:[A-Za-z_]\w*)?\$""", re.S)


def sql_findings(source, path):
    try:
        import duckdb
    except ImportError as error:
        raise ValueError('SQL syntax checking requires the DuckDB Python package.') from error
    try:
        with duckdb.connect(':memory:') as connection:
            connection.extract_statements(source)
    except duckdb.ParserException as error:
        location = re.search(r'\bLINE (\d+):', str(error))
        return [('sql-syntax', int(location[1]) if location else 1, str(error))], []

    candidates = []
    cursor = 0
    while token := SQL_TOKEN.search(source, cursor):
        value, cursor = token.group(), token.end()
        if value.startswith('--'):
            candidates.append(('sql-todo-placeholder', line_number(source, token.start())))
        elif value.startswith('$'):
            end = source.find(value, cursor)
            if end >= 0:
                cursor = end + len(value)
        elif value == '/*':
            depth = 1
            for marker in re.compile(r'/\*|\*/').finditer(source, cursor):
                depth += 1 if marker.group() == '/*' else -1
                if depth == 0:
                    cursor = marker.end()
                    break
    return [], candidates


def code_matches(source, path, policy):
    language = CODE[path.suffix.lower()]
    rules = {rule['id']: rule for rule in policy['rules'] if rule['language'] == language}
    diagnostics, candidates = {
        'code-py': python_findings, 'code-r': r_findings, 'code-sql': sql_findings,
    }[language](source, path)
    flags = [row(rule, line, text) for rule, line, text in diagnostics
             if rule in rules and rules[rule]['action'] == 'flag' and re.search(rules[rule]['pattern'], text)]
    lines = source.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    edits = []
    for rule, number in candidates:
        if rule not in rules:
            continue
        match = re.fullmatch(rules[rule]['pattern'], lines[number - 1], re.I)
        if match and rules[rule]['action'] == 'delete':
            edits.append((starts[number - 1], starts[number], rule, ''))
        elif match and rules[rule]['action'] == 'flag':
            flags.append(row(rule, number, match.group().rstrip('\r\n')))
    return flags, edits


def file_text(path):
    return path.read_bytes().decode('utf-8')


def write_change(path, before, after):
    if before == after:
        return
    target = path.resolve(strict=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(after.encode('utf-8'))
            stream.close()
            temp.chmod(target.stat().st_mode & 0o777)
            if file_text(target) != before:
                raise ValueError(f'File changed during slop scan: {path}')
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)


def fix(source, path, policy=None, *, inspect=False):
    path = Path(path)
    policy = dictionary() if policy is None else policy
    policy = {**policy, 'sourced_block_quotes': True}
    review = []
    if path.suffix.lower() in CODE:
        flags, edits = code_matches(source, path, policy)
        cleaned, fixed = apply_edits(source, edits)
        if fixed:
            # Diagnostics refer to the saved file after line deletions.
            removed = Counter(line_number(source, start) for start, _, rule, _ in set(edits)
                              if any(item['rule'] == rule for item in fixed))
            flags = [dict(hit, line=hit['line'] - sum(count for line, count in removed.items() if line < hit['line']))
                     for hit in flags]
    else:
        def scan(text):
            spans = protected_spans(text, policy)
            return [pair for action in ('replace', 'delete', 'flag')
                    for pair in prose_matches(text, policy, action, spans=spans)]

        matches = scan(source)
        cleaned, replaced = apply_edits(source, prose_edits(source, policy, 'replace', matches=matches))
        if cleaned != source:
            matches = scan(cleaned)
        after, deleted = apply_edits(cleaned, prose_edits(cleaned, policy, 'delete', matches=matches))
        if after != cleaned:
            matches = scan(after)
        cleaned, fixed = after, replaced + deleted
        flags = [
            {**row(rule['id'], line_number(cleaned, start), cleaned[start:end]),
             **{key: rule[key] for key in ('category', 'advice') if key in rule}}
            for rule, match in matches if rule['action'] == 'flag'
            for start, end in [match_span(rule, match)]
        ]
        if inspect:
            for hit in inspect_source(path, cleaned, policy):
                action = hit['action']
                if action in ('flag', 'review'):
                    start, end = hit['start'], hit['end']
                    entry = row(hit['rule_id'], line_number(cleaned, start), cleaned[start:end])
                    if 'category' in hit:
                        entry['category'] = hit['category']
                    (review if action == 'review' else flags).append(entry)
            flags = list({(hit['rule'], hit['line'], hit['text']): hit for hit in flags}.values())
    order = lambda hit: (hit['line'], hit['rule'], hit['text'])
    return cleaned, {'file': str(path), 'fixed': fixed,
                     'flagged': sorted(flags, key=order),
                     **({'review': sorted(review, key=order)} if inspect else {})}


SENTENCE_END = re.compile(
    r'(?:[。！？!?]+|(?<!\d)[.．]+|[.．]+(?!\d))[」』）)”’"\]_*]*')
PROSE_LAYOUT = re.compile(r'(?m)^(?:[ \t]*$|[ \t]*(?:#{1,6}\s|[|>]|[-*+]\s|\d+[.)]\s|\\(?:begin|end|section|item)\b))')
CONTENT_OVERLAP = 0.65


def sentence_spans(text):
    """Split prose without treating a decimal point as a sentence boundary."""
    start = 0
    for end in SENTENCE_END.finditer(text):
        stop = end.end()
        if end[0] == '.' and text[stop:].strip():
            left, right = text[start:end.start()], text[stop:]
            if (re.search(r'\b(?:e\.g|i\.e|et al|Fig|Dr|Mr|Ms|vs)$', left)
                    or len(right) >= 2 and right[1] == '.' and left.endswith(('e', 'i')) and right[0] in 'ge'):
                continue
        segment = text[start:stop]
        if segment.strip():
            yield stop - len(segment.lstrip()), stop, segment.strip(), True
        start = stop
    segment = text[start:]
    if segment.strip():
        yield len(text) - len(segment.lstrip()), len(text.rstrip()), segment.strip(), False


def prose_units(source):
    """Return sentence spans, treating a heading as its own unit."""
    visible = fenced_prose(source)
    start = 0
    for line in PROSE_LAYOUT.finditer(visible):
        if line.start() < start:
            continue
        for left, right, text, _ in sentence_spans(source[start:line.start()]):
            yield start + left, start + right, text
        stop = source.find('\n', line.start())
        stop = len(source) if stop < 0 else stop
        if visible[line.start():stop].strip():
            yield line.start(), stop, source[line.start():stop]
        start = min(stop + 1, len(source))
    for left, right, text, _ in sentence_spans(source[start:]):
        yield start + left, start + right, text


def content_words(text, lang=None):
    text = unicodedata.normalize('NFKC', masked_prose(text, {'allowlist': [], 'sourced_block_quotes': True}))
    return {lemma.casefold() for lemma, surface, tag, _, _ in style_tokens(lang or lang_of(text), text)
            if (tag in CONTENT or tag == 'x' and surface.isalpha())
            and lemma not in {'する', 'ある', 'なる', 'be', 'is', 'are', 'was', 'were',
                              'したがって', 'そのため', 'その結果', 'すなわち', '次に',
                              'therefore', 'thus', 'consequently', 'next'}}


def content_overlap(left, right):
    return len(left & right) / len(left | right) if left and right else 0


def delete_flagged(source, policy):
    hits = [match_span(rule, match) for rule, match in prose_matches(source, policy, 'flag')]
    if not hits:
        return source, []
    deleted = [(start, end, text) for start, end, text in prose_units(source)
               if any(start < right and left < end for left, right in hits)]
    for start, end, _ in reversed(deleted):
        # Remove one separating space when a sentence begins a line.
        if start == 0 or source[start - 1] == '\n':
            while end < len(source) and source[end] in ' \t':
                end += 1
        elif source[start - 1] in ' \t':
            start -= 1
        source = source[:start] + source[end:]
    return source, [text for _, _, text in deleted]


def returned_sentences(source, previous):
    def words_and_quantities(text):
        return content_words(text) | {
            match[0] for match in TOKEN.finditer(fenced_prose(text)) if match.lastgroup == 'quantity'
        }

    unchanged = Counter(previous['retained'])
    deleted = [(text, words_and_quantities(text)) for text in previous['deleted']]
    for start, _, text in prose_units(source):
        if unchanged[text]:
            unchanged[text] -= 1
            continue
        words = words_and_quantities(text)
        if any(text == prior or content_overlap(words, prior_words) >= CONTENT_OVERLAP
               for prior, prior_words in deleted):
            yield row('prose-paraphrase-return', line_number(source, start), text)


def fix_deliverables(source, path, artifacts=(), *, inspect=False, previous=None):
    policy = delivery_policy()

    def repair(text, target):
        original = text
        text, findings = fix(text, target, policy, inspect=inspect)
        if Path(target).suffix.lower() in CODE:
            return text, findings
        text, deleted = delete_flagged(text, policy)
        if prior := (previous or {}).get(str(target)):
            findings['flagged'].extend(returned_sentences(original, prior))
        if deleted:
            findings['deletion'] = {'deleted': deleted, 'retained': [unit for _, _, unit in prose_units(text)]}
        findings['flagged'].extend(delivery_rhythm(text, target))
        return text, findings

    cleaned, final = repair(source, path)
    staged, reports = [], [final]
    for artifact in artifacts:
        before = file_text(artifact)
        after, report = repair(before, artifact)
        staged.append((artifact, before, after))
        reports.append(report)
    for change in staged:
        write_change(*change)
    return cleaned, reports


def count(paths, *, policy=None):
    policy = dictionary() if policy is None else policy
    by_rule, review = Counter(), Counter()
    block = 0
    for path in paths:
        source = file_text(path)
        if path.suffix.lower() in CODE:
            flags, edits = code_matches(source, path, policy)
            by_rule.update(hit['rule'] for hit in flags)
            by_rule.update(rule for _, _, rule, _ in edits)
            block += len(flags)
        else:
            for rule, _ in prose_matches(source, policy):
                if rule['action'] == 'review':
                    review[rule['id']] += 1
                else:
                    by_rule[rule['id']] += 1
                    block += rule['action'] == 'flag'
    return {'total': sum(by_rule.values()), 'block': block, 'by_rule': dict(sorted(by_rule.items())),
            'review': sum(review.values()), 'review_by_rule': dict(sorted(review.items()))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    count_parser = commands.add_parser('count')
    count_parser.add_argument('--max-block', type=int, help='Fail above this many blocking hits')
    count_parser.add_argument('files', nargs='+', type=Path)
    fix_parser = commands.add_parser('fix')
    fix_parser.add_argument('--inspect', action='store_true', help='Report review findings')
    fix_parser.add_argument('files', nargs='+', type=Path)
    args = parser.parse_args(argv)
    try:
        for path in args.files:
            if path.suffix.lower() not in PROSE | CODE.keys():
                raise ValueError(f'Unsupported slop file type: {path}')
        if args.command == 'count':
            report = count(args.files)
            print(json.dumps(report, ensure_ascii=False))
            if args.max_block is not None and report['block'] > args.max_block:
                raise ValueError(f"{report['block']} blocking hits exceed the limit of {args.max_block}")
        else:
            blocked = False
            for path in args.files:
                before = file_text(path)
                policy = delivery_policy() if args.inspect else None
                initial = count([path]) if args.inspect else None
                after, report = fix(before, path, policy, inspect=args.inspect)
                if args.inspect:
                    if path.suffix.lower() in PROSE:
                        report['flagged'].extend(delivery_rhythm(after, path))
                    blocked |= bool(report['flagged'])
                    report.update(initial=initial, sha256=hashlib.sha256(after.encode('utf-8')).hexdigest(),
                                  file=str(path.resolve()), policy='quality/prose_rules.md',
                                  recheck=[sys.executable, str(Path(__file__).resolve()), 'fix', '--inspect', str(path.resolve())])
                write_change(path, before, after)
                print(json.dumps(report, ensure_ascii=False))
            return int(blocked)
    except (OSError, ValueError, LookupError) as error:
        parser.exit(2 if args.command == 'fix' and args.inspect else 1, f'slop: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
