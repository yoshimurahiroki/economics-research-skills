#!/usr/bin/env python3
"""Inventory regulated prose and fail on any flagged expression in changed files."""
import argparse
import ast
import csv
from collections import Counter, defaultdict
from bisect import bisect_right
from difflib import SequenceMatcher
from functools import lru_cache
import io
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import re
import subprocess
import tokenize

import yaml

import slop


ROOT = Path(__file__).resolve().parents[1]
TEXT = {'.md', '.qmd', '.tex', '.txt'}
VENDORED_DIRS = {'third_party', 'vendor', 'vendored'}
REGISTRY_FIELDS = {'description', 'guidance'}
CODE_AREAS = (
    '.devcontainer', 'harness', 'hooks', 'scripts', 'services', 'skills',
)
CODE_SUFFIXES = {'.py', '.r', '.sh', '.ts', '.tsx', '.js', '.mjs', '.html'}
CODE_STRING = re.compile(r"""'([^'\\]*(?:\\.[^'\\]*)*)'|"([^"\\]*(?:\\.[^"\\]*)*)"|`([^`\\]*(?:\\.[^`\\]*)*)`""")
PYTHON_STRING = re.compile("([rubf]*)(\"\"\"|'''|\"|')(.*)\\2", re.I | re.S)
YAML_FIELDS = {
    'abstract', 'caption', 'default_prompt', 'description', 'fig-cap',
    'short_description', 'subtitle', 'tbl-cap', 'title',
}
FRONTMATTER = re.compile(r'\A\ufeff?---[ \t]*\n(.*?)^(?:---|\.\.\.)[ \t]*$', re.M | re.S)
TEX_PROSE = re.compile(
    r'\\(?:caption|chapter|footnote|frametitle|framesubtitle|paragraph|section|'
    r'subsection|subsubsection|subtitle|title|emph|textbf|textit)\*?[ \t]*(?=\{)'
)


def tracked_paths(*areas):
    files = subprocess.check_output(
        ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard',
         '--', *areas],
        cwd=ROOT,
    ).decode().split('\0')
    for path in sorted({Path(name) for name in files if name}):
        if not VENDORED_DIRS.intersection(path.parts[:-1]) and (ROOT / path).is_file():
            yield path


def inventory_paths():
    for path in tracked_paths('AGENTS.md', 'runtime', 'skills', 'harness', 'docs', 'registry'):
        area = path.parts[0]
        direct = len(path.parts) == 2
        suffix = path.suffix.lower()
        template = area == 'skills' and 'templates' in path.parts[2:-1]
        writer = area == 'skills' and path.parts[1] == 'econ-writing'
        if (
            path.as_posix() in {'AGENTS.md', 'docs/ai/project_instructions.txt'}
            or area in {'runtime', 'harness'} and direct and suffix == '.md'
            or area == 'docs' and suffix == '.md'
            or area == 'registry' and direct and suffix == '.json'
            or area == 'skills' and suffix in TEXT
            or template and suffix == '.csv'
            or (template or writer) and suffix in {'.py', '.json', '.yaml', '.yml'}
        ):
            yield path


def json_prose(value, fields=None, location=''):
    if isinstance(value, str) and fields is None:
        yield location, value
    if isinstance(value, dict):
        for key, child in value.items():
            label = key.replace('~', '~0').replace('/', '~1')
            yield from json_prose(child, None if fields and key in fields else fields, f'{location}/{label}')
    if isinstance(value, list):
        for index, child in enumerate(value):
            yield from json_prose(child, fields, f'{location}/{index}')


def yaml_prose(node, active=False, offset=0):
    if isinstance(node, yaml.ScalarNode) and active and node.tag == 'tag:yaml.org,2002:str':
        yield node.start_mark.line + offset + 1, node.value
    if isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            prose_key = isinstance(key, yaml.ScalarNode) and key.value in YAML_FIELDS
            yield from yaml_prose(value, active or prose_key, offset)
    if isinstance(node, yaml.SequenceNode):
        for value in node.value:
            yield from yaml_prose(value, active, offset)


def tex_prose(source):
    # Expose prose arguments while keeping the original offsets and math protections.
    chars = list(source)
    for command in TEX_PROSE.finditer(source):
        end = slop.group_end(source, command.end())
        if end > command.end():
            chars[command.start():command.end() + 1] = ' ' * (command.end() + 1 - command.start())
            chars[end - 1] = ' '
    return ''.join(chars)


