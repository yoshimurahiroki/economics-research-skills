#!/usr/bin/env python3
"""Write and check research prose against the claims adopted for a reading."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from itertools import combinations
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
import unicodedata
from uuid import uuid4

import genre_structures as genres
import slop


NUMBER = re.compile(r'[+\-−]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?:[eE][+\-−]?[0-9]+)?(?:[ \t]*[%‰])?')
MARKER = re.compile(r'<!--[ \t]*c:([A-Za-z0-9][A-Za-z0-9_.:-]*)[ \t]*-->')
MULTI_MARKER = re.compile(r'<!--[ \t]*c:([^\n]*?)[ \t]*-->')
PNG_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*\.png\Z')
EXHIBITS = {'table', 'figure'}
NON_PROSE = EXHIBITS | {'equation'}
VERDICT_SUBTYPES = ('novelty', 'variation', 'design')
# A record that carries publication_status follows the second content standard: the verdict gives the gap in a named
# prior study, the design that closes it, the consequence for what is known and the publication status.
STATUS_SUBTYPES = ('gap', 'design', 'consequence', 'status')
PUBLICATION_STATUS = ('published', 'working_paper', 'rejected')
STATUS_CAP = 5
STANDARD_TYPES = {'economic_value': ('mechanism', 'question'), 'case_selection': ('mechanism', 'data')}
CITED_STUDY = re.compile(r'[（(][12][0-9]{3}[）)]|[12][0-9]{3}年')
TENSE_RESULT = re.compile(r'(?:上がる|下がる|高まる|低下する|減る|増える|縮まる|縮む|上昇する|減少する|増加する'
                          r'|高い|低い|大きい|小さい|多い|少ない|変わる|広がる)$')
TENSE_ACTION = re.compile(r'(?:用いる|使う|集計する|推定する|比べる|作成する|構成する|求める|数える|追跡する|照合する|連結する|取得する)$')
SOURCE = re.compile(
    r'(?:§[ \t]*[A-Z0-9]|(?:section|table|fig(?:ure)?\.?|appendix)\s+[A-Z0-9]|(?:第\s*)?[0-9一二三四五六七八九十]+\s*節'
    r'|(?:表|図|付録)\s*[A-Z0-9一二三四五六七八九十])', re.I)
MARKUP = re.compile(r'[<>\x60|\\\r\n;；]|^\s*(?:[#*+>-]|\d+[.)]\s)|!?\[[^\]]*\]\(')
READING_REQUEST = re.compile(
    r'論文[^。！？\n]{0,60}(?:解説|説明|要約|読解資料|まとめ)|読解資料|ペーパー[^。！？\n]{0,25}(?:解説|説明|要約)'
    r'|\b(?:explain|summari[sz]e|walk me through)\b[^.!?\n]{0,70}\b(?:paper|study|article)\b'
    r'|\b(?:paper|article)\s+(?:summary|explainer|reading (?:notes|deck))\b', re.I)


READING_GENRE = re.compile(
    r'(?m)^\s*(?:<!--|%)\s+ers-(?:reading|structure)\s+\{[^\n]*"genre"\s*:\s*"reading_(?:notes|deck)"')
READING_MARKER = re.compile(rb'(?m)^[ \t]*(?:<!--|%)[ \t]+ers-reading[ \t]+')
DELIVERY_MARK_ADVICE = 'Render the delivered file with claim_record.py render RECORD GENRE LANGUAGE --output FILE.'
EQUATION_SLOTS = {'empirical': {'estimation'}, 'theory': {'model'}, 'econometrics': {'estimand', 'estimator'}}
DISPLAY = re.compile(r'\$\$([^$]+)\$\$', re.S)
INLINE = re.compile(r'(?<!\$)\$([^$\n]+)\$(?!\$)')
LATIN_GREEK = r'[A-Za-zΑ-Ωα-ωϵϑϕϱϖ]'
GREEK = frozenset(('alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa varkappa '
                   'lambda mu nu xi omicron pi varpi rho varrho sigma varsigma tau upsilon phi varphi chi '
                   'psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega').split())
OPERATORS = frozenset(('sum prod int lim min max argmin argmax log exp Pr frac sqrt hat widehat bar overline '
                       'tilde widetilde beta cdot times pm mp le leq ge geq neq approx sim in to mapsto '
                       'mid vert lvert rvert left right big Big bigl bigr Bigl Bigr partial nabla infty '
                       'quad qquad nonumber mathbb mathcal mathbf mathrm text operatorname underbrace '
                       'overbrace top ell langle rangle begin end limits ldots cdots sup inf').split())
LABEL = re.compile(r'\\(?:text|operatorname|mathrm|begin|end)\{[^{}]*\}')
ATOM = re.compile(r'\\[A-Za-z]+|' + LATIN_GREEK + r'|[0-9]+|[^\s]')
DEFINITION = re.compile(
    r'(?P<subjects>\$[^$\n]+\$(?:\s*(?:と|および|、|，|,|and)\s*\$[^$\n]+\$)*)'
    r'\s*(?:(?:とは|は)\s*|(?:denotes?|is|are|stands? for|indexes?|represents?)\s+)(?=[^、，。,.\s])', re.I)
ASSUMPTION = re.compile(
    r'仮定|前提|条件|外生|内生|独立|逆方向|逆因果|交絡|識別の|成り立つ限り|除外制約'
    r'|\b(?:assum\w*|premises?|conditions?|exogen\w*|endogen\w*|independen\w*|confound\w*'
    r'|reverse (?:direction|causal\w*)|identifying (?:restrictions?|assumptions?)'
    r'|exclusion restrictions?|as long as|provided that)\b', re.I)
DESIGN_TEST = re.compile(
    r'均衡検定|バランス検定|密度検定|プラセボ|過剰識別検定|第[一1１]段階[^。]{0,25}(?:[FＦ]\s*値|統計量|検定)'
    r'|\b(?:balance tests?|density tests?|placebos?|overidentification tests?|first[- ]stage[^.!?]{0,25}'
    r'(?:F[- ](?:tests?|statistics?)|test statistics?))\b', re.I)
REPORTED_TEST = re.compile(r'検定|棄却|統計量|\b(?:tests?|reject(?:s|ed|ing)?|statistics?)\b', re.I)
REASON_WORD = re.compile(
    r'検定|統計量|[FＦ]\s*値|プラセボ|頑健|均衡|妥当性|信頼|説得力|強い|弱い|懸念|排除|反論|批判|対処|問題'
    r'|\b(?:tests?|statistics?|robust\w*|balance|validity|credib\w*|convinc\w*|strong|weak|concerns?'
    r'|rule[sd]? out|rebut\w*|critic\w*|address\w*|problems?)\b', re.I)
EDITORIAL = re.compile(
    r'弱点|限界|注意|留保|懸念|課題|慎重|網羅|妥当性|信頼でき|説得力'
    r'|\b(?:weakness\w*|limitations?|cautions?|caveats?|reservations?|concerns?|shortcomings?|drawbacks?'
    r'|comprehen\w*|threats? to validity|credib\w*|convinc\w*)\b', re.I)
CRITICAL_VERDICT = re.compile(
    r'掲載(?:は|を)(?:見送|退け|支持しない)|\b(?:reject|decline) (?:publication|the (?:paper|manuscript))\b', re.I)
METHOD = re.compile(
    r'固定効果|回帰|推定式|標準誤差|操作変数|差の差|二段階最小二乗'
    r'|\b(?:fixed effects?|regressions?|estimating equations?|standard errors?|instrumental variables?'
    r'|difference[s]?[- ]in[- ]difference[s]?|2SLS|two[- ]stage least squares)\b', re.I)
REASON_FORM = {
    'ja': re.compile(r'(?P<fact>.+?)ため[、，]\s*(?P<variation>.+?)(?:によって.+?が変わる|は.+?を通じて.+?を変える)[。．]'),
    'en': re.compile(r'Because (?P<fact>.+?), (?P<variation>.+?) '
                     r'(?:(?:changes?|shifts?) .+|(?:changes?|shifts?) .+ through .+)\.', re.I),
}
DESIGNS = {
    'rct': {'assignment', 'unit'}, 'rdd': {'running_variable', 'cutoff'},
    'assignment': {'assignment', 'unit'},
    'iv': {'instrument', 'treatment'}, 'did': {'treated', 'comparison', 'timing'},
    'panel': {'absorbed', 'within_variation'}, 'structural': {'parameter'},
    'prediction': {'holdout', 'outcome'}, 'measurement': {'comparison', 'benchmark'},
}


def symbols(math):
    """Read LaTeX symbols, indexing each base and retaining the index letters."""
    commands = set(re.findall(r'\\([A-Za-z]+)', math))
    if commands - GREEK - OPERATORS or re.search(r'[<>&%#]|\\[^A-Za-z\\ ,;!:{}|]', math):
        raise ValueError('use LaTeX math commands and notation')
    tokens = ATOM.findall(LABEL.sub('', math))
    found, i = set(), 0
    while i < len(tokens):
        token = tokens[i]
        i += 1
        if not (re.fullmatch(LATIN_GREEK, token) or token[1:] in GREEK):
            continue
        if i < len(tokens) and tokens[i] == '_':
            i += 1
            if i == len(tokens):
                raise ValueError('write the subscript after _')
            if tokens[i] == '{':
                depth, end = 1, i + 1
                while end < len(tokens) and depth:
                    depth += (tokens[end] == '{') - (tokens[end] == '}')
                    end += 1
                if depth:
                    raise ValueError('close the subscript brace')
                index = tokens[i + 1:end - 1]
                i = end
            else:
                index = tokens[i:i + 1]
                i += 1
            found.update(symbols(' '.join(index)))
            token += '_{' + ''.join(index) + '}'
        found.add(token)
    return found


def definitions(text):
    defined = set()
    for match in DEFINITION.finditer(text):
        for symbol in INLINE.findall(match['subjects']):
            tokens = symbols(symbol)
            compact = symbol.replace(' ', '')
            defined.update(token for token in tokens if token == compact or token.replace('{', '').replace('}', '') == compact)
    return defined


def reading_slots(genre, research_type):
    caps = genres.claim_slots(genre, research_type)
    return {('model' if slot == 'assumptions' else slot): cap if slot != 'assumptions' else configuration()['slot_caps']['model']
            for slot, cap in caps.items() if slot != 'design_evaluation'}


def check_content(key, slot, kind, text, policy, *, framework=False, empirical=False, source=''):
    assumption = ASSUMPTION.search(text) or framework_pattern('assumption_names').search(text)
    if empirical:
        assumption = assumption or framework_pattern('empirical_assumptions').search(text)
    if kind == 'reason' and (assumption or REASON_WORD.search(text)):
        raise ValueError(f'{key}: reason uses a prohibited word')
    if empirical:
        if assumption:
            raise ValueError(f'{key}: assumptions and conditions stay out of empirical readings')
        if slot == 'model' and (kind != 'mechanism' or exhibit_references(text) or exhibit_references(source)):
            raise ValueError(f'{key}: empirical model states an economic mechanism without exhibit citations')
    if kind == 'test' and not REPORTED_TEST.search(text):
        raise ValueError(f'{key}: state the paper’s reported test')
    assumption_slots = {'model', 'assumptions', 'equilibrium', 'proof',
                        'estimand', 'estimator', 'guarantees', 'theorem'} if framework else {'model'}
    if slot not in assumption_slots and kind != 'test' and assumption:
        raise ValueError(f'{key}: conditions belong in model or a reported test')
    if DESIGN_TEST.search(text):
        raise ValueError(f'{key}: design diagnostics stay out of readings')
    if EDITORIAL.search(text):
        raise ValueError(f'{key}: editorial evaluation stays out of readings')
    conclusion_slots = {'interpretation', 'policy_implication'}
    if not framework:
        conclusion_slots.add('publication_verdict')
    if slot in conclusion_slots and METHOD.search(text):
        raise ValueError(f'{key}: near the conclusion report the result, use or verdict')
    flags = [rule['id'] for rule, _ in slop.prose_matches(text, policy)
             if rule['action'] in ('flag', 'replace', 'delete')
             and (framework or kind != 'test' or not rule['id'].endswith('-reading-inference-phrasing'))]
    if flags:
        raise ValueError(f'{key}: regulated claim text: {", ".join(flags)}')


def check_identification(record, claims):
    language = record['language']
    evidence = record.get('reason_facts', {})
    if not isinstance(evidence, dict):
        raise ValueError('reason_facts maps sections to facts recorded from the paper')
    variations, reasons = set(), set()
    for claim in claims:
        key, kind, text = claim['id'], claim['type'], claim['text']
        if kind == 'identification':
            details = claim['design']
            if not isinstance(details, dict) or not isinstance(details.get('kind'), str):
                raise ValueError(
                    f"{key}: name the design and the concrete comparison. Claim {key}.design must be a JSON object "
                    'with kind set to rct, rdd, assignment, iv, did, panel, structural, prediction or measurement; '
                    'supply its comparison fields and variation.'
                )
            required = DESIGNS.get(details['kind'])
            if required is None or details.keys() != required | {'kind', 'variation'}:
                raise ValueError(
                    f"{key}: name the design and the concrete comparison. Claim {key}.design must contain exactly "
                    'kind, variation and the fields required for its kind: rct/assignment (assignment, unit), rdd '
                    '(running_variable, cutoff), iv (instrument, treatment), did (treated, comparison, timing), '
                    'panel (absorbed, within_variation), structural (parameter), prediction (holdout, outcome), '
                    'measurement (comparison, benchmark).'
                )
            if len({details[field] for field in required if isinstance(details[field], str)}) != len(required):
                raise ValueError(f'{key}: identify the distinct elements of the comparison')
            for value in (details[field] for field in required | {'variation'}):
                if not plain(value) or value not in text:
                    raise ValueError(f'{key}: the comparison must state every design field')
            variations.add(details['variation'])
        else:
            match = REASON_FORM[language].fullmatch(text)
            if not match or match['variation'] not in variations:
                raise ValueError(
                    f"{key}: use the reason form and repeat the identifying variation. In claim {key}.text, repeat "
                    "the earlier identification claim's exact design.variation. For en write 'Because FACT, "
                    "VARIATION changes OUTCOME.'; for ja write 'FACTため、VARIATIONによってOUTCOMEが変わる。' or "
                    "'FACTため、VARIATIONはMECHANISMを通じてOUTCOMEを変える。'."
                )
            variation, source = match['variation'], claim['source']
            if variation in reasons:
                raise ValueError(f'{key}: use at most one reason per identifying variation')
            facts = evidence.get(source)
            if (not re.match(r'(?:§|section\s|(?:第\s*)?[0-9一二三四五六七八九十]+\s*節)', source, re.I)
                    or not isinstance(facts, list) or match['fact'] not in facts):
                raise ValueError(f'{key}: the cited section must state the recorded reason fact')
            reasons.add(variation)
    if claims and not variations:
        raise ValueError('identification: record the concrete comparison')


def configuration():
    return genres.registry()['claim_record']


def validate_slot_rendering(record):
    renderings = record.get('slot_rendering', {})
    slots = record['slots']
    if not isinstance(renderings, dict) or renderings.keys() - slots.keys():
        raise ValueError('Use slot_rendering with recorded slot IDs')
    for slot, rendering in renderings.items():
        if rendering != 'list':
            raise ValueError(f'{slot}: choose the list rendering')
        limits = configuration()['renderings']['list']
        indices = [index for index, claim in enumerate(slots[slot]) if claim['type'] not in NON_PROSE]
        lower, upper = limits['min_items'], limits['max_items']
        if not lower <= len(indices) - 1 <= upper or indices[-1] - indices[0] + 1 != len(indices):
            raise ValueError(f'{slot}: a list requires a lead claim and {lower} to {upper} consecutive item claims')


def reading_display_units(record, ordered):
    """Project the semantic record into ordered argument units within each reading group.

    A custom projection names claim IDs, not new claim text. Every ID occurs once and
    the order of claims belonging to an individual semantic slot is preserved.
    """
    framework = framework_record(record)
    groups = (framework_layout(record)['groups'] if framework else
              genres.genre_entry(record['genre'], record['research_type'])['reading_groups'])
    slot_rows = defaultdict(list)
    for slot, claim in ordered:
        slot_rows[slot].append((slot, claim))
    units, slot_groups = [], {}
    lists = set(record.get('slot_rendering', {}))
    for index, group in enumerate(groups):
        slots = [spec['id'] if framework else spec for spec in group['slots']]
        if not framework and record['research_type'] == 'theory':
            slots = ['model' if slot == 'assumptions' else slot for slot in slots]
        defaults = group.get('display_units', [[slot] for slot in slots])
        for unit in defaults:
            if not framework and record['research_type'] == 'theory':
                unit = ['model' if slot == 'assumptions' else slot for slot in unit]
            rows = []
            for slot in unit:
                slot_groups[slot] = index
                if slot in lists:
                    if rows:
                        units.append((index, rows))
                        rows = []
                    if slot_rows[slot]:
                        units.append((index, slot_rows[slot]))
                else:
                    rows.extend(slot_rows[slot])
            if rows:
                units.append((index, rows))
    if 'display_units' in record:
        plan = record['display_units']
        by_id = {claim['id']: (slot, claim) for slot, claim in ordered}
        if not isinstance(plan, list) or any(not isinstance(ids, list) or not ids or
                                             not all(isinstance(key, str) for key in ids) for ids in plan):
            raise ValueError('display_units requires nonempty lists of claim IDs')
        flattened = [key for ids in plan for key in ids]
        if Counter(flattened) != Counter(by_id.keys()):
            raise ValueError('display_units must cover every claim ID once')
        units = []
        for ids in plan:
            rows = [by_id[key] for key in ids]
            group_indices = {slot_groups[slot] for slot, _ in rows}
            if len(group_indices) != 1:
                raise ValueError('display_units must stay within a reading group')
            index = group_indices.pop()
            if units and index < units[-1][0]:
                raise ValueError('display_units must preserve reading group order')
            unit_slots = {slot for slot, _ in rows}
            for slot in unit_slots & lists:
                if unit_slots != {slot} or rows != slot_rows[slot]:
                    raise ValueError('display_units must keep a listed slot together')
            units.append((index, rows))
    projected = [row for _, rows in units for row in rows]
    if Counter(claim['id'] for _, claim in projected) != Counter(claim['id'] for _, claim in ordered):
        raise ValueError(
            "Reading groups must cover every claim exactly once. Rebuild the record's reading groups from "
            'the registered layout so that their projected claim IDs cover the JSON slots exactly once; '
            'rerun python harness/claim_record.py validate RECORD.'
        )
    for slot, rows in slot_rows.items():
        if [row for row in projected if row[0] == slot] != rows:
            raise ValueError(f'{slot}: display_units must preserve claim order within a slot')
    if 'frame_messages' in record:
        messages = record['frame_messages']
        first_rows = {rows[0][1]['id']: rows for _, rows in units}
        if (record['genre'] != 'reading_deck' or not isinstance(messages, dict)
                or messages.keys() - first_rows.keys() or not all(plain(text) for text in messages.values())):
            raise ValueError('frame_messages maps the first claim ID of a display unit to plain slide title text')
        for key, text in messages.items():
            rows = first_rows[key]
            evidence = Counter(number for _, claim in rows for number in claim['numbers'])
            evidence.update(number for _, claim in rows for row in claim.get('rows', []) for cell in row
                            for number in numbers(cell))
            if Counter(numbers(text)) - evidence:
                raise ValueError(
                    f"{key}: frame message changes recorded quantities. For frame_messages[{key}], use a plain slide "
                    "title whose numeric occurrences all appear in that display unit's recorded claims or exhibit "
                    'rows.'
                )
    return units


def display_projection(record, ordered):
    units = reading_display_units(record, ordered)
    unit_ids = {claim['id']: index for index, (_, rows) in enumerate(units) for _, claim in rows}
    return [row for _, rows in units for row in rows], unit_ids


def display_prompt(record, ordered):
    units = [[claim['id'] for _, claim in rows] for _, rows in reading_display_units(record, ordered)]
    return ('Compose each ordered display unit as a coherent paragraph or slide argument. Organize sentences '
            'around the question, keeping the explanatory facts and comparisons adjacent. Combine compatible '
            'consecutive claims in one sentence when it conveys each claim; use the marker <!-- c:ID1,ID2 -->. '
            'Use each claim ID once, in the adopted display-unit order. Keep equations, definitions, identification '
            'and reasons in exact individual marked blocks. Preserve the authors’ attribution where recorded. '
            'Display units (claim IDs in presentation order): ' + json.dumps(units, ensure_ascii=False) + '. ')


def reading_unit_title(record, rows, fallback):
    slot, claim = rows[0]
    message = record.get('frame_messages', {}).get(claim['id'])
    if not message:
        return fallback
    aliases = {'economic_policy': 'economic_importance', 'economic_value': 'economic_importance',
               'equilibrium': 'model', 'inference_problem': 'economic_importance',
               'statistical_economics': 'model', 'application_scope': 'case_selection',
               'evaluation_design': 'estimation'}
    role = aliases.get(slot, slot)
    form = genres.title_form(genres.genre_entry('reading_deck', record['research_type']))
    return genres.frame_title(role, message, form, record['language'])


def empirical_layout():
    return genres.genre_entry('reading_notes', 'empirical')['claim_layout']


def framework_layout(record):
    genre, research_type = record.get('genre'), record.get('research_type')
    if (not isinstance(genre, str) or not isinstance(research_type, str)
            or genre not in configuration()['genres'] or research_type not in configuration()['exemplar_suffix']
            or (genre == 'reading_deck' and research_type == 'empirical')):
        raise ValueError(
            'Choose a registered framework reading layout. Set record.genre and research_type to a '
            'registered reading layout: reading_notes or reading_deck, with a registered research_type; the '
            'empirical reading_deck uses the non-framework record schema.'
        )
    return genres.genre_entry(genre, research_type)['claim_layout']


def framework_pattern(name):
    return re.compile(empirical_layout()['checks'][name], re.I)


def framework_record(record):
    return isinstance(record, dict) and record.get('schema') == empirical_layout()['schema']


def exhibit_references(text, *, anchored=False):
    refs = set()
    checks = empirical_layout()['checks']
    number = checks['exhibit_number']
    label = checks['exhibit_label']
    separator = checks['exhibit_separator']
    start = '^' if anchored else ''
    pattern = rf'{start}(?P<label>{label})\s*(?P<numbers>{number}(?:\s*(?:{separator})\s*{number})*)'
    for match in re.finditer(pattern, unicodedata.normalize('NFKC', text), re.I):
        kind = 'table' if match['label'].lower().startswith(('table', '\u8868')) else 'figure'
        for value in re.findall(number, match['numbers'], re.I):
            if kind == 'figure':
                value = re.sub(r'(?<=\d)[a-z]$', '', value, flags=re.I)
            refs.add((kind, value.upper()))
    return refs


def check_reading_section(key, *texts):
    for text in texts:
        text = unicodedata.normalize('NFKC', text)
        if framework_pattern('appendix').search(text):
            raise ValueError(f'{key}: cite main-text evidence in sections 3 and 4')
        if framework_pattern('robustness').search(text):
            raise ValueError(f'{key}: state the main analysis in sections 3 and 4')


def main_exhibits(claims):
    refs = set()
    for claim in claims:
        kind = claim.get('type')
        source = claim.get('source')
        if kind not in EXHIBITS or not isinstance(source, str):
            continue
        check_reading_section(claim['id'], source)
        exhibits = exhibit_references(source)
        if len(exhibits) != 1 or next(iter(exhibits))[0] != kind:
            raise ValueError(f'{claim["id"]}: cite the main {kind} in source')
        refs.update(exhibits)
    return refs


def check_main_exhibits(key, allowed, *texts):
    if any(exhibit_references(text) - allowed for text in texts):
        raise ValueError(f'{key}: cite the main table or key figure in results')


def numbers(text):
    text = unicodedata.normalize('NFKC', text).replace('−', '-')
    return [match[0].replace(',', '').replace(' ', '').replace('\t', '') for match in NUMBER.finditer(text)]


def plain(text):
    return (isinstance(text, str) and text == text.strip() and bool(text)
            and not MARKUP.search(INLINE.sub('', text)) and '$' not in INLINE.sub('', text))


def bibliography_line(record):
    bibliography = record.get('bibliography')
    if not isinstance(bibliography, dict) or bibliography.keys() != {'authors', 'year', 'venue'}:
        raise ValueError('Record bibliography with authors, year and journal or series in venue')
    authors, year, venue = (bibliography[key] for key in ('authors', 'year', 'venue'))
    if (not isinstance(authors, list) or not authors or not all(plain(author) for author in authors)
            or type(year) is not int or not 1000 <= year <= 9999 or not plain(venue)):
        raise ValueError('Record bibliography with full author names, a four-digit year and a journal or series')
    return f'{", ".join(authors)} ({year}). {venue}'


def text_file(path):
    return Path(path).read_text(encoding='utf-8')


def read(path):
    return json.loads(text_file(path))


def validate(record):
    if framework_record(record):
        return validate_framework(record)
    config = configuration()
    if not isinstance(record, dict) or record.get('schema') != config['schema']:
        raise ValueError(
            f"Expected {config['schema']}. Set record.schema to {config['schema']} and supply a JSON object "
            'matching that schema.'
        )
    genre, research_type, language = (record.get(key) for key in ('genre', 'research_type', 'language'))
    if (not all(isinstance(value, str) for value in (genre, research_type, language))
            or genre not in config['genres'] or research_type not in config['exemplar_suffix']
            or language not in ('ja', 'en')):
        raise ValueError(
            'Choose a reading genre, research type and language. Set record.genre to reading_notes or '
            'reading_deck, research_type to empirical, theory or econometrics, and language to ja or en.'
        )
    title = record.get('title')
    if not plain(title) or list(slop.prose_matches(title, slop.delivery_policy(), 'flag')):
        raise ValueError('Use an unregulated, plain-text title')
    bibliography_line(record)
    empirical = research_type == 'empirical'
    caps = reading_slots(genre, research_type)
    slots = record.get('slots')
    if not isinstance(slots, dict) or slots.keys() - caps.keys() or not slots.get('question'):
        raise ValueError(
            'Use registered reading slots and record the question. Set record.slots to an object keyed by '
            'the reading slots registered for genre and research_type; include a nonempty question slot.'
        )
    required = genres.genre_entry(genre, research_type)['required_slots']
    absent = [slot for slot in caps if (slot in required or slot == 'model') and not slots.get(slot)]
    if absent:
        raise ValueError('Record the required slots: ' + ', '.join(absent))
    ids, ordered, equation_slots, errors = set(), [], set(), []
    policy = slop.delivery_policy()
    for slot, cap in caps.items():
        if slot not in slots:
            continue
        claims = slots[slot]
        if not isinstance(claims, list) or not 1 <= len(claims) <= cap:
            errors.append(f'{slot}: expected 1 to {cap} claims')
            continue
        pending = set()
        for claim in claims:
            # Each claim is checked on its own, so one run returns every claim's problem.
            try:
                fields = {'id', 'type', 'text', 'source', 'numbers'}
                if isinstance(claim, dict) and claim.get('type') == 'identification':
                    fields.add('design')
                if isinstance(claim, dict) and claim.get('type') == 'verdict' and 'overturns' in claim:
                    fields.add('overturns')
                if not isinstance(claim, dict) or claim.keys() != fields:
                    raise ValueError(f'{slot}: use id, type, text, source and numbers')
                key = claim['id']
                if not isinstance(key, str) or not genres.ID.fullmatch(key) or key in ids:
                    raise ValueError(f'{slot}: use a distinct claim ID')
                ids.add(key)
                kind, text, source, expected = (claim[name] for name in ('type', 'text', 'source', 'numbers'))
                if kind not in config['types'] or empirical and kind == 'test':
                    raise ValueError(
                        f"{key}: invalid claim type. Set claim {key}.type to one of {', '.join(config['types'])}; "
                        'empirical records exclude test claims.'
                    )
                if empirical and slot == 'model' and kind != 'mechanism':
                    raise ValueError(f'{key}: empirical model states an economic mechanism without exhibit citations')
                if (kind == 'verdict') != (slot == 'publication_verdict') or (slot == 'question' and kind != 'question'):
                    raise ValueError(
                        f"{key}: claim type does not fit {slot}. Set claim {key}.type to verdict in publication_verdict, "
                        'question in question, and a non-verdict type in every other slot.'
                    )
                if (slot == 'identification') != (kind in {'identification', 'reason'}):
                    raise ValueError(
                        f"{key}: identification holds the concrete comparison and its reason. Place claim {key} in "
                        'slots.identification with type identification or reason; use those two types only in that slot.'
                    )
                if kind == 'equation':
                    match = DISPLAY.fullmatch(text) if isinstance(text, str) else None
                    if not match or '=' not in match[1] or not (notation := symbols(match[1])):
                        raise ValueError(f'{key}: enter a LaTeX display equation')
                    pending.update(notation)
                    equation_slots.add(slot)
                else:
                    if not plain(text) or len(list(slop.sentence_spans(INLINE.sub('math', text)))) != 1:
                        raise ValueError(f'{key}: enter one proposition in plain text')
                    for expression in INLINE.findall(text):
                        symbols(expression)
                    if kind == 'definition':
                        if not pending or not (defined := definitions(text)) or defined - pending:
                            raise ValueError(f'{key}: define the preceding equation symbols')
                        pending -= defined
                if not plain(source) or not SOURCE.match(source):
                    raise ValueError(f'{key}: cite a section, table or figure')
                if (not isinstance(expected, list) or not all(isinstance(n, str) and numbers(n) == [n] for n in expected)
                        or Counter(expected) != Counter(numbers(text))):
                    raise ValueError(f'{key}: numbers must list every numeric occurrence, with signs and percent units')
                if kind != 'equation':
                    check_content(key, slot, kind, text, policy, empirical=empirical, source=source)
                ordered.append((slot, claim))
            except ValueError as exc:
                errors.append(str(exc))
        if pending:
            errors.append(
                f"{slot}: undefined equation symbols: {', '.join(sorted(pending))}. Add definition claims to "
                f"slots.{slot} for the remaining LaTeX symbols: {', '.join(sorted(pending))}."
            )
    if errors:
        raise ValueError(f'{len(errors)} problems\n' + '\n'.join(errors))
    if not equation_slots & EQUATION_SLOTS[research_type]:
        raise ValueError('Record a display equation in ' + ' or '.join(sorted(EQUATION_SLOTS[research_type])))
    check_identification(record, slots.get('identification', []))
    main_ids = {claim['id'] for claim in slots.get('summary', [])}
    for verdict in slots.get('publication_verdict', []):
        if ('overturns' in verdict or CRITICAL_VERDICT.search(verdict['text'])) and (
                not isinstance(verdict.get('overturns'), str) or verdict['overturns'] not in main_ids):
            raise ValueError(
                f"{verdict['id']}: a critique must identify the main claim it overturns. Set the critique claim "
                f"{verdict['id']}.overturns to the ID of an existing summary claim."
            )
    check_restatements(((claim['id'], claim['text']) for _, claim in ordered if claim['type'] != 'equation'), language)
    validate_slot_rendering(record)
    reading_display_units(record, ordered)
    return ordered


def claim_sentence(text, language):
    if not plain(text):
        return False
    grammar = empirical_layout()['checks']['ja_sentence']
    sentence = INLINE.sub(grammar['math_word'] if language == 'ja' else 'symbol', text)
    if [span[3] for span in slop.sentence_spans(sentence)] != [True]:
        return False
    if language == 'en':
        return any(tag == 'v' for _, _, tag, _, _ in slop.style_tokens(language, sentence))
    if framework_pattern('reporting_fragment').search(sentence):
        return False
    tokens = list(slop.style_tokens(language, sentence))
    for index, (_, surface, tag, _, _) in enumerate(tokens):
        if surface not in {grammar['topic'], grammar['subject']} or tag != 'f' or index == 0 or tokens[index - 1][2] not in {'n', 'x', 'c'}:
            continue
        predicate = next((i for i in range(index + 1, len(tokens))
                          if tokens[i][2] in {'v', 'a'} or tokens[i][1] in grammar['predicates']), None)
        if predicate is None:
            continue
        following = predicate + 1
        while following < len(tokens) and tokens[following][1] in grammar['auxiliaries']:
            following += 1
        # A relative clause modifying the object does not give the reporting verb a subject.
        if surface == grammar['topic'] or following == len(tokens) or tokens[following][2] != 'n':
            return True
    return False


def printed_unit(unit):
    unit = unicodedata.normalize('NFKC', unit).strip().casefold()
    return empirical_layout()['checks']['unit_aliases'].get(unit, unit)


def units_in(text):
    return {printed_unit(match['unit'] or match[0])
            for match in framework_pattern('unit_pattern').finditer(' ' + unicodedata.normalize('NFKC', text))}


def check_units(key, texts, evidence, cell_units=()):
    units = set(cell_units).union(*(units_in(text) for text in texts))
    if (not isinstance(evidence, list) or not all(plain(label) for label in evidence)
            or units != {printed_unit(label) for label in evidence}):
        raise ValueError(f'{key}: measurement units must match the units recorded from the source')


def check_table(key, rows, columns):
    def cell_text(cell):
        return isinstance(cell, str) and plain(re.sub(r'^[+-](?=[0-9])', '', cell)) and '|' not in cell

    if (not isinstance(rows, list) or not rows
            or any(not isinstance(row, list) or len(row) != columns
                   or not all(cell_text(cell) for cell in row) for row in rows)):
        raise ValueError(f'{key}: record a nonempty table with {columns} filled cells per row')


def check_framework_text(key, slot, kind, text, language, policy, *, empirical=False, source=''):
    if framework_pattern('document_meta').search(text):
        raise ValueError(
            f"{key}: document-meta claims stay out of readings. In claim {key}.text, record the paper's "
            'substantive economic proposition and omit references to document construction.'
        )
    check_content(key, slot, kind, text, policy, framework=True, empirical=empirical, source=source)
    if empirical and slot == 'economic_value' and (
            numbers(text) or framework_pattern('prose_kanji_number').search(text)
            or framework_pattern('economic_value_data').search(text)):
        raise ValueError(f'{key}: economic_value states the economic mechanism or question')
    if (empirical and slot == 'results' and kind == 'mechanism'
            and not framework_pattern('results_interpretation').search(text)):
        raise ValueError(f'{key}: state the authors’ interpretation of the main results')
    if not claim_sentence(text, language):
        raise ValueError(f'{key}: use one complete sentence with an explicit subject and predicate')


def validate_framework(record):
    layout = framework_layout(record)
    language, title, slots = (record.get(key) for key in ('language', 'title', 'slots'))
    if language not in ('ja', 'en'):
        raise ValueError(
            'Choose ja or en. Set record.language to ja or en.'
        )
    policy = slop.delivery_policy()
    if not plain(title) or list(slop.prose_matches(title, policy, 'flag')):
        raise ValueError('Use an unregulated, plain-text title')
    if framework_pattern('document_meta').search(title):
        raise ValueError(
            "document-meta claims stay out of readings. Set record.title to the paper's substantive title "
            'without document-meta wording.'
        )
    bibliography_line(record)
    specs = {slot['id']: slot for group in layout['groups'] for slot in group['slots']}
    if not isinstance(slots, dict) or slots.keys() - specs.keys():
        raise ValueError(
            'Use the registered framework slots. Set record.slots to a JSON object keyed by the slot IDs in '
            'the selected genre and research_type layout in registry/genre_structures.json.'
        )
    if missing := [slot for slot in specs if not slots.get(slot)]:
        raise ValueError('Record the required slots: ' + ', '.join(missing))
    empirical = record['research_type'] == 'empirical'
    main_slots = {spec['id'] for group in layout['groups'][2:4] for spec in group['slots']}
    status = record.get('publication_status')
    if status is not None and status not in PUBLICATION_STATUS:
        raise ValueError('publication_status: choose ' + ', '.join(PUBLICATION_STATUS))

    ids, ordered = set(), []
    for slot, spec in specs.items():
        claims = slots[slot]
        cap = STATUS_CAP if status and slot == 'publication_verdict' else spec['cap']
        if not isinstance(claims, list) or not 1 <= len(claims) <= cap:
            raise ValueError(f'{slot}: expected 1 to {cap} claims')
        for claim in claims:
            if not isinstance(claim, dict):
                raise ValueError(f'{slot}: use a claim object')
            key, kind, text, source, expected = (claim.get(name) for name in ('id', 'type', 'text', 'source', 'numbers'))
            if not isinstance(key, str) or not genres.ID.fullmatch(key) or key in ids:
                raise ValueError(f'{slot}: use a distinct claim ID')
            ids.add(key)
            if kind not in spec['types']:
                raise ValueError(
                    f"{key}: claim type does not fit {slot}. Set claim {key}.type to one of the types registered for "
                    f"slots.{slot}: {', '.join(spec['types'])}."
                )
            fields = {'id', 'type', 'text', 'source', 'numbers'}
            extra = {'equation': 'symbols', 'table': 'rows', 'figure': 'figure', 'identification': 'design'}
            if kind in extra:
                fields.add(extra[kind])
            optional = {'units'}
            if kind == 'table' and slot == 'results':
                optional.add('log_unit')
            if 'topics' in spec:
                fields.add('topic')
            if kind == 'verdict':
                fields.add('subtype')
                optional.add('overturns')
            if not fields <= claim.keys() or claim.keys() - fields - optional:
                raise ValueError(f'{key}: expected fields {", ".join(sorted(fields))}')
            if not plain(source) or not SOURCE.match(source):
                raise ValueError(f'{key}: cite a section, table or figure')
            if not isinstance(text, str) or not isinstance(expected, list) or not all(isinstance(n, str) for n in expected):
                raise ValueError(f'{key}: use text and a list of numeric occurrences')
            if slot in main_slots:
                check_reading_section(key, source, text)
            measurement_texts = [text]
            cell_units = set()
            if kind == 'equation':
                validate_symbol_table(key, text, claim['symbols'])
                if slot in main_slots:
                    check_reading_section(key, *(cell for row in claim['symbols'] for cell in row))
            elif kind in EXHIBITS:
                exhibit_texts, cell_units = validate_exhibit(claim, slot, language, policy, layout, empirical=empirical)
                measurement_texts.extend(exhibit_texts)
                if not plain(text) or framework_pattern('document_meta').search(text):
                    raise ValueError(f'{key}: use a plain exhibit caption')
                check_content(key, slot, kind, text, policy, framework=True, empirical=empirical)
            else:
                check_framework_text(key, slot, kind, text, language, policy,
                                     empirical=empirical, source=source)
                question_endings = empirical_layout()['checks']['ja_sentence']['question_endings'] if language == 'ja' else ['?']
                if kind == 'question' and not text.rstrip('」』）”').endswith(tuple(question_endings)):
                    raise ValueError(f'{key}: write the question as an interrogative')
                for expression in INLINE.findall(text):
                    symbols(expression)
            if Counter(expected) != Counter(numbers(text)):
                raise ValueError(f'{key}: numbers must list every numeric occurrence, with signs and percent units')
            if kind != 'equation':
                check_units(key, measurement_texts, claim.get('units', []), cell_units)
            ordered.append((slot, claim))
    require_framework_claims(slots, layout)
    if status and empirical:
        for slot, kinds in STANDARD_TYPES.items():
            if missing := set(kinds) - {claim['type'] for claim in slots[slot]}:
                raise ValueError(f'{slot}: record required types: {", ".join(sorted(missing))}')
    if empirical:
        results = slots[layout['main_slot']]
        if sum(claim['type'] == 'figure' for claim in results) > 1:
            raise ValueError('results: record one key figure')
        lead = next(claim for claim in results if claim['type'] not in EXHIBITS)
        allowed = main_exhibits(results)
        for claim in results:
            if (claim is not lead and claim['type'] in EXHIBITS | {'estimate'}
                    and not exhibit_references(claim['source'], anchored=True)):
                raise ValueError(f'{claim["id"]}: cite the main table or key figure in source')
            cells = [cell for row in claim.get('rows', []) for cell in row]
            explanation = claim.get('figure', {}).get('explanation', [])
            check_main_exhibits(claim['id'], allowed, claim['source'], claim['text'], *cells, *explanation)
    for slot, spec in specs.items():
        if 'topics' in spec and [claim['topic'] for claim in slots[slot]] != spec['topics']:
            raise ValueError(f'{slot}: write one economics claim and one policy claim in that order')
    check_identification(record, slots.get('identification', []))
    check_verdict(ordered, language, layout['main_slot'], status=status, record=record)
    check_restatements(((claim['id'], claim['text']) for _, claim in ordered
                        if claim['type'] not in EXHIBITS | {'equation'}), language)
    validate_slot_rendering(record)
    reading_display_units(record, ordered)
    return ordered


def validate_symbol_table(key, text, rows):
    match = DISPLAY.fullmatch(text)
    if not match or not re.search(r'=|\\(?:leq?|geq?)\b', match[1]) or not (notation := symbols(match[1])):
        raise ValueError(f'{key}: enter a LaTeX display equation')
    check_table(key, rows, 3)
    if any(framework_pattern('document_meta').search(cell) for row in rows for cell in row):
        raise ValueError(
            f"{key}: document-meta claims stay out of readings. In claim {key}.symbols, use symbol "
            'definitions and their economic meanings instead of document-meta claims.'
        )
    defined = set()
    for symbol, _, _ in rows:
        match = INLINE.fullmatch(symbol)
        if not match or not (normalized := symbols(match[1])):
            raise ValueError(f'{key}: use one inline symbol per row')
        compact = re.sub(r'[\s{}]', '', match[1])
        names = {name for name in normalized if re.sub(r'[\s{}]', '', name) == compact}
        if len(names) != 1 or names & defined or names - notation:
            raise ValueError(f'{key}: define each equation symbol exactly once: {symbol}')
        defined.update(names)
    if missing := notation - defined:
        raise ValueError(
            f"{key}: undefined equation symbols: {', '.join(sorted(missing))}. Add a row to claim {key}.symbols "
            f"for each undefined symbol: {', '.join(sorted(missing))}."
        )


def validate_exhibit(claim, slot, language, policy, layout, *, empirical=False):
    key = claim['id']
    if claim['type'] == 'table':
        rows = claim['rows']
        columns = layout['tables'][slot][language]
        check_table(key, rows, len(columns))
        cells = [cell for row in rows for cell in row]
        check_reading_section(key, *cells)
        if any(framework_pattern('document_meta').search(cell) for row in rows for cell in row):
            raise ValueError(
                f"{key}: document-meta claims stay out of readings. In claim {key}.rows, use substantive cells "
                'drawn from the source exhibit rather than document-meta claims.'
            )
        units = set()
        if slot == 'results':
            if (cap := layout.get('result_row_cap')) is not None:
                if len(rows) > cap:
                    raise ValueError(f'{key}: use at most {cap} data rows from the main specification')
            estimate, error = layout['result_measurements']
            log_unit = claim.get('log_unit')
            if 'log_unit' in claim and log_unit not in empirical_layout()['checks']['log_units'][language]:
                raise ValueError(
                    f"{key}: name the log unit in the measurement headings. Set claim {key}.log_unit to one of the "
                    'log measurement units registered for record.language in registry/genre_structures.json.'
                )
            for cells in rows:
                if any(framework_pattern('unitless_prohibited').search(cell) for cell in cells):
                    raise ValueError(f'{key}: label a value without a printed unit as unitless')
                if empirical and (hits := slop.prose_problems(cells[-1], policy)):
                    finding = hits[0]
                    raise ValueError(f'{key}: state the magnitude in the outcome’s terms ({finding["rule"]}). '
                                     f'{finding.get("advice", "")}')
                if framework_pattern('magnitude_inference').search(cells[-1]):
                    raise ValueError(f'{key}: state the magnitude in the outcome’s terms')
                if cap is not None and any(framework_pattern('secondary_result_row').search(cell) for cell in cells):
                    raise ValueError(f'{key}: use observed estimates from the main specification')
                for index in (estimate, error):
                    if index == error and cells[index] == '—':
                        continue
                    cell = unicodedata.normalize('NFKC', cells[index])
                    match = framework_pattern('result_cell').fullmatch(cell)
                    unit = match and (match['unit'] or log_unit)
                    if not unit or (log_unit and match['unit'] and printed_unit(unit) != printed_unit(log_unit)):
                        raise ValueError(f'{key}: give each estimate and standard error as a value with its source unit')
                    units.add(printed_unit(unit))
        return [cell for row in rows for cell in row], units
    figure = claim['figure']
    if (not isinstance(figure, dict) or figure.keys() != {'file', 'explanation'}
            or not isinstance(figure['file'], str) or not PNG_NAME.fullmatch(figure['file'])
            or not isinstance(figure['explanation'], list) or len(figure['explanation']) != 2):
        raise ValueError(f'{key}: use a sibling PNG and exactly two explanatory sentences')
    for text in figure['explanation']:
        if not plain(text):
            raise ValueError(f'{key}: use plain figure explanation sentences')
        check_reading_section(key, text)
        check_framework_text(key, slot, 'figure', text, language, policy, empirical=empirical)
        if len(prose_numbers(text)) > 2:
            raise ValueError(f'{key}: prose carries at most two numbers')
    return figure['explanation'], set()


def require_framework_claims(slots, layout):
    for slot, kinds in layout['required_types'].items():
        types = Counter(claim['type'] for claim in slots[slot])
        if missing := set(kinds) - types.keys():
            raise ValueError(f'{slot}: record required types: {", ".join(sorted(missing))}')
        if types['table'] > 1:
            raise ValueError(f'{slot}: record one table')
    main_claims = {claim['id'] for claim in slots[layout['main_slot']] if claim['type'] not in EXHIBITS}
    if layout['main_slot'] == 'results':
        main_claims = {claim['id'] for claim in slots['results'] if claim['type'] == 'estimate'}
    critiques = [claim for claim in slots['publication_verdict']
                 if 'overturns' in claim or CRITICAL_VERDICT.search(claim['text'])]
    if (len(critiques) > 1 or any(not isinstance(claim.get('overturns'), str)
                                  or claim['overturns'] not in main_claims for claim in critiques)):
        raise ValueError(
            'publication_verdict: a single critique may identify the main claim it overturns. Use at most '
            'one critique in slots.publication_verdict and set its overturns field to an existing main '
            'estimate claim ID (or main-slot prose claim ID for a non-results layout).'
        )


def check_restatements(prose, language):
    words = [(key, text, slop.content_words(text, language)) for key, text in prose]
    for (key, text, first), (other, restatement, second) in combinations(words, 2):
        if text == restatement or slop.content_overlap(first, second) >= slop.CONTENT_OVERLAP:
            raise ValueError(
                f"{other}: restatement of {key}. Revise claim {other}.text to a distinct economic proposition; "
                f"its wording must differ from claim {key} and fall below the registered content-overlap "
                'threshold.'
            )


def check_tense(key, kind, text, language):
    """What the authors observed and did is written in the past form; the check applies to the finished sentence."""
    if language != 'ja':
        return
    body = re.sub(r'（[^（）]*）$', '', text.rstrip('．。'))
    quantified = NUMBER.search(re.sub(r'(?:表|図)\s*[0-9A-Z]+(?:[-.][0-9]+)?', '', text))
    if kind == 'estimate' and quantified and TENSE_RESULT.search(body):
        raise ValueError(f'{key}: write the observed estimate in the past form')
    if kind in ('data', 'sample') and re.match(r'著者', text) and quantified and TENSE_ACTION.search(body):
        raise ValueError(f'{key}: write what the authors did with this sample in the past form')


def group_name(record, group, language):
    """The group heading; the publication group names the verdict by the paper's publication status."""
    by_status = group.get('names_by_status', {})
    return by_status.get(record.get('publication_status'), group['names'])[language]


