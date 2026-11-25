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


NUMBER = re.compile(r'[+\-−]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?:[ \t]*[%‰])?')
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
                raise ValueError(f'{key}: name the design and the concrete comparison')
            required = DESIGNS.get(details['kind'])
            if required is None or details.keys() != required | {'kind', 'variation'}:
                raise ValueError(f'{key}: name the design and the concrete comparison')
            if len({details[field] for field in required if isinstance(details[field], str)}) != len(required):
                raise ValueError(f'{key}: identify the distinct elements of the comparison')
            for value in (details[field] for field in required | {'variation'}):
                if not plain(value) or value not in text:
                    raise ValueError(f'{key}: the comparison must state every design field')
            variations.add(details['variation'])
        else:
            match = REASON_FORM[language].fullmatch(text)
            if not match or match['variation'] not in variations:
                raise ValueError(f'{key}: use the reason form and repeat the identifying variation')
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


def empirical_layout():
    return genres.genre_entry('reading_notes', 'empirical')['claim_layout']


def framework_layout(record):
    genre, research_type = record.get('genre'), record.get('research_type')
    if (not isinstance(genre, str) or not isinstance(research_type, str)
            or genre not in configuration()['genres'] or research_type not in configuration()['exemplar_suffix']
            or (genre == 'reading_deck' and research_type == 'empirical')):
        raise ValueError('Choose a registered framework reading layout')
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
        raise ValueError('Expected ' + config['schema'])
    genre, research_type, language = (record.get(key) for key in ('genre', 'research_type', 'language'))
    if (not all(isinstance(value, str) for value in (genre, research_type, language))
            or genre not in config['genres'] or research_type not in config['exemplar_suffix']
            or language not in ('ja', 'en')):
        raise ValueError('Choose a reading genre, research type and language')
    title = record.get('title')
    if not plain(title) or list(slop.prose_matches(title, slop.delivery_policy(), 'flag')):
        raise ValueError('Use an unregulated, plain-text title')
    bibliography_line(record)
    empirical = research_type == 'empirical'
    caps = reading_slots(genre, research_type)
    slots = record.get('slots')
    if not isinstance(slots, dict) or slots.keys() - caps.keys() or not slots.get('question'):
        raise ValueError('Use registered reading slots and record the question')
    required = genres.genre_entry(genre, research_type)['required_slots']
    absent = [slot for slot in caps if (slot in required or slot == 'model') and not slots.get(slot)]
    if absent:
        raise ValueError('Record the required slots: ' + ', '.join(absent))
    ids, ordered, equation_slots = set(), [], set()
    policy = slop.delivery_policy()
    for slot, cap in caps.items():
        if slot not in slots:
            continue
        claims = slots[slot]
        if not isinstance(claims, list) or not 1 <= len(claims) <= cap:
            raise ValueError(f'{slot}: expected 1 to {cap} claims')
        pending = set()
        for claim in claims:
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
                raise ValueError(f'{key}: invalid claim type')
            if empirical and slot == 'model' and kind != 'mechanism':
                raise ValueError(f'{key}: empirical model states an economic mechanism without exhibit citations')
            if (kind == 'verdict') != (slot == 'publication_verdict') or (slot == 'question' and kind != 'question'):
                raise ValueError(f'{key}: claim type does not fit {slot}')
            if (slot == 'identification') != (kind in {'identification', 'reason'}):
                raise ValueError(f'{key}: identification holds the concrete comparison and its reason')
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
        if pending:
            raise ValueError(f'{slot}: undefined equation symbols: {", ".join(sorted(pending))}')
    if not equation_slots & EQUATION_SLOTS[research_type]:
        raise ValueError('Record a display equation in ' + ' or '.join(sorted(EQUATION_SLOTS[research_type])))
    check_identification(record, slots.get('identification', []))
    main_ids = {claim['id'] for claim in slots.get('summary', [])}
    for verdict in slots.get('publication_verdict', []):
        if ('overturns' in verdict or CRITICAL_VERDICT.search(verdict['text'])) and (
                not isinstance(verdict.get('overturns'), str) or verdict['overturns'] not in main_ids):
            raise ValueError(f'{verdict["id"]}: a critique must identify the main claim it overturns')
    check_restatements(((claim['id'], claim['text']) for _, claim in ordered if claim['type'] != 'equation'), language)
    validate_slot_rendering(record)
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
        raise ValueError(f'{key}: document-meta claims stay out of readings')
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
        raise ValueError('Choose ja or en')
    policy = slop.delivery_policy()
    if not plain(title) or list(slop.prose_matches(title, policy, 'flag')):
        raise ValueError('Use an unregulated, plain-text title')
    if framework_pattern('document_meta').search(title):
        raise ValueError('document-meta claims stay out of readings')
    bibliography_line(record)
    specs = {slot['id']: slot for group in layout['groups'] for slot in group['slots']}
    if not isinstance(slots, dict) or slots.keys() - specs.keys():
        raise ValueError('Use the registered framework slots')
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
                raise ValueError(f'{key}: claim type does not fit {slot}')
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
    return ordered