def prose_sources(path, source):
    suffix = path.suffix.lower()
    if suffix == '.json':
        fields = REGISTRY_FIELDS if path.parts[0] == 'registry' else None
        yield from json_prose(json.loads(source), fields)
    elif suffix == '.csv':
        reader = csv.reader(io.StringIO(source))
        for row in reader:
            for cell in row:
                yield reader.line_num, cell
    elif suffix in {'.yaml', '.yml'}:
        yield from yaml_prose(yaml.compose(source))
    elif suffix == '.py':
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                yield token.start[0], token.string[1:]
        owners = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, owners) and (doc := ast.get_docstring(node, clean=False)):
                yield node.body[0].lineno, doc
    else:
        if suffix in {'.md', '.qmd'} and (header := FRONTMATTER.match(source)):
            yield from yaml_prose(yaml.compose(header[1]), offset=1)
        yield 1, tex_prose(source) if suffix == '.tex' else source


@lru_cache(maxsize=1)
def lexicon_policy():
    return json.loads((ROOT / 'quality/slop_rules.json').read_text(encoding='utf-8'))


def scan_prose(prose, policy=None):
    """Return the (line, rule, text, context) of every flag-action match; the check fails on any."""
    policy = lexicon_policy() if policy is None else policy
    matches = []
    for rule, match in slop.prose_matches(prose, policy, 'flag'):
        start, end = slop.match_span(rule, match)
        start_line = prose.rfind('\n', 0, start) + 1
        end_line = prose.find('\n', end)
        context = prose[start_line:end_line if end_line >= 0 else len(prose)]
        matches.append((slop.line_number(prose, start), rule['id'], prose[start:end], context))
    return matches


def scan_file(path, source=None):
    policy = lexicon_policy()
    cache = {}
    findings = []
    source = (ROOT / path).read_text(encoding='utf-8') if source is None else source
    for location, prose in prose_sources(path, source):
        if prose not in cache:
            cache[prose] = scan_prose(prose, policy)
        for line, rule, match, context in cache[prose]:
            where = location + line - 1 if isinstance(location, int) else location
            findings.append({'at': where, 'rule': rule, 'text': match, 'context': context})
    findings.sort(key=lambda hit: (hit['at'], hit['rule'], hit['text'], hit['context']))
    return path.as_posix(), findings


def check_base():
    """The commit a check compares against: ERS_CHECK_BASE, or HEAD. A check run on a mirror that commits the
    working tree first sets it to the source HEAD, so the change stays visible."""
    return os.environ.get('ERS_CHECK_BASE') or 'HEAD'


def changed_paths():
    """Paths changed relative to the check base (staged or not) plus untracked files."""
    names = set()
    for args in (('diff', '--name-only', '--relative', '--no-renames', '-z', check_base(), '--'),
                 ('ls-files', '--others', '--exclude-standard', '-z')):
        out = subprocess.check_output(['git', *args], cwd=ROOT).decode()
        names.update(name for name in out.split('\0') if name)
    return {Path(name) for name in names}


def introduced(path, hits):
    """The hits a change adds to PATH: a (rule, expression) counted more often than in the check base.
    Moving or editing a line leaves the expressions it already carried uncounted; a new one is counted."""
    try:
        base = subprocess.run(['git', 'show', f'{check_base()}:{path}'], cwd=ROOT, capture_output=True, check=True).stdout
        previous = Counter((hit['rule'], hit['text']) for hit in scan_file(Path(path), base.decode('utf-8'))[1])
    except (subprocess.CalledProcessError, UnicodeDecodeError, ValueError, SyntaxError):
        previous = Counter()
    added = []
    for hit in hits:
        key = (hit['rule'], hit['text'])
        if previous[key]:
            previous[key] -= 1
        else:
            added.append(hit)
    return added


def inventory(only=None):
    paths = [path for path in inventory_paths() if only is None or path in only]
    if not paths:
        return
    with ProcessPoolExecutor(max_workers=min(len(paths), os.cpu_count() or 4)) as pool:
        yield from pool.map(scan_file, paths, chunksize=8)