def check_status_verdict(ordered, verdicts, wording, main_slot, record):
    """The publication verdict of the second content standard: gap, design, consequence and status."""
    subtypes = [claim['subtype'] for claim in verdicts]
    if (any(subtype not in STATUS_SUBTYPES for subtype in subtypes)
            or set(subtypes) != set(STATUS_SUBTYPES) or subtypes != sorted(subtypes, key=STATUS_SUBTYPES.index)):
        raise ValueError('publication_verdict: give gap, design, consequence and status claims in that order')
    shown = {number for slot, claim in ordered if slot in {'results', main_slot} for number in claim['numbers']}
    for claim in verdicts:
        text = wording(claim)
        if not text:
            continue
        if exhibit_references(text) or shown & set(numbers(text)):
            raise ValueError(
                f"{claim['id']}: the publication verdict repeats a result or an exhibit. Rewrite claim "
                f"{claim['id']}.text as the publication verdict; omit exhibit references and numeric occurrences "
                'already in the results or main slot.'
            )
        if claim['subtype'] == 'gap' and not CITED_STUDY.search(text):
            raise ValueError(f'{claim["id"]}: the gap names a prior study with its year')
        if claim['subtype'] in ('design', 'consequence') and any(not re.fullmatch(r'[12][0-9]{3}', n) for n in numbers(text)):
            raise ValueError(
                f"{claim['id']}: state the {claim['subtype']} without an estimate. Write claim {claim['id']}.text "
                'for its design or consequence subtype using no numeric estimate; cited four-digit years are '
                'permitted.'
            )
        if claim['subtype'] == 'status':
            venue = re.split(r'\s*(?:[,，（(0-9]|No\.|Vol\.)', str(record['bibliography'].get('venue', '')))[0].strip() if record else ''
            if venue and venue not in text:
                raise ValueError(f'{claim["id"]}: the status names the venue {venue}')