def validate_symbol_table(key, text, rows):
    match = DISPLAY.fullmatch(text)
    if not match or not re.search(r'=|\\(?:leq?|geq?)\b', match[1]) or not (notation := symbols(match[1])):
        raise ValueError(f'{key}: enter a LaTeX display equation')
    check_table(key, rows, 3)
    if any(framework_pattern('document_meta').search(cell) for row in rows for cell in row):
        raise ValueError(f'{key}: document-meta claims stay out of readings')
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
        raise ValueError(f'{key}: undefined equation symbols: {", ".join(sorted(missing))}')


def validate_exhibit(claim, slot, language, policy, layout, *, empirical=False):
    key = claim['id']
    if claim['type'] == 'table':
        rows = claim['rows']
        columns = layout['tables'][slot][language]
        check_table(key, rows, len(columns))
        cells = [cell for row in rows for cell in row]
        check_reading_section(key, *cells)
        if any(framework_pattern('document_meta').search(cell) for row in rows for cell in row):
            raise ValueError(f'{key}: document-meta claims stay out of readings')
        units = set()
        if slot == 'results':
            if (cap := layout.get('result_row_cap')) is not None:
                if len(rows) > cap:
                    raise ValueError(f'{key}: use at most {cap} data rows from the main specification')
            estimate, error = layout['result_measurements']
            log_unit = claim.get('log_unit')
            if 'log_unit' in claim and log_unit not in empirical_layout()['checks']['log_units'][language]:
                raise ValueError(f'{key}: name the log unit in the measurement headings')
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
        raise ValueError('publication_verdict: a single critique may identify the main claim it overturns')