def code_text(path, source):
    if path.suffix == '.py':
        fixtures = {
            line
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.FunctionDef) and node.name in {'check_example', 'self_test'}
            for line in range(node.lineno, node.end_lineno + 1)
        }
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.start[0] in fixtures:
                continue
            kind = tokenize.tok_name[token.type]
            if kind == 'FSTRING_MIDDLE':
                yield token.start[0], token.string
            if kind == 'STRING':
                literal = PYTHON_STRING.fullmatch(token.string)
                if literal:
                    yield token.start[0], literal[3]
        return
    for number, line in enumerate(source.splitlines(), 1):
        if path.suffix == '.html':
            for text in re.findall(r'>([^<>]+)<', line):
                yield number, text
        for match in CODE_STRING.finditer(line):
            yield number, next(part for part in match.groups() if part is not None)


def calque_inventory():
    prose_paths = (
        path for path in inventory_paths()
        if path.suffix in {'.md', '.yaml', '.yml'} or path.parts[0] == 'registry'
        or path.as_posix() == 'docs/ai/project_instructions.txt'
    )
    code_paths = (
        path for path in tracked_paths('Makefile', *CODE_AREAS)
        if (path.suffix.lower() in CODE_SUFFIXES or path.name == 'Makefile')
        and not {'tests', 'node_modules'}.intersection(path.parts[:-1])
        and not path.name.startswith(('test_', 'check_'))
    )
    for extract, paths in ((prose_sources, prose_paths), (code_text, code_paths)):
        for path in paths:
            source = (ROOT / path).read_text(encoding='utf-8')
            if not slop.JA_CHAR.search(source):
                continue
            findings = []
            for where, prose in extract(path, source):
                if slop.JA_CHAR.search(prose):
                    for hit in slop.read_calques(prose, include_lists=True):
                        location = where + hit['line'] - 1 if isinstance(where, int) else where
                        findings.append(f"{path}:{location}: {hit['text']}")
            yield path.as_posix(), findings


def exceeds_ceilings(counts, ceilings):
    return [f'{path}: {count} > {ceilings.get(path, 0)}'
            for path, count in counts.items() if count > ceilings.get(path, 0)]


def _legacy_counts(source, policy):
    forms = [rule['id'] for rule in policy['rules']
             if rule['language'] == 'ja' and rule.get('delivery_action') == 'flag']
    counts = Counter()
    prerequisites = dict.fromkeys(('必要', '要る', 'その他'), 0)
    for rule, match in slop.prose_matches(source, policy, 'flag'):
        counts[rule['id']] += 1
        if rule['id'] == 'ja-prerequisite-deferral':
            start, end = slop.match_span(rule, match)
            text = source[start:end]
            key = next((form for form in ('必要', '要る') if text.startswith(form)), 'その他')
            prerequisites[key] += 1
    return {'block': sum(counts.values()), 'forms': {rule: counts[rule] for rule in forms},
            'prerequisites': prerequisites}