def check_verdict(ordered, language, main_slot, rendered=None, status=None, record=None):
    def wording(claim):
        return claim['text'] if rendered is None else rendered.get(claim['id'], '')

    verdicts = [claim for slot, claim in ordered if slot == 'publication_verdict']
    if status:
        return check_status_verdict(ordered, verdicts, wording, main_slot, record)
    subtypes = [claim['subtype'] for claim in verdicts]
    if (any(subtype not in VERDICT_SUBTYPES for subtype in subtypes)
            or len(set(subtypes)) < 2 or subtypes != sorted(subtypes, key=VERDICT_SUBTYPES.index)):
        raise ValueError('publication_verdict: give at least two subtypes in novelty, variation, design order')
    findings = [(claim['id'], slop.content_words(wording(claim), language)) for slot, claim in ordered
                if claim['type'] not in EXHIBITS | {'equation'}
                and (slot in {'results', main_slot} or claim['type'] == 'estimate')]
    for verdict in verdicts:
        words = slop.content_words(wording(verdict), language)
        for key, result in findings:
            if slop.content_overlap(words, result) >= 0.45:
                raise ValueError(
                    f"{verdict['id']}: publication verdict restates result {key}. Revise claim {verdict['id']}.text "
                    f"to a publication judgment distinct from result {key}, with content overlap below 0.45."
                )