def check_restatements(prose, language):
    words = [(key, text, slop.content_words(text, language)) for key, text in prose]
    for (key, text, first), (other, restatement, second) in combinations(words, 2):
        if text == restatement or slop.content_overlap(first, second) >= slop.CONTENT_OVERLAP:
            raise ValueError(f'{other}: restatement of {key}')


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
            raise ValueError(f'{claim["id"]}: the publication verdict repeats a result or an exhibit')
        if claim['subtype'] == 'gap' and not CITED_STUDY.search(text):
            raise ValueError(f'{claim["id"]}: the gap names a prior study with its year')
        if claim['subtype'] in ('design', 'consequence') and any(not re.fullmatch(r'[12][0-9]{3}', n) for n in numbers(text)):
            raise ValueError(f'{claim["id"]}: state the {claim["subtype"]} without an estimate')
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
                raise ValueError(f'{verdict["id"]}: publication verdict restates result {key}')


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
        'Use Japanese in だ・である style with fullwidth sentence punctuation. Vary endings among である, となる, '
        'past forms and 体言止め. Use したがって, そのため, '
        'その結果, すなわち or 次に where a consequence, cause, restatement or sequence holds. '
        'Use clauses with verbs for noun lists and give the subject in the first half of the sentence. Vary sentence openings. '
        'Keep 〜に使える when a claim states a feasible use.'
        if language == 'ja' else 'Write in English. Vary sentence endings and express the relation between consecutive claims.'
    )
    if framework_record(record):
        status = record.get('publication_status')
        questions = [f"{slot['id']}: {(slot.get('prompt_status') if status and slot.get('prompt_status') else slot['prompt'])[language]}"
                     for group in framework_layout(record)['groups'] for slot in group['slots']]
        verdict_instruction = (
            'Give each verdict subtype its own sentence in gap, design, consequence, status order. '
            'The gap names the prior study with its year and the question it left open. The design says why this '
            'paper’s variation or data answer that question credibly. The consequence states what economists or '
            'policy makers can now conclude, in words free of any estimate. The status names the venue and gives '
            'the reason for the publication status. '
            if status else
            'Give each verdict subtype its own sentence in novelty, variation, design order. '
            'Explain what became learnable, what variation the literature lacked, or how the design settled the question. ')
        stage_instruction = (
            'TWO STAGES. The record fixes the content: its claims, their order, their sources, numbers and exhibits. '
            'Add no claim, drop no claim and move no claim. A claim’s text states content and its wording is open: '
            'write each sentence afresh under the expression rules. '
            'Write what the authors did and observed (the data, the sample, the estimation and each estimate) '
            'in the past form, as in 集計した and 上がった. Write definitions, models, mechanisms, what an exhibit shows '
            'and policy implications in the present form. Keep each sentence within 90 characters and join at most four '
            'noun phrases with の. Open no sentence with a label such as 論点は or 理由は and end none with ことである. '
            'Compose as a Japanese economist does, not by translating an English sentence: open at most one sentence '
            'in ten with 著者は. Make the object the topic or use the passive (…が比べられる, …が推定される) for what the '
            'authors did, and call the paper itself 本稿 or 本論文. Open about one sentence in thirty with a connective '
            'that the lexicon leaves open (したがって, そのため, ここで, 例えば, すなわち, ところが, これに対して, まず, 次に). '
            'State definitions, classifications and states of affairs with である, in about one sentence in twelve. '
            'Never write 追う for following a record; choose 調べる, 確かめる or 把握できる. '
            'Vary the subjects of consecutive sentences. '
            if status and language == 'ja' else '')
        return (
            stage_instruction +
            'Write Japanese or English explanatory prose for the research questions below. '
            'Write a complete sentence with an explicit subject. Explain why the observations support '
            'the economic relation. A sentence can combine consecutive claims in the same slot. '
            'State effects directly and preserve the authors’ interpretation when the record attributes it to them. '
            'Give each tagged economics or policy claim its own sentence. '
            'Put <!-- c:ID1,ID2 --> after the sentence on the same line, using each prose claim ID once '
            'in record order. Keep at most two numbers per sentence or item and three per paragraph in sections 3 and 4. '
            'Use the record’s tables '
            'for the other quantities. Keep the cited facts, units, signs and inline notation. '
            + verdict_instruction +
            'Copy identification, reasons, critical verdicts and display equations exactly with their own '
            'markers. Tables, figures and symbol rows are rendered from the record. '
            'Return only marked sentences and equations. Use the corresponding exemplar sections for style. '
            + list_instruction
            + language_instruction + '\n\nFRAMEWORK\n' + '\n'.join(questions)
            + '\n\nCLAIM RECORD\n' + json.dumps(packet, ensure_ascii=False, indent=2)
            + '\n\nSTYLE EXEMPLAR\n' + style)
    return (
        'Write the reading from the claim record below. Output one complete plain-text sentence per claim, '
        'in the given slot and claim order. Append a space and <!-- c:ID --> to each sentence on the same line. '
        'Emit each equation as its exact LaTeX display including delimiters and place the marker after the '
        'closing delimiter. Copy definitions, identification claims and verdicts with an overturns field verbatim. '
        'Keep the claim’s economic names, scope, '
        'direction, relationships and every numeric occurrence. Retain the direct claim even where the example '
        'uses a qualification or attribution. Treat the exemplar only as a sample of style. '
        'Use the supplied text of each claim as the default wording and make local edits for flow. '
        'Return only the marked sentences. ' + list_instruction + language_instruction + '\n\n'
        'CLAIM RECORD\n' + json.dumps(packet, ensure_ascii=False, indent=2)
        + '\n\nSTYLE EXEMPLAR\n' + style)


def render(record, genre, language, command=None):
    ordered = validate(record)
    if (genre, language) != (record['genre'], record['language']):
        raise ValueError('Requested genre and language must agree with the record')
    if command is None:
        command = configuration()['writer_command']
        if override := os.environ.get('ERS_CLAIM_WRITER'):
            command = shlex.split(override)
    # Keep the source document and project out of the writer's working directory and prompt.
    with TemporaryDirectory(prefix='ers-reading-writer-') as cwd:
        result = subprocess.run(command, cwd=cwd, input=writer_prompt(record, ordered), text=True,
                                stdout=subprocess.PIPE, check=False)
    if result.returncode:
        raise ValueError(f'Writer exited {result.returncode}')
    if not result.stdout.strip():
        raise ValueError('Writer produced an empty draft')
    return result.stdout.rstrip() + '\n'


