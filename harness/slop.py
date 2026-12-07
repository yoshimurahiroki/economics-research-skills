#!/usr/bin/env python3
"""Fix dictionary-named slop, count remaining prose and code findings, and review manuscripts read-only (`review`)."""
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
import atexit
import sys
import symtable
import tempfile
import tokenize
import unicodedata
from collections import Counter, defaultdict
from bisect import bisect_left, bisect_right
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
    r'|(?P<quote>[“‘「『«‹＂＇"]|(?<![^\s(\[{–—])\x27(?=\w))'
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
ACADEMIC_TOKEN = re.compile(TOKEN.pattern.replace(r'|(?P<url>',
    r'|(?P<html_comment>(?s:<!--.*?-->|<\?.*?\?>)|<![A-Za-z][^>]*>)'
    r'|(?P<html_tag></?[A-Za-z][A-Za-z0-9:.-]*(?:\s+(?:[^\"\'<>]|\"[^\"]*\"|\'[^\']*\')*)?\s*/?>)'
    r'|(?P<doi>(?<![A-Za-z0-9_/])(?:doi:[ \t]*)?10\.\d{4,9}/[A-Za-z0-9._;()/:+\-]+)'
    r'|(?P<footnote_ref>\[\^[^\]\r\n]+\])|(?P<url>'), TOKEN.flags)
ACADEMIC_ENVIRONMENT = re.compile(ENVIRONMENT.pattern.replace('minted)',
    'minted|tabularx?|longtable|table|quote|quotation)'))
QUOTES = {'“': '”', '‘': '’', '「': '」', '『': '』', '«': '»', '‹': '›', '＂': '＂', '＇': '＇', '"': '"', "'": "'"}


@lru_cache(maxsize=1)
def local_checks_module():
    scanner = next(path for path in (HERE / 'local_checks.py', HERE / 'LOCAL_CHECKS.py') if path.is_file())
    spec = importlib.util.spec_from_file_location('ers_slop_inspector', scanner)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inspect_source(path, source, policy):
    module = local_checks_module()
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


def tex_end(source, start, end, *, academic=False):
    command = source[start:end]
    if command in (r'\[', r'\('):
        closer = r'\]' if command == r'\[' else r'\)'
        close = source.find(closer, end)
        return close + len(closer) if close >= 0 else end
    environment = (ACADEMIC_ENVIRONMENT if academic else ENVIRONMENT).match(source, start)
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


def token_end(source, token, *, academic=False):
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
        return tex_end(source, start, end, academic=academic)
    if kind == 'quote':
        closer = re.escape(QUOTES[value])
        # A quoted legal or empirical criterion can itself contain a quoted
        # term. Match paired delimiters at their nesting depth.
        if value in ('「', '『', '“', '‘', '«', '‹'):
            depth = 1
            for mark in re.finditer(re.escape(value) + '|' + closer, source[end:]):
                depth += 1 if mark[0] == value else -1
                if depth == 0:
                    return end + mark.end()
            return start
        if value in ("'", '"', '＂', '＇'):
            # An ASCII single quote closing a quotation cannot be an apostrophe.
            close = re.compile(r'(?<!\\)' + closer + (r'(?!\w)' if value == "'" else ''))
        else:
            close = re.compile(closer)
        limit = len(source)
        if value in ("'", '"', '＂', '＇'):
            # ASCII quotes pair within one paragraph; an apostrophe left open would otherwise hide
            # every sentence up to the next stray quote mark from the checks.
            paragraph = source.find('\n\n', end)
            limit = min(paragraph if paragraph >= 0 else limit, end + 400)
        match = close.search(source, end, limit)
        return match.end() if match else start
    if kind == 'url' and value == '](':
        return group_end(source, end - 1)
    return end


def protection_records(source, policy, *, academic=True):
    """Lexical intervals and reasons, in the supplied text's character coordinates."""
    spans = []
    cursor = 0
    tokenizer = ACADEMIC_TOKEN if academic else TOKEN
    environment_pattern = ACADEMIC_ENVIRONMENT if academic else ENVIRONMENT
    while token := tokenizer.search(source, cursor):
        end = token_end(source, token, academic=academic)
        if token.lastgroup == 'block_quote' and policy.get('sourced_block_quotes'):
            after = re.match(r'\n(?:[ \t]*\n)?([^\n]+)', source[end:])
            attribution = after[1] if after else ''
            locator = r'https?://|\[@[\w:.-]+\]|(?:出典|Source)[:：]\s*\S'
            if not re.search(locator, token.group() + '\n' + attribution, re.I):
                cursor = token.start() + token.group().find('>') + 1
                continue
        if end > token.start():
            kind = token.lastgroup
            if academic and kind == 'dollars' and source[end - 1:end] != '$':
                kind = 'quantity'
            if kind == 'tex':
                environment = environment_pattern.match(source, token.start())
                name = token.group().lstrip('\\').rstrip('*')
                if environment:
                    env = environment[1].rstrip('*')
                    kind = ('table' if env.startswith(('tabular', 'table', 'longtable')) else
                            'quote' if env in ('quote', 'quotation') else
                            'code' if env in ('verbatim', 'Verbatim', 'lstlisting', 'minted') else 'math')
                elif name in ('[', '('):
                    kind = 'math'
                elif name in ('verb',):
                    kind = 'code'
                elif name in ('footnote', 'footnotetext', 'footnotemark'):
                    kind = 'tex_footnote'
                elif name in ('section', 'subsection', 'subsubsection', 'paragraph', 'chapter', 'title',
                              'emph', 'textbf', 'textit', 'textnormal', 'textsc', 'textsf', 'textrm', 'caption'):
                    kind = 'tex_markup'
                else:
                    kind = 'tex_hidden'
            spans.append((token.start(), end, kind))
            # A visible TeX argument or table/quotation environment can contain
            # further invisible material. Its outer legacy protection remains.
            if academic and token.lastgroup == 'tex' and kind in ('tex_markup', 'table', 'quote'):
                cursor = token.end()
                continue
        cursor = max(end, token.end())
    for entry in policy['allowlist']:
        spans.extend((*match.span(), 'allowlist') for match in re.finditer(entry['pattern'], source, re.I))
    return spans


def source_view(raw, path='draft.md', policy=None, *, genre=None):
    """Academic display, exclusions and original coordinates from fixed UTF-8 input."""
    return local_checks_module().source_view(raw, path, dictionary() if policy is None else policy,
                                            genre=genre, protection=protection_records)


def protected_spans(source, policy):
    """Compatibility adapter: input characters retain their original offsets."""
    return local_checks_module().merge_intervals(protection_records(source, policy, academic=False))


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


class PerceptronTagger:
    """NLTK 3.9's English averaged perceptron (nltk.tag.perceptron.PerceptronTagger(lang='eng').tag), read from the
    same JSON model. Importing nltk loads scipy and scikit-learn, about 2 s for each process that counts prose."""
    START = ['-START-', '-START2-']
    END = ['-END-', '-END2-']
    MODEL = 'taggers/averaged_perceptron_tagger_eng'

    def __init__(self, folder):
        def load(attr):
            return json.loads((folder / f'averaged_perceptron_tagger_eng.{attr}.json').read_text(encoding='utf-8'))
        self.weights, self.tagdict, self.classes = load('weights'), load('tagdict'), set(load('classes'))

    @staticmethod
    def normalize(word):
        if '-' in word and word[0] != '-':
            return '!HYPHEN'
        if word.isdigit() and len(word) == 4:
            return '!YEAR'
        if word and word[0].isdigit():
            return '!DIGITS'
        return word.lower()

    def predict(self, features):
        scores = defaultdict(float)
        for feat, value in features.items():
            if feat not in self.weights or value == 0:
                continue
            for label, weight in self.weights[feat].items():
                scores[label] += value * weight
        return max(self.classes, key=lambda label: (scores[label], label))

    def tag(self, tokens):
        prev, prev2 = self.START
        context = self.START + [self.normalize(word) for word in tokens] + self.END
        output = []
        for i, word in enumerate(tokens):
            tag = self.tagdict.get(word)
            if not tag:
                j = i + len(self.START)
                features = defaultdict(int)
                for parts in (('bias',), ('i suffix', word[-3:]), ('i pref1', word[0] if word else ''),
                              ('i-1 tag', prev), ('i-2 tag', prev2), ('i tag+i-2 tag', prev, prev2),
                              ('i word', context[j]), ('i-1 tag+i word', prev, context[j]),
                              ('i-1 word', context[j - 1]), ('i-1 suffix', context[j - 1][-3:]),
                              ('i-2 word', context[j - 2]), ('i+1 word', context[j + 1]),
                              ('i+1 suffix', context[j + 1][-3:]), ('i+2 word', context[j + 2])):
                    features[' '.join(parts)] += 1
                tag = self.predict(features)
            output.append((word, tag))
            prev2, prev = prev, tag
        return output


def nltk_data_dirs():
    """NLTK's data search order (nltk.data.path) with the repository cache first."""
    dirs = [HERE.parent / '.cache/nltk_data'] + [Path(d) for d in os.environ.get('NLTK_DATA', '').split(os.pathsep) if d]
    if os.path.expanduser('~/') != '~/':
        dirs.append(Path(os.path.expanduser('~/nltk_data')))
    return dirs + [Path(sys.prefix, 'nltk_data'), Path(sys.prefix, 'share', 'nltk_data'), Path(sys.prefix, 'lib', 'nltk_data'),
                   Path('/usr/share/nltk_data'), Path('/usr/local/share/nltk_data'), Path('/usr/lib/nltk_data'),
                   Path('/usr/local/lib/nltk_data')]


@lru_cache(maxsize=1)
def english_tagger():
    for folder in nltk_data_dirs():
        if (folder / PerceptronTagger.MODEL / 'averaged_perceptron_tagger_eng.weights.json').is_file():
            return PerceptronTagger(folder / PerceptronTagger.MODEL)
    import nltk  # the model sits in a zip archive or another NLTK data location
    nltk.data.path.insert(0, str(HERE.parent / '.cache/nltk_data'))
    try:
        return nltk.PerceptronTagger()
    except LookupError as exc:
        raise LookupError(f'{exc}\nSet NLTK_DATA to the folder that holds the English POS model (a project may keep it '
                          'in .cache/nltk_data), or run make lexicon-deps from the repository root to install it.') from exc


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


ACADEMIC_MAIL_GENRES = frozenset(('coauthor_request', 'referee_correspondence'))
# A number alone (an observation year, table number or sample size) is not
# evidence of an evaluation. These are clues to a stated comparison, not a
# verification of the estimate or of the underlying causal claim.
ACADEMIC_EFFECT = re.compile(
    r'推定(?:値|係数|差|結果)?|係数|効果(?:量)?|標準誤差|信頼区間|厚生|便益|費用|'
    r'賃金|雇用|所得|価格|売上|利益|生産性|確率|弾力性|税収|失業|参入率|死亡率|支出|比率|'
    r'標本数|回答数|調査規模|推定対象数')
ACADEMIC_MAGNITUDE = re.compile(
    r'[−+\-]?[0-9０-９]+(?:[.．][0-9０-９]+)?[ \t]*(?:[%％]|ポイント|倍|割|円|万円|億円|人|件|単位)|'
    r'(?:係数|効果量|推定値|標準誤差|差|ATT|ATE|ITT|LATE)[ \t]*(?:は|が|[:：=＝])?[ \t]*[−+\-]?[0-9０-９]+(?:[.．][0-9０-９]+)?|'
    r'[0-9０-９]+[.．][0-9０-９]+[ \t]*(?:から|に|だけ|の差)')
# Results require a measured quantity, not merely a date, table number or
# sample size. Decimal estimates, test values and outcome units are clues
# to the presence of numerical evidence; the check does not validate them.
RESULT_NUMBER = re.compile(
    r'(?:\b(?:p(?:[ -]?value)?|t|F|z|SE|ATT|ATE|ITT|LATE|RMSE)\s*[=:：<≤>≥＝]\s*'
    r'[−+\-]?[0-9０-９]+(?:[.．][0-9０-９]+)?'
    r'|(?:推定値|係数|効果量|標準誤差|検定値|変化幅|変化率|差)\s*(?:は|が|[:：=＝])?\s*'
    r'[−+\-]?[0-9０-９]+(?:[.．][0-9０-９]+)?'
    r'|[−+\-]?[0-9０-９]+[.．][0-9０-９]+'
    r'|[−+\-]?[0-9０-９]+\s*(?:[%％]|ポイント|pp\b|円|ドル|日(?:分|間)?|倍|割|'
    r'percentage points?\b|days?\b|percent\b)'
    r'|[0-9０-９]+\s*(?:から|→|to\s+)[ \t]*[0-9０-９]+)', re.I)

ACADEMIC_COMPARISON = re.compile(
    r'より|比べ|比較|に対し|対照群|処置群|基準(?:年|値)|前年比|前期比|差は|差が|'
    r'増(?:加|え)|減(?:少|っ)|低下|上昇|高(?:い|く|ま)|下(?:が|げ)|上(?:が|げ)|'
    r'縮小|拡大|最大|最小|順位|第[一二三四五六七八九十0-9]+位')
ACADEMIC_IDENTIFICATION = re.compile(
    r'無作為割付|ランダム割付|ランダム化(?:比較)?実験|自然実験|差の差(?:法)?|操作変数(?:法)?|'
    r'回帰不連続(?:デザイン)?|識別(?:仮定|条件|した)|外生(?:的)?変動|\b(?:RCT|DID|RDD|IV)\b', re.I)
ACADEMIC_CITATION = re.compile(r'\[@[^\]\n]+\]|[（(][^）)\n]{1,70}(?:19|20)\d{2}[a-z]?[^）)\n]{0,30}[）)]|'
                               r'表\s*\d+|図\s*\d+')
ACADEMIC_HEADINGS = re.compile(
    r'(?m)^[ \t]*#{1,6}[ \t]+(?P<md>[^\n]+?)\s*$|'
    r'^[ \t]*\\(?:sub)*section\*?(?:\[[^\]\n]*\])?\{(?P<tex>[^{}\n]+)\}[ \t]*$')
ACADEMIC_PLAIN_TEX_HEADING = re.compile(
    r'\\(?:sub)*section\*?(?:\[[^\]\n]*\])?\{(?P<title>[^{}$\\\x60「」『』<>\n]+)\}')
ACADEMIC_CLAUSE_BREAK = re.compile(r'[、，,][ \t]*(?:しかし|だが|一方|ところが|他方|それでも|'
                                   r'また|なお|その一方で)|(?:[たるい]が|ものの|けれども?|けど)[、，,]|[；;]')
ACADEMIC_POLITE = re.compile(
    r'^(?:お世話になっております|お疲れ様(?:です|でした)|こんにちは|こんばんは|'
    r'承知(?:しました|いたしました)|かしこまりました|'
    r'ご(?:質問|指摘|確認|返信|連絡)ありがとうございます|'
    r'ご確認(?:のほど)?(?:よろしく)?お願いいたします|'
    r'どうぞよろしくお願いいたします|(?:ご)?参考になれば幸い(?:です|に存じます)?|'
    r'お役に立てれば幸い(?:です|に存じます)?|よろしくお願(?:い|ひ)(?:い)?たします|'
    r'ご検討(?:のほど)?よろしくお願いいたします)[。．！! \t]*$')
ACADEMIC_RESEARCH_OFFER = re.compile(
    r'(?:必要であれば|必要なら|必要でしたら|ご希望があれば|ご要望があれば|よろしければ)'
    r'[^。．！？\n]{0,45}(?:推定|再推定|再計算|追加検証|頑健性|'
    r'ロバストネス|原稿|識別|標準誤差|データ|集計|表\s*\d+)[^。．！？\n]{0,45}'
    r'(?:実施|送付|共有|提出|確認|修正|再現|報告|計算|推定|作成|提供|追加)(?:します|いたします)')