def writer_prompt(record, ordered):
    genre, language = record['genre'], record['language']
    config = configuration()
    name = config['genres'][genre] + config['exemplar_suffix'][record['research_type']] + '-' + language
    if (genre, record['research_type'], language) == ('reading_notes', 'empirical', 'ja'):
        name = 'reading-exemplar-empirical-ja'
    suffix = '.md' if genre == 'reading_notes' else '.tex'
    exemplar = genres.asset('skills/econ-writing/references/models/' + name + suffix,
                            'MODEL_' + name.upper().replace('-', '_') + suffix)
    style = name + suffix + '\n' + text_file(exemplar)
    if (genre, record['research_type'], language) == ('reading_deck', 'empirical', 'ja'):
        outline = genres.asset('skills/econ-writing/references/models/reading-ja.md', 'MODEL_READING_JA.md')
        style += '\n\nSLIDE PROSE EXEMPLAR\nreading-ja.md\n' + text_file(outline)
    slots = defaultdict(list)
    for slot, claim in ordered:
        slots[slot].append(claim)
    packet = {**record, 'slots': slots}
    list_instruction = (
        'For a slot with list rendering, write the first prose claim as the lead sentence '
        'and give each following claim its own marked sentence in the same grammatical form. '
        'The renderer formats the bullets. Use prose for claims that follow by cause, consequence or sequence. '
    )
    language_instruction = (
        'Use Japanese in だ・である style with fullwidth sentence punctuation. Use したがって, そのため, '
        'その結果, すなわち or 次に where a consequence, cause, restatement or sequence holds. '
        'Use clauses with verbs for noun lists. '
        'Keep 〜に使える when a claim states a feasible use.'
        if language == 'ja' else 'Write in English and state the relation between consecutive claims.'
    )
    if framework_record(record):
        status = record.get('publication_status')
        questions = [f"{slot['id']}: {(slot.get('prompt_status') if status and slot.get('prompt_status') else slot['prompt'])[language]}"
                     for group in framework_layout(record)['groups'] for slot in group['slots']]
        verdict_instruction = (
            'Give each verdict subtype its own sentence in gap, design, consequence, status order. '
            'The gap names the prior study with its year and the question it left open. The design says why this '
            'paper’s variation and data, or its model, method and proofs, answer that question, as the slot asks. The consequence states what economists or '
            'policy makers can now conclude, in words free of any estimate. The status names the venue and gives '
            'the reason for the publication status. '
            if status else
            'Give each verdict subtype its own sentence in novelty, variation, design order. '
            'Explain what became learnable, what variation the literature lacked, or how the design settled the question. ')
        stage_instruction = (
            'TWO STAGES. The record fixes the content: its claims, their sources, numbers and exhibits. '
            'Use the adopted display-unit order. A claim’s text states content and its wording is open: '
            'write each sentence afresh in the composition of native Japanese, from the content alone. '
            'Write what the authors did and observed (the data, the sample, the estimation and each estimate) '
            'in the past form, as in 集計した and 上がった. Write definitions, models, mechanisms, what an exhibit shows '
            'and policy implications in the present form. Call the paper itself 本稿 or 本論文, name the authors '
            'with 著者は where attribution matters, and let context supply the subject of later sentences. '
            'Make the object the topic or use the passive (…が比べられる, …が推定される) where that fits the meaning. '
            'Open a sentence with a connective (したがって, そのため, ここで, 例えば, すなわち, ところが, これに対して, まず, 次に) '
            'where adjacent propositions stand in that relation. '
            'State definitions, classifications and states of affairs with である. '
            'For following a record, choose 調べる, 確かめる or 把握できる. '
            if status and language == 'ja' else '')
        return (
            stage_instruction +
            'Write Japanese or English explanatory prose for the research questions below. '
            'Write each sentence with its subject and predicate; context can supply the subject. Explain why the observations support '
            'the economic relation. A sentence can combine compatible consecutive claims in a display unit. '
            'State effects directly and preserve the authors’ interpretation when the record attributes it to them. '
            'Give each tagged economics or policy claim its own sentence. '
            'Put <!-- c:ID1,ID2 --> after the sentence on the same line, using each prose claim ID once '
            'in display order. Keep at most two numbers per sentence or item and three per paragraph in sections 3 and 4. '
            'Use the record’s tables '
            'for the other quantities. Keep the cited facts, units, signs and inline notation. '
            + verdict_instruction +
            'Copy identification, reasons, critical verdicts and display equations exactly with their own '
            'markers. Tables, figures and symbol rows are rendered from the record. '
            'Return only marked sentences and equations. Use the corresponding exemplar sections for style. '
            + display_prompt(record, ordered) + list_instruction
            + language_instruction + '\n\nFRAMEWORK\n' + '\n'.join(questions)
            + '\n\nCLAIM RECORD\n' + json.dumps(packet, ensure_ascii=False, indent=2)
            + '\n\nSTYLE EXEMPLAR\n' + style)
    return (
        'Write the reading from the claim record below. Write complete plain-text sentences within each display unit. '
        'Append a space and <!-- c:ID --> or <!-- c:ID1,ID2 --> to each sentence on the same line. '
        'Emit each equation as its exact LaTeX display including delimiters and place the marker after the '
        'closing delimiter. Copy definitions, identification claims and verdicts with an overturns field verbatim. '
        'Keep the claim’s economic names, scope, '
        'direction, relationships and every numeric occurrence. Retain the direct claim even where the example '
        'uses a qualification or attribution. Treat the exemplar only as a sample of style. '
        'Use the supplied economic propositions to compose the passage, rather than filling independent prose fields. '
        'Return only the marked sentences and equations. ' + display_prompt(record, ordered) + list_instruction + language_instruction + '\n\n'
        'CLAIM RECORD\n' + json.dumps(packet, ensure_ascii=False, indent=2)
        + '\n\nSTYLE EXEMPLAR\n' + style)


def render(record, genre, language, command=None):
    ordered = validate(record)
    if (genre, language) != (record['genre'], record['language']):
        raise ValueError(
            'Requested genre and language must agree with the record. Pass render RECORD GENRE LANGUAGE '
            'using the genre and language values from RECORD.'
        )
    if command is None:
        command = configuration()['writer_command']
        if override := os.environ.get('ERS_CLAIM_WRITER'):
            command = shlex.split(override)
    # Keep the source document and project out of the writer's working directory and prompt.
    with TemporaryDirectory(prefix='ers-reading-writer-') as cwd:
        result = subprocess.run(command, cwd=cwd, input=writer_prompt(record, ordered), text=True,
                                stdout=subprocess.PIPE, check=False)
    if result.returncode:
        raise ValueError(
            f"Writer exited {result.returncode}. The ERS_CLAIM_WRITER command exited {result.returncode}. Set "
            'ERS_CLAIM_WRITER to a command that accepts the record prompt on stdin, writes the marked draft '
            'to stdout and exits 0; rerun python harness/claim_record.py render RECORD GENRE LANGUAGE.'
        )
    if not result.stdout.strip():
        raise ValueError(
            'Writer produced an empty draft. The ERS_CLAIM_WRITER command returned an empty draft. Use a '
            'writer that reads the record prompt on stdin and emits nonempty marked sentences on stdout; '
            'rerun python harness/claim_record.py render RECORD GENRE LANGUAGE.'
        )
    return result.stdout.rstrip() + '\n'


def render_sections(record, ordered, accepted, output_format):
    genre, research_type, language = (record[key] for key in ('genre', 'research_type', 'language'))
    groups = genres.genre_entry(genre, research_type)['reading_groups']
    separator = '' if language == 'ja' else ' '
    marker = json.dumps({'genre': genre, 'format': output_format})
    bibliography = bibliography_line(record)
    sections = defaultdict(list)
    for index, rows in reading_display_units(record, ordered):
        slot = rows[0][0]
        texts = []
        for _, claim in rows:
            if claim['id'] in accepted:
                text = accepted[claim['id']]
                if claim['type'] == 'reason':
                    source = claim['source']
                    cite = f'（{source}）' if language == 'ja' else f' ({source})'
                    text = text[:-1] + cite + text[-1]
                texts.append((claim['type'], text))
        if not texts:
            continue
        if slot in record.get('slot_rendering', {}) and len(texts) == len(rows):
            # An equation, when recorded, remains outside the parallel prose list.
            prose = [text for kind, text in texts if kind not in NON_PROSE]
            block = ('list', prose[0], prose[1:])
            before, after = [], []
            seen = False
            for kind, text in texts:
                if kind in NON_PROSE:
                    (after if seen else before).append(('display_math', text) if kind == 'equation' else ('prose', text))
                else:
                    seen = True
            sections[index].append((rows, [*before, block, *after]))
        else:
            # Keep equations intact, even when a display unit also includes definitions.
            blocks, prose = [], []
            for kind, text in texts:
                if kind == 'equation':
                    if prose:
                        blocks.append(('prose', separator.join(prose)))
                        prose = []
                    blocks.append(('display_math', text))
                else:
                    prose.append(text)
            if prose:
                blocks.append(('prose', separator.join(prose)))
            sections[index].append((rows, blocks))
    if output_format == 'markdown':
        body = ['# ' + record['title'], bibliography]
        for index, units in sections.items():
            body.append('## ' + groups[index]['names'][language])
            body.extend('\n\n'.join(markdown_block(*block) for block in blocks) for _, blocks in units)
        return '<!-- ers-reading ' + marker + ' -->\n' + '\n\n'.join(body) + '\n'
    if output_format == 'beamer':
        template = text_file(genres.asset('tex/slides/main.tex'))
        template = reading_tex_title(template, record['title'], bibliography)
        frames = []
        for index, units in sections.items():
            for rows, blocks in units:
                title = genres.tex_text(reading_unit_title(record, rows, groups[index]['names'][language]))
                body = '\n\n'.join(block[1] if block[0] == 'display_math' else tex_block(*block) for block in blocks)
                frames.append('\\begin{frame}{' + title + '}\n' + body + '\n\\end{frame}')
        return '% ers-reading ' + marker + '\n' + genres.region(template, 'BODY', '\n\n'.join(frames))
    template = text_file(genres.asset('tex/slides/quarto_template.qmd', 'slides_quarto_template.qmd'))
    header = template.split('\n---\n', 1)[0]
    header = re.sub(r'(?m)^title: .*$', lambda _: 'title: ' + json.dumps(record['title'], ensure_ascii=False), header)
    header = re.sub(r'(?m)^(?:lang|subtitle|author|institute|date): .*\n?', '', header).rstrip() + '\nlang: ' + language
    header += '\nsubtitle: ' + json.dumps(bibliography, ensure_ascii=False) + '\n---\n'
    slides = ['## ' + reading_unit_title(record, rows, groups[index]['names'][language]) + '\n\n'
              + '\n\n'.join(markdown_block(*block) for block in blocks)
              for index, units in sections.items() for rows, blocks in units]
    return header + '\n<!-- ers-reading ' + marker + ' -->\n\n' + '\n\n'.join(slides) + '\n'


def draft_claims(text):
    """Keep display equations whole while checking every prose sentence."""
    start = 0
    for match in DISPLAY.finditer(text):
        yield from prose_claims(text[start:match.start()])
        yield match[0], True
        start = match.end()
    yield from prose_claims(text[start:])


def prose_claims(text):
    masked = INLINE.sub(lambda match: 'm' * len(match[0]), text)
    for left, right, _, complete in slop.sentence_spans(masked):
        yield text[left:right].strip(), complete


def markdown_table(columns, rows):
    return '\n'.join(['| ' + ' | '.join(columns) + ' |', '| ' + ' | '.join(['---'] * len(columns)) + ' |']
                     + ['| ' + ' | '.join(row) + ' |' for row in rows])


def framework_unit_blocks(record, layout, rows, accepted):
    language = record['language']
    names = empirical_layout()['tables'] | layout['tables']
    blocks, paragraph = [], []
    listed = rows[0][0] in record.get('slot_rendering', {})

    def flush():
        if paragraph:
            if (listed and len(paragraph) == sum(claim['type'] not in NON_PROSE for _, claim in rows)):
                lead, *items = [f'{text} <!-- c:{key} -->' for key, text in paragraph]
                blocks.append(('list', lead, items))
            else:
                blocks.append(('prose', ('' if language == 'ja' else ' ').join(text for _, text in paragraph)))
            paragraph.clear()

    for slot, claim in rows:
        kind, key, source = (claim[field] for field in ('type', 'id', 'source'))
        if kind in EXHIBITS or kind == 'equation':
            flush()
        if kind == 'table':
            columns = names[slot][language].copy()
            if log_unit := claim.get('log_unit'):
                for index in layout['result_measurements']:
                    columns[index] += f' ({log_unit})'
            blocks.append((kind, f'{claim["text"]}（{source}）', columns, claim['rows']))
        elif kind == 'figure':
            figure = claim['figure']
            blocks.append((kind, f'{source}　{claim["text"]}', figure['file'],
                           ('' if language == 'ja' else ' ').join(figure['explanation'])))
        elif key in accepted:
            text = accepted[key]
            if kind == 'equation':
                blocks.append((kind, text, names['symbols'][language], claim['symbols']))
            else:
                if kind == 'reason':
                    cite = f'（{source}）' if language == 'ja' else f' ({source})'
                    text = text[:-1] + cite + text[-1]
                paragraph.append((key, text))
    flush()
    return blocks


def markdown_block(kind, text, *fields):
    if kind == 'list':
        return unmark(text) + '\n\n' + '\n'.join('- ' + unmark(item) for item in fields[0])
    if kind == 'figure':
        file, explanation = fields
        return f'![{text}]({file})\n\n**{text}**\n\n{explanation}'
    if kind in {'table', 'equation'}:
        caption = f'**{text}**' if kind == 'table' else text
        return caption + '\n\n' + markdown_table(*fields)
    return text


def unmark(text):
    return MULTI_MARKER.sub('', text).rstrip()