def render_sections(record, sections, output_format):
    genre, research_type, language = (record[key] for key in ('genre', 'research_type', 'language'))
    sections = dict(sections)
    listed = {}
    for slot in record.get('slot_rendering', {}):
        claims = sections.get(slot, [])
        positions = [i for i, text in enumerate(claims) if MARKER.search(text)]
        if len(positions) == sum(claim['type'] not in NON_PROSE for claim in record['slots'][slot]):
            start, end = positions[0], positions[-1] + 1
            key = f'ERSLIST{len(listed)}END'
            block = ('list', claims[start], claims[start + 1:end])
            listed[key] = tex_block(*block) if output_format == 'beamer' else markdown_block(*block)
            sections[slot] = claims[:start] + [key] + claims[end:]
    if research_type == 'theory':
        sections['assumptions'] = sections.pop('model', [])
    math = {}
    pattern = re.compile(DISPLAY.pattern + '|' + INLINE.pattern)

    def substitute(match):
        placeholder = f'ERSMATH{len(math)}END'
        text = match[0]
        math[placeholder] = '\n\n' + text + '\n\n' if match[1] else text
        return placeholder

    for slot, claims in sections.items():
        sections[slot] = [pattern.sub(substitute, text) for text in claims]
    body = genres.render_claim_sections(genre, research_type, language, record['title'], sections, output_format)
    body = re.sub(r'ERSMATH[0-9]+END', lambda match: math.get(match[0], match[0]), body)
    body = re.sub(r'ERSLIST[0-9]+END', lambda match: listed.get(match[0], match[0]), body)
    marker = json.dumps({'genre': genre, 'format': output_format})
    bibliography = bibliography_line(record)
    if output_format == 'beamer':
        return '% ers-reading ' + marker + '\n' + reading_tex_title(body, record['title'], bibliography)
    marker = '<!-- ers-reading ' + marker + ' -->'
    if output_format == 'quarto':
        header, separator, slides = body.partition('\n---\n')
        return header + '\nsubtitle: ' + json.dumps(bibliography, ensure_ascii=False) + separator + '\n' + marker + '\n' + slides
    title, separator, sections = body.partition('\n\n')
    body = title + separator + bibliography + '\n\n' + sections
    return marker + '\n' + body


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