# These additional counts describe observable usage, not the correctness of an
# argument. Keep Japanese and English markers separate, including in mixed drafts.
_USAGE = {
    'ja': {
        'connective': slop.CONNECTIVE_OPENING.pattern + r'|^(?:しかし|一方で|なお)',
        'evaluation': r'有意(?:で|な|に)|重要|妥当|望ましい|適切',
        'inference': r'可能性|と考えられ|と推測|と示唆|だろう|でしょう|かもしれ',
        'condition': r'場合|なら(?:ば)?|と仮定|を条件|限り|であれば',
        'recommendation': r'べき|勧告|推奨|ましょう|ことが望ましい',
        'obligation': r'なければなら|必要で|義務|必須',
        'request': r'ください|お願いいたし|お願いします|いただけ',
        'possibility': r'できる|できます|可能で|可能な',
        'emphasis': r'とりわけ|極めて|非常に|明らかに|必ず|確かに',
        'intention': r'こととする|つもり|予定で|を目指す',
        'explanation': r'というのは|なぜなら|とは|のである|のです',
        'honorific': r'いただ(?:く|き|け|い)|くださ|存じ|申し上げ|いたし|ご(?:指摘|確認|検討|回答)|お(?:願い|礼)|ありがとう',
        'formal': r'において|に関して|に係る|に際し|当該|かかる|実施すること',
        'nominalization': r'こと(?:で|を|に|が)|(?:化|性|的)の',
    },
    'en': {
        'connective': r'\b(?:therefore|thus|hence|however|consequently|in contrast|for example|moreover)\b',
        'evaluation': r'\b(?:significant(?:ly)?|important|appropriate|desirable|robust)\b',
        'inference': r'\b(?:may|might|perhaps|likely|suggests?|could imply|appears?)\b',
        'condition': r'\b(?:if|unless|provided that|conditional on|assuming|under the assumption)\b',
        'recommendation': r'\b(?:should|recommend(?:s|ed)?|advise|ought to)\b',
        'obligation': r'\b(?:must|required|need to|shall)\b',
        'request': r'\b(?:please|(?:could|would) you|we request)\b',
        'possibility': r'\b(?:can|could|feasible|possible)\b',
        'emphasis': r'\b(?:extremely|clearly|very|undoubtedly|particularly|certainly)\b',
        'intention': r'\b(?:intend to|aim to|plan to|will)\b',
        'explanation': r'\b(?:because|as a result|that is|in other words)\b',
        'honorific': r'\b(?:please|thank(?:s| you)|appreciate|grateful|(?:could|would) you|dear|professor)\b',
        'formal': r'\b(?:with respect to|pursuant to|in accordance with|hereby|thereby|furthermore)\b',
        'nominalization': r'\b[a-z]+(?:ization|isation|ification|ment|ance|ence)\b',
    },
}
_ENDING = re.compile(r'[。．.!?！？」』）)\]”’"\s]+$')
_THOUSANDS = re.compile(r'(?<=\d)[，,](?=\d{3}(?!\d))')
_CONTACT_GENRES = {'mail', 'email', 'letter', 'correspondence', 'review_response', 'referee_response',
                   'review_reply', 'response_to_reviewers', 'research_contact', 'coauthor_message',
                   'coauthor_contact', 'collaborator_message', 'reviewer_response'}
_STANCE_ENDINGS = {
    'description': {'description', 'inference', 'question'},
    'theory': {'description', 'inference', 'obligation', 'question'},
    'recommendation': {'description', 'inference', 'recommendation', 'obligation', 'question'},
    'request': {'description', 'inference', 'recommendation', 'obligation', 'request', 'question'},
}
_POLICY_SECTION = re.compile(r'政策(?:含意|勧告|提言|推奨)|(?:policy|practical) (?:implications|recommendations)|recommendations', re.I)


def _distribution_view(view):
    """Display only body/list material, masking quoted text at its R1 coordinates."""
    quote_ranges = slop.local_checks_module().merge_intervals(
        (entry['raw_start'], entry['raw_end']) for entry in view.protected_ranges
        if entry['reason'] in ('quote', 'block_quote'))
    ends = [end for _, end in quote_ranges]
    chars = list(slop.mask_spans(view.display, [(0, len(view.display))]))
    for block in view.blocks:
        if block['kind'] not in ('body', 'list'):
            continue
        for i in range(block['display_start'], block['display_end']):
            left, right = view.display_mapping[i]
            pos = bisect_right(ends, left)
            if pos == len(ends) or quote_ranges[pos][0] >= right:
                chars[i] = view.display[i]
    return ''.join(chars)


def _display_location(view, left, right):
    return view.location(*view.normalized_span(*view.original_span(left, right)))