def tex_block(kind, text, *fields):
    def inline(value):
        parts, start = [], 0
        for match in INLINE.finditer(value):
            parts.extend((genres.tex_text(value[start:match.start()]), match[0]))
            start = match.end()
        return ''.join(parts) + genres.tex_text(value[start:])

    if kind == 'list':
        items = '\n'.join(r'\item ' + inline(unmark(item)) for item in fields[0])
        return inline(unmark(text)) + '\n\n\\begin{itemize}\n' + items + '\n\\end{itemize}'
    if kind == 'figure':
        file, explanation = fields
        return (r'\includegraphics[width=\linewidth,height=.48\textheight,keepaspectratio]{' + file + '}\n\n'
                + inline(text) + '\n\n' + inline(explanation))
    if kind in {'table', 'equation'}:
        columns, rows = fields
        lines = [' & '.join(map(inline, row)) + r' \\' for row in (columns, *rows)]
        # Fixed-width cells wrap long definitions and keep the exhibit inside the frame.
        width = f'{.9 / len(columns):.3f}'
        table = (r'{\fontsize{17}{21}\selectfont\begin{tabular}{'
                 + (r'p{' + width + r'\linewidth}') * len(columns) + '}\n'
                 + lines[0] + '\n\\hline\n' + '\n'.join(lines[1:]) + '\n\\end{tabular}}')
        return (text if kind == 'equation' else inline(text)) + '\n\n' + table
    return inline(text)


def reading_tex_title(template, title, bibliography):
    fields = [r'\title{' + genres.tex_text(title) + '}', r'\subtitle{' + genres.tex_text(bibliography) + '}',
              r'\date{}']
    return genres.region(template, 'TITLE', '\n'.join(fields))


def render_framework(record, ordered, accepted, output_format):
    layout, language = framework_layout(record), record['language']
    marker = json.dumps({'genre': record['genre'], 'format': output_format})
    comment = '<!-- ers-reading ' + marker + ' -->'
    bibliography = bibliography_line(record)
    blocks = [comment, '# ' + record['title'], bibliography]
    slides = []
    grouped = defaultdict(list)
    for index, rows in reading_display_units(record, ordered):
        grouped[index].append(rows)
    for index, group in enumerate(layout['groups']):
        heading = f'{index + 1}. {group_name(record, group, language)}'
        blocks.append('## ' + heading)
        labels = {spec['id']: spec.get('label', {}).get(language) for spec in group['slots']}
        last_label = None
        for rows in grouped[index]:
            slots = {slot for slot, _ in rows}
            label = labels[rows[0][0]] if len(slots) == 1 else None
            if label and label != last_label:
                blocks.append('### ' + label)
            last_label = label
            slide_title = reading_unit_title(record, rows, label or heading)
            for block in framework_unit_blocks(record, layout, rows, accepted):
                if output_format == 'markdown':
                    blocks.append(markdown_block(*block))
                elif block[0] == 'table':
                    kind, caption, columns, rows = block
                    rows_per_frame = 4 if len(columns) >= 5 else 7
                    for start in range(0, len(rows), rows_per_frame):
                        slides.append((slide_title, None, (kind, caption, columns, rows[start:start + rows_per_frame])))
                else:
                    slides.append((slide_title, None, block))
    if output_format == 'markdown':
        return '\n\n'.join(blocks) + '\n'
    if output_format == 'quarto':
        yaml = ('---\ntitle: ' + json.dumps(record['title'], ensure_ascii=False)
                + '\nsubtitle: ' + json.dumps(bibliography, ensure_ascii=False)
                + '\nlang: ' + language + '\nformat: beamer\n---\n')
        frames = ['## ' + (label or heading) + '\n\n' + markdown_block(*block)
                  for heading, label, block in slides]
        return yaml + comment + '\n\n' + '\n\n'.join(frames) + '\n'
    template = text_file(genres.asset('tex/slides/main.tex'))
    template = reading_tex_title(template, record['title'], bibliography)
    frames = ['\\begin{frame}{' + genres.tex_text(label or heading) + '}\n' + tex_block(*block) + '\n\\end{frame}'
              for heading, label, block in slides]
    return '% ers-reading ' + marker + '\n' + genres.region(template, 'BODY', '\n\n'.join(frames))


# Keep rejection codes stable for callers; attach the repair guidance to the report.
DRAFT_ERROR_REASONS = {
    'equation_mismatch': (
        'Copy the RECORD equation claim text exactly including LaTeX delimiters into DRAFT, followed by a '
        'marker containing that claim ID alone.'
    ),
    'invalid_sentence': (
        'Write one complete plain-text sentence for the DRAFT marker, with an explicit subject and '
        'predicate when required by the framework.'
    ),
    'combined_topics': (
        'Mark each topic-bearing claim in DRAFT separately, one claim ID per sentence.'
    ),
    'combined_verdicts': (
        'Mark each verdict claim in DRAFT separately, one claim ID per sentence.'
    ),
    'exact_claim_mismatch': (
        'Copy the referenced definition, identification, reason or overturns claim text exactly from '
        'RECORD into DRAFT and mark it with its ID alone.'
    ),
    'attribution_mismatch': (
        'Restore the recorded author attribution in the marked DRAFT sentence from the corresponding '
        'RECORD claim text.'
    ),
    'too_many_numbers': (
        'In the marked DRAFT sentence, use at most two prose numeric occurrences; preserve other recorded '
        'numbers in the registered table where applicable.'
    ),
    'number_mismatch': (
        'Use only recorded numeric occurrences in the DRAFT sentence, preserving signs and units; for the '
        'non-framework schema reproduce every occurrence in the marked claims.'
    ),
    'unplaced_number': (
        'Place each recorded numeric occurrence from the marked RECORD claims in the DRAFT sentence or '
        'its registered table.'
    ),
    'low_overlap': (
        'Revise the marked DRAFT sentence to retain the corresponding RECORD claim content words; meet '
        'the registered overlap threshold and retain the distinctive content of each combined claim.'
    ),
    'notation_mismatch': (
        'Copy each inline LaTeX expression from the corresponding RECORD claims into the DRAFT sentence '
        'in its original order.'
    ),
    'unit_mismatch': (
        'Use only measurement units recorded in the referenced RECORD claim text in the marked DRAFT '
        'sentence.'
    ),
    'unsupported_critique': (
        'In DRAFT, cite a verdict claim with an overturns field naming an existing main claim when '
        'expressing a critique.'
    ),
    'untraced_sentence': (
        'In DRAFT, append a same-line <!-- c:ID --> or <!-- c:ID1,ID2 --> marker to this sentence; use an '
        'ID recorded in RECORD.'
    ),
    'unknown_marker': (
        'In DRAFT, replace the unknown marker IDs with existing claim IDs from RECORD.slots.'
    ),
    'duplicate_marker': (
        'Use each RECORD claim ID once in DRAFT markers, without repeating an ID within a marker or '
        'across markers.'
    ),
    'out_of_order': (
        'In DRAFT, order marker IDs as in the RECORD display projection; multi-ID markers must reference '
        'consecutive claims.'
    ),
    'cross_display_unit_marker': (
        'In DRAFT, mark each sentence with claim IDs from a single RECORD display unit.'
    ),
    'combined_list_claims': (
        'In DRAFT, give each claim in a slot_rendering list its own marked sentence.'
    ),
    'combined_questions_or_verdicts': (
        'Mark question and verdict claims in DRAFT separately, one ID per sentence.'
    ),
}


def framework_sentence_error(keys, text, complete, claims, language, table_numbers):
    rows = [claims[key][1] for key in keys]
    if any(row['type'] == 'equation' for row in rows):
        return None if len(rows) == 1 and text == rows[0]['text'] else 'equation_mismatch'
    if not complete or not claim_sentence(text, language):
        return 'invalid_sentence'
    if len(rows) > 1 and any('topic' in row for row in rows):
        return 'combined_topics'
    if len(rows) > 1 and any(row['type'] == 'verdict' for row in rows):
        return 'combined_verdicts'
    if any(row['type'] in {'identification', 'reason', 'definition'} or 'overturns' in row for row in rows):
        if len(rows) != 1 or text != rows[0]['text']:
            return 'exact_claim_mismatch'
    if not attribution_preserved(rows, text):
        return 'attribution_mismatch'
    counts = Counter(numbers(text))
    if len(prose_numbers(text)) > 2:
        return 'too_many_numbers'
    recorded = Counter(number for row in rows for number in row['numbers'])
    if counts - recorded:
        return 'number_mismatch'
    if (recorded - counts).keys() - table_numbers:
        return 'unplaced_number'
    words = slop.content_words(text, language)
    recorded_words = [slop.content_words(row['text'], language) for row in rows]
    cited = set().union(*recorded_words)
    if slop.content_overlap(words, cited) < empirical_layout()['overlap']:
        return 'low_overlap'
    if len(rows) > 1:
        for index, recorded in enumerate(recorded_words):
            distinctive = recorded - set().union(*(other for i, other in enumerate(recorded_words) if i != index))
            # The FR1 Japanese combined-results fixture retains 3/11 words in its
            # compressed estimate clause. Keep that compression while rejecting
            # a marker whose entire distinct content is missing from the sentence.
            if ((recorded and len(words & recorded) / len(recorded) < .25)
                    or (distinctive and not words & distinctive)):
                return 'low_overlap'
    if INLINE.findall(text) != [formula for row in rows for formula in INLINE.findall(row['text'])]:
        return 'notation_mismatch'
    if units_in(text) - set().union(*(units_in(row['text']) for row in rows)):
        return 'unit_mismatch'
    if claims[keys[0]][0] == 'publication_verdict' and CRITICAL_VERDICT.search(text) and 'overturns' not in rows[0]:
        return 'unsupported_critique'
    return None


def attribution_preserved(rows, text):
    attribution = framework_pattern('results_interpretation')
    return not any(attribution.search(row['text']) for row in rows) or attribution.search(text) is not None


def check_framework(record, ordered, draft, output_format):
    formats = genres.genre_entry(record['genre'], record['research_type'])['formats']
    output_format = output_format or formats[0]
    if output_format not in formats:
        raise ValueError(
            f"Choose a format from {', '.join(formats)}. Set --format to one of {', '.join(formats)}; for "
            'render --output use a matching .md, .tex or .qmd extension.'
        )
    language = record['language']
    policy = slop.delivery_policy()
    layout = framework_layout(record)
    main_slots = {spec['id'] for group in layout['groups'][2:4] for spec in group['slots']}
    empirical = record['research_type'] == 'empirical'
    allowed = main_exhibits(record['slots']['results']) if empirical else set()
    projection, unit_ids = display_projection(record, ordered)
    claims = {claim['id']: (slot, claim) for slot, claim in projection if claim['type'] not in EXHIBITS}
    table_numbers = {number for _, claim in ordered if claim['type'] == 'table'
                     for row in claim['rows'] for cell in row for number in numbers(cell)}
    positions = {claim['id']: index for index, (_, claim) in enumerate(projection)}
    accepted, rejected, used, covered = {}, [], set(), set()
    start, position = 0, -1
    for marker in MULTI_MARKER.finditer(draft):
        sentences = list(draft_claims(draft[start:marker.start()]))
        start = marker.end()
        rejected.extend({'code': 'untraced_sentence', 'text': text,
                         'reason': DRAFT_ERROR_REASONS['untraced_sentence']} for text, _ in sentences[:-1])
        text, complete = sentences[-1] if sentences else ('', False)
        keys = [key.strip() for key in marker[1].split(',')]
        error = None
        if any(key not in claims for key in keys):
            error = 'unknown_marker'
        elif len(keys) != len(set(keys)) or used.intersection(keys):
            error = 'duplicate_marker'
        elif (positions[keys[0]] <= position or
              any(positions[key] != positions[keys[0]] + index for index, key in enumerate(keys))):
            error = 'out_of_order'
        elif len({unit_ids[key] for key in keys}) != 1:
            error = 'cross_display_unit_marker'
        elif len(keys) > 1 and any(claims[key][0] in record.get('slot_rendering', {}) for key in keys):
            error = 'combined_list_claims'
        else:
            error = framework_sentence_error(keys, text, complete, claims, language, table_numbers)
            if error is None and claims[keys[0]][1]['type'] != 'equation':
                try:
                    for key in keys:
                        slot, claim = claims[key]
                        if slot in main_slots:
                            check_reading_section(','.join(keys), text)
                        if empirical and slot == 'results':
                            check_main_exhibits(','.join(keys), allowed, text)
                        check_framework_text(','.join(keys), slot, claim['type'], text, language, policy,
                                             empirical=empirical)
                        if record.get('publication_status'):
                            check_tense(','.join(keys), claim['type'], text, language)
                except ValueError as exc:
                    rejected.append({'code': 'claim_content', 'id': ','.join(keys), 'text': text, 'reason': str(exc)})
                    used.update(keys)
                    continue
        used.update(keys)
        if error:
            rejected.append({'code': error, 'id': ','.join(keys), 'text': text,
                             'reason': DRAFT_ERROR_REASONS[error]})
        else:
            accepted[keys[0]] = text
            covered.update(keys)
            position = positions[keys[-1]]
    rejected.extend({'code': 'untraced_sentence', 'text': text,
                     'reason': DRAFT_ERROR_REASONS['untraced_sentence']} for text, _ in draft_claims(draft[start:]))
    try:
        check_verdict(ordered, language, framework_layout(record)['main_slot'], accepted,
                      status=record.get('publication_status'), record=record)
        check_restatements(((key, text) for key, text in accepted.items()
                            if claims[key][1]['type'] != 'equation'), language)
    except ValueError as exc:
        rejected.append({'code': 'restatement', 'text': str(exc)})
    trace = [{'id': claim['id'], 'slot': slot, 'source': claim['source']} for slot, claim in ordered
             if claim['id'] in covered or claim['type'] in EXHIBITS]
    markdown = render_framework(record, ordered, accepted, 'markdown')
    flags = prose_flags(markdown, language, policy) + prose_number_problems(markdown)
    body = markdown if output_format == 'markdown' else render_framework(record, ordered, accepted, output_format)
    missing = [key for key in claims if key not in covered]
    return body, {'pass': not (rejected or missing or flags), 'trace': trace,
                  'removed': rejected, 'missing': missing, 'flags': flags}


def prose_flags(prose, language, policy):
    prose = MULTI_MARKER.sub('', prose)
    flags = slop.prose_problems(prose, policy)
    if language == 'ja':
        flags.extend(slop.ja_rhythm(prose))
        flags.extend(slop.read_calques(prose, include_lists=True, include_bullets=False))
    return flags


def delivery_mark_problems(body):
    if not body.startswith('<!-- ers-reading '):
        return []
    return [dict(slop.row('reading-claim-mark', slop.line_number(body, match.start()), match[0]),
                 advice=DELIVERY_MARK_ADVICE)
            for match in re.finditer(r'<!--[ \t]*c:[^\n]*?(?:-->|$)', body, re.M)]


def final_prose_problems(body, path):
    flags = delivery_mark_problems(body)
    body = re.sub(r'(?:% )?<!--[ \t]*c:[^\n]*?-->', '', body)
    policy = slop.delivery_policy()
    flags.extend(slop.prose_problems(body, policy))
    flags.extend(slop.delivery_rhythm(body, path))
    flags.extend(prose_number_problems(body))
    for hit in slop.inspect_source(Path(path), body, policy):
        if hit['action'] == 'review':
            start, end = hit['start'], hit['end']
            flags.append(slop.row(hit['rule_id'], slop.line_number(body, start), body[start:end]))
    return flags


def reading_receipt_path(output):
    data = (os.environ.get('PLUGIN_DATA') or os.environ.get('CLAUDE_PLUGIN_DATA')
            or Path.home() / '.local' / 'state' / 'econ-harness')
    key = hashlib.sha256(os.fsencode(Path(output).resolve())).hexdigest()
    return Path(data) / 'reading-checks' / (key + '.json')


def last_reading_receipt(output):
    try:
        return read(reading_receipt_path(output))
    except (OSError, ValueError):
        return None


def record_reading(output, body):
    output = Path(output).resolve()
    actual = hashlib.sha256(output.read_bytes()).hexdigest()
    if actual != hashlib.sha256(body.encode('utf-8')).hexdigest():
        raise ValueError(
            f"{output}: reading changed before its receipt was saved. The reading output {output} changed "
            'before receipt creation. Restore the checked body exactly and rerun python '
            'harness/claim_record.py check RECORD DRAFT --output OUTPUT without further edits.'
        )
    receipt = {'id': uuid4().hex, 'path': str(output), 'sha256': actual}
    path = reading_receipt_path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_text(json.dumps(receipt) + '\n', encoding='utf-8')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return receipt