def framework_sections(record, layout, ordered, accepted):
    language = record['language']
    names = empirical_layout()['tables'] | layout['tables']
    slots = defaultdict(list)
    paragraph = []

    def flush(slot):
        if paragraph:
            if (slot in record.get('slot_rendering', {}) and
                    len(paragraph) == sum(claim['type'] not in NON_PROSE for claim in record['slots'][slot])):
                lead, *items = [f'{text} <!-- c:{key} -->' for key, text in paragraph]
                slots[slot].append(('list', lead, items))
            else:
                slots[slot].append(('prose', ('' if language == 'ja' else ' ').join(text for _, text in paragraph)))
            paragraph.clear()

    for slot, claim in ordered:
        kind, key, source = (claim[field] for field in ('type', 'id', 'source'))
        if kind in EXHIBITS or kind == 'equation':
            flush(slot)
        if kind == 'table':
            columns = names[slot][language].copy()
            if log_unit := claim.get('log_unit'):
                for index in layout['result_measurements']:
                    columns[index] += f' ({log_unit})'
            slots[slot].append((kind, f'{claim["text"]}（{source}）', columns, claim['rows']))
        elif kind == 'figure':
            figure = claim['figure']
            slots[slot].append((kind, f'{source}　{claim["text"]}', figure['file'],
                                ('' if language == 'ja' else ' ').join(figure['explanation'])))
        elif key in accepted:
            text = accepted[key]
            if kind == 'equation':
                slots[slot].append((kind, text, names['symbols'][language], claim['symbols']))
            else:
                if kind == 'reason':
                    cite = f'（{source}）' if language == 'ja' else f' ({source})'
                    text = text[:-1] + cite + text[-1]
                paragraph.append((key, text))
        # Keep prose in its slot even when the next claim was combined with this one.
        if claim is record['slots'][slot][-1]:
            flush(slot)
    return slots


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
    slots = framework_sections(record, layout, ordered, accepted)
    marker = json.dumps({'genre': record['genre'], 'format': output_format})
    comment = '<!-- ers-reading ' + marker + ' -->'
    bibliography = bibliography_line(record)
    blocks = [comment, '# ' + record['title'], bibliography]
    slides = []

    for index, group in enumerate(layout['groups'], 1):
        heading = f'{index}. {group_name(record, group, language)}'
        blocks.append('## ' + heading)
        for spec in group['slots']:
            label = spec.get('label', {}).get(language)
            if label:
                blocks.append('### ' + label)
            for block in slots[spec['id']]:
                if output_format == 'markdown':
                    blocks.append(markdown_block(*block))
                elif block[0] == 'table':
                    kind, caption, columns, rows = block
                    rows_per_frame = 4 if len(columns) >= 5 else 7
                    for start in range(0, len(rows), rows_per_frame):
                        slides.append((heading, label, (kind, caption, columns, rows[start:start + rows_per_frame])))
                else:
                    slides.append((heading, label, block))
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
    if any(row['type'] in {'identification', 'reason'} or 'overturns' in row for row in rows):
        if len(rows) != 1 or text != rows[0]['text']:
            return 'exact_claim_mismatch'
    counts = Counter(numbers(text))
    if len(prose_numbers(text)) > 2:
        return 'too_many_numbers'
    recorded = Counter(number for row in rows for number in row['numbers'])
    if counts - recorded:
        return 'number_mismatch'
    if (recorded - counts).keys() - table_numbers:
        return 'unplaced_number'
    cited = set().union(*(slop.content_words(row['text'], language) for row in rows))
    if slop.content_overlap(slop.content_words(text, language), cited) < empirical_layout()['overlap']:
        return 'low_overlap'
    if INLINE.findall(text) != [formula for row in rows for formula in INLINE.findall(row['text'])]:
        return 'notation_mismatch'
    if units_in(text) - set().union(*(units_in(row['text']) for row in rows)):
        return 'unit_mismatch'
    if claims[keys[0]][0] == 'publication_verdict' and CRITICAL_VERDICT.search(text) and 'overturns' not in rows[0]:
        return 'unsupported_critique'
    return None