class AcademicLexicalContext:
    """Context for ambiguous lexical hits with coordinates in the R1 source.

    Rule triggers and literal exceptions live in the dictionary. The few
    checks needing neighbouring prose (genre, heading body, evidence) use
    this shared, read-only context. No inference or evidence is manufactured.
    """

    def __init__(self, source, spans, genre=None, required_headings=(), selection=None):
        self.source = source
        self.spans = spans
        self.ends = [right for _, right in spans]
        # Keep quantities/citations as textual clues. Never count a number in
        # a code block, quoted passage, URL or formula as supporting evidence.
        self.visible = mask_spans(source, [(left, right) for left, right in spans
                                           if not self.evidence_token(source[left:right])])
        self.boundaries = [0] + [m.end() for m in re.finditer(
            r'\n|[。！？!?]|(?<!\d)[.．]|[.．](?!\d)', self.visible)] + [len(source)]
        self.genre = genre
        self.required_headings = required_headings
        self.selection = selection
        self._heading_matches = None
        self._genre_info = None

    @staticmethod
    def evidence_token(text):
        match = TOKEN.fullmatch(text)
        return match is not None and match.lastgroup in ('quantity', 'citation')

    def genre_info(self):
        if self._genre_info is None:
            genres = structure_genres()
            explicit = self.selection.get('genre') if self.selection is not None else self.genre
            try:
                self._genre_info = genres.identify_genre(explicit, manuscript=self.source)
            except (ValueError, json.JSONDecodeError):
                self._genre_info = {'genre': None, 'provenance': 'unknown'}
        return self._genre_info

    def sentence(self, start, end):
        left = self.boundaries[bisect_right(self.boundaries, start) - 1]
        right = self.boundaries[min(bisect_left(self.boundaries, end), len(self.boundaries) - 1)]
        # A hit reaching a sentence stop belongs to that sentence.
        return left, right, self.visible[left:right]

    def details(self, start, end):
        left, right, _ = self.sentence(start, end)
        return self.source[max(left, start - 180):min(right, end + 180)].strip()

    @staticmethod
    def measured_comparison(text):
        return bool(ACADEMIC_EFFECT.search(text) and ACADEMIC_MAGNITUDE.search(text)
                    and ACADEMIC_COMPARISON.search(text))

    def plain_tex_heading(self, start, end):
        """Consult a visible simple TeX title without allowing edits to its macro.

        The exact enclosing protected interval must be a heading macro, not
        a fenced example, formula, quotation or nested command.
        """
        index = bisect_right(self.ends, start)
        if index == len(self.spans):
            return False
        left, right = self.spans[index]
        macro = ACADEMIC_PLAIN_TEX_HEADING.fullmatch(self.source[left:right])
        if not macro:
            return False
        a, b = macro.span('title')
        return left + a <= start < end <= left + b

    def heading_reason(self, start, end):
        if self._heading_matches is None:
            self._heading_matches = [
                heading for heading in ACADEMIC_HEADINGS.finditer(self.source)
                if ((heading['md'] is not None and self.visible[slice(*heading.span('md'))].strip())
                    or (heading['tex'] is not None and self.plain_tex_heading(*heading.span('tex'))))]
        for i, heading in enumerate(self._heading_matches):
            title = heading.group('md') or heading.group('tex')
            group = 'md' if heading.group('md') is not None else 'tex'
            a, b = heading.span(group)
            if a <= start and end <= b:
                title = title.strip().strip('#').strip().strip('*_').strip()
                clean = structure_title(title)
                allowed = structural_headings(self.genre_info()['genre'], self.required_headings, self.selection)
                if clean in allowed or clean in ('introduction', 'はじめに', 'introduction and background'):
                    return 'required or standard section heading'
                if len(title) > 8:
                    return 'not a short metaphorical heading'
                stop = (self._heading_matches[i + 1].start()
                        if i + 1 < len(self._heading_matches) else len(self.source))
                body = self.visible[heading.end():stop]
                # A definition of the title in Japanese quotation marks is a
                # body reference, even though the term itself is protected.
                defining_mention = re.compile(r'[「『]' + re.escape(title)
                                             + r'[」』](?:とは|は|を)[^。．！？\n]{1,50}(?:指す|表す|定義|意味|呼ぶ)')
                if title in body or any(
                        defining_mention.match(self.source, a) for a, b in self._quoted_terms(heading.end(), stop)):
                    return 'heading names an expression used in its section'
                return None
        return 'not a section heading'

    def _quoted_terms(self, left, right):
        # Only direct term quotations in visible body text, not hidden code.
        for match in re.finditer(r'[「『][^」』\n]+[」』]', self.source[left:right]):
            a, b = left + match.start(), left + match.end()
            if self.visible[b:min(right, b + 2)].strip():
                yield a, b

    def exemption(self, rule, match, start, end):
        selector = rule.get('academic_context')
        if selector == 'lexical':
            return None
        if selector == 'heading':
            return self.heading_reason(start, end)
        if selector == 'conversation_caveat':
            # A requested title or a real research section may name the
            # conditions governing its claim. The conversational filler rule
            # applies to empty declarations, not the section title itself.
            # The dictionary's anchored heading rule includes the Markdown
            # marker and sometimes bold delimiters, not just the visible title.
            line_start = self.source.rfind('\n', 0, start) + 1
            line_end = self.source.find('\n', end)
            line_end = len(self.source) if line_end < 0 else line_end
            heading = ACADEMIC_HEADINGS.match(self.source, line_start, line_end)
            if heading:
                span = heading.span('md' if heading['md'] is not None else 'tex')
                reason = self.heading_reason(*span)
            else:
                reason = self.heading_reason(start, end)
            # A caveat heading is regulated in every genre; only a heading the request requires stays.
            return reason if reason == 'required or standard section heading' else None
        left, right, sentence = self.sentence(start, end)
        before, after = self.visible[left:start], self.visible[end:right]
        hit = self.source[start:end]
        # An independent contrast or follow-up claim is not a premise for the
        # hit, even if both clauses are punctuated as a single sentence.
        claim_before = ACADEMIC_CLAUSE_BREAK.split(before)[-1]
        claim_after = ACADEMIC_CLAUSE_BREAK.split(after)[0]
        claim = claim_before + hit + claim_after
        if selector == 'conversation':
            if self.genre_info()['genre'] in ACADEMIC_MAIL_GENRES:
                courtesy = re.fullmatch(
                    r'(?:推定結果|分析結果|集計表|資料|コメント|改稿案|査読回答|原稿|報告書|表\s*\d+)'
                    r'(?:が|を|も)(?:ご)?参考になれば幸い(?:です|に存じます)[。． \t]*', sentence.strip())
                if (ACADEMIC_POLITE.fullmatch(sentence.strip()) or courtesy
                        or ACADEMIC_RESEARCH_OFFER.search(sentence)):
                    return 'courtesy or actual research offer in correspondence'
        elif selector == 'result_judgment':
            measured = re.sub(r'\d{4}年(?:\d{1,2}月(?:\d{1,2}日)?)?|\d{4}[-/]\d{1,2}[-/]\d{1,2}', '', sentence)
            # Inline math is evidence for this rule, but leave the shared
            # context and its protections unchanged for other lexical rules.
            math = [self.source[a:b] for a, b in self.spans
                    if left <= a and b <= right and re.fullmatch(r'\$[^$\n]+\$', self.source[a:b])]
            if RESULT_NUMBER.search(measured) or any(RESULT_NUMBER.search(value) for value in math):
                return 'measured result or test statistic in the same sentence'
        elif selector == 'exaggeration':
            if re.match(r'[ \t]*(?:とは|とも|という|と(?:は)?思|と(?:は)?言|と(?:は)?述べ|かどうか)', after):
                return 'mention or qualification of the conclusion'
            if self.measured_comparison(claim_before) or (
                    ACADEMIC_CITATION.search(claim_before) and ACADEMIC_COMPARISON.search(claim_before)
                    and ACADEMIC_EFFECT.search(claim_before)):
                return 'comparison and stated evidence in the same claim'
        elif selector == 'impact':
            if 'インパクト' in hit:
                explicit_target = (re.search(r'(?:への|に対する)[^、，。．！？\n]{0,24}$', claim_before)
                                   and ACADEMIC_EFFECT.search(claim_before)
                                   or ACADEMIC_EFFECT.search(claim_after))
                if (explicit_target and ACADEMIC_MAGNITUDE.search(claim_after)
                        and ACADEMIC_COMPARISON.search(claim)):
                    return 'target and measured comparison specified'
        elif selector == 'evaluation':
            # A number does not resolve a redundant predicate (優位性が優れて
            # いる); only a real comparison which specifies the ranking does.
            if self.measured_comparison(claim) and not re.search(
                    r'優位性[^。．！？]{0,5}優れ|利点[^。．！？]{0,5}魅力|強み[^。．！？]{0,5}強', hit):
                return 'measured ranking or comparison'
        elif selector == 'ai_phrase':
            if '見立て' in hit and re.search(
                    r'(?:専門家|研究者|エコノミスト|査読者|中央銀行|日銀|当局|担当者|医師)(?:ら)?の\s*$',
                    before + hit[:hit.find('見立て')]):
                return 'attributed professional judgment'
            if '潜' in hit and re.search(
                    r'(?:測定誤差|逆因果|選択バイアス|交絡|欠測|破綻(?:の)?リスク|デフォルト(?:の)?リスク|'
                    r'脱落|内生性|過大推定|過小推定)[^。．！？]{0,15}$', before):
                return 'specific named risk'
            if '招' in hit:
                inviter = r'(?:研究会|学会|大学|研究所|主催者|編集部|ゼミ|会議|委員会|共著者|研究者)が'
                invitee = r'(?:講師|研究者|参加者|講演者|専門家|登壇者|教授|著者)'
                if (re.search(inviter + r'\s*$', before + hit[:hit.find('招')]) and re.search(invitee, after)
                        or re.search(inviter + r'[^。．！？、，]{0,15}' + invitee + r'を招(?:く|いた)', claim)):
                    return 'literal invitation, not a causal claim'
                if (ACADEMIC_IDENTIFICATION.search(claim) and ACADEMIC_EFFECT.search(claim)
                        and ACADEMIC_MAGNITUDE.search(claim_after)):
                    return 'identified comparison and effect stated'
            if '多岐' in hit and (len(re.findall(r'[、，,・]', before)) >= 2
                                  or len(re.findall(r'[、，,・]', after)) >= 2):
                return 'scope enumerated'
            if '求められ' in hit and re.search(
                    r'(?:(?:法令|法律|規則|規程|契約|第[0-9０-９一二三四五六七八九十]+条)(?:で|により)|'
                    r'(?:査読者|編集者|委員会|厚生労働省|財務省|当局|共同著者|共著者|政府|'
                    r'労働組合|業界団体)(?:ら)?(?:から|により|によって|の[^。．！？]{0,10}により))',
                    claim_before):
                return 'actual requesting or rule-making authority specified'
        return None


EXHIBIT_ENV = re.compile(
    r'\\begin[ \t]*\{(table\*?|figure\*?|tabularx?\*?|longtable\*?|longtabu|threeparttable|sidewaystable|'
    r'sidewaysfigure|subfigure|wrapfigure|wraptable|tablenotes|tabu)\}')
EXHIBIT_COMMAND = re.compile(
    r'\\(captionof|caption|subcaption|floatfoot|tablenote|figurenote|sourcenote|tnote|figcaption)\*?(?![A-Za-z@])')
EXHIBIT_HTML = re.compile(r'<(table|figure)\b.*?</\1[ \t]*>', re.I | re.S)
EXHIBIT_ROW = re.compile(r'^[ \t]*(?:\||\+[-=])')
EXHIBIT_RULE = re.compile(r'^[ \t]*\|?[ \t]*:?-{2,}:?[ \t]*(?:\|[ \t]*:?-{2,}:?[ \t]*)+\|?[ \t]*$')
EXHIBIT_CAPTION = re.compile(
    r'^[ \t]*(?:(?:\*\*|__|\*|_)[ \t]*)?(?:(?:Appendix[ \t]+)?(?:Table|Figure|Fig\.|Exhibit|Panel|Chart)[ \t]*'
    r'[A-Z]?[0-9]+(?:[.-][0-9]+)?[A-Za-z]?|(?:Table|Figure)|[表図][ \t]*[A-Z]?[0-9０-９]+(?:[.-][0-9０-９]+)?[A-Za-z]?)'
    r'(?:[ \t]*(?:\*\*|__|\*|_))?(?:[ \t]*[.:：．]|\u3000|[ \t]*(?:\*\*|__)[ \t]*[^ \t])', re.I)
EXHIBIT_IMAGE = re.compile(r'^[ \t]*!\[')
EXHIBIT_NOTE = re.compile(
    r'^[ \t]*(?:(?:\*\*|__|\*|_)[ \t]*)?(?:notes?|source|sources|figure[ \t]+notes?|table[ \t]+notes?|注記?|出典|資料|'
    r'備考|出所|原注)(?:[ \t]*(?:\*\*|__|\*|_))?[ \t]*(?:[:：.）)]|$)|^[ \t]*(?:（注）|\(注\)|※)', re.I)
EXHIBIT_CODA = re.compile(r'^[ \t]*:[ \t]+\S')
EXHIBIT_DIV = re.compile(r'^[ \t]*:{3,}[ \t]*\{[^}\n]*(?:#(?:tbl|fig)-|\.(?:table|figure))[^}\n]*\}[ \t]*$', re.M)

def exhibit_spans(source):
    """Tables, figures, their captions and notes: character intervals that body-prose rules leave alone."""
    spans = []
    for env in EXHIBIT_ENV.finditer(source):
        name = env[1]
        close = re.compile(r'\\end[ \t]*\{' + re.escape(name) + r'\}').search(source, env.end())
        if close:
            spans.append((env.start(), close.end()))
    for command in EXHIBIT_COMMAND.finditer(source):
        pos, groups = command.end(), 2 if command[1] == 'captionof' else 1
        while groups and pos < len(source):
            while pos < len(source) and source[pos] in ' \t':
                pos += 1
            if pos < len(source) and source[pos] == '[':
                pos = max(group_end(source, pos), pos + 1)
            elif pos < len(source) and source[pos] == '{':
                pos = max(group_end(source, pos), pos + 1)
                groups -= 1
            else:
                break
        spans.append((command.start(), pos))
    spans.extend(match.span() for match in EXHIBIT_HTML.finditer(source))
    for div in EXHIBIT_DIV.finditer(source):
        close = re.compile(r'^[ \t]*:{3,}[ \t]*$', re.M).search(source, div.end())
        spans.append((div.start(), close.end() if close else len(source)))
    spans.sort()
    lines, offset = [], 0
    for text in source.split('\n'):
        lines.append((offset, offset + len(text), text))
        offset += len(text) + 1
    count = len(lines)
    adjacent = held = False        # adjacent: an exhibit line precedes; held: the paragraph is a caption or note
    for index, (a, b, text) in enumerate(lines):
        if not text.strip():
            held = False
            continue
        row = bool(EXHIBIT_ROW.match(text)) or (
            '|' in text and (bool(EXHIBIT_RULE.match(text))
                             or index + 1 < count and bool(EXHIBIT_RULE.match(lines[index + 1][2]))
                             or index > 0 and bool(EXHIBIT_RULE.match(lines[index - 1][2]))
                             and '|' in lines[index - 1][2]))
        following = next((lines[k][2] for k in range(index + 1, count) if lines[k][2].strip()), '')
        if any(left < max(b, a + 1) and a < right for left, right in spans):
            adjacent = True
            continue
        if row:
            spans.append((a, b))
            adjacent = True
        elif held or EXHIBIT_IMAGE.match(text) or EXHIBIT_CAPTION.match(text) or (
                adjacent and (EXHIBIT_NOTE.match(text) or EXHIBIT_CODA.match(text))) or (
                EXHIBIT_CODA.match(text) and EXHIBIT_ROW.match(following)):
            spans.append((a, b))
            held = adjacent = True
        else:
            adjacent = False
    return merge_spans(spans)


def merge_spans(spans):
    merged = []
    for left, right in sorted(spans):
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    return merged


def semantic_matches(source, rules, spans, *, genre=None, required_headings=(), selection=None,
                     context_exclusions=None):
    """Match constructions in source text, validating the marked interval against ERS protections."""
    ends = [end for _, end in spans]
    boundaries = None
    exhibits = None
    hits = []
    academic = (AcademicLexicalContext(source, spans, genre, required_headings, selection)
                if any(rule.get('academic_context') for rule in rules) else None)
    for rule in rules:
        lang = rule['language']
        pattern = re.compile(rule['pattern'], regex_flags(lang))
        for match in pattern.finditer(source):
            start, end = match_span(rule, match)
            index = bisect_right(ends, start)
            if (index < len(spans) and spans[index][0] < end
                    and not (rule.get('academic_context') == 'heading' and academic.plain_tex_heading(start, end))):
                continue
            if rule.get('exhibit_exempt'):
                if exhibits is None:
                    exhibits = exhibit_spans(source)
                at = bisect_right(exhibits, (start, len(source) + 1)) - 1
                if (at >= 0 and exhibits[at][1] > start) or (at + 1 < len(exhibits) and exhibits[at + 1][0] < end):
                    continue
            if rule.get('sentence_start'):
                left = source[source.rfind('\n', 0, start) + 1:start]
                if not re.search(r'(?:^|[.!?。．！？])[ \t]*(?:(?:[-*+]|\d+[.)]|#{1,6})[ \t]+)?$', left):
                    continue
            if lang == 'ja' and (not rule.get('academic_context') or rule.get('academic_token_boundaries')):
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
            if rule.get('academic_context'):
                reason = academic.exemption(rule, match, start, end)
                if reason:
                    if context_exclusions is not None:
                        context_exclusions.append({'rule_id': rule['id'], 'start': start, 'end': end,
                                                   'reason': reason})
                    continue
            hits.append((rule, match, start, end))
    specific_starts, specific_ends = [], []
    for start, end in sorted((a, b) for rule, _, a, b in hits if rule.get('category') != 'negation'
                             and not rule.get('academic_context')):
        if not specific_ends or end > specific_ends[-1]:
            specific_starts.append(start)
            specific_ends.append(end)
    for rule, match, start, end in hits:
        index = bisect_right(specific_starts, start) - 1
        if rule.get('category') == 'negation' and index >= 0 and end <= specific_ends[index]:
            continue
        yield rule, match


@lru_cache(maxsize=1)
def _base_whitelist():
    paths = (HERE.parent / 'quality/lexicon_whitelist.json', HERE / 'lexicon_whitelist.json')
    path = next((path for path in paths if path.is_file()), None)
    raw = path.read_bytes() if path else b'[]'
    return tuple(json.loads(raw)), hashlib.sha256(raw).hexdigest()


PROJECT_LEXICON = Path('private-config/project-lexicon.json')
MAX_LEXICON_BYTES = 1024 * 1024
MAX_LEXICON_ENTRIES = 256
MAX_LEXICON_REGEX = 64
MAX_LEXICON_PATTERN = 256
LEXICON_TIMEOUT = 0.10  # seconds, per regex over the entire input (also each validation example)
PROTECTED_TERMS = frozenset(('estimand', 'variable', 'institution', 'source'))


def vocabulary_rule(rule):
    """An allow entry cannot waive an inference, causal, quantity or source check."""
    return (rule.get('action') in ('flag', 'review', 'replace', 'delete')
            and (rule.get('kind') in ('calque', 'ai-vocabulary', 'vocabulary', 'jargon')
                 or rule.get('category') in ('ai_slop', 'stock_metaphor', 'business_jargon', 'connection')))


def _lexicon_diagnostic(source, code, message, entry=None, *, severity='error', line=None, rule_id=None):
    return {'severity': severity, 'code': code, 'source': str(source), 'entry': entry,
            'line': line, 'id': rule_id, 'message': message}


def _term_character(char):
    # Japanese adjacency delimits Latin terms; identifier/combining characters do not.
    return not JA_CHAR.fullmatch(char) and (char == '_' or unicodedata.category(char)[0] in 'LNM')


def _literal_edges(text, start, end, term):
    return not ((start and _term_character(term[0]) and _term_character(text[start - 1]))
                or (end < len(text) and _term_character(term[-1]) and _term_character(text[end])))


@lru_cache(maxsize=MAX_LEXICON_ENTRIES)
def _project_pattern(term, pattern, case_sensitive=False):
    flags = 0 if case_sensitive else re.I
    if term is not None:
        return re.compile(re.escape(term), flags)
    # Use the locked regex engine's deadline rather than an unbounded Python re scan.
    # Limit syntax, size and repeat counts before compiling, including constructs
    # whose compilation cost is unrelated to the length of the input.
    import regex
    if (re.search(r'\(\?(?![:=!<]|P<)|\\(?:[1-9]|g|k)', pattern)
            or any(int(number) > 100 for repeat in re.findall(r'\{(\d+(?:,\d*)?)\}', pattern)
                   for number in re.findall(r'\d+', repeat))):
        raise ValueError("unsupported regex construct or repeat count (>100): Set the dictionary entry's pattern "
                         "to a portable regex using explicit repeat counts of at most 100; use literals, "
                         "character classes, groups or lookarounds instead of unsupported constructs or backreferences.")
    re.compile(pattern, flags)  # portable syntax subset
    return regex.compile(pattern, 0 if case_sensitive else regex.I)


def _term_matches(entry, source):
    term, pattern = entry.get('term'), entry.get('pattern')
    case_sensitive = entry.get('case_sensitive', bool(term and (entry.get('kind') in PROTECTED_TERMS
                                                                 or term.isascii() and term.isupper())))
    compiled = _project_pattern(term, pattern, case_sensitive)
    matches = compiled.finditer(source) if term is not None else compiled.finditer(source, timeout=LEXICON_TIMEOUT)
    for match in matches:
        start, end = match.span('hit' if 'hit' in compiled.groupindex else 0)
        if start < end and (term is None or _literal_edges(source, start, end, term)):
            yield start, end