def _snapshot_metrics(view, policy, genre, profile):
    body = _distribution_view(view)
    hits, units = defaultdict(list), []
    endings, registers, languages = Counter(), Counter(), Counter()
    line_bounds = [m.span() for m in re.finditer(r'[^\n]*(?:\n|$)', body) if m.start() < m.end()]
    for block in view.blocks:
        if block['kind'] not in ('body', 'list'):
            continue
        offset = block['display_start']
        for left, right, text, _ in slop.sentence_spans(body[offset:block['display_end']]):
            if not any(c.isalpha() for c in text):
                continue
            loc = _display_location(view, offset + left, offset + right)
            lang = slop.lang_of(text)
            languages[lang] += 1
            tail = _ENDING.sub('', text)
            matched = set()
            total_markers = Counter()
            for name, pattern in _USAGE[lang].items():
                for match in re.finditer(pattern, text, re.I if lang == 'en' else 0):
                    total_markers[name] += 1
                    matched.add(name)
                    hits[f'{lang}:{name}'].append(_display_location(view, offset + left + match.start(), offset + left + match.end()))
            if lang == 'ja':
                ending = ('question' if text.rstrip().endswith(('？', '?')) else
                          'recommendation' if re.search(r'べき(?:だ|である|です)?$|ましょう$|ことが望ましい$', tail) else
                          'obligation' if re.search(r'なければなら(?:ない|ぬ|ないのだ|ないです|ないこと)$|必要(?:だ|である|です)$', tail) else
                          'request' if re.search(r'ください$|お願い(?:します|いたします)$', tail) else
                          'inference' if re.search(r'だろう$|でしょう$|かもしれ(?:ない|ません)$|と考えられる$|と推測される$', tail) else
                          'description')
                register = ('polite' if slop.POLITE_END.search(tail) or re.search(r'(?:です|ます|ません|でしょう)か$|ください$|ましょう$', tail)
                            else 'plain' if slop.ending_form(tail) not in (None, '体言止め') else 'other')
            else:
                ending = ('question' if text.rstrip().endswith('?') else next(
                    (name for name in ('request', 'obligation', 'recommendation', 'inference') if name in matched), 'description'))
                register = ('informal' if re.search(r"\b(?:gonna|wanna|gotta|[a-z]+['’](?:t|re|ve|ll|m|d))\b", text, re.I)
                            else 'formal' if 'formal' in matched or 'honorific' in matched else 'neutral')
            endings[f'{lang}:{ending}'] += 1
            registers[f'{lang}:{register}'] += 1
            comma_hits = [m for m in re.finditer(r'[、，,]', text) if not _THOUSANDS.match(text, m.start())]
            for m in comma_hits:
                hits[f'{lang}:comma'].append(_display_location(view, offset + left + m.start(), offset + left + m.end()))
            for mark, label in (('!', 'exclamation'), ('?', 'question_mark'), ('！', 'exclamation'), ('？', 'question_mark')):
                for m in re.finditer(re.escape(mark), text):
                    hits[f'{lang}:{label}'].append(_display_location(view, offset + left + m.start(), offset + left + m.end()))
            units.append({'location': loc, 'text': text, 'language': lang, 'ending': ending, 'register': register,
                          'length': sum(not char.isspace() for char in text), 'commas': len(comma_hits),
                          'honorific': total_markers['honorific'], 'usage': dict(total_markers)})
    # Existing delivery rules and the same native-style detectors underpin the
    # detailed measures. R1 provides display/source positions; legacy counts
    # above continue to use the original legacy scope and policy.
    for rule, match in slop.prose_matches(body, policy, 'flag', spans=[], genre=genre, profile=profile):
        hits[rule['id']].append(_display_location(view, *slop.match_span(rule, match)))
    if languages['ja']:
        for check in (slop.noun_chains, slop.long_sentences, slop.no_chains, slop.native_style, slop.ending_balance):
            for hit in check(body):
                if check in (slop.native_style, slop.ending_balance) and units:
                    hits[hit['rule']].append(units[0]['location'])
                elif 0 < hit['line'] <= len(line_bounds):
                    hits[hit['rule']].append(_display_location(view, *line_bounds[hit['line'] - 1]))
    for unit in units:
        hits[f"{unit['language']}:ending:{unit['ending']}"].append(unit['location'])
        hits[f"{unit['language']}:register:{unit['register']}"].append(unit['location'])
    headings = [{'location': view.location(block['start'], block['end']),
                 'length': sum(not c.isspace() for c in block['display'])} for block in view.blocks if block['kind'] == 'heading']
    exclusions = {name: dict(value) for name, value in view.metrics['excluded'].items()}
    exclusions['non_body_blocks'] = {kind: group['blocks'] for kind, group in view.metrics['by_kind'].items()
                                      if kind not in ('body', 'list')}
    exclusions['thousands_separator'] = {'ranges': len(list(_THOUSANDS.finditer(body)))}
    count = len(units)
    commas_by_language = {lang: sum(u['commas'] for u in units if u['language'] == lang) for lang in ('ja', 'en')}
    comma_rates = {lang: commas_by_language[lang] / max(languages[lang], 1) for lang in ('ja', 'en')}
    for lang, categories in _USAGE.items():
        for category in (*categories, 'comma', 'exclamation', 'question_mark'):
            hits.setdefault(f'{lang}:{category}', [])
        for category in ('description', 'inference', 'recommendation', 'obligation', 'request', 'question'):
            hits.setdefault(f'{lang}:ending:{category}', [])
        for category in (('plain', 'polite', 'other') if lang == 'ja' else ('formal', 'informal', 'neutral')):
            hits.setdefault(f'{lang}:register:{category}', [])
    for name in ('ja-noun-chain', 'ja-long-sentence', 'ja-no-chain', 'ja-author-subject', 'ja-connective-share',
                 'ja-passive-share', 'ja-ending-copula', 'ja-ending-past'):
        hits.setdefault(name, [])
    ratios = {lang: {'honorific_rate': sum(u['honorific'] > 0 for u in units if u['language'] == lang) / max(languages[lang], 1),
                     'honorific_per_sentence': sum(u['honorific'] for u in units if u['language'] == lang) / max(languages[lang], 1)}
              for lang in ('ja', 'en')}
    ratios['ja']['polite_rate'] = registers['ja:polite'] / max(languages['ja'], 1)
    japanese = ''.join(u['text'] for u in units if u['language'] == 'ja')
    summary = {'visible_chars': view.metrics['prose_chars'], 'sentences': count, 'languages': dict(languages),
               'exclusions': exclusions, 'endings': dict(endings), 'registers': dict(registers), 'honorific': ratios,
               'mean_sentence_length': sum(u['length'] for u in units) / max(count, 1),
               'kanji_share': len(re.findall(r'[一-龠]', japanese)) / max(sum(c.isalpha() for c in japanese), 1),
               'commas': sum(u['commas'] for u in units), 'comma_rate': sum(u['commas'] for u in units) / max(count, 1),
               'commas_by_language': commas_by_language, 'comma_rates': comma_rates,
               'headings': headings, 'heading_chars': sum(h['length'] for h in headings), 'units': units,
               'rules': {rule: {'count': len(locations), 'locations': locations} for rule, locations in sorted(hits.items())}}
    return summary