def prose_numbers(text):
    text = unicodedata.normalize('NFKC', INLINE.sub(' ', text))
    text = framework_pattern('prose_number_exclusions').sub(' ', text)
    return numbers(text) + framework_pattern('prose_kanji_number').findall(text)


def prose_number_problems(body):
    visible = re.sub(r'<!--.*?-->', '', DISPLAY.sub('', body), flags=re.S)
    precision_ids = empirical_layout()['checks']['prose_precision_rules']
    precision = [framework_pattern('prose_precision')]
    precision.extend(re.compile(rule['pattern'], re.I) for rule in slop.dictionary()['rules']
                     if rule['id'] in precision_ids)
    section = None
    flags = []
    for paragraph in re.split(r'\n[ \t]*\n', visible):
        lines, units = [], []
        for line in paragraph.splitlines():
            if match := re.match(r'^## (\d+)\.\s', line):
                section = int(match[1])
            elif line.startswith('## '):
                section = None
            elif (not line.lstrip().startswith(('#', '|', '!['))
                  and not re.fullmatch(r'\*\*[^*。．!?！？]+\*\*', line.strip())):
                if bullet := slop.BULLET.match(line):
                    units.append(' '.join(lines).strip())
                    lines = [bullet[2]]
                else:
                    lines.append(line)
        if section in (3, 4):
            for prose in filter(None, [*units, ' '.join(lines).strip()]):
                if len(prose_numbers(prose)) > 3:
                    flags.append({'rule': 'reading-paragraph-numbers', 'text': prose,
                                  'reason': ('In the indicated section 3 or 4 prose paragraph, keep at most three '
                                             'prose numeric occurrences; present other estimates in the '
                                             'corresponding recorded exhibit.')})
                for text, _ in prose_claims(prose):
                    if len(prose_numbers(text)) > 2:
                        flags.append({'rule': 'reading-sentence-numbers', 'text': text,
                                      'reason': ('In the indicated section 3 or 4 prose sentence, keep at most two '
                                                 'prose numeric occurrences; place additional recorded numbers '
                                                 'in the appropriate table or separate sentence.')})
                    if any(pattern.search(text) for pattern in precision):
                        flags.append({'rule': 'reading-prose-precision', 'text': text})
    return flags


def check(record, draft, output_format=None):
    ordered = validate(record)
    if framework_record(record):
        return check_framework(record, ordered, draft, output_format)
    genre, research_type, language = (record[key] for key in ('genre', 'research_type', 'language'))
    formats = genres.genre_entry(genre, research_type)['formats']
    output_format = output_format or formats[0]
    if output_format not in formats:
        raise ValueError(
            f"Choose a format from {', '.join(formats)}. Set --format to one of {', '.join(formats)}; for "
            'render --output use a matching .md, .tex or .qmd extension.'
        )
    projection, unit_ids = display_projection(record, ordered)
    claims = {claim['id']: (slot, claim) for slot, claim in projection}
    positions = {key: index for index, key in enumerate(claims)}
    accepted, rejected, used, covered = {}, [], set(), set()
    policy = slop.delivery_policy()
    start, position = 0, -1
    for marker in MULTI_MARKER.finditer(draft):
        sentences = list(draft_claims(draft[start:marker.start()]))
        start = marker.end()
        rejected.extend({'code': 'untraced_sentence', 'text': text,
                         'reason': DRAFT_ERROR_REASONS['untraced_sentence']} for text, _ in sentences[:-1])
        text, complete = sentences[-1] if sentences else ('', False)
        keys = [key.strip() for key in marker[1].split(',')]
        error = None
        if any(key not in claims for key in keys):
            error = 'unknown_marker'
        elif len(keys) != len(set(keys)) or used.intersection(keys):
            error = 'duplicate_marker'
        elif (positions[keys[0]] <= position or
              any(positions[key] != positions[keys[0]] + index for index, key in enumerate(keys))):
            error = 'out_of_order'
        elif len({unit_ids[key] for key in keys}) != 1:
            error = 'cross_display_unit_marker'
        elif len(keys) > 1 and any(claims[key][0] in record.get('slot_rendering', {}) for key in keys):
            error = 'combined_list_claims'
        else:
            rows = [claims[key][1] for key in keys]
            if any(claim['type'] == 'equation' for claim in rows):
                if len(rows) != 1 or text != rows[0]['text']:
                    error = 'equation_mismatch'
            elif not complete or not plain(text):
                error = 'invalid_sentence'
            elif any(claim['type'] in {'definition', 'identification', 'reason'} or 'overturns' in claim for claim in rows) and (
                    len(rows) != 1 or text != rows[0]['text']):
                error = 'exact_claim_mismatch'
            elif len(rows) > 1 and any(claim['type'] in {'question', 'verdict'} for claim in rows):
                error = 'combined_questions_or_verdicts'
            elif Counter(numbers(text)) != Counter(number for claim in rows for number in claim['numbers']):
                error = 'number_mismatch'
            elif not attribution_preserved(rows, text):
                error = 'attribution_mismatch'
            else:
                words = slop.content_words(text, language)
                recorded = [slop.content_words(claim['text'], language) for claim in rows]
                cited = set().union(*recorded)
                if (slop.content_overlap(words, cited) < slop.CONTENT_OVERLAP or
                        any(words_for_claim and len(words & words_for_claim) / len(words_for_claim) < slop.CONTENT_OVERLAP
                            for words_for_claim in recorded)):
                    error = 'low_overlap'
            if error is None and rows[0]['type'] != 'equation':
                try:
                    if INLINE.findall(text) != [formula for claim in rows for formula in INLINE.findall(claim['text'])]:
                        raise ValueError('Preserve the recorded inline notation')
                    for key in keys:
                        slot, claim = claims[key]
                        if slot == 'publication_verdict' and CRITICAL_VERDICT.search(text) and 'overturns' not in claim:
                            raise ValueError(
                                "A critique must identify the main claim it overturns. Set the referenced verdict claim's "
                                'overturns to an existing main claim ID before marking its critique sentence in DRAFT.'
                            )
                        check_content(key, slot, claim['type'], text, policy, empirical=research_type == 'empirical')
                        if slot in record.get('slot_rendering', {}) and len(prose_numbers(text)) > 2:
                            raise ValueError('Use at most two numbers per list item')
                except ValueError as exc:
                    rejected.append({'code': 'claim_content', 'id': ','.join(keys), 'text': text, 'reason': str(exc)})
                    used.update(keys)
                    continue
        used.update(keys)
        if error:
            rejected.append({'code': error, 'id': ','.join(keys), 'text': text,
                             'reason': DRAFT_ERROR_REASONS[error]})
        else:
            accepted[keys[0]] = text
            covered.update(keys)
            position = positions[keys[-1]]
    rejected.extend({'code': 'untraced_sentence', 'text': text,
                     'reason': DRAFT_ERROR_REASONS['untraced_sentence']} for text, _ in draft_claims(draft[start:]))
    try:
        check_restatements(((key, text) for key, text in accepted.items() if claims[key][1]['type'] != 'equation'), language)
    except ValueError as exc:
        rejected.append({'code': 'restatement', 'text': str(exc)})
    body = render_sections(record, ordered, accepted, output_format)
    prose = body if output_format == 'markdown' else render_sections(record, ordered, accepted, 'markdown')
    flags = prose_flags(prose, language, policy)
    trace = [{'id': claim['id'], 'slot': slot, 'source': claim['source']} for slot, claim in ordered if claim['id'] in covered]
    missing = [key for key in claims if key not in covered]
    return body, {'pass': not (rejected or missing or flags), 'trace': trace,
                  'removed': rejected, 'missing': missing, 'flags': flags}


# Revision candidates are a projection of aligned R3 sentences and W2 intent,
# not a second adopted-claim ledger. Lexical matches have bounded confidence.
REVISION_MARKERS = {
    'evidence_kind': {
        'observation': r'観測|記述統計|\bobserv(?:ed|ation)\b|descriptive statistics',
        'association': r'相関|関連(?:する|がある)|\bcorrelat\w+|\bassociation\b',
        'causal': r'因果|引き起こ|原因(?:で|は)|\bcaus(?:es?|ed|al)\b|causal effect',
        'prediction': r'理論(?:上|は)?予測|予想|\bpredict\w*|\bforecast\w*',
        'conditional': r'条件付き|仮定の下|\bconditional\b|under (?:the )?assumption',
        'proposal': r'提案|勧告|推奨|\bpropos\w*|\brecommend\w*',
    },
    'certainty': {
        'tentative': r'可能性|かもしれ|示唆|と考え(?:る|られる)|\b(?:may|might|suggest\w*|possibly|likely)\b',
        'certain': r'確実|断定|必ず|\b(?:certainly|definitely|demonstrates?|establishes?)\b',
    },
    'status': {
        'pending': r'未(?:推定|確認|検証|確定|取得|査読|実施)|調査中|検証中|執筆中|未定|保留|暫定|\b(?:pending|unverified|unestimated|preliminary|not yet)\b',
        'planned': r'予定|計画中|実施する予定|\b(?:plan(?:s|ned)? to|scheduled|will conduct)\b',
        'completed': r'(?:推定|確認|検証|取得|査読|実施|完了)(?:済み?|した|しました)|\b(?:estimated|verified|completed|conducted|confirmed)\b',
        'decision': r'決定した|採択した|承認した|\b(?:decided|adopted|approved)\b',
    },
    'emotion': {
        'thanks': r'感謝|ありがとう|\bthank\w*\b',
        'apology': r'謝罪|申し訳|お詫び|\bapologi[sz]\w*\b',
        'concern': r'懸念|心配|\bconcern\w*\b',
        'agreement': r'同意|賛同|\bagree\w*\b',
    },
    'commitment': {
        'promise': r'約束|確約|必ず(?:実施|提出)|\b(?:promise\w*|commit(?:s|ted)? to)\b',
        'future_action': r'(?:実施|提出|追加|分析)します|\bwill (?:run|submit|provide|add|implement)\b',
    },
    'guarantee': {
        'guarantee': r'保証|誓約|必ず(?:収束|識別)|\b(?:guarantee\w*|ensure\w*|always converges)\b',
    },
    'permission': {
        'eligibility': r'申請資格|申請(?:が)?許可|申請できる|借入(?:が)?許可|許可され|\b(?:eligible|permitted|allowed|authorized)\b',
        'ability': r'実行可能|推定可能|借入可能|能力|\b(?:feasible|capable|able to|can estimate)\b',
    },
    'choice': {
        'and': r'および|及び|かつ|\band\b',
        'or': r'または|又は|若しくは|\bor\b',
        'exclusive_or': r'いずれか一方|どちらか一方|\beither\b|exclusive OR',
    },
    'obligation': {
        'required': r'必要条件|必須|義務|しなければなら|\b(?:necessary|required|mandatory|must)\b',
        'sufficient': r'十分条件|\bsufficient\b',
        'optional': r'任意|不要|選択可能|\b(?:optional|voluntary|need not)\b',
    },
    'quantifier': {
        'all': r'すべて|全(?:企業|標本|家計|地域)|全て|\b(?:all|every|each)\b',
        'some': r'一部|一部の|\b(?:some|a subset)\b',
        'average': r'平均(?:的)?|\b(?:average|on average)\b',
        'arbitrary': r'任意の\s*[a-zA-Zｉ]|\bfor any\b',
        'local': r'局所(?:平均処置効果)?|\b(?:LATE|local average treatment effect)\b',
    },
    'scope': {
        'sample': r'標本(?:内|に限)|サンプル内|\b(?:in the sample|sample only)\b',
        'small_firms': r'中小企業|小規模企業|\bsmall firms\b',
        'large_firms': r'大企業|大規模企業|\blarge firms\b',
        'short_term': r'短期|\bshort[- ](?:run|term)\b',
        'long_term': r'長期|\blong[- ](?:run|term)\b',
        'limited': r'に限(?:る|り|定)|のみ|\bonly\b|limited to',
    },
    'condition': {
        'parallel_trends': r'平行トレンド|並行トレンド|parallel trends?',
        'exclusion': r'排除制約|除外制約|exclusion restrictions?',
        'sutva': r'SUTVA|安定単位処置値仮定',
        'external_validity': r'外的妥当性|external validity',
        'exogeneity': r'外生性|外生的|exogeneity|exogenous',
        'common_support': r'共通サポート|common support',
        'interior': r'内点解|interior solutions?',
        'fixed_prices': r'価格(?:を)?一定|価格が一定|fixed prices?|constant prices?',
        'ceteris_paribus': r'他の条件(?:を)?一定|ceteris paribus|all else equal',
        'exception': r'例外(?:あり|を除く|を認め)|\bexcept\b|exception applies',
    },
    'precision': {
        'standard_error': r'標準誤差|standard errors?|\bSE\s*[=:]',
        'confidence_interval': r'信頼区間|confidence intervals?|\bCI\s*[=:]',
        'statistical_significance': r'有意(?:差|水準|で)|統計的有意|statistically significant|p[- ]?value',
    },
    'function': {
        'question': r'[?？]\s*$|か[。．]?$',
        'report': r'と報告|によると|著者(?:は|が).*?(?:示|述)|\b(?:reports?|according to)\b',
        'theoretical_prediction': r'理論.*?予測|モデル.*?予測|theory predicts|model predicts',
        'empirical_result': r'推定(?:結果|値|した)|実証結果|\b(?:we estimate[d]?|estimates show|empirical results?)\b',
        'policy_recommendation': r'勧告|推奨|\brecommend\w*\b',
        'referee_request': r'査読(?:者)?(?:からの)?要請|してください|お願い|\b(?:please|the referee requests?)\b',
        'decision': r'決定した|採択した|承認した|\b(?:decided|adopted|approved)\b',
    },
    'institution_date': {
        'effective': r'施行|発効|takes? effect|effective date',
        'promulgation': r'公布|promulgat\w*',
    },
    'attribution': {
        'author': r'著者(?:は|が)|\b(?:authors?|the study) (?:reports?|finds?|estimates?)',
        'own': r'本稿(?:では|は)|我々(?:は|が)|\bwe (?:report|find|estimate)',
        'quoted': r'によると|と報告|\baccording to\b',
    },
    'observation_time': {
        'observed': r'を観測した|を確認した|\bobserved\b',
        'occurred': r'が発生した|\boccurred\b',
        'hypothesis': r'原因.*?かもしれ|原因仮説|hypothesized cause|possible cause',
    },
}
REVISION_ACTORS = (
    '処置群', '対照群', '短期', '長期', '家計', '企業', '政府', '政策', '委員会', '家計価格', '企業価格', '価格',
    '研究者', '著者', '査読者', '編集者', '共同著者', '研究チーム', '担当者', '先生',
    '私', 'RA', 'PI', '需要', '供給', '効率', '公平', '男女', '女性', '男性',
    'treated firms', 'control firms', 'treated group', 'control group',
    'short run', 'long run', 'households', 'household', 'firms', 'firm',
    'government', 'committee', 'authors', 'reviewer', 'referee', 'editor', 'we', 'I',
)
REVISION_ACTOR_CANONICAL = {
    'households': '家計', 'household': '家計', 'firms': '企業', 'firm': '企業',
    'treated firms': '処置群', 'treated group': '処置群', 'control firms': '対照群',
    'control group': '対照群', 'short run': '短期', 'long run': '長期',
    'government': '政府', 'committee': '委員会', 'authors': '著者',
    'reviewer': '査読者', 'referee': '査読者', 'editor': '編集者',
}
REVISION_PREDICATES = {
    'pass_through': r'転嫁(?:しない|する|した|される|させる)?|pass(?:es|ed)?\s+(?:through\s+)?',
    'increase': r'増え(?:ない|る|た)|増加(?:しない|する|した)|上昇(?:しない|する|した)|\b(?:increas\w*|rise[sn]?|rose)\b',
    'decrease': r'減(?:らない|る|った)|減少(?:しない|する|した)|低下(?:しない|する|した)|\b(?:decreas\w*|fall\w*|fell)\b',
    'reject': r'棄却(?:しない|する|した)|\breject\w*\b',
    'identify': r'識別(?:できない|できる|した|する)|\bidentif\w*\b',
    'change': r'変更(?:しない|する|した|させる)|変え(?:ない|る|た|させる)|\bchang\w*\b',
    'decision': r'決定(?:しない|する|した)|採択(?:しない|する|した)|\b(?:decid\w*|adopt\w*)\b',
    'recommend': r'提案(?:しない|する|した)|勧告(?:しない|する|した)|\b(?:propos\w*|recommend\w*)\b',
    'estimate': r'推定(?:しない|する|した)|\bestimat\w*\b',
    'observe': r'観測(?:しない|する|した)|\bobserv\w*\b',
}
REVISION_DIMENSIONS = {
    'actor': ('actor', 'role_reversal', 'topic_association', 'actor_ambiguous', 'honorific_direction', 'authority', 'recipient_mismatch'),
    'relation': ('relation', 'polarity', 'polarity_migration', 'contrast_reversal', 'evidence_kind', 'certainty', 'function', 'status',
                 'emotion', 'commitment', 'guarantee', 'permission', 'choice', 'obligation'),
    'population_conditions': ('scope', 'quantifier', 'condition', 'condition_scope'),
    'estimand_precision': ('precision', 'quantities', 'estimand'),
    'attribution': ('attribution', 'claim_ids', 'source_refs'),
    'argument_position': ('depends_on', 'argument_link', 'function'),
}
REVISION_STRUCTURED = {
    'actor': 'actor', 'subject': 'actor', 'outcome': 'relation', 'target': 'relation', 'polarity': 'polarity',
    'conditions': 'condition', 'scope': 'scope', 'certainty': 'certainty', 'quantities': 'quantities',
    'function': 'function', 'evidence': 'evidence_kind', 'role': 'function',
    'proposition': 'relation', 'propositions': 'relation', 'estimand': 'estimand',
    'identification': 'condition', 'claim_ids': 'claim_ids', 'source_refs': 'source_refs',
    'depends_on': 'depends_on', 'kind': 'evidence_kind', 'type': 'evidence_kind',
    'status': 'status', 'population': 'scope', 'period': 'scope', 'precision': 'precision',
    'attribution': 'attribution', 'predicate': 'relation',
}