def _validate_project_entry(row):
    if not isinstance(row, dict):
        raise ValueError('entry must be an object')
    entry = dict(row)
    entry['positive'] = entry.get('positive', entry.get('pass'))
    entry['negative'] = entry.get('negative', entry.get('fail'))
    entry['reason'] = entry.get('reason', entry.get('meaning'))
    for key in ('id', 'positive', 'negative', 'reason'):
        if not isinstance(entry.get(key), str) or not entry[key].strip():
            raise ValueError(f'{key} must be nonempty text')
    if not re.fullmatch(r'[\w.-]{1,80}', entry['id']):
        raise ValueError('id must contain at most 80 letters, numbers, underscores, dots or hyphens')
    if entry.get('action') not in ('allow', 'watch', 'preferred', 'definition'):
        raise ValueError('action must be allow, watch, preferred or definition')
    fields = [key for key in ('term', 'pattern') if key in entry]
    if len(fields) != 1 or not isinstance(entry[fields[0]], str) or not 0 < len(entry[fields[0]]) <= MAX_LEXICON_PATTERN:
        raise ValueError(f'exactly one term or pattern (1–{MAX_LEXICON_PATTERN} characters) is required')
    for key in ('context', 'definition_ref', 'definition_text', 'preferred', 'rule', 'kind', 'source'):
        if key in entry and (not isinstance(entry[key], str) or not entry[key].strip()):
            raise ValueError(f'{key} must be nonempty text')
    if entry['action'] == 'preferred' and not entry.get('preferred'):
        raise ValueError('preferred action requires a preferred term: For a dictionary entry with action="preferred", '
                         'set preferred to a nonempty replacement term.')
    if entry.get('kind', 'ordinary') not in PROTECTED_TERMS | {'ordinary', 'technical'}:
        raise ValueError("unknown term kind: Set the entry's kind to ordinary, technical, estimand, "
                         "variable, institution or source.")
    for key in ('genres', 'fields', 'readers'):
        if key in entry and (not isinstance(entry[key], list) or not entry[key]
                             or not all(isinstance(x, str) and x.strip() for x in entry[key])):
            raise ValueError(f'{key} must be a nonempty list of labels')
    if 'importance' in entry and (type(entry['importance']) is not int or not 1 <= entry['importance'] <= 5):
        raise ValueError('importance must be an integer from 1 to 5')
    if 'case_sensitive' in entry and type(entry['case_sensitive']) is not bool:
        raise ValueError('case_sensitive must be a boolean')
    if entry['action'] == 'allow' and 'rule' in entry:
        rules = {rule['id']: rule for rule in delivery_policy()['rules']}
        if entry['rule'] not in rules or not vocabulary_rule(rules[entry['rule']]):
            raise ValueError('allow may name only an existing vocabulary rule')
    for example in ('positive', 'negative'):
        if len(entry[example]) > 2048:
            raise ValueError(f'{example} example exceeds 2048 characters')
    def example_matches(text):
        preferred = list(_term_matches({'term': entry['preferred']}, text)) if entry.get('preferred') else []
        return ((not entry.get('context') or entry['context'] in text)
                and any(not any(a <= start and end <= b for a, b in preferred)
                        for start, end in _term_matches(entry, text)))
    if not example_matches(entry['positive']) or example_matches(entry['negative']):
        raise ValueError('positive example must match and negative example must not match')
    return entry


def resolve(root, explicit=None):
    """Resolve a project-only overlay once: explicit path wins, no ancestor search.

    The returned object is JSON-safe. A different project root never inherits a
    neighbouring project's private settings. The raw-byte hashes bind the exact
    common and project dictionaries used in the report.
    """
    root = Path(root).resolve()
    base, base_sha = _base_whitelist()
    path = root / (Path(explicit) if explicit is not None else PROJECT_LEXICON)
    diagnostics, entries = [], []
    digest, label = None, 'base'
    source = None
    try:
        if not root.is_dir():
            raise ValueError('project root is not a directory: Set --root to an existing project directory.')
        target = path.resolve(strict=False)
        if not target.is_relative_to(root):
            raise ValueError('project dictionary escapes its root: Set --lexicon to a JSON file whose resolved path '
                             'is inside the --root project.')
        if any(part.startswith('.') or re.search(r'(?:^|[-_.])(?:credentials?|secrets?|tokens?|keys?)(?:$|[-_.])', part, re.I)
               for part in target.relative_to(root).parts):
            raise ValueError('project dictionary is a hidden or credential path: Set --lexicon to a regular JSON file '
                             'inside --root under a nonhidden, noncredential path.')
        if explicit is not None or path.exists() or path.is_symlink():
            source = str(path)
            if target.suffix.lower() != '.json' or not target.is_file():
                raise ValueError('project dictionary must be a regular JSON file')
            with target.open('rb') as handle:
                raw = handle.read(MAX_LEXICON_BYTES + 1)
            if len(raw) > MAX_LEXICON_BYTES:
                raise ValueError(f'project dictionary exceeds {MAX_LEXICON_BYTES} bytes')
            digest = hashlib.sha256(raw).hexdigest()
            text = raw.decode('utf-8-sig')
            data = json.loads(text)
            if not isinstance(data, dict) or not isinstance(data.get('version'), str) or not data['version'].strip():
                raise ValueError('project dictionary must declare a textual version')
            label = data['version']
            if 'project_root' in data and (not isinstance(data['project_root'], str)
                                           or (root / data['project_root']).resolve() != root):
                raise ValueError('project_root differs from the selected project: Set project_root in the lexicon JSON '
                                 'to "." or a path that resolves to the directory passed as --root.')
            rows = data.get('entries')
            if not isinstance(rows, list) or len(rows) > MAX_LEXICON_ENTRIES:
                raise ValueError(f'entries must be a list of at most {MAX_LEXICON_ENTRIES} objects')
            ids, scopes = {}, {}
            regex_count = 0
            cursor = 0
            for number, row in enumerate(rows, 1):
                entry_id = row.get('id') if isinstance(row, dict) else None
                marker = re.compile(r'"id"\s*:\s*' + re.escape(json.dumps(entry_id, ensure_ascii=False)))
                hit = marker.search(text, cursor)
                line = text.count('\n', 0, hit.start()) + 1 if hit else None
                if hit:
                    cursor = hit.end()
                try:
                    if isinstance(row, dict) and 'pattern' in row:
                        regex_count += 1
                        if regex_count > MAX_LEXICON_REGEX:
                            raise ValueError(f'at most {MAX_LEXICON_REGEX} regex entries are permitted: Keep at most '
                                             f'{MAX_LEXICON_REGEX} entries with a pattern in the lexicon JSON; '
                                             'use term entries for literal matches.')
                    entry = _validate_project_entry(row)
                    if entry_id in ids:
                        if entry == ids[entry_id]:
                            diagnostics.append(_lexicon_diagnostic(path, 'duplicate', 'identical entry ignored', number,
                                                                   severity='warning', line=line, rule_id=entry_id))
                            continue
                        raise ValueError('conflicting duplicate id: Give each distinct entry in the lexicon JSON a unique id; '
                                         'use an identical entry only for an identical definition.')
                    scope = (entry.get('term', entry.get('pattern')).casefold(), fields_key(entry))
                    previous = scopes.get(scope, [])
                    if any((other.get('definition_ref') != entry.get('definition_ref')
                            and other.get('definition_ref') and entry.get('definition_ref'))
                           or (not {'allow', 'definition'} & {other['action'], entry['action']}
                               and (other['action'], other.get('preferred')) != (entry['action'], entry.get('preferred')))
                           for other in previous):
                        raise ValueError('conflicting term in the same scope; declare its distinct context')
                    ids[entry_id] = entry
                    scopes.setdefault(scope, []).append(entry)
                    entries.append(dict(entry, dictionary_source=source, entry_number=number, line=line))
                except (ValueError, TimeoutError, ImportError, re.error) as error:
                    diagnostics.append(_lexicon_diagnostic(path, 'invalid_entry', str(error), number,
                                                           line=line, rule_id=entry_id))
    except (OSError, ValueError, RuntimeError) as error:
        diagnostics.append(_lexicon_diagnostic(path, 'invalid_dictionary', str(error),
                                               line=getattr(error, 'lineno', None)))
    sha = hashlib.sha256((base_sha + ':' + (digest or '')).encode('ascii')).hexdigest()
    return {'version': label, 'sha256': sha, 'base_sha256': base_sha, 'project_sha256': digest,
            'root': str(root), 'source': source, 'base': list(base), 'entries': entries, 'diagnostics': diagnostics}


def fields_key(entry):
    return tuple(tuple(sorted(entry.get(key, []))) for key in ('genres', 'fields', 'readers')) + (entry.get('context'),)


def whitelist(project=None):
    base = _base_whitelist()[0] if project is None else tuple(project['base'])
    return base + tuple(entry for entry in (project or {}).get('entries', []) if entry['action'] == 'allow')


@lru_cache(maxsize=1)
def _base_whitelist_patterns():
    patterns = {}
    for entry in whitelist():
        patterns.setdefault(entry['rule'], []).append(re.compile(entry['pattern'], re.I))
    return patterns


def whitelist_patterns(project=None):
    # Project entries retain their scope and deadline; do not compile them into
    # the unrestricted common regex loop. This contract exposes both layers.
    if project is None:
        return _base_whitelist_patterns()
    return {'base': _base_whitelist_patterns(), 'project': [row for row in whitelist(project)
                                                           if row.get('action') == 'allow']}


def _project_scope(entry, genre, profile, field):
    return all(not entry.get(key) or value in entry[key]
               for key, value in (('genres', genre), ('readers', profile), ('fields', field)))


def _span_index(spans):
    starts, ends = [], []
    for start, end in sorted(spans):
        if not ends or end > ends[-1]:
            starts.append(start)
            ends.append(end)
    return starts, ends


def _span_contained(index, start, end):
    starts, ends = index
    i = bisect_right(starts, start) - 1
    return i >= 0 and end <= ends[i]


def project_candidates(source, policy, project, *, spans=None, genre=None, profile=None, field=None,
                       section_at=None, view=None):
    """Read-only author consultation and exact-span lexical allowances.

    Source, spans and returned coordinates must share one coordinate space.
    The CLI passes SourceView.source, protection spans and its location API.
    A supplied view also maps display-only terms back through their source span.
    An adopted terminology decision remains separate from a text replacement.
    """
    spans = protected_spans(source, policy) if spans is None else spans
    if view is not None and view.source != source:
        raise ValueError('project vocabulary source view mismatch: Use the same manuscript source for source and '
                         'view.source in project_candidates; recreate the SourceView from that source.')

    def term_positions(entry):
        positions = set(_term_matches(entry, source))
        if view is not None and view.display != source:
            positions.update(view.normalized_span(*view.original_span(left, right))
                             for left, right in _term_matches(entry, view.display))
        return sorted(positions)

    ends = [end for _, end in spans]
    boundaries = [0] + [m.end() for m in re.finditer(r'\n|[。．！？]|(?<!\d)\.(?=\s|$)|[!?](?=\s|$)', source)] + [len(source)]
    candidates, excluded, diagnostics, protected, exemptions, term_allowances = [], [], [], [], {}, []
    vocabulary = {rule['id'] for rule in policy['rules'] if vocabulary_rule(rule)}
    # These are distinct estimands, not interchangeable stylistic variants.
    # Classification alone neither supplies a definition nor exempts inference.
    for term in ('ITT', 'ATT', 'ATE', 'LATE'):
        for start, end in term_positions({'term': term, 'kind': 'estimand'}):
            protected.append({'id': 'econometric-estimand', 'text': source[start:end], 'start': start, 'end': end,
                              'kind': 'estimand', 'reason': 'distinct estimand; verify definition before renaming'})
    protected.sort(key=lambda row: (row['start'], row['end']))
    for entry in project['entries']:
        if not _project_scope(entry, genre, profile, field):
            excluded.append({'id': entry['id'], 'reason': 'outside genre, field or reader scope'})
            continue
        try:
            matches = term_positions(entry)
            preferred = _span_index(term_positions({'term': entry['preferred']})) if entry.get('preferred') else ([], [])
        except TimeoutError:
            diagnostics.append(_lexicon_diagnostic(entry['dictionary_source'], 'regex_timeout',
                                                   'project regex exceeded its scan deadline: '
                                                   f"Simplify the pattern of lexicon entry {entry['id']} in "
                                                   f"{entry['dictionary_source']} to a regex that scans within "
                                                   f'{LEXICON_TIMEOUT:.2f} seconds.', entry['entry_number'],
                                                   line=entry['line'], rule_id=entry['id']))
            continue
        eligible = []
        for start, end in matches:
            index = bisect_right(ends, start)
            if index < len(spans) and spans[index][0] < end:
                excluded.append({'id': entry['id'], 'start': start, 'end': end, 'reason': 'protected source span'})
                if entry.get('kind') in PROTECTED_TERMS:
                    protected.append({'id': entry['id'], 'start': start, 'end': end, 'text': source[start:end],
                                      'kind': entry['kind'], 'reason': entry['reason']})
                continue
            sentence = bisect_right(boundaries, start) - 1
            left, right = boundaries[sentence], boundaries[sentence + 1]
            if entry.get('context') and entry['context'] not in source[left:right]:
                excluded.append({'id': entry['id'], 'start': start, 'end': end, 'reason': 'context differs'})
                continue
            if _span_contained(preferred, start, end):
                excluded.append({'id': entry['id'], 'start': start, 'end': end, 'reason': 'inside preferred term'})
                continue
            eligible.append((start, end, left, right))
        for number, (start, end, left, right) in enumerate(eligible):
            common = {'id': entry['id'], 'start': start, 'end': end, 'text': source[start:end],
                      'kind': entry.get('kind', 'ordinary'), 'context': source[max(left, start - 120):min(right, end + 120)],
                      'before': source[max(0, start - 120):start], 'after': source[end:end + 120],
                      'genre': genre, 'profile': profile, 'field': field, 'source': entry['dictionary_source'],
                      'definition_ref': entry.get('definition_ref'), 'dictionary_version': project['version'],
                      'dictionary_sha256': project['sha256'], 'entry': entry['entry_number'], 'reason': entry['reason']}
            if callable(section_at):
                location = section_at(start, end)
                common['section'] = location.get('section') if isinstance(location, dict) else location
            if common['kind'] in PROTECTED_TERMS:
                protected.append(common)
            if entry['action'] == 'allow':
                rules = vocabulary & {entry['rule']} if entry.get('rule') else vocabulary
                for rule in rules:
                    exemptions.setdefault(rule, []).append((start, end))
                if not entry.get('rule'):
                    term_allowances.append((start, end))
                excluded.append(dict(common, reason='project lexical allowance', rule_ids=sorted(rules)))
                continue
            if entry['action'] == 'definition':
                if number:
                    continue  # a definition candidate belongs at the first occurrence only
                if (profile in ('expert', 'specialist') or entry.get('definition_text')
                        and entry['definition_text'] in source[:right]):
                    excluded.append(dict(common, reason='expert readership or supplied definition already present'))
                    continue
                # Definitions must come from the author or adopted evidence, not a lint rewrite.
                common.update(importance=entry.get('importance', 3), occurrences=len(eligible),
                              definition_status='reference_available' if entry.get('definition_ref') else 'missing')
            candidates.append(dict(common, rule_id='project-term-' + entry['id'], action='review',
                                   candidate_kind=entry['action'], decision='consult', preferred=entry.get('preferred'),
                                   advice=entry['reason'], applied=False))
    kept, allowances = [], _span_index(term_allowances)
    for row in candidates:
        if row['candidate_kind'] != 'definition' and _span_contained(allowances, row['start'], row['end']):
            excluded.append(dict(row, reason='project lexical allowance'))
        else:
            kept.append(row)
    candidates = sorted(kept, key=lambda row: (row['start'], row['end'], row['rule_id']))
    return {'candidates': candidates, 'exemptions': exemptions, 'excluded': excluded,
            'protected_terms': protected, 'diagnostics': diagnostics}


def propose_lexicon_entry(comment, *, approved=False, consent=False):
    """Return a validated proposal from an adopted comment; never write a dictionary."""
    if (not approved or not consent or not isinstance(comment, dict) or comment.get('decision') != 'adopted'
            or not isinstance(comment.get('evidence'), str) or not comment['evidence'].strip()):
        raise ValueError('adopted comment, evidence and explicit approval and consent required: Supply a comment object '
                         'with decision="adopted", nonempty evidence text and a valid entry; call '
                         'propose_lexicon_entry with approved=True and consent=True after obtaining explicit '
                         'approval and consent.')
    return dict(_validate_project_entry(comment.get('entry')), source=comment['evidence'])


def prose_exemptions(source, policy, *, inspect=False, project=None, genre=None, profile=None, field=None, spans=None):
    registered = whitelist_patterns()
    patterns = {rule['id']: list(registered[rule['id']]) for rule in policy['rules']
                if rule['id'] in registered
                and (rule['action'] in ('flag', 'review') or rule.get('delivery_action') in ('flag', 'review')
                     or rule.get('academic_context'))}
    for rule in policy['rules']:
        if ('review_exempt' in rule and
                (rule.get('academic_context') or rule['action'] == 'review')):
            patterns.setdefault(rule['id'], []).append(re.compile(rule['review_exempt'], re.I))
    exemptions = {}
    if patterns:
        for left, _, sentence, _ in sentence_spans(source):
            for rule, regexes in patterns.items():
                for regex in regexes:
                    for match in regex.finditer(sentence):
                        start, end = match.span('hit' if 'hit' in regex.groupindex else 0)
                        if 0 <= start < end:
                            exemptions.setdefault(rule, []).append((left + start, left + end))
    if project is not None:
        result = project_candidates(source, policy, project, spans=spans, genre=genre, profile=profile, field=field)
        for rule, positions in result['exemptions'].items():
            exemptions.setdefault(rule, []).extend(positions)
    return exemptions


def is_exempt(spans, start, end):
    return any(left <= start and end <= right for left, right in spans)


def prose_matches(source, policy, action=None, *, spans=None, project=None, genre=None, profile=None, field=None,
                  required_headings=(), selection=None, context_exclusions=None):
    exemptions = prose_exemptions(source, policy, project=project, genre=genre, profile=profile, field=field,
                                  spans=spans)
    for rule, match in lexicon_matches(source, policy, action, spans=spans, genre=genre,
                                       required_headings=required_headings, selection=selection,
                                       context_exclusions=context_exclusions):
        if not is_exempt(exemptions.get(rule['id'], ()), *match_span(rule, match)):
            yield rule, match
        elif rule.get('academic_context') and context_exclusions is not None:
            start, end = match_span(rule, match)
            context_exclusions.append({'rule_id': rule['id'], 'start': start, 'end': end,
                                       'reason': 'rule-specific lexical exception'})


def lexicon_matches(source, policy, action=None, *, spans=None, genre=None, required_headings=(),
                    selection=None, context_exclusions=None):
    if spans is None:
        spans = protected_spans(source, policy)
    pieces = prose_regions(source, spans)
    contextual = {'ja': [], 'en': []}
    semantic = []
    for rule in policy['rules']:
        if (rule.get('kind') == 'structural' or rule.get('delivery_only') or rule['language'].startswith('code-')
                or action is not None and action != rule['action']):
            continue
        if 'base_pattern' in rule:
            rule = {**rule, 'pattern': rule['base_pattern']}
        if 'feature' in rule:
            contextual[rule['language']].append(rule)
            continue
        if 'category' in rule or rule.get('academic_context'):
            semantic.append(rule)
            continue
        pattern = re.compile(rule['pattern'], regex_flags(rule['language']))
        for start, end in pieces:
            for match in pattern.finditer(source, start, end):
                if rule['id'] != 'ja-reading-method-calque' or not text_reading_context(source, match.start()):
                    yield rule, match
    yield from semantic_matches(source, semantic, spans, genre=genre, required_headings=required_headings,
                                selection=selection, context_exclusions=context_exclusions)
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


def prose_problems(source, policy=None, *, project=None, genre=None, profile=None, field=None,
                   required_headings=(), selection=None):
    policy = delivery_policy() if policy is None else policy
    return [{**row(rule['id'], line_number(source, left), source[left:right]),
             **({'advice': rule['advice']} if 'advice' in rule else {})}
            for rule, match in prose_matches(source, policy, project=project, genre=genre, profile=profile,
                                             field=field, required_headings=required_headings, selection=selection)
            if rule['action'] in ('flag', 'replace', 'delete')
            for left, right in [match_span(rule, match)]]


def reply_overlap(text, other, *, minimum=12, threshold=.8):
    def grams(value):
        normalized = re.sub(r'[^\w]', '', value.casefold())
        return {normalized[i:i + 3] for i in range(len(normalized) - 2)}
    active = grams(text)
    return len(active) >= minimum and len(active & grams(other)) / len(active) >= threshold