def _paired_units(old, new):
    """Match unchanged sentences before considering local, similar replacements."""
    def canonical(unit):
        return re.sub(r'[\W_]+', '', unit['text']).casefold()
    left, right = [canonical(u) for u in old], [canonical(u) for u in new]
    for tag, i, ie, j, je in SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
        if tag == 'equal':
            yield from zip(old[i:ie], new[j:je])
        elif tag == 'replace':
            # Inspect local neighbours when an inserted/deleted sentence shifts the
            # positional pairing. Enforce monotone one-to-one correspondence.
            last = j - 1
            for a in range(i, ie):
                center = j + round((a - i) * (je - j) / max(ie - i, 1))
                options = [(SequenceMatcher(None, left[a], right[b], autojunk=False).ratio(), -abs(b-center), -b)
                           for b in range(max(last + 1, center - 3), min(je, center + 4))
                           if old[a]['language'] == new[b]['language']]
                if options and max(options)[0] >= .45:
                    last = -max(options)[2]
                    yield old[a], new[last]


def _location_changes(views, occurrences):
    # Pair equal rule occurrences by raw marker and section, with occurrence
    # order as a tie-break for repeated markers. Position changes remain visible
    # in the full side-specific locations, while moves alone do not inflate counts.
    def unmatched(view, locations, counterpart, others):
        def key(source, loc):
            return loc['section'], source.raw[loc['raw_start']:loc['raw_end']]
        remaining = Counter(key(counterpart, loc) for loc in others)
        result = []
        for loc in locations:
            marker = key(view, loc)
            if remaining[marker]:
                remaining[marker] -= 1
            else:
                result.append(loc)
        return result
    return (unmatched(views[0], occurrences[0], views[1], occurrences[1]),
            unmatched(views[1], occurrences[1], views[0], occurrences[0]))