def _revision_matches(text, patterns):
    """Return canonical label plus local span for each observed marker."""
    result = {}
    for label, pattern in patterns.items():
        hits = [{'quote': m[0], 'start': m.start(), 'end': m.end()}
                for m in re.finditer(pattern, text, re.I)]
        if hits:
            result[label] = hits
    return result


def _revision_actor_pattern(aliases):
    names = {*REVISION_ACTORS, *aliases, *REVISION_ACTOR_CANONICAL}
    words = sorted(names, key=lambda s: (-len(s), s))
    return '|'.join((r'(?<![A-Za-z])' + re.escape(w) + r'(?![A-Za-z])'
                     if w.isascii() else re.escape(w)) for w in words) + r'|[A-ZＡ-Ｚ](?:社|省|庁)|[男女]性(?:家計)?'


def revision_propositions(text, aliases=None):
    """Recognize a bounded set of economic topic/role/polarity frames.

    Empty roles are not guessed. The local spans are relative to the R3 unit's
    displayed text; its original coordinates are retained separately.
    """
    aliases = {str(k).casefold(): str(v) for k, v in (aliases or {}).items()}
    actor_pattern = _revision_actor_pattern(aliases)
    def canonical(value):
        key = value.casefold()
        key = aliases.get(key, key).casefold()
        return REVISION_ACTOR_CANONICAL.get(key, key)
    frames, entities = [], set()
    for match in re.finditer(actor_pattern, text, re.I):
        entities.add(canonical(match[0]))
    for clause in re.finditer(r'[^。．！？!?;；、，,\n]+', text):
        body = clause[0]
        actors = list(re.finditer(r'(' + actor_pattern + r')\s*(では|には|から|が|は|を|に|へ)?', body, re.I))
        predicates = sorted((m.start(), name, m) for name, pattern in REVISION_PREDICATES.items()
                            for m in re.finditer(pattern, body, re.I))
        for pos, predicate, match in predicates:
            before, after = body[:pos], body[match.end():]
            negative = ('ない' in match[0] or bool(re.search(r'(?:\b(?:not|never|no longer|cannot|can.t)\b|n.t)\s*(?:\w+\s*){0,2}$', before, re.I)))
            if negative and re.match(r'わけではない|ことはない', after):
                negative = False
            subj = [canonical(x[1]) for x in actors if x[2] in ('が', 'は') and x.start() < pos]
            objs = [canonical(x[1]) for x in actors if x[2] in ('を', 'に', 'へ', 'には') and x.start() < pos]
            topics = [canonical(x[1]) for x in actors if x[2] in ('では', 'は') and
                      canonical(x[1]) in {'処置群', '対照群', '短期', '長期', '女性', '男性'} and x.start() < pos]
            # Constrained English active clause; passive/unknown structure remains unresolved.
            if not subj:
                en = [x for x in actors if x[1].isascii() and x.start() < pos]
                if len(en) == 1 and not re.search(r'\b(?:was|were|is|are)\s+(?:\w+\s+){0,1}$', before, re.I):
                    subj = [canonical(en[0][1])]
                    objs.extend(canonical(x[1]) for x in actors if x.start() >= match.end())
            if not subj and topics:
                subj = list(topics)
            embedded = None
            if 'させる' in match[0] and len(subj) == 1:
                inner = [canonical(x[1]) for x in actors if x[2] == 'に' and x.start() < pos]
                if len(inner) == 1:
                    embedded = inner[0]
                    objs = [x for x in objs if x != embedded]
            frames.append({'topic': sorted(set(topics)), 'actor': subj[0] if len(subj) == 1 else None,
                           'predicate': predicate, 'object': sorted(set(objs)), 'embedded_actor': embedded,
                           'polarity': 'negative' if negative else 'positive',
                           'span': {'start': clause.start()+match.start(), 'end': clause.start()+match.end(), 'quote': match[0]}})
    return {'entities': sorted(entities), 'frames': frames}


def _revision_annotations(annotations):
    if annotations is None:
        return {}, {}
    if 'history' in annotations:
        import sentence_annotation
        sentence_annotation.validate_state(annotations)
        annotations = sentence_annotation.current(annotations)
    units = annotations.get('units', annotations)
    reports = (annotations.get('import_record') or {}).get('reports', [])
    observed = {}
    for report in reports:
        if (report.get('origin') == 'author-stated' and report.get('exact_span_match')
                and len(report.get('unit_ids', [])) == 1 and isinstance(report.get('observed'), dict)
                and units[report['unit_ids'][0]].get('source_span') == report.get('source_span')
                and units[report['unit_ids'][0]]['text'] == report['text']):
            observed[report['unit_ids'][0]] = report['observed']
    return units, observed


def _revision_unit(row, annotations):
    units, observed = annotations
    unit = next((units[key] for key in row.get('ids', []) if key in units), None)
    if unit is not None and unit.get('text') != row['text']:
        raise ValueError(
            "sentence annotation text differs from corresponding unit. Set each sentence annotation's text "
            'to the exact text of its corresponding sentence unit.'
        )
    intent = (unit or {}).get('intent') or {}
    fields = intent.get('intent', intent.get('details', {}))
    origin = fields.get('origin', intent.get('origin', 'unknown'))
    fields = {k: v for k, v in fields.items() if k in REVISION_STRUCTURED}
    if unit:
        for name in ('claim_ids', 'source_refs'):
            if unit.get(name) or name not in fields:
                fields[name] = unit.get(name, [])
    elif row.get('claim_ids'):
        fields['claim_ids'] = row['claim_ids']
    if row.get('role'):
        fields.setdefault('function', row['role'])
    actual = observed.get((unit or {}).get('unit_id'))
    if unit and isinstance(unit.get('deviation'), dict):
        deviation = unit['deviation']
        place = deviation.get('span', {})
        if (deviation.get('authority') and place.get('start') == 0 and place.get('end') == len(row['text'])
                and place.get('quote') == row['text'] and isinstance(deviation.get('observed'), dict)):
            actual = deviation['observed']
    return {'intent': fields, 'origin': origin, 'observed': actual}


def _revision_location(row):
    return {**row, 'sentence_ids': row.get('ids', []) or [f"unregistered:{row.get('index', row.get('raw_start', 0))}"]}


def _revision_signature(value):
    if isinstance(value, list):
        return sorted((json.dumps(item, sort_keys=True, ensure_ascii=False) for item in value))
    return value


def _revision_role(brief, axis):
    value = (brief or {}).get('audience_context', {}).get(axis, {})
    return str(value.get('value') or '') if value.get('provenance') == 'explicit' else ''