RECAP_OPENER = re.compile(r'^(?:まとめると|要するに|結論をまとめると|in summary\b|to sum up\b)[、，,：:\s]*', re.I)


def reply_structure(source, prompt):
    """Flag confirmed prompt restatement or repetition, not a new conclusion.

    The same check can be used for conversations of any length. It does not
    decide whether a required paper or report section is sufficiently argued.
    """
    visible = fenced_prose(source)
    prose = [(i, line.strip()) for i, line in enumerate(visible.splitlines(), 1)
             if line.strip() and not line.lstrip().startswith(('#', '|', '>'))]
    if not prose:
        return []
    first_number, first_line = prose[0]
    first = re.split(r'[。！？!?]|\.(?=\s|$)', first_line, maxsplit=1)[0]
    problems = []
    if re.match(r'ご質問は|質問の趣旨は|you (?:asked|are asking)\b|the question is whether\b', first, re.I) or (
            not re.search(r'\d|採用|増え|減る|を選ぶ|recommend|adopt|fell|rose', first, re.I)
            and reply_overlap(first, prompt)):
        problems.append(row('reply-restatement', first_number, first))

    # Compare the final prose paragraph with all preceding sentences. If the
    # reply consists of one paragraph, test its final sentence instead.
    lead = prose[-1][0]
    for index in range(len(prose) - 1, 0, -1):
        if prose[index][0] - prose[index - 1][0] > 1:
            break
        lead = prose[index - 1][0]
    last = ' '.join(line for number, line in prose if number >= lead)
    previous = ' '.join(line for number, line in prose if number < lead)
    final_units = list(sentence_spans(last))
    if not previous and len(final_units) > 1:
        previous, last = last[:final_units[-1][0]], final_units[-1][2]
        lead = prose[-1][0]
    old = [s for _, _, s, _ in sentence_spans(previous)]
    recap = RECAP_OPENER.sub('', last)
    new = [s for _, _, s, _ in sentence_spans(recap)]
    def key(s):
        return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s)).rstrip('。.!?！？').casefold()
    if old and new and all(key(sentence) in {key(prior) for prior in old} for sentence in new):
        problems.append(row('reply-recap', lead, last))
    return problems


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
    policy_brief = source.startswith(('## Page 1 | Decision\n', '## 1. 結論\n'))
    for lead, items in bullet_lists(source):
        if not any(lang_of(text) == 'ja' for _, text in items) or (exempt and exempt(items[0][0])):
            continue
        if all(re.match(r'[A-Z][\w.-]*\d (?:So what|Why so):', text) for _, text in items):
            continue
        if policy_brief and all(re.search(r' — [+-\u2212]\s*(?:\d|\.\d)', text) for _, text in items):
            policy_brief = False
            continue
        number, first = items[0]
        # A single finding or two genuine parallel comparisons are sufficient.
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
THIN_ADVICE = 'Check whether the reader needs a reason, magnitude or condition. A complete short answer or definition needs no expansion.'


NUMBER_ENUMERATION = re.compile(
    r'第[ \t]*\d+(?:[ \t]*[・、，,／/][ \t]*(?:第[ \t]*)?\d+)+'
    r'|(?<!\d)\d+(?:[ \t]*[・、／][ \t]*\d+)+')


def noun_chains(source, limit=NOUN_CHAIN, *, list_exempt=None):
    """Flag runs of at least `limit` nouns, affixes and list separators outside code and number enumerations."""
    tagger, mode = japanese_tokenizer()
    found = []
    visible = masked_prose(source, {'allowlist': [], 'sourced_block_quotes': True})
    items = (((line, sentence) for _, _, sentence, _ in sentence_spans(text))
             for _, group in bullet_lists(visible) for line, text in group
             if lang_of(text) == 'ja' and not (list_exempt and list_exempt(line)))
    for paragraph in chain(ja_paragraphs(visible), items):
        for number, sentence in paragraph:
            run = longest = 0
            enumerations = [match.span() for match in NUMBER_ENUMERATION.finditer(sentence)]
            for token in tagger.tokenize(sentence, mode):
                if any(left <= token.begin() and token.end() <= right for left, right in enumerations):
                    continue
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


POLITE_END = re.compile(r'(?:です|ます|でした|ました|ません|でしょう)$')
COPULAR_END = re.compile(r'(?:である|であった|となる|となった|にある|に当たる|に当たった)$')
PAST_END = re.compile(r'(?:た|だった)$')
AUTHOR_OPENING = re.compile(r'^著者(?:ら)?は')
CONNECTIVE_OPENING = re.compile(
    r'^(?:したがって|ここで|例えば|たとえば|以上|まず|そこで|すなわち|特に|とくに|そのため|つまり|このため|その結果|次に'
    r'|ところが|他方|逆に|このように|こうして|これに対して|これに対し|最後に|そして|ほかに|いずれも)[，、]?')
PASSIVE_END = re.compile(r'(?:れる|られる|れた|られた|れて|られて|れない)$')


@lru_cache(maxsize=1)
def native_baseline():
    path = next((p for p in (HERE.parent / 'quality/native_baseline.json',
                             HERE / 'native_baseline.json') if p.is_file()), None)
    return json.loads(path.read_text(encoding='utf-8')) if path else {}


NATIVE_PATTERNS = {
    'author_opening': ('ja-author-subject', AUTHOR_OPENING),
    'connective_opening': ('ja-connective-share', CONNECTIVE_OPENING),
    'passive_ending': ('ja-passive-share', PASSIVE_END),
    'copular_ending': ('ja-ending-copula', COPULAR_END),
    'past_ending': ('ja-ending-past', PAST_END),
    'paper_opening': ('ja-paper-opening', re.compile(r'^(?:本稿|本論文|本研究)は')),
}
ENDING_FEATURES = frozenset(('copular_ending', 'past_ending'))


def native_style_metrics(source, *, genre='paper', size=None, list_exempt=None):
    """Observed style shares, reference population, and occurrence lines.

    Direct diagnostic callers can select a paper; the delivery path supplies
    the actual identified genre. A missing policy, unknown genre, short or
    polite text leaves the comparison inapplicable, not failed.
    """
    baseline = native_baseline()
    settings = baseline.get('diagnostic', {})
    result = {'applicable': False, 'genre': genre,
              'reference': {k: baseline.get(k) for k in ('sentences', 'documents', 'style', 'population')},
              'metrics': {}}
    if genre not in settings.get('genres', ()):
        return dict(result, reason='genre-not-applicable')
    minimum_length = settings['minimum_sentence_characters']
    units = [(number, sentence) for _, number, sentence in prose_sentences(source, list_exempt=list_exempt)
             if len(sentence) + 1 >= minimum_length]
    total = len(units)
    result['sentences'] = total
    if not total or total < (settings['minimum_sentences'] if size is None else size):
        return dict(result, reason='insufficient-sentences')
    if sum(bool(POLITE_END.search(s)) for _, s in units) / total >= settings['maximum_polite_share']:
        return dict(result, reason='polite-register')
    if sum(bool(LABELLED.match(s)) for _, s in units) / total >= settings['maximum_labelled_share']:
        return dict(result, reason='labelled-text')
    for key, (rule, pattern) in NATIVE_PATTERNS.items():
        occurrences = [{'line': number, 'text': sentence} for number, sentence in units if pattern.search(sentence)]
        fraction = len(occurrences) / total
        limit = settings['thresholds'].get(key, {})
        outside = (fraction < limit['minimum'] if 'minimum' in limit else
                   fraction > limit['maximum'] if 'maximum' in limit else False)
        result['metrics'][key] = {'rule': rule, 'count': len(occurrences), 'denominator': total,
                                  'rate': fraction, 'reference_rate': baseline['rates'][key],
                                  'threshold': limit, 'outside_reference_band': outside,
                                  'occurrences': occurrences}
    return dict(result, applicable=True, reason='plain-style-research-document')


def native_style_findings(metrics, *, ending):
    found = []
    for feature, value in metrics['metrics'].items():
        if (feature in ENDING_FEATURES) != ending or not value['outside_reference_band']:
            continue
        found.append(dict(row(value['rule'], value['occurrences'][0]['line'] if value['occurrences'] else 1,
                              f"{value['denominator']}文中{value['count']}文（{value['rate']:.1%}、参考値{value['reference_rate']:.1%}）。"),
                          action='review', metrics=value, reference=metrics['reference']))
    return found


def ending_balance(source, size=None, *, list_exempt=None, genre='paper'):
    """Consult copular and past endings as diagnostics, never as quotas."""
    return native_style_findings(native_style_metrics(source, genre=genre, size=size, list_exempt=list_exempt),
                                 ending=True)


def native_style(source, size=None, *, list_exempt=None, genre='paper'):
    """Consult native economists' writing rates for comparable genres."""
    return native_style_findings(native_style_metrics(source, genre=genre, size=size, list_exempt=list_exempt),
                                 ending=False)


def ja_rhythm(source, *, list_exempt=None, slide_lists=False, thin_source=None, genre=None, include_review=False,
              native_metrics=None):
    """Return determinate calques; optionally include advisory rhythm and style diagnostics."""
    found = read_calques(source, list_exempt=list_exempt)
    if include_review:
        consultations = (ending_runs(source) + noun_chains(source, list_exempt=list_exempt) + short_runs(source)
                         + opening_runs(source) + thin_sentences(source if thin_source is None else thin_source)
                         + long_sentences(source, list_exempt=list_exempt) + no_chains(source, list_exempt=list_exempt)
                         + koto_de_aru(source, list_exempt=list_exempt) + label_topics(source, list_exempt=list_exempt)
                         + opening_share(source, list_exempt=list_exempt))
        if not slide_lists:
            # Rates measured from a corpus (native_style_metrics) describe the corpus; they locate nothing in a
            # draft, which is read beside its exemplar documents instead.
            consultations.extend(bullet_rhythm(source, exempt=list_exempt))
        found.extend(dict(hit, action='review') for hit in consultations)
    advice = dictionary()['japanese_prose']['advice']
    return [dict(hit, advice=advice[hit['rule']]) if hit['rule'] in advice else hit for hit in found]


# A deliverable with an abstract is a paper: finish asks for its referee report (paper-workflow W5 step 6).
ABSTRACT_BLOCK = re.compile(
    r'(?ms)^abstract:[ \t]*[|>]?[-+]?[ \t]*\n(?P<yaml>(?:[ \t]+[^\n]*\n?)+)'
    r'|\\begin\{abstract\}(?P<tex>.*?)\\end\{abstract\}'
    r'|^#{1,3}[ \t]+(?:Abstract|要旨|概要)[ \t]*\n(?P<md>.*?)(?=^#|\Z)')


def delivery_rhythm(source, path, *, genre=None, include_review=False, native_metrics=None):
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
    return ([dict(hit, advice=hit.get('advice', CALQUE_ADVICE if hit['rule'] == 'ja-read-calque'
                                     else 'runtime/WRITING.md#3-expression-rules'))
            for hit in ja_rhythm(source, slide_lists=slide_lists, thin_source=thin_source, genre=genre,
                                 include_review=include_review, native_metrics=native_metrics)] if JA_CHAR.search(source) else [])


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
            raise ValueError(f'ruff failed to check Python file {path}: {result.stderr.strip()}. '
                             'Run ruff check --isolated --select F821,F823 --output-format json '
                             f'{path} using the project\'s installed ruff; resolve the reported failure and '
                             'repeat the slop command.')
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
    # Parse the supplied source, which can differ from the file saved at path.
    script = ('d <- utils::getParseData(parse(text=readLines(file("stdin", encoding="UTF-8"), warn=FALSE), keep.source=TRUE)); '
              'cat(d$line1[d$token == "COMMENT"], sep="\\n")')
    try:
        result = subprocess.run(['Rscript', '--vanilla', '-e', script], input=source,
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
                raise ValueError(f'File changed during slop scan: {path} changed since the scan. Read its current contents, '
                                 f'reconcile concurrent edits, and rerun python3 harness/slop.py fix {path} '
                                 '(with --inspect if originally requested).')
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)


def fix(source, path, policy=None, *, inspect=False, genre=None, profile=None,
        project=None, field=None, required_headings=(), selection=None):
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
            return list(prose_matches(text, policy, spans=spans, genre=genre, profile=profile,
                                      project=project, field=field, required_headings=required_headings,
                                      selection=selection))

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
             'start': start, 'end': end, **{key: rule[key] for key in ('category', 'advice') if key in rule}}
            for rule, match in matches if rule['action'] == 'flag'
            for start, end in [match_span(rule, match)]
        ]
        review.extend({**row(rule['id'], line_number(cleaned, start), cleaned[start:end]),
                       **{key: rule[key] for key in ('category', 'advice') if key in rule},
                       'action': 'review'}
                      for rule, match in matches if rule['action'] == 'review'
                      for start, end in [match_span(rule, match)])
        if inspect:
            rules = {rule['id']: rule for rule in policy['rules']}
            for hit in inspect_source(path, cleaned, policy):
                action = hit['action']
                if action in ('flag', 'review'):
                    start, end = hit['start'], hit['end']
                    entry = dict(row(hit['rule_id'], line_number(cleaned, start), cleaned[start:end]), start=start, end=end)
                    if 'category' in hit:
                        entry['category'] = hit['category']
                    rule = rules.get(hit['rule_id'], {})
                    if rule.get('academic_context'):
                        entry['advice'] = rule.get('advice') or rule.get('note')
                    (review if action == 'review' else flags).append(entry)
            flags = list({(hit['rule'], hit['line'], hit['text']): hit for hit in flags}.values())
    order = lambda hit: (hit['line'], hit['rule'], hit['text'])
    return cleaned, {'file': str(path), 'fixed': fixed,
                     'flagged': sorted(flags, key=order),
                     'review': sorted({(hit['rule'], hit['line'], hit['text']): hit for hit in review}.values(), key=order)}


SENTENCE_END = re.compile(
    r'(?:[。！？!?]+|(?<!\d)[.．]+|[.．]+(?!\d))[」』）)”’"\]_*]*')
PROSE_LAYOUT = re.compile(r'(?m)^(?:[ \t]*$|[ \t]*(?:#{1,6}\s|[|>]|[-*+]\s|\d+[.)]\s|\\(?:begin|end|section|item)\b))')
CONTENT_OVERLAP = 0.65


def sentence_spans(text):
    """Split prose without treating a decimal point as a sentence boundary."""
    start = 0
    content_end = len(text.rstrip())
    for end in SENTENCE_END.finditer(text):
        stop = end.end()
        if end[0] == '.' and stop < content_end:
            left, right = text[start:end.start()], text[stop:stop + 2]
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


SCIENTIFIC_CONTENT = re.compile(
    r'\d|[+−±]|識別|仮定|条件|対照|処置|比較|効果|推定|係数|標本|母集団|欠測|区間|確率|帰無|反実仮想|'
    r'整合|均衡|\b(?:if|unless|provided|conditional|assumpt\w*|control|treated|treatment|estimat\w*|'
    r'coefficient|sample|population|missing|interval|hypothes\w*|counterfactual|equilibrium)\b', re.I)
EMPTY_PREFACE = re.compile(
    r'(?:念のため(?:に)?(?:お)?断っておく|念のため(?:に)?申し(?:上げる|上げます)|'
    r'念のため(?:に)?付言する|あらかじめ(?:お)?断り(?:しておく|します))[。．.!！ ]*')


def deletion_candidates(source, policy, *, genre=None, required_headings=(), selection=None, findings=None):
    """Locate flagged units and retain the original text and the reason to protect it.

    A keyword is not evidence that the other words in its sentence can be
    discarded. A structural line (including a table row or list item) is
    never a whole-sentence deletion; quantities, citations, equations and
    unidentified factual clauses also preclude a mechanical proposal.
    """
    if findings is None:
        findings = [(rule['id'], *match_span(rule, match)) for rule, match in
                    prose_matches(source, policy, 'flag', genre=genre,
                                  required_headings=required_headings, selection=selection)]
    if not findings:
        return []
    protected = protection_records(source, policy)
    candidates = []
    for start, end, unit in prose_units(source):
        hits = [(rid, a, b) for rid, a, b in findings if a < end and b > start]
        if not hits:
            continue
        facts = [{'text': source[a:b], 'start': a, 'end': b, 'reason': kind}
                 for a, b, kind in protected if a < end and b > start]
        if PROSE_LAYOUT.match(source[start:end]):
            reason = 'document structure; edit locally'
        elif facts:
            reason = 'protected source material'
        elif SCIENTIFIC_CONTENT.search(unit):
            reason = 'quantity or scientific statement'
        else:
            remaining = mask_spans(source[start:end], local_checks_module().merge_intervals(
                [(max(start, a)-start, min(end, b)-start) for _, a, b in hits]))
            reason = ('unmatched propositional text' if re.search(r'\w', remaining)
                      and not EMPTY_PREFACE.fullmatch(unit.strip()) else None)
        candidates.append({'start': start, 'end': end, 'text': unit, 'line': line_number(source, start),
                           'rules': list(dict.fromkeys(rid for rid, _, _ in hits)),
                           'protected': facts, 'reason': reason, 'action': 'review'})
    return candidates


def delete_flagged(source, policy, *, candidates=None):
    """Return a proposed deletion, not an accepted revision or file write."""
    if candidates is None:
        candidates = deletion_candidates(source, policy)
    deleted = [item for item in candidates if item['reason'] is None]
    for item in reversed(deleted):
        start, end = item['start'], item['end']
        if start == 0 or source[start - 1] == '\n':
            while end < len(source) and source[end] in ' \t':
                end += 1
        elif source[start - 1] in ' \t':
            start -= 1
        source = source[:start] + source[end:]
    return source, [item['text'] for item in deleted]


def returned_sentences(source, previous):
    """Detect potential repetitions; lexical similarity is not semantic equivalence."""
    def signature(text):
        return ({match[0] for match in re.finditer(r'[−+±-]?\d+(?:[.,．]\d+)*', text)},
                {text[a:b] for a, b, _ in protection_records(text, {'allowlist': []})})

    unchanged = Counter(previous['retained'])
    deleted = [(text, content_words(text), signature(text)) for text in previous['deleted']]
    for start, _, text in prose_units(source):
        if unchanged[text]:
            unchanged[text] -= 1
            continue
        words = content_words(text)
        quantities, protected = signature(text)
        if any(text == prior or (quantities == prior_facts[0] and protected == prior_facts[1]
                                and content_overlap(words, prior_words) >= CONTENT_OVERLAP)
               for prior, prior_words, prior_facts in deleted):
            yield dict(row('prose-paraphrase-return', line_number(source, start), text),
                       action='review',
                       advice='Compare the previous sentence and its new evidence; retain facts and remove only redundant wording.')