def compare_revision_metrics(original, revised, *, genre, profile, old_path='draft.md', new_path='draft.md',
                             old_view=None, new_view=None, intended_conversion=False, stance=None):
    """Compare fixed UTF-8 drafts under one genre/profile; all suggestions require review."""
    policy = slop.delivery_policy()
    views = (old_view or slop.source_view(original, old_path, policy, genre=genre),
             new_view or slop.source_view(revised, new_path, policy, genre=genre))
    result = {label: {**_legacy_counts(view.raw, policy), 'metrics': _snapshot_metrics(view, policy, genre, profile)}
              for label, view in zip(('old', 'new'), views)}
    left, right = (result[label]['metrics'] for label in ('old', 'new'))
    pairs = list(_paired_units(left['units'], right['units']))
    candidates = []
    def candidate(subkind, basis, old=None, new=None, **detail):
        candidates.append(dict(kind='style', subkind=subkind, basis=basis, severity='review', old=old, new=new, **detail))
    delta = {rule: {'old': left['rules'].get(rule, {}).get('count', 0),
                    'new': right['rules'].get(rule, {}).get('count', 0)}
             for rule in sorted(left['rules'].keys() | right['rules'].keys())}
    for rule, change in delta.items():
        change['delta'] = change['new'] - change['old']
        locations = [metrics['rules'].get(rule, {}).get('locations', []) for metrics in (left, right)]
        change['removed_locations'], change['added_locations'] = _location_changes(views, locations)
    if (left['languages'].get('ja') and right['languages'].get('ja')
            and right['commas_by_language']['ja'] - left['commas_by_language']['ja'] >= 3
            and right['comma_rates']['ja'] - left['comma_rates']['ja'] >= .3 - 1e-12):
        affected = [{'old': a['location'], 'new': b['location'], 'added': b['commas'] - a['commas']}
                    for a, b in pairs if a['language'] == b['language'] == 'ja' and b['commas'] - a['commas'] >= 2]
        candidate('comma_increase', 'at least 3 additional commas and 0.3 per sentence',
                  old=affected[0]['old'] if affected else next(iter(left['rules']['ja:comma']['locations']), None),
                  new=affected[0]['new'] if affected else next(iter(delta['ja:comma']['added_locations']), None), affected=affected)
    for origin, target in (('plain', 'polite'), ('polite', 'plain')):
        switches = [(a, b) for a, b in pairs if a['language'] == b['language'] == 'ja' and a['register'] == origin and b['register'] == target]
        before = left['registers'].get(f'ja:{origin}', 0)
        if len(switches) >= 3 and len(switches) * 2 >= before and not intended_conversion:
            major = before > left['registers'].get(f'ja:{target}', 0) and right['registers'].get(f'ja:{target}', 0) > right['registers'].get(f'ja:{origin}', 0)
            candidate('register_switch' if major else 'register_unification', '3 or more matched sentences and at least half of previous register',
                      direction=f'{origin}_to_{target}', old=switches[0][0]['location'], new=switches[0][1]['location'],
                      count=len(switches), previous=before, affected=[{'old': a['location'], 'new': b['location']} for a, b in switches])
    if genre in _CONTACT_GENRES:
        for lang in ('ja', 'en'):
            if not left['languages'].get(lang) or not right['languages'].get(lang):
                continue
            changes = {metric: right['honorific'][lang][metric] - value for metric, value in left['honorific'][lang].items()}
            if any(abs(value) >= .20 - 1e-12 for value in changes.values()):
                a = delta[f'{lang}:honorific']['removed_locations'] or (delta['ja:register:polite']['removed_locations'] if lang == 'ja' else [])
                b = delta[f'{lang}:honorific']['added_locations'] or (delta['ja:register:polite']['added_locations'] if lang == 'ja' else [])
                candidate('honorific_change', 'correspondence: honorific share, occurrences per sentence or Japanese polite-ending share changed by 0.20',
                          old=a[0] if a else None, new=b[0] if b else None, language=lang, changes=changes)
    if stance is None:
        stance = ('request' if genre in _CONTACT_GENRES else 'recommendation' if genre == 'policy_brief'
                  else 'theory' if genre == 'theorem' else 'description')
    if stance not in _STANCE_ENDINGS:
        raise ValueError(f'unknown comparison stance: {stance}')
    for metrics in (left, right):
        metrics['stance_exclusions'] = [{'location': unit['location'], 'reason': 'policy implications section'}
                                        for unit in metrics['units'] if unit['ending'] == 'recommendation'
                                        and _POLICY_SECTION.search(unit['location']['section'])]
        metrics['stance_mismatches'] = [{'location': unit['location'], 'ending': unit['ending']}
                                       for unit in metrics['units'] if unit['ending'] not in _STANCE_ENDINGS[stance]
                                       and not (unit['ending'] == 'recommendation' and _POLICY_SECTION.search(unit['location']['section']))]
    # Return counts and locations for every observable rule, including zero delta;
    # stance deviations and shifts in rhythm/tone are descriptive review cues.
    for rule, change in delta.items():
        if not change['delta'] or not (rule.endswith((':ending:request', ':ending:obligation', ':ending:recommendation',
                                                      ':formal', ':nominalization', ':emphasis', ':exclamation', ':question_mark',
                                                      'en:register:formal', 'en:register:informal'))
                                     or rule in ('ja-noun-chain', 'ja-long-sentence', 'ja-no-chain')):
            continue
        a, b = change['removed_locations'], change['added_locations']
        if intended_conversion and rule.endswith((':formal', ':emphasis', ':exclamation', ':question_mark', 'en:register:informal')):
            continue
        candidate('usage_shift', rule, old=a[0] if a else None, new=b[0] if b else None, counts=change)
    result.update(genre=genre, profile=profile, stance=stance, input_hashes=dict(zip(('old', 'new'), (v.raw_sha256 for v in views))),
                  delta=delta, measures_delta={key: right[key] - left[key] for key in ('visible_chars', 'sentences', 'commas', 'comma_rate',
                                                                                     'mean_sentence_length', 'kanji_share', 'heading_chars')},
                  intended_conversion=bool(intended_conversion),
                  exclusions=['declared presentation conversion: register and tone shifts are informational'] if intended_conversion else [],
                  candidates=candidates)
    return result