def compare_revision_claims(correspondence, *, old_annotations=None, new_annotations=None,
                            adopted_claims=None, aliases=None, brief=None, decision_refs=()):
    """Review aligned sentence pairs; never turn lexical candidates into gate failures.

    An adopted record can be keyed by claim ID (or existing record list with
    id). A contradiction requires an author-stated observation anchored to
    the whole sentence and a differing explicit field in a source-backed
    adopted record, not a guessed parse or intended wording.
    """
    pairs = correspondence.get('correspondence', []) if isinstance(correspondence, dict) else correspondence
    annotations = [_revision_annotations(x) for x in (old_annotations, new_annotations)]
    adopted = adopted_claims or {}
    if isinstance(adopted, list):
        adopted = {row['id']: row for row in adopted}
    candidates, contradictions, comparisons, unresolved = [], [], [], []
    author = _revision_role(brief, 'author_role')
    recipient = _revision_role(brief, 'recipient_role')
    pair_rows = []
    for pair in pairs:
        sides = [[_revision_location(row) for row in pair[side] if row['kind'] == 'sentence']
                 for side in ('old', 'new')]
        if not any(sides):
            continue
        texts = [' '.join(row['text'] for row in rows) for rows in sides]
        fields = [[_revision_unit(row, ann) for row in rows] for rows, ann in zip(sides, annotations)]
        markers = [{name: _revision_matches(body, patterns) for name, patterns in REVISION_MARKERS.items()}
                   for body in texts]
        frames = [revision_propositions(body, aliases) for body in texts]
        pair_rows.append((pair, sides, texts, fields, markers, frames))
    for pair, sides, texts, fields, markers, frames in pair_rows:
        old, new = sides
        left, right = texts
        pair_candidates = []
        ids = [sorted({key for row in side for key in row['sentence_ids']}) for side in sides]
        claim_ids = [sorted({key for row, meta in zip(side, vals)
                             for key in row.get('claim_ids', []) + meta['intent'].get('claim_ids', []) +
                             [key for key in row.get('ids', []) if key in adopted]})
                     for side, vals in zip(sides, fields)]
        sources = [[ref for meta in vals for ref in meta['intent'].get('source_refs', [])] for vals in fields]

        def emit(subkind, before, after, basis, cap=.75, **details):
            row = {'id': f'claim-c{len(candidates)+1}', 'kind': 'claim', 'subkind': subkind,
                   'basis': basis, 'severity': 'review', 'confidence': min(cap, pair.get('confidence', 0) or .4),
                   'old': old, 'new': new, 'old_ids': ids[0], 'new_ids': ids[1], 'claim_ids': claim_ids,
                   'source_refs': sources, 'before': before, 'after': after, **details}
            candidates.append(row)
            pair_candidates.append(row)
            return row

        if left != right:
            for name in REVISION_MARKERS:
                x, y = [obs[name] for obs in markers]
                if set(x) != set(y):
                    details = {}
                    if name == 'condition' and set(x) - set(y):
                        lost = set(x) - set(y)
                        details['possible_relocation'] = [
                            {'condition': sorted(lost & set(other[4][1]['condition'])),
                             'new_ids': [key for row in other[1][1] for key in row['sentence_ids']]}
                            for other in pair_rows if other[0] is not pair and lost & set(other[4][1]['condition'])]
                    emit(name, x, y, 'lexical_marker_change', **details)
                elif x and name in ('commitment', 'guarantee'):
                    # Same marker can conceal an expanded undertaking. Compare
                    # the actual target sentence, not just promise keywords.
                    normalized = lambda value: re.sub(r'[\s、，,。．.!?！？]+', '', value).casefold()
                    if normalized(left) != normalized(right):
                        emit(name, left, right, 'commitment_or_guarantee_scope_changed', .45)
        if old and new and left != right:
            if ('association' in markers[0]['evidence_kind'] and 'association' not in markers[1]['evidence_kind']
                    and 'causal' not in markers[1]['evidence_kind'] and re.search(r'効果|\beffects?\b', right, re.I)):
                emit('evidence_kind', 'association', right, 'effect_language_after_association', .5)
            # Conditional scope is more than the presence of an assumption name.
            condition_clause = r'(?:もし|場合|限り|仮定|条件|\bif\b|provided that|as long as|\bunder\b)'
            causal_link = r'(?:ため|ので|したがって|により|\bbecause\b|\btherefore\b|\bso that\b|\bto ensure\b)'
            if (bool(re.search(condition_clause, left, re.I)) != bool(re.search(condition_clause, right, re.I))
                    or pair.get('relation') in {'split', 'merged', 'grouped'} and re.search(condition_clause + '|' + causal_link, left+' '+right, re.I)):
                emit('condition_scope', left, right, 'conditional_or_reason_scope', .5)
            links = {'reason': r'ため|なぜなら|\bbecause\b', 'conclusion': r'したがって|ゆえに|\btherefore\b',
                     'contrast': r'一方|しかし|\bhowever\b', 'example': r'例えば|\bfor example\b', 'purpose': r'ために|\bin order to\b'}
            if set(_revision_matches(left, links)) != set(_revision_matches(right, links)):
                emit('argument_link', _revision_matches(left, links), _revision_matches(right, links), 'discourse_marker_change')
            for obs in frames:
                obs['keys'] = {(f['actor'], f['predicate'], tuple(f['topic']), tuple(f['object']), f['embedded_actor']): f['polarity']
                               for f in obs['frames'] if f['actor']}
            x, y = frames
            for key in sorted(x['keys'].keys() & y['keys'].keys(), key=str):
                if x['keys'][key] != y['keys'][key]:
                    emit('polarity', x['keys'][key], y['keys'][key], 'same_frame_negation', frame=list(key))
            # A changed role assignment is not a changed word order.
            xa, ya = list(x['keys']), list(y['keys'])
            if set(xa) != set(ya):
                if any(a[1] == b[1] and (a[0] in b[3] and b[0] in a[3] or
                       a[4] == b[0] and b[4] == a[0]) for a in xa for b in ya):
                    emit('role_reversal', x['frames'], y['frames'], 'role_frame_reversal')
                elif set(x['entities']) == set(y['entities']) and xa and ya:
                    emit('topic_association', x['frames'], y['frames'], 'role_or_topic_reassignment')
            if set(x['entities']) != set(y['entities']):
                emit('actor', x['entities'], y['entities'], 'entity_set_change')
            if any(f['actor'] is None for f in x['frames']+y['frames']) and x['frames'] != y['frames']:
                emit('actor_ambiguous', x['frames'], y['frames'], 'unresolved_role_assignment', .45)
            # When a predicate has no explicit subject, polarity still supplies a candidate.
            if not (x['keys'].keys() & y['keys'].keys()):
                for a in x['frames']:
                    for b in y['frames']:
                        if a['predicate'] == b['predicate'] and a['polarity'] != b['polarity']:
                            emit('polarity', a, b, 'unresolved_predicate_negation', .5)
            contrast = r'(.+?)ではなく\s*(.+?)(?:[。．]|$)|not\s+(.+?)\s+but\s+(.+?)(?:[.!?]|$)'
            a, b = (re.search(contrast, body, re.I) for body in texts)
            if a and b:
                an, bn = [tuple(re.sub(r'\s+', '', v).strip('、，,') for v in m.groups() if v is not None) for m in (a, b)]
                if an == bn[::-1]:
                    emit('contrast_reversal', an, bn, 'economic_contrast_reversal')
        elif bool(old) != bool(new) and (frames[0]['entities'] or frames[1]['entities']):
            emit('actor', frames[0]['entities'], frames[1]['entities'], 'unmatched_sentence_entity', .4)

        # Authorship, stated recipient and decision authority are independent of
        # lexical confidence. A reference is accepted only if supplied as a
        # scoped, supporting decision for this sentence/claim.
        explicit_decision = any(isinstance(ref, dict) and ref.get('source_id') and
                                ref.get('supports') in ('decision', 'knowledge', 'commitment') and
                                set(ref.get('claim_ids', [])+ref.get('sentence_ids', [])) &
                                set(ids[1]+claim_ids[1]) for ref in decision_refs)
        if right and left != right:
            restricted = bool(re.search(r'\bRA\b|研究補助|査読者|reviewer|referee', author, re.I)) or any(
                f['actor'] in ('ra', '査読者') and f['predicate'] == 'decision' for f in frames[1]['frames'])
            if restricted and not explicit_decision and (
                'decision' in markers[1]['status'] or re.search(r'未公開.*?(?:確認|知っている)|unpublished.*?(?:confirmed|know)', right, re.I)):
                emit('authority', author, right, 'unconfirmed_knowledge_or_decision_authority', .7)
            def salutation(body):
                hit = re.search(r'^\s*([^\n、。]{1,40}?)\s*(?:先生|様|殿)\s*(?:[、，,\n]|$)|^\s*Dear\s+([^,\n]+),', body, re.M | re.I)
                return (hit[1] or hit[2]).strip() if hit else None
            s1, s2 = map(salutation, texts)
            if s2 and s1 and s1 != s2:
                emit('recipient_mismatch', s1, s2, 'salutation_changed')
            elif s2 and recipient and s2 != re.sub(r'(?:先生|様|殿)$', '', recipient).strip() and s2 != s1:
                emit('recipient_mismatch', recipient, s2, 'specified_recipient_differs', .5)
            respectful = r'(?:先生|PI|査読者)(?:は|が).*?(?:拝見|伺い|申し上げ)|(?:私は|私が|著者は).*?(?:ご覧にな(?:る|ります|りました|った)|おっしゃ(?:る|います|いました)|いらっしゃ(?:る|います|いました))|おっしゃられる'
            if re.search(respectful, right) and not re.search(respectful, left):
                emit('honorific_direction', left, right, 'honorific_role_direction', .65)

        # W2 records keep prospective intent separate from observations.
        for name, kind in REVISION_STRUCTURED.items():
            x, y = [[meta['intent'][name] for meta in vals if name in meta['intent']] for vals in fields]
            if name in ('claim_ids', 'source_refs', 'depends_on'):
                x, y = [sorted({json.dumps(ref, ensure_ascii=False, sort_keys=True) for refs in values for ref in refs}) for values in (x, y)]
            if x != y and sorted(map(str, x)) != sorted(map(str, y)):
                emit(kind, x, y, 'sentence_intent_change', .9, field=name)
        for row, meta in zip(new, fields[1]):
            if not meta['observed']:
                continue
            for key in sorted(set(row.get('claim_ids', []) + row.get('ids', []) + meta['intent'].get('claim_ids', [])) & set(adopted)):
                record = adopted[key]
                if not (record.get('sources') or record.get('bindings') or record.get('source')):
                    continue
                for name, value in meta['observed'].items():
                    def normalized(v):
                        if name in ('actor', 'subject') and isinstance(v, str):
                            key = (aliases or {}).get(v, v).casefold()
                            return REVISION_ACTOR_CANONICAL.get(key, key)
                        return _revision_signature(v)
                    if name in REVISION_STRUCTURED and name in record and normalized(value) != normalized(record[name]):
                        contradictions.append({'code': 'adopted_claim_mismatch', 'id': key, 'field': name,
                                               'expected': record[name], 'observed': value, 'new': row,
                                               'reason': (f'Correct the new sentence or annotation for claim {key} so that '
                                                          f'its {name} matches the adopted record {record[name]}; '
                                                          'use the cited source_refs.'),
                                               'source_refs': record.get('sources') or record.get('bindings') or [record['source']],
                                               'basis': 'author_observation_against_adopted_record'})
        if new:
            ambiguous_terms = {'quantity': r'大幅|大きな効果|有意|substantial|large effect|significant',
                               'mechanism': r'厚生改善|安定性向上|構造的障壁|welfare improvement|mechanism'}
            for name, pattern in ambiguous_terms.items():
                if re.search(pattern, right, re.I):
                    have_value = bool(numbers(right)) if name == 'quantity' else any(meta['intent'].get('outcome') and meta['intent'].get('actor') for meta in fields[1])
                    if not have_value:
                        emit('estimand' if name == 'quantity' else 'relation', None, right, 'unspecified_'+name, .5)
        if 'pending' in markers[0]['status']:
            unresolved.append({'priority': 1, 'origin': 'original_pending', 'old_ids': ids[0], 'new_ids': ids[1],
                               'question': 'Was the original pending analysis resolved? Identify its registered result.'
                               if 'pending' not in markers[1]['status'] else 'Original unresolved analysis; preserve its pending status.',
                               'source_refs': sources})
        for item in pair_candidates:
            questions = {'estimand': 'Which outcome, estimate, baseline, unit, comparison and precision are intended?',
                         'relation': 'Which actor, outcome, mechanism and condition support this claim?',
                         'condition_scope': 'Which proposition does this assumption, reason or purpose govern after the edit?',
                         'function': 'Does the adopted evidence authorize changing the question, report or proposal into an assertion?',
                         'actor': 'Which actor or recipient is named in the adopted source?',
                         'certainty': 'Which adopted estimate or theorem supports this strength of wording?'}
            priority = 1 if item['subkind'] in {'condition', 'condition_scope', 'evidence_kind', 'polarity', 'role_reversal', 'estimand', 'authority'} else 2
            unresolved.append({'priority': priority, 'origin': 'editor_unknown', 'candidate_id': item['id'],
                               'old_ids': ids[0], 'new_ids': ids[1], 'question': questions.get(item['subkind'], 'Verify '+item['subkind']+' against the adopted claim and source.'),
                               'source_refs': sources})
        comparisons.append({'old': old, 'new': new, 'old_ids': ids[0], 'new_ids': ids[1], 'claim_ids': claim_ids,
                            'source_refs': sources, 'intent': fields, 'observations': markers,
                            'adopted_context': {key: {name: adopted[key][name] for name in (
                                'type', 'kind', 'source', 'sources', 'bindings', 'design', 'conditions',
                                'identification', 'status', 'estimand', 'population', 'period') if name in adopted[key]}
                                for key in sorted(set(claim_ids[0]+claim_ids[1]) & set(adopted))},
                            'propositions': [{k: v for k, v in obs.items() if k != 'keys'} for obs in frames],
                            'relation': pair.get('relation'), 'moved': pair.get('moved', False),
                            'candidate_ids': [x['id'] for x in pair_candidates]})
    # Distinguish a group-to-group polarity migration from a mere move of
    # sentences: compare topic-associated predicates in both whole revisions.
    topic_maps = [defaultdict(set), defaultdict(set)]
    topic_rows = [defaultdict(list), defaultdict(list)]
    groups = {'処置群', '対照群', '短期', '長期', '女性', '男性'}
    for pair in comparisons:
        for side, props in enumerate(pair['propositions']):
            for frame in props['frames']:
                topics = frame['topic'] or ([frame['actor']] if frame['actor'] in groups else [])
                if len(topics) == 1 and frame['actor']:
                    key = (topics[0], frame['predicate'])
                    topic_maps[side][key].add(frame['polarity'])
                    topic_rows[side][key].append(pair)
    flipped = [key for key in sorted(topic_maps[0].keys() & topic_maps[1].keys())
               if len(topic_maps[0][key]) == len(topic_maps[1][key]) == 1 and topic_maps[0][key] != topic_maps[1][key]]
    for predicate in sorted({key[1] for key in flipped}):
        keys = [key for key in flipped if key[1] == predicate]
        if {next(iter(topic_maps[0][key])) for key in keys} != {'positive', 'negative'}:
            continue
        selected = [list({id(pair): pair for key in keys for pair in rows[key]}.values()) for rows in topic_rows]
        places = [[row for pair in pairs for row in pair[side]] for pairs, side in zip(selected, ('old', 'new'))]
        ids = [sorted({uid for row in rows for uid in row['sentence_ids']}) for rows in places]
        flag = {'id': f'claim-c{len(candidates)+1}', 'kind': 'claim', 'subkind': 'polarity_migration',
                'basis': 'topic_associated_polarity_map', 'severity': 'review', 'confidence': .6,
                'old': places[0], 'new': places[1], 'old_ids': ids[0], 'new_ids': ids[1],
                'claim_ids': [sorted({key for pair in rows for key in pair['claim_ids'][side]})
                              for side, rows in enumerate(selected)],
                'source_refs': [[ref for pair in rows for ref in pair['source_refs'][side]]
                                for side, rows in enumerate(selected)],
                'before': {key[0]: next(iter(topic_maps[0][key])) for key in keys},
                'after': {key[0]: next(iter(topic_maps[1][key])) for key in keys}, 'predicate': predicate}
        candidates.append(flag)
        for pair in {id(p): p for rows in selected for p in rows}.values():
            pair['candidate_ids'].append(flag['id'])
        unresolved.append({'priority': 1, 'origin': 'editor_unknown', 'candidate_id': flag['id'],
                           'old_ids': ids[0], 'new_ids': ids[1], 'question': 'Which group has the recorded effect sign?'})
    return {'candidates': candidates, 'contradictions': contradictions, 'comparisons': comparisons,
            'unresolved': sorted(unresolved, key=lambda row: row['priority'])}


def review_revision_meaning(correspondence, *, judgments=None, **options):
    """Produce six-point review, separating machine, visual and author methods.

    Judgments key (old sentence ID, new sentence ID, dimension) as a single
    string joined by '|'. Each review names the reviewer and evidence. A
    zero-candidate paraphrase is ambiguous until reviewed.
    """
    result = compare_revision_claims(correspondence, **options)
    by_id = {row['id']: row for row in result['candidates']}
    for pair in result['comparisons']:
        checks = {}
        r3 = correspondence.get('candidates') if isinstance(correspondence, dict) else None
        related = []
        for flag in r3 or []:
            for side in ('old', 'new'):
                place = flag.get(side)
                if isinstance(place, dict) and 'raw_start' in place and any(
                        row['raw_start'] < place['raw_end'] and place['raw_start'] < row['raw_end']
                        for row in pair[side]):
                    related.append(flag)
                    break
        identical = ([row['text'] for row in pair['old']] == [row['text'] for row in pair['new']]
                     and not pair['moved'] and pair['intent'][0] == pair['intent'][1])
        for name, kinds in REVISION_DIMENSIONS.items():
            matches = [key for key in pair['candidate_ids'] if by_id[key]['subkind'] in kinds]
            r3_matches = [flag for flag in related if
                          (name == 'estimand_precision' and flag['kind'] == 'quantity')
                          or (name == 'population_conditions' and flag['kind'] == 'registered' and flag.get('subkind') in ('population', 'period'))
                          or (name == 'estimand_precision' and flag['kind'] == 'registered' and flag.get('subkind', '').startswith('quantity'))
                          or (name == 'attribution' and flag['kind'] == 'protected' and 'citation' in flag['subkind'])
                          or (name == 'argument_position' and flag['kind'] == 'structure')]
            key = '|'.join([','.join(pair['old_ids']), ','.join(pair['new_ids']), name])
            judgment = (judgments or {}).get(key)
            conflicts = [row for row in result['contradictions'] if row['new']['sentence_ids'] and
                         set(row['new']['sentence_ids']) & set(pair['new_ids']) and
                         REVISION_STRUCTURED.get(row['field']) in kinds]
            ambiguous_role = name in ('actor', 'relation') and any(
                frame['actor'] is None for props in pair['propositions'] for frame in props['frames'])
            observed = [[{k: v for k, v in (meta['observed'] or {}).items() if REVISION_STRUCTURED.get(k) in kinds}
                         for meta in metas] for metas in pair['intent']]
            confirmed = bool(observed[0] and any(observed[0]) and observed[0] == observed[1])
            status = 'changed' if conflicts or any(flag['severity'] == 'block' for flag in r3_matches) else 'preserved' if confirmed and not matches and not r3_matches and not ambiguous_role else 'ambiguous'
            visual, author = 'not-run', 'not-run'
            if judgment:
                if (judgment.get('status') not in ('preserved', 'changed', 'ambiguous')
                        or judgment.get('method') not in ('visual', 'author') or not judgment.get('reviewer')
                        or not judgment.get('evidence')):
                    raise ValueError(
                        "meaning judgment needs status, method, reviewer and evidence. Set each meaning judgment's "
                        'status to preserved, changed or ambiguous; method to visual or author; provide nonempty '
                        'reviewer and evidence fields.'
                    )
                if (conflicts or any(flag['severity'] == 'block' for flag in r3_matches)) and judgment['status'] == 'preserved':
                    raise ValueError('cannot mark a registered contradiction preserved')
                status = judgment['status']
                if judgment['method'] == 'visual':
                    visual = 'reviewed'
                else:
                    author = 'reviewed'
            checks[name] = {'status': status, 'machine': 'executed', 'visual': visual,
                            'author': author, 'candidate_ids': matches, 'r3_candidate_ids': [flag['id'] for flag in r3_matches],
                            'judgment': judgment, 'contradictions': conflicts,
                            'basis': 'adopted_record_conflict' if conflicts else 'author_observed_match' if confirmed else 'unchanged_wording_only' if identical and not matches else 'candidate_or_unreviewed_paraphrase'}
        checks['structure'] = {'status': 'ambiguous', 'machine': 'executed' if r3 is not None else 'not-run',
                               'visual': 'not-run', 'author': 'not-run', 'candidate_ids': [flag['id'] for flag in related],
                               'basis': 'R3 structural and protected-range comparison' if r3 is not None else 'use R3 comparison'}
        pair['meaning'] = checks
    return result

def check_figure_files(record, directory):
    for claims in record['slots'].values():
        for claim in claims:
            if claim['type'] != 'figure':
                continue
            path = directory / claim['figure']['file']
            if not png_complete(path.read_bytes()):
                raise ValueError(f'{path}: expected a PNG crop from the paper')


def png_complete(data):
    """A PNG signature, IHDR first, every chunk's CRC intact and IEND last."""
    import zlib
    if data[:16] != b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR':
        return False
    offset = 8
    while offset + 12 <= len(data):
        length = int.from_bytes(data[offset:offset + 4], 'big')
        kind, body = data[offset + 4:offset + 8], data[offset + 8:offset + 8 + length]
        crc = data[offset + 8 + length:offset + 12 + length]
        if len(body) != length or len(crc) != 4 or zlib.crc32(kind + body) != int.from_bytes(crc, 'big'):
            return False
        offset += 12 + length
        if kind == b'IEND':
            return offset == len(data)
    return False


def publish(record, draft, draft_path, output, output_format=None):
    body, results = check(record, draft, output_format)
    if results['pass'] and framework_record(record):
        check_figure_files(record, (output or draft_path).parent)
    if results['pass'] and output:
        results['flags'] = final_prose_problems(body, output)
        results['pass'] = not results['flags']
        if results['pass']:
            output.write_bytes(body.encode('utf-8'))
            results['reading_receipt'] = record_reading(output, body)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('validate', 'render', 'check'):
        cmd = commands.add_parser(name)
        cmd.add_argument('record', type=Path)
        if name == 'render':
            cmd.add_argument('genre', choices=configuration()['genres'])
            cmd.add_argument('language', choices=('ja', 'en'))
            cmd.add_argument('--output', type=Path,
                             help='Save the reading and its -marked.md draft; a marked.md or *-marked.md path saves only the draft')
        if name == 'check':
            cmd.add_argument('draft', type=Path)
            cmd.add_argument('--format', choices=('markdown', 'beamer', 'quarto'))
            cmd.add_argument('--output', type=Path, help='Save the publication after a clean check')
    args = parser.parse_args()
    try:
        record = read(args.record)
        if args.command == 'validate':
            print(json.dumps({'claims': len(validate(record))}))
            return 0
        if args.command == 'render':
            body = render(record, args.genre, args.language)
            if args.output is None:
                sys.stdout.write(body)
                return 0
            if args.output.name == 'marked.md' or args.output.name.endswith('-marked.md'):
                args.output.write_text(body, encoding='utf-8')
                return 0
            marked = args.output.with_name(args.output.stem + '-marked.md')
            marked.write_text(body, encoding='utf-8')
            output_format = {'.md': 'markdown', '.tex': 'beamer', '.qmd': 'quarto'}.get(args.output.suffix.lower())
            results = publish(record, body, marked, args.output, output_format)
        else:
            results = publish(record, text_file(args.draft), args.draft, args.output, args.format)
        print(json.dumps(results, ensure_ascii=False))
        return 0 if results['pass'] else 1
    except (OSError, ValueError) as exc:
        parser.exit(1, f'claim-record: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