def fix_deliverables(source, path, artifacts=(), *, inspect=False, previous=None,
                     genre=None, profile=None, project=None, field=None,
                     required_headings=(), selection=None, commit_artifacts=False):
    """Repair static wording; report editorial candidates and stage artifact updates.

    Delivery callers can incorporate artifact_update into their publication
    transaction. A failed review does not overwrite a saved artifact. Explicit
    commit_artifacts is for standalone callers that request immediate writes.
    """
    policy = delivery_policy()
    resolved = None

    def repair(original, target, *, primary=False):
        nonlocal resolved
        if Path(target).suffix.lower() in CODE:
            return fix(original, target, policy, inspect=inspect)
        named = genre if primary else None
        selected_template = selection if primary else None
        headings = required_headings if primary else ()
        try:
            picked = (selected_template or {}).get('genre') or named
            identified = structure_genres().identify_genre(picked, manuscript=original)['genre']
        except (ValueError, json.JSONDecodeError):
            identified = None
        # Use the same source view, candidate IDs, raw spans and exemptions as
        # explicit review for a selected/inferred document genre.
        editorial = None
        if resolved is None and (identified is not None or inspect or project is not None):
            resolved = project if isinstance(project, dict) else resolve(project or Path.cwd())
        if identified is not None or inspect:
            editorial = review_report(original, target, resolved, genre=named, profile=profile, field=field,
                                      policy=policy, required_headings=headings, selection=selected_template)
        text, static = original, []
        if editorial is not None:
            edits = [(edit['raw_start'], edit['raw_end'], item['rule_id'], edit['replacement'])
                     for item in editorial['candidates']
                     if item['action'] in ('replace', 'delete') and (edit := item.get('suggested_edit'))]
            text, static = apply_edits(original, edits)
        if editorial is not None and original == text:
            findings = {'file': str(target), 'fixed': [],
                        'flagged': [{**hit, 'rule': hit['rule_id']}
                                    for hit in editorial['candidates'] if hit['action'] == 'flag'],
                        'review': []}
        else:
            text, findings = fix(text, target, policy, inspect=inspect and editorial is None,
                                 genre=identified, profile=profile, project=resolved, field=field,
                                 required_headings=headings, selection=selected_template)
            findings['fixed'] = static + findings['fixed']
        candidates = deletion_candidates(text, policy, genre=identified,
                                         required_headings=headings, selection=selected_template,
                                         findings=[(hit['rule'], hit.get('raw_start', hit['start']),
                                                    hit.get('raw_end', hit['end']))
                                                   for hit in findings['flagged'] if 'start' in hit])
        proposal, deleted = delete_flagged(text, policy, candidates=candidates)
        if candidates:
            findings['deletion_candidates'] = candidates
        if deleted:
            findings['deletion'] = {'deleted': deleted, 'retained': [unit for _, _, unit in prose_units(proposal)],
                                    'proposed_text': proposal}
        if prior := (previous or {}).get(str(target)):
            findings['review'].extend(returned_sentences(original, prior))
        for hit in delivery_rhythm(text, target, genre=identified, include_review=True,
                                   native_metrics=editorial['metrics']['native_style']
                                   if editorial is not None and text == original else None):
            (findings['review'] if hit.get('action') == 'review' else findings['flagged']).append(hit)
        if editorial is not None:
            findings['editorial_review'] = editorial
            findings['review'].extend({**hit, 'rule': hit['rule_id']} for hit in editorial['candidates']
                                      if hit['action'] == 'review')
        return text, findings

    cleaned, final = repair(source, path, primary=True)
    staged, reports = [], [final]
    for artifact in artifacts:
        before = file_text(artifact)
        after, report = repair(before, artifact)
        if before != after:
            report['artifact_update'] = {'before_sha256': hashlib.sha256(before.encode('utf-8')).hexdigest(),
                                         'after': after}
            staged.append((artifact, before, after))
        reports.append(report)
    if commit_artifacts and not any(report['flagged'] for report in reports):
        for change in staged:
            write_change(*change)
    return cleaned, reports


def blocking_hits(paths, *, policy=None, advice=False):
    """Each blocking prose hit as 'FILE:LINE: RULE: TEXT', for rewriting a brief or a delegated deliverable.
    With advice, the rule's advice (or note) follows on an indented line, so the repair needs no rule lookup."""
    policy = dictionary() if policy is None else policy
    lines = []
    for path in paths:
        source = file_text(path)
        if path.suffix.lower() in CODE:
            flags, _ = code_matches(source, path, policy)
            lines.extend(f"{path}:{hit['line']}: {hit['rule']}: {hit.get('text', '')}" for hit in flags)
            continue
        for rule, match in prose_matches(source, policy):
            if rule['action'] == 'flag':
                start = match.start() if hasattr(match, 'start') else match[0]
                text = match.group(0) if hasattr(match, 'group') else str(match)
                lines.append(f"{path}:{source.count(chr(10), 0, start) + 1}: {rule['id']}: {text}")
                hint = rule.get('advice') or rule.get('note')
                if advice and hint:
                    lines.append(f"    -> {hint}")
    return lines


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


# Structural diagnostics share R1's source view and W3's genre selection. They
# are read-only review rules, not regular-expression replacements.
STRUCTURE_PROSE = frozenset(('body', 'list'))
STRUCTURE_HIDDEN = frozenset(('header', 'fence', 'quarto', 'shortcode', 'claim_marker', 'html_comment',
    'html_tag', 'html_code', 'doi', 'url', 'footnote_ref', 'backticks', 'citation', 'dollars', 'math',
    'code', 'tex_hidden', 'tex_footnote', 'tex_comment', 'reference_definition', 'reference',
    'link_metadata', 'quote', 'block_quote', 'table', 'footnote'))
STRUCTURE_LIST_GENRES = frozenset(('seminar', 'short_talk', 'reading_deck', 'research_meeting',
    'research_update', 'coauthor_request', 'replication_readme', 'data_verification_sheet',
    'research_handback', 'incident_report'))
ASSUMPTION_SECTION = re.compile(r'仮定|識別条件|モデルの条件|変数(?:の)?定義|適用条件|'
    r'\b(?:assumptions?|model conditions|variable definitions?|eligibility)\b', re.I)
ASSUMPTION_ITEM = re.compile(r'^(?:\s*(?:[-+*]|\d+[.)])\s+|\s*\\item\s*)?\s*\**'
    r'(?:仮定|条件|定義|変数|Assumption|Condition|Definition|Variable)\s*(?:[\d０-９A-Z]+|[:：])', re.I)
SOURCE_LABEL = re.compile(r'^\s*(?:出典|資料|注記?|表\s*\d*|図\s*\d*|変数|証明|'
    r'Sources?|Notes?|Table\s*\d*|Figure\s*\d*|Variable|Proof)\s*[:：—―]', re.I)
SUMMARY_TITLE = re.compile(r'^(?:まとめ|総括|おわりに|終わりに|結論|要約|Summary(?: of findings)?|Conclusion[s]?)$', re.I)
REDUNDANT_BRACKET = re.compile(r'[（(]\s*(?:概要|詳細|概説|補足|まとめ|要点|ポイント|Overview|Details?|Summary)\s*[）)]\s*$', re.I)
BOLD_RUN = re.compile(r'(?<!\*)\*{2,3}(?!\*)|(?<!_)_{2,3}(?!_)')
DASH_RUN = re.compile(r'[-‐–—―─━−]{1,}|ー{2,}')
LABEL_BOLD = re.compile(r'^\s*(?:[-+*]|\d+[.)])\s+(?:\*\*([^*\n]+?)\*\*\s*[:：]|\*\*([^*\n]+?[:：])\*\*)')