def compare_deliverables(old, new, *, genre=None, profile=None, intended_conversion=False, stance=None):
    if (genre is None) != (profile is None):
        raise ValueError("specify both genre and profile, or omit both")
    if genre is not None and profile is not None:
        return compare_revision_metrics(Path(old).read_bytes(), Path(new).read_bytes(), genre=genre, profile=profile,
                                        old_path=old, new_path=new, intended_conversion=intended_conversion, stance=stance)
    policy = slop.delivery_policy()
    return {label: _legacy_counts(Path(path).read_text(encoding='utf-8'), policy)
            for label, path in (('old', old), ('new', new))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--hits', action='store_true', help='List the rule, expression and location for each flag')
    mode.add_argument('--check', action='store_true',
                      help='Fail on flags a change adds to files changed relative to ERS_CHECK_BASE (default HEAD) and to untracked prose files')
    mode.add_argument('--all', action='store_true', help='Fail on any flag across the full regulated set')
    mode.add_argument('--check-calques', action='store_true', help='Enforce a ceiling of zero Japanese calques per file')
    mode.add_argument('--compare-deliverables', nargs=2, type=Path, metavar=('OLD', 'NEW'))
    parser.add_argument('--genre')
    parser.add_argument('--profile')
    parser.add_argument('--intended-conversion', action='store_true')
    parser.add_argument('--stance', choices=sorted(_STANCE_ENDINGS))
    args = parser.parse_args()

    if args.compare_deliverables:
        if (args.genre is None) != (args.profile is None):
            parser.error("specify both --genre and --profile, or omit both")
        print(json.dumps(compare_deliverables(*args.compare_deliverables, genre=args.genre, profile=args.profile,
                                              intended_conversion=args.intended_conversion, stance=args.stance), ensure_ascii=False))
        return 0

    if args.check_calques:
        calques = dict(calque_inventory())
        increases = exceeds_ceilings({path: len(hits) for path, hits in calques.items()}, {})
        if increases:
            matches = [hit for hits in calques.values() for hit in hits]
            parser.exit(1, 'Japanese calques increased:\n' + '\n'.join(increases + matches) + '\n')
        print(f'Japanese calques: 0 flags across {len(calques)} files with Japanese text (ceiling: 0)')
        return 0

    findings = dict(inventory(changed_paths() if args.check else None))
    if args.check:
        findings = {path: introduced(path, hits) for path, hits in findings.items()}
    counts = {path: len(hits) for path, hits in findings.items()}
    if not (args.check or args.all):
        print(json.dumps(findings if args.hits else counts, ensure_ascii=False, indent=2))
        return 0
    flagged = {path: hits for path, hits in findings.items() if hits}
    if flagged:
        lines = [f"{path}:{hit['at']}: {hit['rule']}: {hit['text']}" for path, hits in flagged.items() for hit in hits]
        parser.exit(1, 'Regulated prose flagged:\n' + '\n'.join(lines) + '\n')
    print(f'Regulated prose: 0 flags across {len(counts)} files')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