def check_framework(record, ordered, draft, output_format):
    formats = genres.genre_entry(record['genre'], record['research_type'])['formats']
    output_format = output_format or formats[0]
    if output_format not in formats:
        raise ValueError(f'Choose a format from {", ".join(formats)}')
    language = record['language']
    policy = slop.delivery_policy()
    layout = framework_layout(record)
    main_slots = {spec['id'] for group in layout['groups'][2:4] for spec in group['slots']}
    empirical = record['research_type'] == 'empirical'
    allowed = main_exhibits(record['slots']['results']) if empirical else set()
    claims = {claim['id']: (slot, claim) for slot, claim in ordered if claim['type'] not in EXHIBITS}
    table_numbers = {number for _, claim in ordered if claim['type'] == 'table'
                     for row in claim['rows'] for cell in row for number in numbers(cell)}
    positions = {key: index for index, key in enumerate(claims)}
    accepted, rejected, used, covered = {}, [], set(), set()
    start, position = 0, -1
    for marker in MULTI_MARKER.finditer(draft):
        sentences = list(draft_claims(draft[start:marker.start()]))
        start = marker.end()
        rejected.extend({'code': 'untraced_sentence', 'text': text} for text, _ in sentences[:-1])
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
        elif len({claims[key][0] for key in keys}) != 1:
            error = 'cross_slot_marker'
        elif len(keys) > 1 and claims[keys[0]][0] in record.get('slot_rendering', {}):
            error = 'combined_list_claims'
        else:
            error = framework_sentence_error(keys, text, complete, claims, language, table_numbers)
            if error is None and claims[keys[0]][1]['type'] != 'equation':
                slot, claim = claims[keys[0]]
                try:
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
            rejected.append({'code': error, 'id': ','.join(keys), 'text': text})
        else:
            accepted[keys[0]] = text
            covered.update(keys)
            position = positions[keys[-1]]
    rejected.extend({'code': 'untraced_sentence', 'text': text} for text, _ in draft_claims(draft[start:]))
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
        raise ValueError(f'{output}: reading changed before its receipt was saved')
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
                    flags.append({'rule': 'reading-paragraph-numbers', 'text': prose})
                for text, _ in prose_claims(prose):
                    if len(prose_numbers(text)) > 2:
                        flags.append({'rule': 'reading-sentence-numbers', 'text': text})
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
        raise ValueError(f'Choose a format from {", ".join(formats)}')
    claims = {claim['id']: claim for _, claim in ordered}
    positions = {key: index for index, key in enumerate(claims)}
    accepted, rejected, used = {}, [], set()
    policy = slop.delivery_policy()
    start, position = 0, -1
    for marker in MARKER.finditer(draft):
        sentences = list(draft_claims(draft[start:marker.start()]))
        start = marker.end()
        key = marker[1]
        for text, _ in sentences[:-1]:
            rejected.append({'code': 'untraced_sentence', 'text': text})
        text, complete = sentences[-1] if sentences else ('', False)
        claim = claims.get(key)
        error = None
        if key in used:
            error = 'duplicate_marker'
        elif claim is None:
            error = 'unknown_marker'
        elif positions[key] <= position:
            error = 'out_of_order'
        elif claim['type'] == 'equation':
            if text != claim['text']:
                error = 'equation_mismatch'
        elif not complete or not plain(text):
            error = 'invalid_sentence'
        elif (claim['type'] in {'definition', 'identification', 'reason'} or 'overturns' in claim) and text != claim['text']:
            error = 'exact_claim_mismatch'
        elif Counter(numbers(text)) != Counter(claim['numbers']):
            error = 'number_mismatch'
        elif slop.content_overlap(slop.content_words(text, language),
                                  slop.content_words(claim['text'], language)) < slop.CONTENT_OVERLAP:
            error = 'low_overlap'
        if error is None and claim['type'] != 'equation':
            slot = ordered[positions[key]][0]
            try:
                if INLINE.findall(text) != INLINE.findall(claim['text']):
                    raise ValueError('Preserve the recorded inline notation')
                if slot == 'publication_verdict' and CRITICAL_VERDICT.search(text) and 'overturns' not in claim:
                    raise ValueError('A critique must identify the main claim it overturns')
                check_content(key, slot, claim['type'], text, policy, empirical=research_type == 'empirical')
            except ValueError as exc:
                rejected.append({'code': 'claim_content', 'id': key, 'text': text, 'reason': str(exc)})
                used.add(key)
                continue
        used.add(key)
        if error:
            rejected.append({'code': error, 'id': key, 'text': text})
        else:
            accepted[key] = text
            position = positions[key]
    for text, _ in draft_claims(draft[start:]):
        rejected.append({'code': 'untraced_sentence', 'text': text})

    sections, trace = defaultdict(list), []
    for slot, claim in ordered:
        key = claim['id']
        if key in accepted:
            text = accepted[key]
            if claim['type'] == 'reason':
                source = claim['source']
                citation = f'（{source}）' if language == 'ja' else f' ({source})'
                text = text[:-1] + citation + text[-1]
            if slot in record.get('slot_rendering', {}) and claim['type'] not in NON_PROSE:
                if len(prose_numbers(text)) > 2:
                    rejected.append({'code': 'too_many_numbers', 'id': key, 'text': text})
                text += f' <!-- c:{key} -->'
            sections[slot].append(text)
            trace.append({'id': key, 'slot': slot, 'source': claim['source']})
    try:
        check_restatements(((key, text) for key, text in accepted.items() if claims[key]['type'] != 'equation'), language)
    except ValueError as exc:
        rejected.append({'code': 'restatement', 'text': str(exc)})
    body = render_sections(record, sections, output_format)
    prose = body if output_format == 'markdown' else render_sections(record, sections, 'markdown')
    flags = prose_flags(prose, language, policy)
    missing = [key for key in claims if key not in accepted]
    return body, {'pass': not (rejected or missing or flags), 'trace': trace,
                  'removed': rejected, 'missing': missing, 'flags': flags}


def check_figure_files(record, directory):
    for claims in record['slots'].values():
        for claim in claims:
            if claim['type'] != 'figure':
                continue
            path = directory / claim['figure']['file']
            with path.open('rb') as stream:
                if stream.read(16) != b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR':
                    raise ValueError(f'{path}: expected a PNG crop from the paper')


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