@lru_cache(maxsize=1)
def structure_genres():
    path = next(path for path in (HERE / 'genre_structures.py', HERE / 'TOOL_genre_structures.py') if path.is_file())
    spec = importlib.util.spec_from_file_location('ers_structure_genres', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def structure_title(text):
    return re.sub(r'^\s*(?:\d+(?:\.\d+)*[.、]?\s+|第\s*\d+\s*節\s*)', '', text).strip().casefold()


def structural_genre(view, genre, selection):
    genres = structure_genres()
    explicit = genre if genre is not None else view.genre
    if selection is not None:
        selected = selection.get('genre')
        if explicit is not None and genres.canonical_genre(explicit) != selected:
            raise ValueError(f"structure genre conflicts with selected template: Set --genre to the selected template's "
                             f"canonical genre ({selected}) or select the matching template.")
        return genres.identify_genre(selected, manuscript=view.source)
    if explicit is not None and genres.canonical_genre(explicit) not in genres.registry()['genres']:
        # Legacy review accepted free-text genres. Do not infer a paper from one.
        return {'genre': None, 'provenance': 'unknown', 'reason': 'unregistered explicit genre: ' + explicit}
    try:
        return genres.identify_genre(explicit, manuscript=view.source)
    except json.JSONDecodeError:
        return {'genre': None, 'provenance': 'unknown', 'reason': 'invalid structure marker'}


def structural_headings(genre, required, selection):
    """W3's required slots and author-supplied headings are not style targets."""
    registry = structure_genres().registry()
    titles = {structure_title(title) for title in required}
    if genre is None:
        return titles
    if selection is not None and selection.get('entry'):
        entries = (selection['entry'],)
    else:
        entries = tuple(entry for entry in registry['genres'][genre].values()
                        if isinstance(entry, dict) and 'required_slots' in entry)
    for entry in entries:
        for slot in entry['required_slots']:
            role = registry['roles'].get(slot, {})
            for field in ('names', 'short_names'):
                titles.update(structure_title(value) for value in role.get(field, {}).values())
        # Even optional headings explicitly selected by the author are protected.
        for title in entry.get('headings', {}).values():
            titles.update(structure_title(value) for value in (title.values() if isinstance(title, dict) else (title,)))
    if genre == 'paper':
        titles.update(structure_title(title) for title in ('結論', 'おわりに', '終わりに', 'Conclusion', 'Conclusions'))
    return titles


def bold_flanks(source, start, end):
    """CommonMark-style left/right flanking, including Japanese punctuation."""
    before, after = source[start - 1:start] if start else '', source[end:end + 1]
    whitespace = lambda c: not c or c.isspace()
    punct = lambda c: bool(c) and (unicodedata.category(c)[0] in 'PS' or c in r'!"#$%&\'()*+,-./:;<=>?@[\]^_`{|}~')
    left = not whitespace(after) and (not punct(after) or whitespace(before) or punct(before))
    right = not whitespace(before) and (not punct(before) or whitespace(after) or punct(after))
    if source[start] == '_':
        return left and (not right or punct(before)), right and (not left or punct(after))
    return left, right


def structural_blocks(view):
    """Restore a wrapped list item without merging distinct numbered items."""
    blocks = []
    marker = re.compile(r'^\s*(?:[-+*]\s+|\d+[.)]\s+|\\item(?:\[[^\]]*\])?)')
    for block in view.blocks:
        if (blocks and block['kind'] == blocks[-1]['kind'] == 'list'
                and blocks[-1]['end'] == block['start'] and blocks[-1]['section'] == block['section']
                and not marker.match(view.source[block['start']:block['end']])):
            parent = blocks[-1]
            parent.update(end=block['end'], raw_end=block['raw_end'], end_line=block['end_line'],
                          display_end=block['display_end'], display=parent['display'] + block['display'],
                          display_mapping=parent['display_mapping'] + block['display_mapping'])
        else:
            blocks.append(dict(block))
    return blocks


def details_ranges(view):
    """Recognize matched HTML details tags, not code examples."""
    stack, records = [], []
    tags = {(r['start'], r['end']) for r in view.protected_ranges if r['reason'] == 'html_tag'}
    for match in re.finditer(r'</?details\b[^>]*>', view.source, re.I):
        if match.span() not in tags:
            continue
        if match[0].startswith('</'):
            if stack:
                start = stack.pop()
                if not stack:
                    records.append(dict(start=start, end=match.end(), reason='details'))
        else:
            stack.append(match.start())
    return records


def structural_bold(view, blocks, reason_at):
    """Yield strong groups and malformed runs from original markup, never display guesses."""
    source = view.source
    for block in blocks:
        left, right = block['start'], block['end']
        if view.kind == 'tex':
            for match in re.finditer(r'\\textbf\s*\{', source[left:right]):
                start, content = left + match.start(), left + match.end()
                end = group_end(source, content - 1)
                if end <= right and source[end - 1:end] == '}':
                    yield start, end, content, end - 1, True, reason_at(start, end, block)
                else:
                    yield start, content, content, content, False, reason_at(start, content, block)
            continue
        pending = {}
        for marker in BOLD_RUN.finditer(source, left, right):
            start, end = marker.span()
            escape_at = start
            while escape_at > left and source[escape_at - 1] == '\\':
                escape_at -= 1
            if (start - escape_at) % 2:
                continue
            reason = reason_at(start, end, block)
            can_open, can_close = bold_flanks(source, start, end)
            key = marker[0][0]
            if key == '_' and source[start - 1:start].isalnum() and source[end:end + 1].isalnum():
                reason = reason or 'literal-intraword-identifier'
            if not reason and key not in pending and key == '*':
                coefficient = re.search(r'(?:\d+[.．]\d+|\b[01])$', source[max(left, start - 16):start])
                next_marker = BOLD_RUN.search(source, end, right)
                if (coefficient and (not can_open or not next_marker or next_marker[0][0] != '*')
                        or not can_open and re.match(r'\s*(?:p\s*[<=>]|有意水準|significan)', source[end:right], re.I)):
                    reason = 'statistical-significance'
            if reason:
                yield start, end, start, end, False, reason
                continue
            # Thematic breaks are never broken strong delimiters.
            line_end = source.find('\n', end, right)
            line = source[max(left, source.rfind('\n', left, start) + 1):line_end if line_end != -1 else right]
            if re.fullmatch(r'\s*(?:\*\s*){3,}|\s*(?:_\s*){3,}', line):
                yield start, end, start, end, False, 'thematic-break'
                continue
            if key in pending:
                a, b, opens = pending.pop(key)
                valid = opens and can_close and bool(source[b:start].strip())
                yield a, end, b, start, valid, reason_at(a, end, block) if valid else None
            else:
                pending[key] = (start, end, can_open)
        for a, b, _ in pending.values():
            yield a, b, a, b, False, None


def academic_structure(view, policy=None, *, genre=None, required_headings=(), sentence_ids=None,
                       sentence_limit=None, selection=None):
    """Review structural rules with R1 source offsets, denominators and reasons.

    `sentence_ids` maps normalized sentence-start offsets (or (start,end) pairs)
    to caller IDs. Unbound sentences get position-derived IDs. No input is edited.
    """
    policy = dictionary() if policy is None else policy
    rules = {rule['id']: rule for rule in policy['rules'] if rule.get('kind') == 'structural'}
    if not rules:
        return {'candidates': [], 'excluded': [], 'metrics': {}, 'genre': {
            'genre': view.genre, 'provenance': 'not-evaluated', 'reason': 'no structural rules in policy'}}
    selected = structural_genre(view, genre, selection)
    genre = selected['genre']
    applicability = structure_genres().check_applicability(genre, rules, selection=selection)
    waived = {rid: value['reason'] for rid, value in applicability['exemptions'].items()}
    for rid, rule in rules.items():
        if 'genres' in rule and genre not in rule['genres'] and rid not in applicability['required_checks']:
            waived.setdefault(rid, 'unknown-genre' if genre is None else 'genre-not-applicable: ' + genre)
    if genre in STRUCTURE_LIST_GENRES:
        for rid in ('excess_list', 'bold_label_list', 'ja-long-sentence'):
            if rid not in applicability['required_checks']:
                waived.setdefault(rid, 'genre-structured-items: ' + genre)
    titles = structural_headings(genre, required_headings, selection)
    source = view.source
    blocks = structural_blocks(view)
    candidates, excluded, metrics = [], [], {}
    exclusion_keys = set()
    hidden = [row for row in view.protected_ranges if row['reason'] in STRUCTURE_HIDDEN]
    details = details_ranges(view)
    # Prefix maxima locate the first overlapping reason, including nested spans.
    records = sorted(hidden + details, key=lambda row: (row['start'], row['end']))
    ends = []
    for record in records:
        ends.append(max(record['end'], ends[-1] if ends else 0))

    def protection(start, end):
        index = bisect_right(ends, start)
        if index < len(records) and records[index]['start'] < end:
            return records[index]['reason']
        return None

    def emit(rid, start, end, reason=None, **extra):
        if rid not in rules or start >= end:
            return
        reason = reason or waived.get(rid)
        location = view.location(start, end)
        if reason:
            key = (rid, start, end, reason)
            if key not in exclusion_keys:
                excluded.append(dict(rule_id=rid, reason=reason, **location, **extra))
                exclusion_keys.add(key)
        else:
            candidates.append(dict(rule_id=rid, action='review', reason=rules[rid]['advice'],
                                   text=source[start:end], original_text=view.raw[location['raw_start']:location['raw_end']],
                                   **location, **extra))

    def block_reason(block):
        if block['kind'] not in STRUCTURE_PROSE | {'heading'}:
            return 'block-' + block['kind']
        if any(r['start'] <= block['start'] and block['end'] <= r['end'] + int(source[r['end']:r['end']+1] == '\n')
               for r in details):
            return 'details'
        return None

    def list_reason(block):
        reason = block_reason(block)
        if reason:
            return reason
        if block['kind'] != 'list':
            return None
        if ASSUMPTION_SECTION.search(block['section']) or ASSUMPTION_ITEM.match(source[block['start']:block['end']]):
            return 'assumption-or-variable-definition'
        if genre in ('referee_report', 'referee_correspondence') and re.match(r'\s*(?:\d+[.)]|[-+*]\s+\**(?:Comment|Question|指摘|質問)\s*\d)', source[block['start']:block['end']], re.I):
            return 'numbered-referee-comment'
        if genre in STRUCTURE_LIST_GENRES:
            return 'genre-structured-items: ' + genre
        return None

    def reason_at(start, end, block):
        return block_reason(block) or protection(start, end)

    def visible_span(block, a, b):
        raw_a = block['display_mapping'][a][0]
        raw_b = block['display_mapping'][b - 1][1]
        return view.normalized_span(raw_a, raw_b)

    def metric(rid, count, denominator, threshold=None, **extra):
        if rid in rules:
            metrics[rid] = dict(count=count if rid not in waived else 0, denominator=denominator, threshold=threshold,
                                applicable=rid not in waived, **extra)
            if rid in waived:
                metrics[rid].update(reason=waived[rid], observed_count=count)

    # Exclude quoted characters while retaining the display positions of prose.
    # Formula/citation syntax has already been removed by SourceView.
    quotes = local_checks_module().merge_intervals([
        (r['raw_start'], r['raw_end']) for r in hidden if r['reason'] in ('quote', 'block_quote')]
        + [(row['raw_start'], row['raw_end']) for r in details
           for row in (view.location(r['start'], r['end']),)])
    quote_ends = [b for _, b in quotes]
    def prose_display(block):
        return ''.join(' ' if (i := bisect_right(quote_ends, a)) < len(quotes) and quotes[i][0] < b
                       and c != '\n' else c for c, (a, b) in zip(block['display'], block['display_mapping']))

    prose = [(block, prose_display(block)) for block in blocks if block['kind'] in STRUCTURE_PROSE]
    eligible = [(block, text) for block, text in prose if list_reason(block) is None]
    body_chars = sum(sum(not c.isspace() for c in text) for _, text in eligible)
    list_blocks = [block for block, _ in eligible if block['kind'] == 'list']
    raw_line_ends = [m.end() for m in re.finditer(r'\r\n|\r|\n', view.raw)]
    def visible_lines(block, text):
        return len({bisect_right(raw_line_ends, a) for char, (a, _) in zip(text, block['display_mapping'])
                    if not char.isspace()})
    lines = sum(visible_lines(block, text) for block, text in eligible)
    list_lines = sum(visible_lines(block, text) for block, text in eligible if block['kind'] == 'list')
    for block, text in prose:
        reason = list_reason(block)
        if reason:
            for rid in ('excess_bold', 'excess_list', 'bold_label_list', 'ja-long-sentence'):
                if rid == 'excess_list' and block['kind'] != 'list':
                    continue
                emit(rid, block['start'], block['end'], reason)
    ratio = list_lines / lines if lines else 0
    if 'excess_list' in rules:
        limit = rules['excess_list']['max_line_share']
        metric('excess_list', list_lines, lines, limit, line_share=ratio, unit='visible-lines')
        if ratio > limit:
            for block in list_blocks:
                emit('excess_list', block['start'], block['end'], metrics=metrics['excess_list'])

    # Count rendered groups, not runs of stars or emphasized characters.
    strong, protected_bold_chars, malformed, rendered = [], 0, 0, 0
    block_starts = [block['start'] for block in blocks]
    eligible_starts = {block['start'] for block, _ in eligible}
    display_starts = [a for a, _ in view.display_mapping]
    for a, b, inner_a, inner_b, valid, reason in structural_bold(view, blocks, reason_at):
        block = blocks[bisect_right(block_starts, a) - 1]
        block_kind = block['kind']
        # A definition does not waive unrelated strong groups on the same line.
        following = re.split(r'[。！？!?\n]', source[b:block['end']], maxsplit=1)[0]
        following = re.split(r'\*\*|__', following, maxsplit=1)[0]
        defined = (re.search(r'^\s*(?:とは|は[^。]{0,40}と定義|を[^。]{0,40}と定義|を定義|を指す|を表す|と呼ぶ|と記す|を記す|is defined as|denotes|stands for)', following, re.I)
                   or ASSUMPTION_SECTION.search(block['section']) or ASSUMPTION_ITEM.match(source[block['start']:block['end']]))
        # Mathematical notation inside a valid bold group still disqualifies it
        # from density and repair, but is not itself a malformed marker.
        if not valid:
            if not reason:
                malformed += 1
            emit('bold_not_rendered', a, b, reason, suggested_edit=None)
            if reason:
                emit('excess_bold', a, b, reason)
        if valid:
            rendered += not bool(reason)
            contextual_reason = reason or list_reason(block) or ('research-definition' if defined else None)
            if contextual_reason or block_kind not in STRUCTURE_PROSE:
                if defined and not reason and block['start'] in eligible_starts and inner_a < inner_b:
                    raw_a, raw_b = view.mapping[inner_a][0], view.mapping[inner_b - 1][1]
                    left, right = bisect_left(display_starts, raw_a), bisect_left(display_starts, raw_b)
                    protected_bold_chars += sum(not c.isspace() for c in view.display[left:right])
                emit('excess_bold', a, b, contextual_reason or 'block-' + block_kind)
            else:
                strong.append((a, b, inner_a, inner_b))
    bold_body_chars = max(0, body_chars - protected_bold_chars)
    density = 1000 * len(strong) / bold_body_chars if bold_body_chars else 0
    metric('bold_not_rendered', malformed, rendered + malformed, unit='strong-groups-or-malformed-runs')
    if 'excess_bold' in rules:
        rule = rules['excess_bold']
        metric('excess_bold', len(strong), bold_body_chars, rule['max_per_1000'], per_1000=density,
               min_body_chars=rule['min_body_chars'], unit='visible-body-characters')
        if bold_body_chars > rule['min_body_chars'] and density > rule['max_per_1000']:
            for a, b, inner_a, inner_b in strong:
                inner = source[inner_a:inner_b]
                # Remove markup only when purely textual and no protected material.
                safe = (not re.search(r'[\d*_\\$<>{}\[\]]', inner) and not protection(a, b)
                        and (view.kind == 'tex' or inner_a - a == b - inner_b == 2))
                edit = {**view.location(a, b), 'replacement': inner} if safe else None
                emit('excess_bold', a, b, metrics=metrics['excess_bold'], suggested_edit=edit)

    import regex as unicode_regex
    emoji = unicode_regex.compile(r'\p{Regional_Indicator}{2}|[0-9#*]\ufe0f?\u20e3|'
        r'(?:\p{Emoji_Presentation}|\p{Extended_Pictographic}\ufe0f)\ufe0f?\p{Emoji_Modifier}?'
        r'(?:\u200d\p{Extended_Pictographic}\ufe0f?\p{Emoji_Modifier}?)*[\U000e0020-\U000e007f]*')
    emoji_count = 0
    for block in blocks:
        for match in emoji.finditer(source, block['start'], block['end']):
            a, b = match.span()
            reason = reason_at(a, b, block)
            if match[0][0] in '✓✔☑✅❎❌↔↕↖↗↘↙⬅➡⬆⬇➕➖✖' or re.search(r'調査票|回答欄|questionnaire|response options', block['section'], re.I):
                reason = reason or 'statistical-or-survey-symbol'
            emoji_count += not bool(reason)
            emit('emoji_prohibited', a, b, reason)
    metric('emoji_prohibited', emoji_count, body_chars, unit='visible-body-characters')

    dash_counts = Counter()
    headings, preceding = [], []
    protected_claims = {'math', 'dollars', 'citation', 'quote', 'block_quote', 'tex_hidden'}
    preceding_claims = set()
    protected_records = [row for row in hidden if row['reason'] in protected_claims]
    claim_starts = [row['start'] for row in protected_records]

    def claim_fragments(block):
        # A formula, citation or quotation omitted from display can introduce
        # new information. Do not equate sentences on displayed words alone.
        first = bisect_left(claim_starts, block['start'])
        last = bisect_left(claim_starts, block['end'])
        return {source[r['start']:r['end']] for r in protected_records[first:last]}

    def summary_key(sentence):
        sentence = unicodedata.normalize('NFKC', sentence)
        sentence = re.sub(r'\s+', '', sentence).rstrip('。.!?！？')
        # Keep decimal punctuation, signs, variable case and all quantities.
        return re.sub(r'(?<!\d)[.,、]|[.,、](?!\d)', '', sentence)
    # Preserve this short-document heading diagnostic. Repeated conclusions
    # in long manuscripts are reviewed by academic_japanese's recap index.
    summary_limit = rules.get('short_summary_heading', {}).get('max_body_chars', 2000)
    label_run = []
    label_limit = rules.get('bold_label_list', {}).get('min_run', 3)
    label_count = 0
    def flush_labels():
        nonlocal label_count
        if len(label_run) >= label_limit:
            label_count += len(label_run)
            for a, b, reason in label_run:
                emit('bold_label_list', a, b, reason, run_length=len(label_run))
        label_run.clear()

    colon_count = heading_count = bracket_count = summary_count = 0
    for index, block in enumerate(blocks):
        a, b = block['start'], block['end']
        text = source[a:b]
        display = block['display'].strip()
        kind = block['kind']
        if kind == 'heading':
            title = structure_title(display)
            heading_reason = 'required-heading' if title in titles else block_reason(block)
            headings.append(block)
            if re.search(r'とは\s*[:：]', display):
                reason = heading_reason or ('research-definition' if (ASSUMPTION_SECTION.search(display)
                    or re.match(r'^(?:[A-Z][A-Z0-9_-]{1,14}|.*(?:の定義|変数定義))\s*とは\s*[:：]', display)) else None)
                heading_count += not bool(reason)
                emit('heading_colon', a, b, reason)
            if REDUNDANT_BRACKET.search(display):
                bracket_count += not bool(heading_reason)
                emit('redundant_bracket', a, b, heading_reason)
            if SUMMARY_TITLE.fullmatch(title):
                # Require repeated content, not just a heading or a short document.
                following = []
                following_claims = set()
                for other in blocks[index + 1:]:
                    if other['kind'] == 'heading':
                        break
                    if other['kind'] in STRUCTURE_PROSE and not list_reason(other):
                        following.append(prose_display(other))
                        following_claims.update(claim_fragments(other))
                summarized = [s for _, _, s, _ in sentence_spans('\n'.join(following))]
                old = {summary_key(s) for p in preceding for _, _, s, _ in sentence_spans(p)}
                repeat = (bool(summarized) and following_claims <= preceding_claims
                          and all(summary_key(s) in old for s in summarized))
                reason = heading_reason or ('document-length' if body_chars >= summary_limit else
                                            'summary-adds-information-or-no-confirmed-repetition' if not repeat else None)
                summary_count += not bool(reason)
                emit('short_summary_heading', a, b, reason, repeated_sentences=len(summarized) if repeat else 0)
        if kind in STRUCTURE_PROSE and not list_reason(block):
            preceding.append(prose_display(block))
            preceding_claims.update(claim_fragments(block))
        for match in re.finditer(r'[^\n]+', text):
            start, end = a + match.start(), a + match.end()
            line = match[0]
            hits = []
            for dash in DASH_RUN.finditer(line):
                left, right = dash.span()
                value = dash[0]
                # Minus signs, numeric/date ranges, compound terms and ordinary list markers.
                before, after = line[:left], line[right:]
                protected = reason_at(start + left, start + right, block)
                if kind == 'heading':
                    protected = protected or ('required-heading' if structure_title(display) in titles else 'block-heading')
                if (re.search(r'\d\s*$', before) and re.match(r'\s*\d', after)
                        or re.match(r'\s*\d', after) and len(value) == 1
                        or SOURCE_LABEL.match(line) or (not before.strip() and (SOURCE_LABEL.match(after)
                            or re.match(r'\s*[^\s「『]{1,12}[「『]', after)))
                        or re.search(r'\d(?:年|年度|月|日)\s*$', before) and re.match(r'\s*\d', after)
                        or DASH_RUN.fullmatch(line.strip())):
                    if value not in ('-', '−') or protected:
                        emit('dash_decoration', start + left, start + right, protected or 'numeric-range-or-source')
                    continue
                if len(value) == 1 and value not in '—―' or value == '--' and view.kind != 'tex':
                    continue
                if protected:
                    emit('dash_decoration', start + left, start + right, protected)
                    continue
                hits.append((left, right))
            if hits:
                first, last = hits[0], hits[-1]
                trailing = not line[last[1]:].strip(' \t。．.!?！？')
                if trailing and re.search(r'[、，,・／/]', line[:last[0]]) and kind in STRUCTURE_PROSE:
                    rid, x, y = 'dash_list_ending', start, start + last[1]
                    dash_counts[rid] += 1
                    emit(rid, x, y)
                elif len(hits) >= 2 and line[:first[0]].strip() and line[last[1]:].strip():
                    rid = 'dash_insertion'
                    dash_counts[rid] += 1
                    emit(rid, start + first[0], start + last[1])
                else:
                    for x, y in hits:
                        if (not line[:x].strip() or not line[y:].strip(' \t。．.!?！？') or y - x >= 2
                                or line[x - 1:x].isspace() or line[y:y + 1].isspace()):
                            dash_counts['dash_decoration'] += 1
                            emit('dash_decoration', start + x, start + y)
            if re.search(r'[:：]\s*$', line):
                colon = start + len(line.rstrip()) - 1
                reason = reason_at(colon, colon + 1, block)
                if kind == 'heading' or SOURCE_LABEL.match(line) or re.fullmatch(r'\s*[A-Z][A-Z0-9_]{1,14}\s*[:：]\s*', line):
                    reason = reason or 'heading-proof-source-or-variable-label'
                next_text = source[end:].lstrip('\n \t')
                if re.match(r'(?:[-+*]\s|\d+[.)]\s|\|[^\n]*\||\$|\\(?:item|begin|\[|\()|[>]|[−+\-]?\d|https?://)', next_text):
                    reason = reason or 'following-value-list-or-equation'
                colon_count += not bool(reason)
                emit('trailing_colon', colon, colon + 1, reason)
            label = LABEL_BOLD.match(line)
            if kind == 'list' and label:
                reason = list_reason(block)
                value = line[label.end():].strip()
                if re.fullmatch(r'[−+\-]?\d[\d,.．]*(?:\s*(?:年|月|日|円|人|件|%|％|pp|bps|USD|JPY|倍|割))?', value, re.I):
                    reason = reason or 'compact-statistical-label'
                if reason:
                    flush_labels()
                    emit('bold_label_list', start + label.start(), start + label.end(), reason)
                else:
                    label_run.append((start + label.start(), start + label.end(), None))
            else:
                flush_labels()
    flush_labels()
    for rid in ('dash_decoration', 'dash_insertion', 'dash_list_ending'):
        metric(rid, dash_counts[rid], body_chars, unit='visible-body-characters')
    metric('heading_colon', heading_count, len(headings), unit='headings')
    metric('redundant_bracket', bracket_count, len(headings), unit='headings')
    metric('short_summary_heading', summary_count, body_chars, summary_limit, unit='visible-body-characters')
    metric('trailing_colon', colon_count, lines, unit='visible-lines')
    metric('bold_label_list', label_count, list_lines, label_limit, unit='visible-list-lines')

    if 'ja-long-sentence' in rules:
        limit = rules['ja-long-sentence']['threshold'] if sentence_limit is None else sentence_limit
        if type(limit) is not int or limit <= 0:
            raise ValueError('sentence_limit must be a positive character count')
        sentences_checked = long_count = 0
        ids = sentence_ids or {}
        for block, display in prose:
            context_reason = list_reason(block)
            for a, b, sentence, _ in sentence_spans(display):
                if len(JA_CHAR.findall(sentence)) < 8:
                    continue
                size = sum(not c.isspace() for c in sentence.rstrip('。．！？.!?'))
                start, end = visible_span(block, a, b)
                sentence_details = dict(sentence_id=ids.get((start, end), ids.get(start, f'sentence:{start}:{end}')),
                               visible_chars=size, threshold=limit, display_text=sentence, suggested_edit=None)
                sentences_checked += not bool(context_reason)
                if size > limit:
                    long_count += not bool(context_reason)
                    emit('ja-long-sentence', start, end, context_reason, **sentence_details)
                elif not context_reason and sum(not c.isspace() for c in source[start:end].rstrip('。．！？.!?')) > limit:
                    # Preserve why an apparently long source sentence is short
                    # enough in display, including math and citation commands.
                    first, last = bisect_left(claim_starts, start), bisect_left(claim_starts, end)
                    reasons = sorted({row['reason'] for row in protected_records[first:last]})
                    if reasons:
                        emit('ja-long-sentence', start, end, 'non-prose-length: ' + ', '.join(reasons), **sentence_details)
        metric('ja-long-sentence', long_count, sentences_checked, limit, unit='Japanese-sentences')

    counts = Counter(row['rule_id'] for row in excluded)
    reasons = {rid: Counter(row['reason'] for row in excluded if row['rule_id'] == rid) for rid in metrics}
    for rid, result in metrics.items():
        result.update(excluded_count=counts[rid], excluded_reasons=dict(reasons[rid]))
    for hit in candidates + excluded:
        hit.setdefault('metrics', metrics.get(hit['rule_id'], {}))
    candidates.sort(key=lambda row: (row['rule_id'], -row.get('visible_chars', 0), row['start'], row['end']))
    excluded.sort(key=lambda row: (row['start'], row['end'], row['rule_id'], row['reason']))
    return {'candidates': candidates, 'excluded': excluded, 'metrics': metrics, 'genre': selected}


# Contextual Japanese advice is deliberately separate from the repair/flag
# dictionary: an editorial observation is not an adjudication of a claim.
JA_COMMA = re.compile(r'[、，]')
JA_SUMMARY = re.compile(r'^(?:まとめると|総じて|要するに|結論をまとめると|以上をまとめると)[、，\s]*')
JA_INTRO = re.compile(r'^(?:本(?:記事|報告|稿|文|資料|論文|節)|ここ)では[、，\s]*')
JA_NEGATIVE = re.compile(r'(?:では|じゃ|ものでは|ことでは)(?:ない|ありません)[。．]?$')
JA_SCIENCE_NEGATION = re.compile(r'識別|仮定|条件|帰無|仮説|棄却|反証|因果|内生|外生|有意|推定対象|'
                                 r'均衡|反実仮想|制約|比較|対照群|処置群|代替説明|独立|非交絡|平行トレンド')
JA_TOPIC = re.compile(r'([一-龠々ァ-ヶー]{2,}|[A-Za-z][A-Za-z0-9_]{1,})は(?!じ|ず)')
JA_COMMON_TOPIC = re.compile(r'^(?:場合|対象|効果|結果|理由|方法|内容|目的|必要|今回|本文|以下|'
                             r'推定値|標準誤差|係数|賃金|所得|雇用率|雇用|消費|価格|企業|家計|'
                             r'研究|分析|調査|統計|政府|市場|政策|標本|データ|補助金|需要|供給|'
                             r'処置群|対照群|確率|均衡|回帰|識別|比較|モデル|[A-Za-z_0-9]+)$')
JA_TECH_NOUN = re.compile(r'係数|標準誤差|信頼区間|処置群|対照群|操作変数|説明変数|被説明変数|'
                           r'固定効果|限界効果|推定量|推定値|潜在結果|平行トレンド|帰無仮説|'
                           r'均衡|識別|弾力性|確率|共変量|変数|パラメータ|ATT|LATE|ITT|ATE')
JA_CONDITION = re.compile(r'(?:なら|ならば|場合|とき|時|ため|ので|から|により|に応じ|によって|'
                           r'条件|仮定|限り|たら|れば|一方|ただし|しかし|および|及び|または|'
                           r'また、|ならびに|並びに|例えば|たとえば|すなわち)')
JA_DECLARATION = re.compile(r'(ポイント|理由|観点|方法|要点|項目|論点|貢献|仮定|比較対象)(?:は|が|を)'
                             r'[、，\s]*([0-9０-９]+|[一二三四五六七八九十])(?:つ|点|個|項目)')
JA_RESIDUE = re.compile(r'(?:箇条書き|Markdown|マークダウン|JSON|指定の(?:形式|文体)|'
                         r'ですます調|である調|[0-9０-９]+字以内)(?:で|に|を守って)'
                         r'[^。．]{0,20}(?:回答|出力|生成|記述|執筆|書|まとめ)|'
                         r'(?:ここでは|今回は)[^。．]{0,25}(?:詳述|説明|解説)しない')
JA_ACTOR = re.compile(r'([一-龠々ァ-ヶー]{2,15})(?:は|が)(?![、，])')
JA_DEFINITION = r'(?:を(?:ここでは|以下)?定義|と定義|を指す|をいう|とは|と呼ぶ|とする)'


@lru_cache(maxsize=1)
def japanese_usage_module():
    path = next(path for path in (HERE / 'japanese_check.py', HERE / 'TOOL_japanese_check.py') if path.is_file())
    spec = importlib.util.spec_from_file_location('ers_japanese_usage', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def academic_japanese(view, policy=None, *, genre=None, profile=None, required_headings=(),
                     sentence_ids=None, selection=None, project=None):
    """Review argument, pragmatics and usage with R1 source coordinates.

    Positions address original text; every proposed change remains a consultation.
    Counts are observations, not quality points or a permission to remove claims.
    """
    policy = dictionary() if policy is None else policy
    settings = policy.get('japanese_prose', {}).get('academic_review', {})
    rules = settings.get('rules', {})
    selected = structural_genre(view, genre, selection)
    if not rules or not JA_CHAR.search(view.source):
        return dict(candidates=[], excluded=[], metrics={}, genre=selected)
    canonical = selected['genre']
    slides = canonical in ('seminar', 'short_talk', 'reading_deck', 'research_meeting') or bool(
        SLIDE_SOURCE.search(view.source)) or genre in ('slide', 'slides')
    referee = canonical in ('referee_report', 'referee_correspondence') or genre in ('referee-response', 'referee_response')
    titles = structural_headings(canonical, required_headings, selection)
    source, ids = view.source, sentence_ids or {}
    blocks = structural_blocks(view)
    hidden = [r for r in view.protected_ranges if r['reason'] in STRUCTURE_HIDDEN] + details_ranges(view)
    hidden_spans = local_checks_module().merge_intervals([(r['start'], r['end']) for r in hidden])
    ends = [b for _, b in hidden_spans]
    protected = [r for r in view.protected_ranges if r['reason'] not in ('tex_markup',)]
    protected_terms = [] if project is None else [e for e in project.get('entries', ()) if e.get('term')]
    candidates, excluded, seen_keys, units = [], [], set(), []
    thresholds = settings.get('thresholds', {})
    comma_limit = thresholds.get('comma_count', 3)
    density_limit = thresholds.get('negative_count', 3)
    usage = japanese_usage_module()

    def overlaps(a, b):
        i = bisect_right(ends, a)
        return i < len(hidden_spans) and hidden_spans[i][0] < b

    def span(block, a, b):
        return view.normalized_span(block['display_mapping'][a][0], block['display_mapping'][b-1][1])

    def emit(rid, a, b, *, unit=None, exclusion=None, reason=None, **extra):
        if rid not in rules or a >= b:
            return
        key = (rid, a, b, exclusion)
        if key in seen_keys:
            return
        seen_keys.add(key)
        location = view.location(a, b)
        sa, sb = (a, b) if unit is None else (unit['start'], unit['end'])
        details = dict(rule_id=rid, category=rules[rid]['category'], **location,
                       sentence_id=ids.get((sa, sb), ids.get(sa, f'sentence:{sa}:{sb}')),
                       reason=exclusion or reason or rules[rid]['advice'], advice=rules[rid]['advice'],
                       text=source[a:b], original_text=view.raw[location['raw_start']:location['raw_end']],
                       decision='consult', applied=False, suggested_edit=None, **extra)
        if exclusion:
            excluded.append(details)
        else:
            candidates.append(dict(details, action='review'))

    def at(rid, u, a=0, b=None, *, exclusion=None, **extra):
        b = len(u['text']) if b is None else b
        if a >= b:
            return
        x, y = span(u['block'], u['offset'] + a, u['offset'] + b)
        emit(rid, x, y, unit=u, exclusion=exclusion, **extra)

    def evidence(u, a=0, b=None):
        b = len(u['text']) if b is None else b
        return view.location(*span(u['block'], u['offset'] + a, u['offset'] + b))

    def context_rule(u):
        block = u['block']
        if block['kind'] == 'list':
            if slides or canonical in STRUCTURE_LIST_GENRES:
                return 'structured-list'
            if ASSUMPTION_SECTION.search(block['section']) or ASSUMPTION_ITEM.match(source[block['start']:block['end']]):
                return 'assumption-or-definition-list'
        return None

    # Preserve token boundaries when protected material remains in display.
    # Inspect the raw source as well for facts omitted from the display view.
    for bi, block in enumerate(blocks):
        if block['kind'] not in STRUCTURE_PROSE | {'heading'}:
            continue
        text = ''.join(' ' if c != '\n' and overlaps(*view.normalized_span(a, b)) else c
                       for c, (a, b) in zip(block['display'], block['display_mapping']))
        if not JA_CHAR.search(text):
            continue
        if block['kind'] == 'heading':
            if slides and not re.match(r'^\s*#\s', source[block['start']:block['end']]):
                for comma in JA_COMMA.finditer(text):
                    a, b = span(block, *comma.span())
                    if re.search(r'\d[，、]\d', text[max(0, comma.start()-1):comma.end()+1]):
                        continue
                    why = ('required-heading' if structure_title(text) in titles else
                           'condition-or-question' if JA_CONDITION.search(text) or re.search(r'[？?]', text) else None)
                    emit('ja-slide-heading-comma', a, b, exclusion=why)
            continue
        for a, b, sentence, _ in sentence_spans(text):
            if not JA_CHAR.search(sentence):
                continue
            start, end = span(block, a, b)
            units.append(dict(text=sentence, offset=a, start=start, end=end, block=block, bi=bi,
                              raw=source[start:end]))
        # The spelling checker owns grammatical form and brackets. Its offsets
        # are relative to the original normalized block (not projected text).
        raw_block = source[block['start']:block['end']]
        masked = mask_spans(raw_block, [(max(0, a-block['start']), min(len(raw_block), b-block['start']))
                                      for a, b in hidden_spans if a < block['end'] and b > block['start']])
        for hit in usage.academic_usage(masked, profile=profile, genre=canonical or genre):
            a, b = block['start']+hit['start'], block['start']+hit['end']
            if overlaps(a, b):
                continue
            owner = next((u for u in reversed(units) if u['start'] <= a < u['end']), None)
            extra = {k: v for k, v in hit.items() if k not in ('rule_id', 'start', 'end', 'reason', 'excluded', 'category')}
            named = any(e.get('kind') in PROTECTED_TERMS and any(
                block['start']+m.start() < b and a < block['start']+m.end()
                for m in re.finditer(re.escape(e['term']), raw_block)) for e in protected_terms)
            emit(hit['rule_id'], a, b, unit=owner, reason=hit['reason'],
                 exclusion='project-research-term' if named else hit['reason'] if hit.get('excluded') else None, **extra)
        # Include text split by emphasis while preserving formatting. The raw
        # checker remains authoritative about literal spelling and whitespace.
        if text != raw_block and not overlaps(block['start'], block['end']):
            for hit in usage.academic_usage(text, profile=profile, genre=canonical or genre):
                if hit['rule_id'] not in ('ja-auxiliary-form','ja-formal-noun') or hit.get('excluded'):
                    continue
                a, b = span(block,hit['start'],hit['end'])
                if any(e.get('kind') in PROTECTED_TERMS and e['term'] in raw_block for e in protected_terms):
                    continue
                owner = next((u for u in reversed(units) if u['start'] <= a < u['end']), None)
                extra = {k: v for k,v in hit.items() if k not in ('rule_id','start','end','reason','excluded','category')}
                emit(hit['rule_id'],a,b,unit=owner,reason=hit['reason'],**extra)

    # Beamer renders frame titles even though R1 treats their commands as
    # metadata. Only simple titles are scanned, never nested TeX/quoted content.
    if slides and view.kind == 'tex':
        for m in re.finditer(r'\\(?:frametitle|begin\{frame\}(?:\[[^\]\n]*\])?)\s*\{([^{}\n]*)\}', source):
            if any(r['reason'] in ('code', 'fence', 'tex_comment', 'math', 'dollars', 'quote')
                   and r['start'] <= m.start() < r['end'] for r in protected):
                continue
            title = m[1]
            for comma in JA_COMMA.finditer(title):
                a = m.start(1)+comma.start()
                if not JA_CHAR.search(title) or re.search(r'\d[、，]\d', title[max(0,comma.start()-1):comma.end()+1]):
                    continue
                why = ('required-heading' if structure_title(title) in titles else
                       'condition-or-question' if JA_CONDITION.search(title) or re.search(r'[？?]', title) else None)
                if not re.search(r'[\\$「」『』]', title):
                    emit('ja-slide-heading-comma', a, a+1, exclusion=why)

    def words(text):
        # Reuse the tokenization used by the existing rhythm/style detectors.
        return list(style_tokens('ja', text))

    def nouns(tokens):
        return [(lemma, a, b) for lemma, _, tag, a, b in tokens if tag == 'n' and len(lemma) >= 2]

    def fact_tokens(text):
        return set(re.findall(r'[−+\-]?\d[\d,.．]*(?:[%％]|pp|円|人|年|件|点)?|'
                              r'\$[^$\n]+\$|\\\([^\n]*?\\\)|\\cite\w*\{[^{}]+\}|\[@[^\]]+\]|[「『][^」』]+[」』]|[（(][^）)\n]*(?:19|20)\d{2}[^）)\n]*[）)]|'
                              r'(?:(?:ない|なかった|ず|ません|除外|条件|なら|場合|限り|仮定))', text))

    def signature(text):
        return re.sub(r'[\W_]', '', JA_INTRO.sub('', JA_SUMMARY.sub('', text)))

    def repeated(text, other):
        left, right = signature(text), signature(other)
        if not left or not right:
            return False
        if left in right:
            return True
        return reply_overlap(left, right, minimum=8, threshold=.85)

    negative, paragraph_negatives, paragraph_units = [], Counter(), Counter()
    # Index exact previous occurrences and definition evidence by visible
    # sentence, not hidden source. No dictionary entry is automatically added.
    seen_topics, recap_index = set(), {}
    visible_prior = []
    last_block_index = -1
    definition_text = [(u['text'], u) for u in units]
    for i, u in enumerate(units):
        text, raw, bi = u['text'], u['raw'], u['bi']
        previous = units[i-1] if i else None
        following = units[i+1] if i+1 < len(units) else None
        prior = previous if previous and previous['bi'] == bi else None
        question = previous and bool(re.search(r'[？?]|(?:か|でしょうか)[。．]$', previous['text']))
        list_reason = context_rule(u)
        paragraph_units[bi] += 1
        if bi != last_block_index:
            visible_prior.extend(b['display'] for b in blocks[last_block_index+1:bi] if b['kind']=='heading')
            last_block_index = bi

        marker = JA_SUMMARY.match(text)
        recent = units[max(0, i-12):i]
        exact_prior = recap_index.get(signature(text), ())
        final_recap = (i > 0 and units[-1]['bi'] == bi and previous['bi'] != bi
                       and (exact_prior or any(repeated(text, v['text']) for v in recent)))
        if marker or final_recap:
            tail = [v for v in units[i:] if v['bi'] == bi]
            # Exact prior sentences can be arbitrarily far away in a long
            # paper. The local window remains for approximate matches; an
            # index avoids rescanning the entire preceding document.
            old_by_start = {v['start']: v for v in recent}
            for v in tail:
                old_by_start.update((w['start'], w) for w in recap_index.get(signature(v['text']), ()))
            old = sorted(old_by_start.values(), key=lambda v: v['start'])
            before = ' '.join(source[b['start']:b['end']] for b in {v['bi']:v['block'] for v in old if v['bi']!=bi}.values())
            before += ' '.join(v['raw'] for v in old if v['bi']==bi)
            same = bool(old) and all(any(repeated(v['text'], w['text']) for w in old) for v in tail)
            new = fact_tokens(source[u['block']['start']:u['block']['end']]) - fact_tokens(before)
            why = None if same and not new else 'new-claim-condition-or-no-confirmed-repetition'
            at('ja-summary-restatement', u, exclusion=why, repeated_sentences=len(tail) if same else 0,
               preceding=[evidence(w) for w in old if any(repeated(v['text'],w['text']) for v in tail)],
               new_fact_tokens=sorted(new))
        recap_index.setdefault(signature(text), []).append(u)
        if JA_INTRO.match(text):
            next_units = units[i+1:i+5]
            same = [v for v in next_units if repeated(text, v['text'])
                    and fact_tokens(raw) <= fact_tokens(v['raw'])]
            why = ('research-purpose-or-roadmap' if canonical == 'paper' or re.search(r'第[0-9０-９一二三四五六]+節|章|研究質問', text)
                   else 'new-introduction-or-no-confirmed-repetition' if not same else None)
            at('ja-meta-intro', u, exclusion=why, following=[evidence(v) for v in same])
        if m := JA_DECLARATION.search(text):
            count = int(m[2].translate(str.maketrans('０１２３４５６７８９','0123456789'))) if m[2].isdigit() else '一二三四五六七八九十'.index(m[2])+1
            subsequent = []
            for other in blocks[bi+1:]:
                if other['kind'] != 'list':
                    break
                subsequent.append(other)
            enum_positions = [view.location(b['start'],b['end']) for b in subsequent]
            if not enum_positions:
                for v in units[i:min(i+5,len(units))]:
                    if v['bi'] != bi:
                        break
                    enum_positions.extend(evidence(v,*ordinal.span()) for ordinal in
                                          re.finditer(r'第[一二三四五六七八九十0-9０-９]+(?:に|点|は)', v['text'])
                                          if v is not u or ordinal.start() > m.end())
            why = ('research-count' if m[1] in ('貢献','仮定','論点','比較対象') else
                   'no-following-enumeration' if not enum_positions else None)
            at('ja-count-declaration', u, *m.span(), exclusion=why, declared_count=count,
               actual_count=len(enum_positions), count_matches=count == len(enum_positions),
               list_positions=enum_positions)
        for m in JA_RESIDUE.finditer(text):
            why = ('research-scope' if re.search(r'詳述|説明|解説', m[0]) and canonical == 'paper' else
                   'referee-context' if referee else None)
            at('ja-instruction-residue', u, *m.span(), exclusion=why)
        if re.match(r'^もちろん[、，]', text) and len(text) <= thresholds.get('short_mochiron',30):
            at('ja-short-mochiron', u, exclusion='question-or-referee-response' if question or referee else None)
        if re.search(r'のは[、，][^。．]{1,50}[、，][^。．]{1,30}[。．]?$', text) and not re.search(r'(?:である|です|した|する|なる|ない)[。．]$',text):
            at('ja-cleft-list', u, exclusion='question-comparison-or-list' if question or list_reason or slides
               or re.search(r'比較|仮定|識別|条件',text) else None)
        if JA_NEGATIVE.search(text) and following and following['bi'] == bi and not JA_NEGATIVE.search(following['text']):
            why = ('scientific-negation-or-refutation' if referee or JA_SCIENCE_NEGATION.search(text+' '+following['text']) else
                   'not-confirmed-contrast' if not re.search(r'(?:だ|である|です|になる|であった|だった)[。．]?$',following['text']) else None)
            emit('ja-negative-parallelism', u['start'], following['end'], unit=u, exclusion=why,
                 negated=evidence(u), contrasted=evidence(following))
            if not why:
                negative.append(u)
                paragraph_negatives[bi] += 1

        commas = [m for m in JA_COMMA.finditer(text) if not re.search(r'\d[、，]\d', text[max(0,m.start()-1):m.end()+1])]
        positions = [evidence(u,*m.span()) for m in commas]
        if len(commas) >= comma_limit:
            # A sequence of coefficient or covariate names is not excess punctuation.
            enum = len(commas) >= 3 and len([p for p in JA_COMMA.split(text) if re.search(r'[をはがに].*(?:し|た|る|て|ます)',p)]) < 2
            at('ja-comma-load', u, exclusion='enumeration-or-structured-list' if enum or list_reason else None,
               comma_count=len(commas), comma_positions=positions)
        for m in commas:
            left, right = text[:m.start()], text[m.end():]
            topic = re.fullmatch(r'\s*[一-龠々ァ-ヶー]{1,10}(?:の[一-龠々ァ-ヶー]{1,8})?[はがを]',left)
            slide_pause = (slides and u['block']['kind']=='list' and len(text)<=thresholds.get('slide_chars',60)
                           and re.fullmatch(r'[ぁ-ん一-龠々ァ-ヶー]{2,10}(?:に|く|へ)', left))
            if not topic and not slide_pause:
                continue
            why = ('condition-or-separate-subject' if JA_CONDITION.search(text) or JA_ACTOR.search(right)
                   or len(commas)>1 or re.search(r'とは[、，]|(?:を|は|が)[、，]\s*[^、，]{1,14}[、，]',text) else None)
            rid = 'ja-slide-comma' if slides and u['block']['kind']=='list' and len(text)<=thresholds.get('slide_chars',60) else 'ja-pause-comma'
            if rid == 'ja-pause-comma' and list_reason:
                why = why or list_reason
            at(rid, u, *m.span(), exclusion=why, comma_positions=positions, topic=left.strip())

        if len(text)<=30 and commas and len(commas)==1 and re.match(r'^[ぁ-ん一-龠々ァ-ヶー]{2,10}(?:に|な|く|へ)[、，]',text):
            tail = text[commas[0].end():].rstrip('。．')
            if tail and (tail_words := words(tail)) and tail_words[-1][2] == 'n':
                at('ja-copy-noun',u,exclusion='slide-or-contextual-list' if slides or list_reason else None)
        if len(text)<=30 and len(commas)>=2 and not re.search(r'[をはが]',text):
            clauses_ = JA_COMMA.split(text.rstrip('。．'))
            if all(any(t[2]=='v' for t in words(p)) for p in clauses_):
                why = list_reason or ('prior-agent-or-object' if prior and re.search(r'[をはが]',prior['text']) else None)
                at('ja-bare-verb-chain',u,exclusion=why)

        if commas:
            first = text[:commas[0].start()]
            after = text[commas[0].end():]
            new_actor = JA_ACTOR.search(after)
            if (new_actor and not JA_ACTOR.search(first) and not JA_SUMMARY.match(text) and not JA_INTRO.match(text)
                    and re.search(r'(?:し|して|き|いて|り|って|て|で|なら|れば|たら|と)$', first)):
                antecedents = JA_ACTOR.findall(prior['text']) if prior else []
                same_actor = bool(antecedents) and set(antecedents)=={new_actor[1]}
                at('ja-actor-switch',u,exclusion='same-explicit-actor-or-structured-list' if list_reason or same_actor else None,
                   preceding_actor_candidates=antecedents,
                   following_actor=new_actor[1], preceding_clause=evidence(u,0,commas[0].start()),
                   following_clause=evidence(u,commas[0].end(),len(text)))
        for m in JA_TOPIC.finditer(text):
            word = m[1]
            prefix = text[:m.start()]
            if word in seen_topics or word in prefix or any(word in t for t in visible_prior) or prefix.endswith(('この','その','あの')):
                continue
            definition = next((evidence(v) for s,v in definition_text if re.search(re.escape(word)+JA_DEFINITION,s)
                               or re.search(JA_DEFINITION+r'[^。．]{0,8}'+re.escape(word),s)),None)
            entry = next((e for e in protected_terms if e['term']==word),None)
            if entry and entry.get('definition_text'):
                index = source.find(entry['definition_text'])
                if index>=0:
                    definition = view.location(index,index+len(entry['definition_text']))
            why = ('standard-or-technical-term' if JA_COMMON_TOPIC.fullmatch(word) or JA_TECH_NOUN.search(word)
                   or entry and entry.get('kind') in ('variable','estimand','institution') and entry.get('action')!='definition'
                   else 'defined-before-use' if definition and definition['start']<=u['start'] else None)
            at('ja-first-topic',u,*m.span(1),exclusion=why,term=word,definition_position=definition,
               definition_ref=entry.get('definition_ref') if entry else None)
        seen_topics.update(word for word,_,_ in nouns(words(text)))
        visible_prior.append(text)
        echo = re.search(r'([一-龠々ァ-ヶー]{2,})は[、，]?(.*?)(?:である|です|だ)[。．]?$',text)
        if echo and echo[2].endswith(echo[1]):
            word = echo[1]
            why = ('definition-or-technical-comparison' if JA_TECH_NOUN.search(word) or re.search(r'定義|比較|対照|同一|とは',text) else None)
            at('ja-topic-predicate-repeat',u,exclusion=why,term=word,
               topic_position=evidence(u,*echo.span(1)),
               predicate_position=evidence(u,echo.end(2)-len(word),echo.end(2)))

    denominator = len(units)
    if len(negative)>=density_limit:
        emit('ja-negative-density',negative[0]['start'],negative[-1]['end'],unit=negative[0],
             negative_count=len(negative),denominator=denominator,
             negative_positions=[evidence(u) for u in negative])
    counts = Counter(h['rule_id'] for h in candidates)
    skipped = Counter(h['rule_id'] for h in excluded)
    metrics = {rid:dict(count=counts[rid],excluded_count=skipped[rid],denominator=denominator,
                        unit='Japanese-sentences') for rid in rules}
    if 'ja-negative-density' in metrics:
        metrics['ja-negative-density'].update(count=len(negative), candidate_count=counts['ja-negative-density'],
        threshold=density_limit, share=len(negative)/denominator if denominator else 0,
        paragraphs=[dict(start=blocks[bi]['start'],count=paragraph_negatives[bi],denominator=n)
                    for bi,n in paragraph_units.items() if paragraph_negatives[bi]])
    if 'ja-comma-load' in metrics:
        metrics['ja-comma-load'].update(threshold=comma_limit)
    for rid, kind in (('ja-slide-comma','list'),('ja-slide-heading-comma','heading')):
        if rid in metrics:
            metrics[rid].update(denominator=sum(b['kind']==kind for b in blocks), unit=kind+'-blocks', applicable=slides)
    # Keep comma-load candidates ordered by observed count, then source position.
    candidates.sort(key=lambda h:(h['rule_id'],-h.get('comma_count',0),h['start'],h['end']))
    excluded.sort(key=lambda h:(h['start'],h['end'],h['rule_id']))
    return dict(candidates=candidates,excluded=excluded,metrics=metrics,genre=selected)


REVIEW_FORMAT_VERSION = '1.0'


def _review_resolve(path, *, strict=True):
    try:
        return Path(path).resolve(strict=strict)
    except RuntimeError as error:
        # Path.resolve can report a symlink cycle as RuntimeError on older Python.
        raise ValueError('cannot resolve review input path: Supply a resolvable manuscript path in the FILE or '
                         '--root/--library argument; replace broken or cyclic symlinks with the corresponding '
                         'existing target path.') from error


def review_input_path(name, root, libraries=()):
    """Resolve only manuscript files in the selected project's data/work or libraries."""
    from pathlib import PureWindowsPath
    windows = PureWindowsPath(name)
    if windows.drive and (os.name != 'nt' or not windows.is_absolute()):
        raise ValueError('ambiguous drive-relative or foreign input path: Pass FILE as a project-relative path '
                         'or an absolute path on the current host (on Windows, an absolute drive path).')
    path = Path(name)
    if path.suffix.lower() not in PROSE:
        raise ValueError('review requires a Markdown, Quarto, TeX or text manuscript')
    if not path.is_absolute():
        path = root / path
    target = _review_resolve(path)
    permitted = [root / 'work', root / 'data', *libraries]
    forbidden = {'private-config', 'config', 'credentials', 'credential', 'secrets', 'secret',
                 'passwords', 'password', 'tokens', 'token', 'id_rsa', 'id_ed25519', 'api-key', 'api_key',
                 'settings', 'auth', 'authentication'}

    def safe_parts(parts):
        return all(not part.startswith('.') and Path(part).stem.lower() not in forbidden
                   for part in parts)

    if target.suffix.lower() not in PROSE or not safe_parts((target.name,)):
        raise ValueError('review input is not an authorized manuscript: Pass FILE as an existing .md, .qmd, .tex or '
                         '.txt manuscript in an authorized work/data or --library directory, with a nonhidden, '
                         'nonconfiguration basename.')
    # Implicit work/data roots cannot silently redirect outside the project.
    for base in permitted:
        base = Path(base).absolute()
        resolved_base = _review_resolve(base, strict=False)
        if base in permitted[:2] and not resolved_base.is_relative_to(root):
            continue
        base_parts = (base.relative_to(root).parts if base.is_relative_to(root) else base.parts[1:])
        real_parts = (resolved_base.relative_to(root).parts if resolved_base.is_relative_to(root)
                      else resolved_base.parts[1:])
        if not base_parts or not real_parts or not safe_parts(base_parts) or not safe_parts(real_parts):
            continue
        if (path.is_relative_to(base) and target.is_relative_to(resolved_base)
                and safe_parts(path.relative_to(base).parts)
                and safe_parts(target.relative_to(resolved_base).parts)):
            if not target.is_file():
                raise ValueError('review input is not a regular file')
            return target
    raise ValueError("review input outside authorized manuscripts or in a hidden/settings path: Pass FILE in the "
                     "selected project's work/ or data/ directory, or in an explicitly authorized --library; both "
                     "the path and its resolved target must remain in that directory and avoid hidden or configuration paths.")


SEVERITY_ORDER = {'error': 0, 'warn': 1, 'info': 2}


def merge_same_span(hits):
    """One finding per span: rules matching the same span are listed in `breakdown`.

    The most severe rule leads and keeps its own fields and suggested edit; a
    static rewrite carried by another rule of the span is kept when the lead has none.
    """
    groups = {}
    for hit in hits:
        groups.setdefault((hit['start'], hit['end']), []).append(hit)
    merged = []
    for group in groups.values():
        if len(group) == 1:
            merged.append(group[0])
            continue
        lead = min(group, key=lambda h: (SEVERITY_ORDER[h['severity']], h.get('suggested_edit') is None,
                                         h['rule_id'], h['action']))
        extra = {}
        if lead.get('suggested_edit') is None:
            donor = next((h for h in group if h.get('suggested_edit') is not None), None)
            if donor is not None:
                extra['suggested_edit'] = donor['suggested_edit']
        extra['breakdown'] = [{'rule_id': h['rule_id'], 'action': h['action'], 'severity': h['severity'],
                               'candidate_id': h['candidate_id'], 'reason': h['reason'],
                               **({'suggested_edit': h['suggested_edit']} if h.get('suggested_edit') is not None else {})}
                              for h in sorted(group, key=lambda h: (h['rule_id'], h['action']))]
        merged.append({**lead, **extra})
    return merged


def review_report(raw, path, project, *, genre=None, profile=None, field=None, policy=None,
                  required_headings=(), sentence_ids=None, sentence_limit=None, selection=None):
    """Read-only findings from the common source view and resolved vocabulary."""
    if isinstance(raw, str):
        raw = raw.encode('utf-8')
    policy = delivery_policy() if policy is None else policy
    view = source_view(raw, path, policy, genre=genre)
    source = view.source
    effective_genre = structural_genre(view, genre, selection)['genre'] or genre
    rule_hash = hashlib.sha256(json.dumps(policy, sort_keys=True, ensure_ascii=False,
                                          separators=(',', ':')).encode('utf-8')).hexdigest()
    rules = {rule['id']: rule for rule in policy['rules']}
    project_report = project_candidates(source, policy, project, spans=view.protected_spans,
                                        genre=effective_genre, profile=profile, field=field,
                                        section_at=view.location, view=view)
    exemptions = prose_exemptions(source, policy, inspect=True)
    project_exemptions = project_report['exemptions']
    candidates, skipped = {}, {}

    def candidate(rule_id, action, start, end, evidence, **details):
        key = (rule_id, action, start, end)
        if key in candidates:
            return
        rule = rules.get(rule_id, {})
        if is_exempt(exemptions.get(rule_id, ()), start, end):
            skipped[key] = {'rule_id': rule_id, 'reason': 'base-whitelist', **view.location(start, end)}
            return
        if is_exempt(project_exemptions.get(rule_id, ()), start, end):
            skipped[key] = {'rule_id': rule_id, 'reason': 'project-allow', **view.location(start, end)}
            return
        location = view.location(start, end)
        identity = json.dumps([view.raw_sha256, rule_id, action, location['raw_start'], location['raw_end']])
        candidates[key] = {
            **details,
            'candidate_id': hashlib.sha256(identity.encode()).hexdigest(),
            'rule_id': rule_id, 'action': action,
            'severity': {'flag': 'error', 'replace': 'warn', 'delete': 'warn', 'review': 'info'}[action],
            **location, 'text': source[start:end],
            'original_text': view.raw[location['raw_start']:location['raw_end']],
            'basis': evidence,
            'reason': details.get('reason') or details.get('advice') or rule.get('advice')
                      or rule.get('note') or rule.get('category') or rule.get('kind') or rule_id,
        }

    lexical_context_exclusions = []
    academic_context = AcademicLexicalContext(source, view.protected_spans, effective_genre, required_headings, selection)
    for rule, match in lexicon_matches(source, policy, spans=view.protected_spans, genre=effective_genre,
                                       required_headings=required_headings, selection=selection,
                                       context_exclusions=lexical_context_exclusions):
        extra = {}
        basis = 'source'
        if rule.get('academic_context'):
            basis = 'academic-lexical-context'
            extra.update(context=academic_context.details(*match_span(rule, match)),
                         decision='consult', applied=False, suggested_edit=None)
        if rule['action'] in ('delete', 'replace'):
            edit = next(prose_edits(source, policy, rule['action'], matches=[(rule, match)]), None)
            if edit is not None and any(term['start'] < edit[1] and edit[0] < term['end']
                                        for term in project_report['protected_terms']):
                extra['edit_blocked_reason'] = 'overlaps protected research terminology'
                edit = None
            extra['suggested_edit'] = ({**view.location(edit[0], edit[1]), 'replacement': edit[3]}
                                       if edit is not None else None)
        candidate(rule['id'], rule['action'], *match_span(rule, match), basis, **extra)
    # The conservative inspector also catches expressions split by inline markup.
    # It consumes the same source view but retains its historical raw-source scan.
    # Contextual rules already ran on this exact normalized source and are not
    # projected by the conservative inspector, so do not tokenize them twice.
    remaining = [rule for rule in policy['rules'] if 'feature' not in rule and 'category' not in rule
                 and not rule.get('academic_context') and rule.get('kind') != 'structural']
    scanner = local_checks_module()
    name = str(path)
    for hit in scanner.scan({name: raw}, {**policy, 'rules': remaining}, inspect=True,
                            source_views={name: view}):
        start, end = view.normalized_span(hit['start'], hit['end'])
        candidate(hit['rule_id'], hit['action'], start, end, hit['view'],
                  matched_text=hit['matched_text'], character_spans=hit['character_spans'])
    for hit in project_report['candidates']:
        details = {k: v for k, v in hit.items() if k not in ('rule_id', 'action', 'start', 'end', 'text')}
        candidate(hit['rule_id'], hit['action'], hit['start'], hit['end'], 'project-lexicon', **details)

    structure = academic_structure(view, policy, genre=genre, required_headings=required_headings,
                                   sentence_ids=sentence_ids, sentence_limit=sentence_limit, selection=selection)
    for hit in structure['candidates']:
        details = {k: v for k, v in hit.items() if k not in ('rule_id', 'action', 'start', 'end', 'text', 'original_text')}
        edit = details.get('suggested_edit')
        if edit is not None and any(term['start'] < edit['end'] and edit['start'] < term['end']
                                    for term in project_report['protected_terms']):
            details.update(suggested_edit=None, edit_blocked_reason='overlaps protected research terminology')
        candidate(hit['rule_id'], hit['action'], hit['start'], hit['end'], 'academic-structure', **details)

    japanese = academic_japanese(view, policy, genre=genre, profile=profile,
                                required_headings=required_headings, sentence_ids=sentence_ids,
                                selection=selection, project=project)
    for hit in japanese['candidates']:
        details = {k: v for k, v in hit.items() if k not in ('rule_id', 'action', 'start', 'end', 'text', 'original_text')}
        candidate(hit['rule_id'], hit['action'], hit['start'], hit['end'], 'academic-japanese', **details)

    native = native_style_metrics(source, genre=structure['genre']['genre'])
    hits = merge_same_span(sorted(candidates.values(),
                                  key=lambda hit: (hit['start'], hit['end'], hit['rule_id'], hit['action'])))

    def positioned(rows):
        return [{**row, **view.location(row['start'], row['end'])} if 'start' in row and 'end' in row else row
                for row in rows]

    return {'format_version': REVIEW_FORMAT_VERSION, 'mode': 'read-only', 'file': name,
            'genre': genre, 'structural_genre': structure['genre'], 'profile': profile, 'field': field,
            'input_sha256': view.raw_sha256, 'offset_basis': 'normalized-source-unicode',
            'raw_offset_basis': 'raw-source-unicode', 'rule_version': policy['version'], 'rule_sha256': rule_hash,
            'lexicon': {key: project[key] for key in ('version', 'sha256', 'base_sha256', 'project_sha256',
                                                     'source', 'diagnostics')},
            'metrics': {**view.metrics, 'structural': structure['metrics'], 'japanese': japanese['metrics'],
                        'native_style': native}, 'candidate_count': len(hits),
            'counts': dict(sorted(Counter(hit['action'] for hit in hits).items())), 'candidates': hits,
            'excluded': {'whitelist': sorted(skipped.values(), key=lambda hit: (hit['start'], hit['rule_id'])),
                         'lexical_context': positioned(lexical_context_exclusions),
                         'project': positioned(project_report['excluded']),
                         'protected_terms': positioned(project_report['protected_terms']),
                         'protected_ranges': view.protected_ranges, 'structural': structure['excluded'], 'japanese': japanese['excluded']},
            'diagnostics': project_report['diagnostics'],
            'checks': {'executed': ['source-view', 'lexical-rules', 'contextual-rules', 'project-lexicon']
                                    + (['academic-lexical-context'] if any(r.get('academic_context') for r in policy['rules']) else [])
                                    + (['academic-structure'] if structure['metrics'] else [])
                                    + (['academic-japanese'] if japanese['metrics'] else [])
                                    + (['native-style-diagnostic'] if native['applicable'] else []),
                       'not_run': ['automatic-repair', 'legacy-rhythm', 'revision-meaning', 'source-verification',
                                   'scientific-validity', 'code-analysis']}}


def render_review(report):
    """Text projection with the same candidates, coordinates and reasons as JSON."""
    lines = [f"{report['file']}: {report['candidate_count']} candidates (read-only; format {report['format_version']})",
             f"Rules {report['rule_version']} / {report['rule_sha256']}",
             f"Lexicon {report['lexicon']['version']} / {report['lexicon']['sha256']}",
             f"Input SHA-256: {report['input_sha256']}",
             f"Genre: {report['genre']}; profile: {report['profile']}; field: {report['field']}",
             'Executed: ' + ', '.join(report['checks']['executed']),
             'Not run: ' + ', '.join(report['checks']['not_run'])]
    for hit in report['candidates']:
        lines.append(f"{hit['line']}:{hit['column']}-{hit['end_line']}:{hit['end_column']} "
                     f"{hit['severity']} {hit['rule_id']} ({hit['action']}) "
                     f"[{hit['raw_start']}:{hit['raw_end']}] {hit['original_text']!r}: {hit['reason']}")
        extra = {key: val for key, val in hit.items() if key not in (
            'line', 'column', 'end_line', 'end_column', 'severity', 'rule_id', 'action',
            'raw_start', 'raw_end', 'original_text', 'reason')}
        lines.append('  ' + ' | '.join(f'{key}={value}' for key, value in extra.items()))
    for field_name in ('lexicon', 'counts', 'metrics', 'excluded', 'diagnostics'):
        lines.append(f"{field_name}: {json.dumps(report[field_name], ensure_ascii=False, sort_keys=True)}")
    return '\n'.join(lines)


def run_review(args):
    root = _review_resolve(args.root)
    if not root.is_dir():
        raise ValueError('review root must be a directory')
    libraries = tuple((root / path).absolute() for path in args.library)
    for path in libraries:
        if not path.is_dir():
            raise ValueError('review library must be a directory')
    project = resolve(root, args.lexicon)
    # Validate every path before printing any manuscript findings.
    if args.files.count('-') > 1:
        raise ValueError('standard input may be selected only once')
    paths = [None if name == '-' else review_input_path(name, root, libraries) for name in args.files]
    scanner = local_checks_module()
    reports = []
    for path in paths:
        if path is None:
            raw = sys.stdin.buffer.read(scanner.MAX_BYTES + 1)
            if len(raw) > scanner.MAX_BYTES:
                raise ValueError('review input too large: Keep the UTF-8 manuscript supplied as FILE=- at or below '
                                 '16 MiB; pass smaller manuscript inputs separately.')
            name = 'stdin' + args.stdin_suffix
        else:
            raw = scanner.regular_bytes(path)
            name = path
        if b'\x00' in raw:
            raise ValueError('review requires UTF-8 text without NUL characters')
        reports.append(review_report(raw, name, project, genre=args.genre, profile=args.profile, field=args.field,
                                     required_headings=args.required_heading, sentence_limit=args.sentence_limit))
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if args.format == 'json':
        print(json.dumps(reports[0] if len(reports) == 1 else reports, ensure_ascii=False))
    else:
        print('\n\n'.join(render_review(report) for report in reports))
    sys.stdout.flush()
    if any(item['severity'] == 'error' for report in reports
           for item in report['lexicon']['diagnostics'] + report['diagnostics']):
        return 2
    return int(any(hit['action'] == 'flag' or args.fail_on == 'review'
                   for report in reports for hit in report['candidates'])) if args.fail_on != 'none' else 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Keep the old subcommands untouched unless a read-only review is selected.
    if argv[:1] == ['--review']:
        argv[0] = 'review'
    elif argv[:1] == ['count'] and '--review' in argv:
        argv = ['review', *[arg for arg in argv[1:] if arg != '--review']]
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    count_parser = commands.add_parser('count')
    count_parser.add_argument('--max-block', type=int, help='Fail above this many blocking hits')
    count_parser.add_argument('--hits', action='store_true',
                              help='Also print each blocking hit as FILE:LINE: RULE: TEXT (delegated deliverables, briefs)')
    count_parser.add_argument('--advice', action='store_true',
                              help='With each hit, print the rule\'s advice on the next line (implies --hits)')
    count_parser.add_argument('files', nargs='+', type=Path, help='Files, or - for a Markdown text on standard input')
    fix_parser = commands.add_parser('fix')
    fix_parser.add_argument('--inspect', action='store_true', help='Report review findings')
    fix_parser.add_argument('files', nargs='+', type=Path)
    review_parser = commands.add_parser('review', help='Review manuscripts without changing them')
    review_parser.add_argument('--root', type=Path, default=Path.cwd())
    review_parser.add_argument('--library', type=Path, action='append', default=[])
    review_parser.add_argument('--lexicon', type=Path, help='Explicit project vocabulary JSON')
    review_parser.add_argument('--genre')
    review_parser.add_argument('--profile', help='Reader/profile for vocabulary review')
    review_parser.add_argument('--field')
    review_parser.add_argument('--required-heading', action='append', default=[])
    review_parser.add_argument('--sentence-limit', type=int)
    review_parser.add_argument('--stdin-suffix', choices=sorted(PROSE), default='.md')
    review_parser.add_argument('--fail-on', choices=('none', 'flag', 'review'), default='none')
    review_parser.add_argument('--format', choices=('json', 'text'), default='text')
    review_parser.add_argument('files', nargs='+', help='Manuscripts or - for UTF-8 standard input')
    args = parser.parse_args(argv)
    try:
        if args.command == 'review':
            return run_review(args)
        stdin_file = None
        if args.command == 'count' and Path('-') in args.files:
            stdin_file = tempfile.NamedTemporaryFile('w', suffix='.md', encoding='utf-8', delete=False)
            with stdin_file:
                stdin_file.write(sys.stdin.read())
            atexit.register(os.unlink, stdin_file.name)
            args.files = [Path(stdin_file.name) if path == Path('-') else path for path in args.files]
        for path in args.files:
            if path.suffix.lower() not in PROSE | CODE.keys():
                raise ValueError(f'Unsupported slop file type: {path}. Pass FILE with .md, .tex, .qmd, .txt, .py, .r or '
                                 '.sql extension; use - for Markdown stdin with count.')
        if args.command == 'count':
            report = count(args.files)
            if args.hits or args.advice:
                for line in blocking_hits(args.files, advice=args.advice):
                    print(line.replace(stdin_file.name, '<stdin>', 1) if stdin_file else line)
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
        if args.command == 'review' and isinstance(error, BrokenPipeError):
            # Avoid a second failed stream flush at interpreter shutdown.
            with open(os.devnull, 'wb') as null:
                os.dup2(null.fileno(), sys.stdout.fileno())
        parser.exit(2 if args.command == 'review' or args.command == 'fix' and args.inspect else 1,
                    f'slop: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
