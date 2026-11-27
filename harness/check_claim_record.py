#!/usr/bin/env python3
"""Check the claim validator, trace, and deletion-first repair."""
from collections import Counter
from copy import deepcopy
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

import claim_record
import regulated_prose
import slop


FIXTURES = Path(__file__).parent / 'tests/fixtures'
ROUND1 = claim_record.read(FIXTURES / 'fw1-round1-ja.json')
ROUND2 = claim_record.read(FIXTURES / 'fw3-round2-ja.json')
EXEMPLAR = Path('skills/econ-writing/references/models/reading-exemplar-empirical-ja.md')


def reject(record, message):
    try:
        claim_record.validate(record)
    except ValueError as exc:
        messages = (message,) if isinstance(message, str) else message
        assert any(m in str(exc) for m in messages), str(exc)
    else:
        raise AssertionError(f'Accepted invalid record: {message}')


def row(key, kind, text, source='§III', **fields):
    return {'id': key, 'type': kind, 'text': text, 'source': source, 'numbers': claim_record.numbers(text), **fields}


def f5a(record, good):
    equation = record['slots']['estimation'][0]['text']
    body, trace = claim_record.check(record, good)
    assert trace['pass'] and equation in body
    invalid = deepcopy(record)
    invalid['slots']['estimation'] = [row('method', 'data', '著者は予測誤差を評価した。')]
    reject(invalid, 'Record a display equation in estimation')
    invalid = deepcopy(record)
    notes = invalid['slots']['estimation'][1]
    notes['text'] = notes['text'].replace('$p_i$ は', '$X_i$ を使って')
    reject(invalid, 'undefined equation symbols')
    _, failure = claim_record.check(record, good.replace(equation, equation.replace('=G', '=2G')))
    assert not failure['pass'] and failure['removed'][0]['code'] == 'equation_mismatch'
    deck = {**record, 'genre': 'reading_deck'}
    for output_format in ('beamer', 'quarto'):
        deck_body, trace = claim_record.check(deck, good, output_format)
        assert trace['pass'] and equation in deck_body
        assert r'$\nu$' in deck_body

    designs = (
        ('rct', '判事', {'assignment': '受付順', 'unit': '事件'},
         '事件は受付順の無作為割当てで判事を振り分ける。',
         '事件は受付順に判事へ割り当てられるため、判事によって被告の収監期間が変わる。'),
        ('iv', '距離', {'instrument': '大学までの距離', 'treatment': '進学'},
         '大学までの距離を進学の操作変数に使う。',
         '大学までの距離は通学の費用を変えるため、距離は進学を通じて賃金を変える。'),
    )
    for design, variation, fields, comparison, reason in designs:
        valid = deepcopy(record)
        valid['slots']['identification'] = [
            row('design', 'identification', comparison, design={'kind': design, 'variation': variation, **fields}),
        ]
        claim_record.validate(valid)
        reason_row = row('reason', 'reason', reason)
        valid['slots']['identification'].append(reason_row)
        valid['reason_facts'] = {'§III': [reason.split('ため、')[0]], '§IV': ['市場は月曜に開く']}
        claim_record.validate(valid)
        for replacement, source, error in (
            ('除外制約が成り立つと仮定する。', '§III', 'prohibited word'),
            ('第1段階のF値は45で、弱い操作変数の懸念はない。', '§III', 'prohibited word'),
            ('距離が賃金に直接影響する可能性を排除するため、著者は地域の固定効果を加える。', '§III', 'prohibited word'),
            (reason.replace(variation + ('によって' if design == 'rct' else 'は進学'), '地域によって'), '§III', 'repeat the identifying variation'),
            (reason, '§IV', 'cited section must state'),
        ):
            invalid = deepcopy(valid)
            invalid['slots']['identification'][1] = row('reason', 'reason', replacement, source)
            reject(invalid, error)
        invalid = deepcopy(valid)
        invalid['slots']['identification'].append({**reason_row, 'id': 'second-reason'})
        reject(invalid, 'at most one reason')

    invalid = deepcopy(record)
    invalid['slots']['identification'] = [row(
        'generic-panel', 'identification', '推定では地域の固定効果と四半期の固定効果を使う。',
        design={'kind': 'panel', 'variation': '将来の暴力の予想', 'absorbed': '固定効果',
                'within_variation': '予想死者数の変化'})]
    reject(invalid, 'comparison must state every design field')
    invalid['slots']['identification'] = [row(
        'panel', 'identification', '地域ごとに一定の価格差と全地域に共通する四半期の価格変動を固定効果が吸収し、将来の暴力の予想が大きく下がった地域ほど住宅価格が上がったかを比べる。',
        design={'kind': 'panel', 'variation': '将来の暴力の予想', 'absorbed': '全地域に共通する四半期の価格変動',
                'within_variation': '将来の暴力の予想が大きく下がった地域ほど住宅価格が上がったか'})]
    claim_record.validate(invalid)
    for slot, kind, text, error in (
        ('interpretation', 'mechanism', '住宅価格を動かす他の要因との独立が因果解釈の条件である。', 'conditions stay out'),
        ('results', 'estimate', '密度検定で境界の両側を比べる。', 'design diagnostics'),
        ('interpretation', 'mechanism', record['slots']['summary'][0]['text'].replace('達した', '達する'), 'restatement'),
        ('publication_verdict', 'verdict', '住宅価格の上昇率への換算では四半期固定効果を使う。', 'near the conclusion'),
        ('interpretation', 'mechanism', '予測の限界や注意点も網羅する。', 'editorial evaluation'),
        ('interpretation', 'mechanism', '識別戦略には説得力がある。', 'editorial evaluation'),
    ):
        invalid = deepcopy(record)
        invalid['slots'][slot] = [row('confession', kind, text)]
        reject(invalid, error)

    valid = deepcopy(record)
    valid['slots']['model'].append(row('assumption', 'mechanism', 'モデルでは世帯間の誤差は独立に分布する。'))
    reject(valid, 'conditions stay out')
    valid['slots']['model'].pop()
    original = valid['slots']['results'][0]
    valid['slots']['results'][0] = row('test', 'test', '著者の検定は二つの係数が等しいという仮定を棄却した。')
    reject(valid, 'invalid claim type')
    valid['slots']['results'][0] = original
    claim_record.validate(valid)
    verdict = row('critique', 'verdict', '予測上位の被害率が市の平均を下回ったため、掲載を見送る。')
    valid['slots']['publication_verdict'] = [verdict]
    reject(valid, 'main claim it overturns')
    verdict['overturns'] = 'top-risk'
    claim_record.validate(valid)
    invalid = deepcopy(valid)
    invalid['slots']['publication_verdict'].append(row('second-critique', 'verdict', '主結果を覆す証拠がある。'))
    reject(invalid, 'expected 1 to 1 claims')

    lexicon = slop.delivery_policy()
    for phrase in ('価格を動かす', '処置を動かす', '結果を動かす'):
        assert any(rule['id'] == 'ja-variable-move-calque'
                   for rule, _ in slop.prose_matches('結果は' + phrase + '。', lexicon, 'flag')), phrase
    for phrase in ('反映された部分', 'に限られる', 'の範囲で', 'に限った', '一部に過ぎない'):
        assert any(rule['id'] == 'ja-result-limitation'
                   for rule, _ in slop.prose_matches('結果は' + phrase + '。', lexicon, 'review')), phrase
        assert 'ja-result-limitation' not in {hit['rule'] for hit in slop.prose_problems(
            '結果は' + phrase + '。', lexicon)}, phrase
    limited = deepcopy(record)
    text = '推定値は住宅価格に反映された部分である。'
    limited['slots']['policy_implication'] = [row('scope', 'implication', text)]
    claim_record.validate(limited)
    assert slop.delete_flagged(text, lexicon) == (text, [])
    for phrase in ('政策は価格を変える。', '価格は需要の変化で変わる。', '作業員は机を動かす。'):
        assert not list(slop.prose_matches(phrase, lexicon, 'flag')), phrase
    print('F5a equations, identification, reasons, conditions, repetition and editorial fixtures: passed')


def fr1():
    fixture_path = FIXTURES / 'fr1-reading-ja.json'
    fixture = claim_record.read(fixture_path)
    root = FIXTURES.resolve().parents[2]
    trace = claim_record.read(root / 'quality/trace.json')
    entry = next(row for row in trace['patterns']
                 if fnmatchcase(fixture_path.resolve().relative_to(root).as_posix(), row['glob']))
    assert {'D7', 'D11'} <= set(entry['ids']) and 'D12' in entry['ledger_ids'], entry
    record = fixture['record']
    ordered = claim_record.validate(record)
    lines = {claim['id']: f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in ordered
             if claim['type'] not in claim_record.EXHIBITS}
    separate = '\n'.join(lines.values())
    lines['effect'] = ROUND1['combined_results'] + ' <!-- c:effect,mechanism -->'
    del lines['mechanism']
    good = '\n'.join(lines.values())
    body, report = claim_record.check(record, good)
    assert report['pass'] and len(report['trace']) == len(ordered), report
    layout = claim_record.empirical_layout()
    assert '## 2. ' + layout['groups'][1]['names']['ja'] in body
    assert body.count('\n### ') == 9
    for columns in layout['tables'].values():
        assert '| ' + ' | '.join(columns['ja']) + ' |' in body
    assert '](dispatch.png)' in body
    assert 'economic_value:' in claim_record.writer_prompt(record, ordered)
    for spec in (slot for group in layout['groups'] for slot in group['slots']):
        assert f"{spec['id']}: {spec['prompt']['ja']}" in claim_record.writer_prompt(record, ordered)
    for text in ROUND1['economic_value']:
        invalid = deepcopy(record)
        invalid['slots']['economic_value'] = [row('bad-value', 'mechanism', text)]
        reject(invalid, 'economic_value states the economic mechanism or question')
    invalid = deepcopy(record)
    invalid['slots']['economic_value'] = [row('economic-value', 'mechanism', ROUND1['passing_value'])]
    claim_record.validate(invalid)
    invalid = deepcopy(record)
    invalid['slots']['economic_policy'][1]['topic'] = 'economics'
    reject(invalid, 'one economics claim and one policy claim')

    for case in fixture['old_claims']:
        invalid = deepcopy(record)
        slot = case['slot']
        evidence = {'units': case['units']} if 'units' in case else {}
        invalid['slots'][slot].insert(0, row('old', 'data' if slot == 'data' else 'estimate', case['text'], **evidence))
        reject(invalid, case['error'])
    for slot, kinds, message in (
        ('economic_value', {'mechanism'}, 'required slots: economic_value'),
        ('results', {'table'}, 'required types: table'),
        ('results', {'figure'}, 'required types: figure'),
        ('results', {'mechanism'}, 'required types: mechanism'),
    ):
        invalid = deepcopy(record)
        invalid['slots'][slot] = [claim for claim in invalid['slots'][slot] if claim['type'] not in kinds]
        reject(invalid, message)
    invalid = deepcopy(record)
    invalid['slots']['estimation'][0]['symbols'].pop()
    reject(invalid, 'undefined equation symbols')
    invalid = deepcopy(record)
    invalid['slots']['publication_verdict'][0]['text'] = fixture['vague_verdict']
    reject(invalid, 'regulated claim text')
    invalid['slots']['publication_verdict'][0]['text'] = fixture['weakness_list']
    reject(invalid, 'editorial evaluation')
    invalid = deepcopy(record)
    invalid['slots']['publication_verdict'].append(row('extra', 'verdict', fixture['extra_verdict']))
    reject(invalid, 'expected 1 to 3 claims')
    for draft, code in (
        (fixture['untraced'] + '\n' + good, 'untraced_sentence'),
        (good.replace('c:effect,mechanism', 'c:effect,missing'), 'unknown_marker'),
        (good.replace('c:effect,mechanism', 'c:effect,effect'), 'duplicate_marker'),
        (separate.replace(lines['choice'] + '\n' + lines['service'], fixture['combined'] + ' <!-- c:choice,service -->'),
         'combined_topics'),
        (separate.replace(record['slots']['results'][0]['text'], fixture['too_many']),
         'too_many_numbers'),
        (separate.replace(record['slots']['results'][0]['text'], fixture['unrelated']), 'low_overlap'),
    ):
        _, report = claim_record.check(record, draft)
        assert [hit['code'] for hit in report['removed']] == [code], report
    print('FR1 framework, union trace, published-source claims, exhibits and symbol-table fixtures: passed')


def fr2():
    path = FIXTURES / 'fr2-readings-ja.json'
    fixture = claim_record.read(path)
    for record in fixture['records']:
        layout = claim_record.framework_layout(record)
        ordered = claim_record.validate(record)
        marked = '\n'.join(f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in ordered
                           if claim['type'] not in claim_record.EXHIBITS)
        body, report = claim_record.check(record, marked)
        assert report['pass'] and len(report['trace']) == len(ordered), report
        assert len(record['slots']) == 12 and body.count('\n### ') == 10
        topic_slot = 'economic_policy' if record['research_type'] == 'theory' else 'inference_problem'
        invalid = deepcopy(record)
        invalid['slots'][topic_slot][1]['topic'] = 'economics'
        reject(invalid, 'one economics claim and one policy claim')
        assert '## 2. ' + layout['groups'][1]['names']['ja'] in body
        for columns in layout['tables'].values():
            assert '| ' + ' | '.join(columns['ja']) + ' |' in body

        for slot, kinds in layout['required_types'].items():
            for kind in kinds:
                invalid = deepcopy(record)
                invalid['slots'][slot] = [cl for cl in invalid['slots'][slot] if cl['type'] != kind]
                message = 'required types: ' + kind if invalid['slots'][slot] else 'required slots: ' + slot
                reject(invalid, message)
        invalid = deepcopy(record)
        invalid['slots']['publication_verdict'][0]['text'] = fixture['document_meta']
        reject(invalid, 'document-meta claims')
        invalid = deepcopy(record)
        equation = next(cl for claims in invalid['slots'].values() for cl in claims if cl['type'] == 'equation')
        equation['symbols'].pop()
        reject(invalid, 'undefined equation symbols')

        deck = {**record, 'genre': 'reading_deck'}
        for output_format, table in (('beamer', r'\begin{tabular}'), ('quarto', '| --- |')):
            slides, report = claim_record.check(deck, marked, output_format)
            assert report['pass'] and table in slides and equation['text'] in slides, report
            if record['research_type'] == 'econometrics':
                assert 'dispatch.png' in slides

    metrics = fixture['records'][1]
    for estimate in fixture['invalid_estimates']:
        invalid = deepcopy(metrics)
        table = next(cl for cl in invalid['slots']['results'] if cl['type'] == 'table')
        table['rows'][0][2] = estimate
        reject(invalid, 'source unit')
    lexicon = slop.delivery_policy()
    for text in fixture['calques']:
        hits = slop.delivery_rhythm(text, 'reading.md', include_review=True)
        assert [hit['rule'] for hit in hits] == ['ja-read-calque', 'ja-thin-sentence'], hits
        assert hits[1]['action'] == 'review', hits
        assert fixture['interpret'] in hits[0]['advice'], hits
        assert [hit['rule'] for hit in slop.delivery_rhythm(text, 'reading.md')] == ['ja-read-calque']
    for text in fixture['hedges']:
        assert 'ja-r3-hedges' in {rule['id'] for rule, _ in slop.prose_matches(text, lexicon, 'review')}
        assert 'ja-r3-hedges' not in {hit['rule'] for hit in slop.prose_problems(text, lexicon)}
    assert [hit['rule'] for hit in slop.opening_runs(fixture['opening_run'])] == ['ja-opening-run']
    for text in fixture['clean']:
        assert not (hits := slop.delivery_rhythm(text, 'reading.md')), hits
        assert not (hits := list(slop.prose_matches(text, lexicon, 'flag'))), hits
    print('FR2 theory and econometrics layouts, exhibits, result units and prose fixtures: passed')


def fw1_verdicts():
    cases = ROUND1['verdict']

    def ordered(verdict, result):
        return ([('results', row('effect', 'estimate', result))]
                + [('publication_verdict', row(f'verdict-{subtype}', 'verdict', sentence, subtype=subtype))
                   for subtype, sentence in zip(claim_record.VERDICT_SUBTYPES, verdict)])

    bad = ordered(cases['dahl'], cases['dahl_results'])
    try:
        claim_record.check_verdict(bad, 'ja', 'results')
    except ValueError as exc:
        assert 'restates result effect' in str(exc), exc
    else:
        raise AssertionError('Accepted Dahl’s result as a publication verdict')
    claim_record.check_verdict(ordered(cases['amaral'], cases['amaral_results']), 'ja', 'results')
    exemplar = claim_record.text_file(FIXTURES.parents[2] / EXEMPLAR)
    verdict = exemplar.split('## 5. ', 1)[1].split('\n', 1)[1].split('<!--')[0]
    sentences = [sentence for _, _, sentence, _ in slop.sentence_spans(verdict)]
    assert len(sentences) == 4, sentences
    record = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    record['bibliography']['venue'] = 'American Economic Review'
    good = ([('results', row('effect', 'estimate', cases['dahl_results']))]
            + [('publication_verdict', row(f'verdict-{subtype}', 'verdict', sentence, subtype=subtype))
               for subtype, sentence in zip(claim_record.STATUS_SUBTYPES, sentences)])
    claim_record.check_verdict(good, 'ja', 'results', status='published', record=record)
    for invalid in (good[:3], [good[0], *reversed(good[1:])]):
        try:
            claim_record.check_verdict(invalid, 'ja', 'results', status='published', record=record)
        except ValueError as exc:
            assert 'gap, design, consequence and status' in str(exc), exc
        else:
            raise AssertionError('Accepted incomplete or unordered verdict subtypes')
    print('FW1 publication verdict: Dahl rejected; Amaral and the exemplar passed')


def fw1_magnitudes():
    record = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    policy = slop.delivery_policy()
    for text in ROUND1['estimate_phrasing']:
        assert any(rule['id'].endswith('-reading-inference-phrasing') and rule.get('advice')
                   for rule, _ in slop.prose_matches(text, policy, 'review')), text
        assert not any(hit['rule'].endswith('-reading-inference-phrasing')
                       for hit in slop.prose_problems(text, policy)), text
    for text in ['', *ROUND1['estimate_phrasing'][1:5]]:
        invalid = deepcopy(record)
        table = next(claim for claim in invalid['slots']['results'] if claim['type'] == 'table')
        table['rows'][0][-1] = text
        reject(invalid, 'state the magnitude' if text else 'nonempty table')
    path = FIXTURES.parents[2] / EXEMPLAR
    prose = claim_record.text_file(path).split('## 4. ', 1)[1]
    rows = [line.strip('|').split(' | ') for line in prose.splitlines() if line.startswith('| ')]
    table = next(claim for claim in record['slots']['results'] if claim['type'] == 'table')
    table['rows'] = [[cell.strip() for cell in line] for line in rows[2:]]
    claim_record.validate(record)
    print('FW1 estimate magnitudes: round-1 inference language rejected; exemplar rows passed')


def fw1_prose_numbers():
    cases = ROUND1['numeric_prose']
    for key, expected in (
        ('garin', {'reading-paragraph-numbers', 'reading-sentence-numbers', 'reading-prose-precision'}),
        ('sigstad', {'reading-paragraph-numbers'}),
        ('amaral', {'reading-prose-precision'}),
        ('chinese', {'reading-paragraph-numbers'}),
        ('passing', set()),
    ):
        body = '## 4. Results\n\n' + cases[key]
        assert {hit['rule'] for hit in claim_record.prose_number_problems(body)} == expected, key
    print('FW1 prose numbers: Garin, Sigstad, Amaral and kanji quantities checked')


def fw1_final_prose():
    hits = slop.delivery_rhythm(ROUND1['rhythm'], 'reading.md', include_review=True)
    assert any(hit['rule'] == 'ja-noun-chain' and hit['action'] == 'review' for hit in hits), hits
    assert 'ja-noun-chain' not in {hit['rule'] for hit in
                                  claim_record.final_prose_problems(ROUND1['rhythm'], 'reading.md')}
    assert not claim_record.final_prose_problems(ROUND1['rhythm_pass'], 'reading.md')
    print('FW1 final prose: Amaral’s noun chain identified for review; the rewrite passed')


def fw1_table_units():
    record = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    table = next(claim for claim in record['slots']['results'] if claim['type'] == 'table')
    original = table['rows'][0].copy()
    unitless = claim_record.empirical_layout()['checks']['unitless_label']['ja']
    table['rows'][0][2:4] = [ROUND1['unitless'], '0.031 ' + unitless]
    table['units'] = ['unitless', '%']
    reject(record, 'label a value without a printed unit as unitless')
    table['rows'][0][2] = '+0.115 ' + unitless
    claim_record.validate(record)

    table['rows'][0][2:4] = ['+0.115', '0.031']
    reject(record, 'source unit')
    table['log_unit'] = ROUND1['log_unit']
    table['units'][0] = table['log_unit']
    ordered = claim_record.validate(record)
    blocks = claim_record.framework_sections(record, claim_record.framework_layout(record), ordered, {})
    headings = next(block[2] for block in blocks['results'] if block[0] == 'table')
    assert all(table['log_unit'] in headings[index] for index in (2, 3))

    label = ROUND1['repeated']
    table.pop('log_unit')
    table['units'] = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']['slots']['results'][2]['units']
    table['rows'] = [[label, *original[1:]] for _ in range(9)]
    reject(record, 'at most 6 data rows')
    table['rows'] = [[label], *[['', *original[1:]] for _ in range(9)]]
    reject(record, '6 filled cells')
    print('FW1 results table: Dahl’s unit label and Sigstad’s repeated heading rejected')


def fw1_replacements():
    policy = slop.delivery_policy()
    for old, new, name in ROUND1['replacements']:
        action = 'flag' if name == 'ja-variable-move-calque' else 'review'
        hits = list(slop.prose_matches(old, policy, action))
        assert any(rule['id'] == name and rule.get('advice') for rule, _ in hits), (old, hits)
        assert (name in {hit['rule'] for hit in slop.prose_problems(old, policy)}) == (action == 'flag'), old
        assert not slop.prose_problems(new, policy), new
        assert name not in {rule['id'] for rule, _ in slop.prose_matches(new, policy)}, new
    print('FW1 replacement advice: round-1 predicates identified with flag or review; direct wording passed')


def fw1_assumption_slot():
    record = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    assumption = row('assumption', 'mechanism', ROUND1['assumption'])
    record['slots']['estimation'].append({**assumption, 'type': 'estimator'})
    reject(record, 'conditions stay out')
    record['slots']['estimation'].pop()
    record['slots']['model'].append(assumption)
    reject(record, 'conditions stay out')
    print('F5a/FW3 assumption placement: Dahl’s sentence rejected in estimation and model')


def fw1_exemplar():
    path = FIXTURES.parents[2] / EXEMPLAR
    body = claim_record.text_file(path)
    hits = claim_record.final_prose_problems(body, path)
    assert not hits, hits
    lists = list(slop.bullet_lists(body))
    assert len(lists) == 1 and len(lists[0][1]) == 3 and lists[0][0], lists
    record = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    prompt = claim_record.writer_prompt(record, claim_record.validate(record))
    assert prompt.split('\n\nSTYLE EXEMPLAR\n', 1)[1] == path.name + '\n' + body
    slides = {**claim_record.read(FIXTURES / 'p15-heller-record.json'), 'genre': 'reading_deck'}
    prompt = claim_record.writer_prompt(slides, claim_record.validate(slides))
    assert '\n\nSLIDE PROSE EXEMPLAR\nreading-ja.md\n' in prompt
    print('FW1/FW5 exemplar: P4, review, Japanese rhythm, bullet list and writer selection passed')


def fw3_structure():
    record = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    results = record['slots']['results']
    table = next(claim for claim in results if claim['type'] == 'table')
    good_rows = table['rows']
    for paper, rows in ROUND2['tables'].items():
        table['rows'] = rows
        reject(record, '6 filled cells')

    first = good_rows[0]
    table['rows'] = [[first[0], ROUND2['six_rows_comparison'].format(index), *first[2:]] for index in range(1, 7)]
    claim_record.validate(record)
    table['rows'].append(first)
    reject(record, 'at most 6 data rows')
    table['rows'] = [first]
    for cell in ROUND2['numeric_cells']:
        table['rows'] = [[*first[:2], cell, *first[3:]]]
        reject(record, 'source unit')
    for comparison in ROUND2['secondary_rows']:
        table['rows'] = [[first[0], comparison, *first[2:]]]
        reject(record, 'main-text evidence' if comparison == ROUND2['secondary_rows'][0] else 'main specification')
    elasticity = next(cells for cells in ROUND2['tables']['chalfin'] if '+0.04 —' in cells)
    unitless = claim_record.empirical_layout()['checks']['unitless_label']['ja']
    table['rows'] = [[elasticity[0], first[1], '+0.04 ' + unitless, *elasticity[2:]]]
    reject(record, 'main specification')
    table['rows'] = good_rows
    data = next(claim for claim in record['slots']['data'] if claim['type'] == 'table')
    good_data = data['rows']
    data['rows'] = [[good_data[0][0], '', '', '']]
    reject(record, '4 filled cells')
    data['rows'] = good_data
    claim_record.validate(record)

    for case in ROUND2['results']:
        results.append(row('round2', case['type'], case['text'], case['source']))
        reject(record, 'claim type does not fit results')
        results.pop()
    results.extend([results[0]] * 3)
    reject(record, 'expected 1 to 6 claims')
    del results[-3:]
    effect = results[0]
    original_source = effect['source']
    for source in ROUND2['outside_sources']:
        effect['source'] = source
        reject(record, 'main table or key figure')
    effect['source'] = ROUND2['inside_sources']
    claim_record.validate(record)
    effect['source'] = original_source

    for slot, text, error in ROUND2['section_text']:
        rows = record['slots'][slot]
        original = rows[0]
        rows[0] = {**original, **row(original['id'], original['type'], text, original['source'])}
        reject(record, error)
        rows[0] = original
    for appendix in ROUND2['appendices']:
        data['rows'] = [[*good_data[0][:3], ROUND2['appendix_cell'].format(appendix)]]
        reject(record, 'main-text evidence')
    data['rows'] = good_data
    ordered = claim_record.validate(record)
    marked = '\n'.join(f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in ordered
                       if claim['type'] not in claim_record.EXHIBITS)
    rendered, trace = claim_record.check(record, marked)
    headings = claim_record.empirical_layout()['tables']['results']['ja']
    assert trace['pass'] and '| ' + ' | '.join(headings) + ' |' in rendered, trace
    revised = marked.replace(effect['text'], effect['text'][:-1] + ROUND2['inserted_exhibit'])
    _, trace = claim_record.check(record, revised)
    assert not trace['pass'] and 'main table or key figure' in trace['removed'][0]['reason'], trace
    print('FW3 flat tables, main exhibits and sections 3–4: round-2 cases rejected; paired cases passed')


def fw3_reading_instructions():
    root = FIXTURES.resolve().parents[2]
    literature = root / 'skills/econ-literature/references'
    paths = [EXEMPLAR.parent.parent / 'explain.md', literature / 'paper-reading.md', *sorted(literature.glob('read-*.md'))]
    topics = re.compile(r'\b(?:diagnostics|alternatives|premises|appendices|robustness|placebo)\b', re.I)
    assert topics.search(ROUND2['checklist']) and topics.search(ROUND2['instruction'])
    for path in paths:
        assert not (hit := topics.search(claim_record.text_file(root / path))), (path, hit[0])
    print('FW3 reading instructions: scope and checklist lint passed')


def fw3_model():
    record = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    model = record['slots']['model']
    cases = ROUND2['model']
    for slot, kind in (('model', 'mechanism'), ('estimation', 'estimator'),
                       ('results', 'mechanism'), ('policy_implication', 'implication')):
        claims = record['slots'][slot]
        for text in cases['assumptions']:
            claims.append(row('assumption', kind, text))
            reject(record, 'conditions stay out')
            claims.pop()
    for text, source, error in (
        (cases['balance'], '§III', 'main analysis'),
        (cases['exhibit_text'], '§III', 'economic mechanism'),
        (model[0]['text'], cases['exhibit_source'], 'economic mechanism'),
    ):
        model.append(row('exhibit-evidence', 'mechanism', text, source))
        reject(record, error)
        model.pop()
    model.append(row('invalid-type', 'comparison', model[0]['text']))
    reject(record, 'claim type does not fit model')
    model.pop()
    exemplar = claim_record.text_file(FIXTURES.parents[2] / EXEMPLAR)
    theory = exemplar.split('## 3. ', 1)[1].split('### ', 2)[1].split('\n\n', 1)[1]
    model[:] = [row(f'theory-{index}', 'mechanism', sentence)
                for index, (_, _, sentence, _) in enumerate(slop.sentence_spans(theory))]
    claim_record.validate(record)
    print('FW3 empirical theory: Adger’s assumptions and exhibits rejected; theory and F5a reasons passed')


def fw3_wording():
    policy = slop.delivery_policy()
    for name, old, new in ROUND2['precision']:
        assert any(rule['id'] == name and rule.get('advice')
                   for rule, _ in slop.prose_matches(old, policy, 'review')), old
        assert name not in {hit['rule'] for hit in slop.prose_problems(old, policy)}, old
        assert not (hits := slop.prose_problems(new, policy)), (new, hits)
        assert name not in {rule['id'] for rule, _ in slop.prose_matches(new, policy)}, new
        if name.endswith('-imprecision'):
            assert 'reading-prose-precision' in {hit['rule'] for hit in claim_record.prose_number_problems('## 4. Results\n\n' + old)}
            assert 'reading-prose-precision' not in {hit['rule'] for hit in claim_record.prose_number_problems('## 4. Results\n\n' + new)}
    for old, new in ROUND2['linking']:
        assert any(hit['rule'] == 'ja-connection-reading-verbs' and hit.get('advice')
                   for hit in slop.prose_problems(old, policy)), old
        assert not (hits := slop.prose_problems(new, policy)), (new, hits)
    for key in ('technical_linkage', 'physical_linkage'):
        assert not (hits := slop.prose_problems(ROUND2[key], policy)), hits
    technical = slop.prose_exemptions(ROUND2['technical_linkage'], policy)
    assert technical.get('ja-connection-construction'), technical
    for text in ROUND2['author_interpretation']:
        assert not (hits := claim_record.final_prose_problems(text, 'reading.md')), hits
    unattributed = ROUND2['unattributed_interpretation']
    assert 'ja-interpretive-treatment' in {rule['id'] for rule, _ in
                                          slop.prose_matches(unattributed, policy, 'review')}
    assert 'ja-interpretive-treatment' not in {hit['rule'] for hit in slop.prose_problems(unattributed, policy)}
    # The reading-specific publication check still checks attribution.
    assert 'ja-interpretive-treatment' in {hit['rule'] for hit in
                                          claim_record.final_prose_problems(unattributed, 'reading.md')}
    print('FW3 prose: readings-as-effects and imprecision proposed for review; technical uses passed')


def fw3_title_and_exemplars():
    transit = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    legacy = claim_record.read(FIXTURES / 'p15-heller-record.json')
    for record in (transit, legacy):
        absent = {key: value for key, value in record.items() if key != 'bibliography'}
        reject(absent, 'Record bibliography')
        for field, value in (('authors', []), ('year', '2024'), ('venue', '')):
            reject({**record, 'bibliography': {**record['bibliography'], field: value}}, 'Record bibliography')
        ordered = claim_record.validate(record)
        marked = '\n'.join(f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in ordered
                           if claim['type'] not in claim_record.EXHIBITS)
        body, trace = claim_record.check(record, marked)
        assert trace['pass'] and f"# {record['title']}\n\n{claim_record.bibliography_line(record)}" in body, trace
    metrics_and_theory = claim_record.read(FIXTURES / 'fr2-readings-ja.json')['records']
    for record, name in zip(metrics_and_theory, ('reading-theory-ja.md', 'reading-metrics-ja.md')):
        path = FIXTURES.parents[2] / EXEMPLAR.with_name(name)
        body = claim_record.text_file(path)
        hits = claim_record.final_prose_problems(body, path)
        assert not hits, (name, hits)
        assert body.count('\n## ') == 5 and body.split('\n\n')[2].startswith(('Alessandro', 'Henrik')), name
        verdict = body.split('\n## 5. ', 1)[1].split('\n\n')[1]
        assert len(list(slop.sentence_spans(verdict))) == 3, (name, verdict)
        prompt = claim_record.writer_prompt(record, claim_record.validate(record))
        assert prompt.split('\n\nSTYLE EXEMPLAR\n', 1)[1] == name + '\n' + body
    print('FW3 bibliography and exemplars: title blocks, P4, review, Japanese rhythm and writer selection passed')


def fw5_reading_lists():
    base = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    base['slots']['publication_verdict'][-1]['text'] = ROUND2['fw5_transit_verdict']
    legacy = claim_record.read(FIXTURES / 'p15-heller-record.json')
    for fixture in ROUND2['fw5_readings']:
        slot = fixture['slot']
        records = [row(f'fw5-{index}', fixture['type'], text, fixture['source'],
                       units=sorted(claim_record.units_in(text)))
                   for index, text in enumerate(fixture['sentences'])]
        record = deepcopy(base)
        record['slots'][slot] = records + [item for item in record['slots'][slot] if item['type'] in claim_record.EXHIBITS]

        def marked(record):
            return '\n'.join(f"{item['text']} <!-- c:{item['id']} -->" for _, item in claim_record.validate(record)
                             if item['type'] not in claim_record.EXHIBITS)

        draft = marked(record)
        flat_body, flat = claim_record.check(record, draft)
        hits = slop.delivery_rhythm(flat_body, 'reading.md', genre='reading_notes', include_review=True)
        assert any(hit['rule'] == 'ja-short-run' and hit['action'] == 'review' for hit in hits), hits
        expected = {'reading-paragraph-numbers'} if fixture['name'] == 'adger' else set()
        assert {hit['rule'] for hit in flat['flags']} == expected, (fixture['name'], flat)
        assert flat['pass'] == (not expected), (fixture['name'], flat)
        record['slot_rendering'] = {slot: 'list'}
        body, trace = claim_record.check(record, draft)
        assert trace['pass'], (fixture['name'], trace)
        assert trace['trace'] == flat['trace'], (fixture['name'], trace)
        assert f"{records[0]['text']}\n\n- " in body
        assert all(f"- {item['text']}" in body for item in records[1:])
        assert '<!-- c:' not in body
        assert not (hits := claim_record.final_prose_problems(body, 'reading.md')), hits
        invalid = deepcopy(record)
        invalid['slots'][slot].pop(0)
        reject(invalid, 'requires a lead claim and 3 to 6')
        if over := fixture.get('number_overflow'):
            _, invalid = claim_record.check(record, draft.replace(records[1]['text'], over))
            assert not invalid['pass'] and invalid['removed'][0]['code'] == 'too_many_numbers', invalid
            joined = draft.replace(records[1]['text'] + ' <!-- c:fw5-1 -->\n', '').replace('c:fw5-2', 'c:fw5-1,fw5-2')
            _, invalid = claim_record.check(record, joined)
            assert not invalid['pass'] and invalid['removed'][0]['code'] == 'combined_list_claims', invalid
            invalid = deepcopy(record)
            invalid['slots'][slot][-1]['rows'][0].pop()
            reject(invalid, '4 filled cells')

    deck = {**legacy, 'genre': 'reading_deck', 'slot_rendering': {'results': 'list'}}
    deck['slots']['results'] = [row(item['id'], 'comparison', item['text'], item['source']) for item in records]
    draft = marked(deck)
    for format_name, marker, suffix in (('beamer', r'\item ', '.tex'), ('quarto', '- ', '.qmd')):
        slides, trace = claim_record.check(deck, draft, format_name)
        assert trace['pass'] and all(marker + item['text'] in slides for item in records[1:]), trace
        assert '<!-- c:' not in slides
        assert not (hits := slop.delivery_rhythm(slides, 'reading' + suffix)), hits
    print('FW5 round-2 lists: Adger and Alsan, claim trace, numbers, tables, Beamer and Quarto passed')


def fw5_genre_lists():
    import research_meetings

    fixture = ROUND2['fw5_conduct']
    lead, bullets = fixture['lead'], fixture['bullets']
    body = lead + '\n\n' + bullets
    root = FIXTURES.resolve().parents[2]
    genres = claim_record.genres
    registry = genres.registry()['prose_lists']
    assert registry['rule'].split('#')[0] == 'runtime/WRITING.md'
    for genre, format_name in (('memo', 'markdown'), ('public_column', 'markdown'), ('paper', 'quarto'),
                               ('seminar', 'quarto'), ('short_talk', 'quarto')):
        slot = genres.genre_entry(genre, 'empirical')['required_slots'][1]
        meta = genres.document_marker(genre, 'empirical', 'ja', format_name, [])
        source = meta + '\n\n' + genres.render_rows([{'slot': slot, 'title': slot, 'body': body}], level=2)
        assert body in source and not (hits := slop.delivery_rhythm(source, 'document.md')), (genre, source)
        if registry['genres'][genre] == 'slide':
            two = meta + '\n\n' + bullets.rsplit('\n', 1)[0]
            assert not slop.delivery_rhythm(two, 'slides.qmd'), genre
    native_list = lead + '\n\n' + r'\begin{itemize}' + '\n' + bullets.replace('- ', r'\item ') + '\n' + r'\end{itemize}'
    assert not (hits := slop.delivery_rhythm(native_list, 'paper.tex')), hits
    meeting = {'title': 'FW5', 'sections': [{'id': 'findings', 'title': 'Results'}]}
    rendered = research_meetings.document_source(root, meeting, {'findings': body})
    assert body in rendered
    print('FW5 genre lists: memo, column, paper, seminar, short talk and meeting sources passed')


def fw7_round3():
    cases = claim_record.read(FIXTURES / 'fw7-round3-ja.json')
    record = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    results = record['slots']['results']
    table = next(claim for claim in results if claim['type'] == 'table')
    table['source'] = cases['main_table_result']['source']
    figure = next(claim for claim in results if claim['type'] == 'figure')
    results.remove(table)
    results.remove(figure)
    results[:0] = [table, figure]
    results.append(row('figure-result', 'estimate', figure['figure']['explanation'][1], figure['source']))
    record['slot_rendering'] = {'results': 'list'}
    for claim in cases['section_results']:
        results.append(claim)
        error = ('cite the main table or key figure in source' if claim['type'] == 'estimate'
                 else 'state the authors’ interpretation of the main results')
        reject(record, f'{claim["id"]}: {error}')
        results.pop()
    results.append(cases['main_table_result'])
    marked = '\n'.join(f"{claim['text']} <!-- c:{claim['id']} -->"
                       for _, claim in claim_record.validate(record) if claim['type'] not in claim_record.EXHIBITS)
    body, trace = claim_record.check(record, marked)
    assert trace['pass'] and f"- {cases['main_table_result']['text']}" in body, trace
    assert '<!-- c:' not in body
    print('FW7 results: six Moreno-Medina and Tuttle extensions rejected; main-table claim passed')

    for cells in cases['imprecise_rows']:
        table['rows'] = [cells]
        # An imprecise cell that also calls the series flat meets the unmeasured-judgment rule first.
        reject(record, ('ja-reading-imprecision', 'ja-unmeasured-result-judgment'))
    assert not slop.prose_problems(cases['precise_cell'])
    table['rows'] = [[*cases['imprecise_rows'][0][:-1], cases['precise_magnitude']]]
    claim_record.validate(record)
    print('FW7 magnitude: two Gonçalves cells rejected; signed estimate and standard error passed')

    for claim in cases['experiment_in_estimation']:
        record['slots']['estimation'].append(claim)
        reject(record, f'{claim["id"]}: claim type does not fit estimation')
        record['slots']['estimation'].pop()
    record['slots']['data'].append(cases['experiment_in_data'])
    claim_record.validate(record)
    print('FW7 estimation: two Moreno-Medina stimulus claims rejected; treatment arms passed in data')


def fw9_delivery():
    fixture = claim_record.read(FIXTURES / 'fw9-round4-ja.json')
    old = fixture['chalfin_delivered']
    hits = claim_record.delivery_mark_problems(old)
    assert [hit['line'] for hit in hits] == [33, 35, 36, 37, 106, 108, 109, 110], hits
    assert [hit for hit in claim_record.final_prose_problems(old, 'chalfin.md')
            if hit['rule'] == 'reading-claim-mark'] == hits
    assert all('claim_record.py render' in hit['advice'] for hit in hits)

    no_list = claim_record.read(FIXTURES / 'fr1-reading-ja.json')['record']
    words = ROUND1['publication_words']
    for claims in no_list['slots'].values():
        for item in claims:
            if item['id'] in words:
                item['text'] = words[item['id']]
    cases = [('chalfin', fixture['chalfin'], 38, 8),
             ('moreno', fixture['moreno'], 31, 10),
             ('transit', no_list, None, 0)]
    with TemporaryDirectory(prefix='ers-fw9-') as temporary:
        directory = Path(temporary)
        for name, record, mark_count, list_count in cases:
            ordered = claim_record.validate(record)
            entries = [(slot, item) for slot, item in ordered if item['type'] not in claim_record.EXHIBITS]
            draft = '\n'.join(f"{item['text']} <!-- c:{item['id']} -->" for _, item in entries) + '\n'
            source = directory / (name + '-record.json')
            source.write_text(json.dumps(record, ensure_ascii=False), encoding='utf-8')
            writer = directory / 'writer.md'
            writer.write_text(draft, encoding='utf-8')
            for _, item in ordered:
                if item['type'] == 'figure':
                    (directory / item['figure']['file']).write_bytes(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR')
            output = directory / (name + '.md')
            marked = directory / (name + '-marked.md')
            command = [sys.executable, str(Path(claim_record.__file__).resolve()), 'render', str(source),
                       record['genre'], record['language'], '--output', str(output)]
            env = {**os.environ, 'PLUGIN_DATA': str(directory / 'state'),
                   'ERS_CLAIM_WRITER': shlex.join([sys.executable, '-c',
                       'import sys; from pathlib import Path; sys.stdout.write(Path(sys.argv[1]).read_text(encoding="utf-8"))',
                       str(writer)])}
            rendered = subprocess.run(command, env=env, text=True, capture_output=True)
            assert rendered.returncode == 0, rendered.stdout + rendered.stderr
            assert marked.read_text(encoding='utf-8') == draft
            assert draft.count('<!-- c:') == (mark_count if mark_count is not None else len(entries))
            assert sum(slot in record.get('slot_rendering', {}) for slot, _ in entries) == list_count
            body = output.read_text(encoding='utf-8')
            assert '<!-- c:' not in body
            assert bool(re.search(r'^- ', body, re.M)) == bool(list_count)
            assert not claim_record.final_prose_problems(body, output)
            checked, trace = claim_record.check(record, marked.read_text(encoding='utf-8'))
            assert trace['pass'] and checked == body, trace
    print('FW9 round-4 delivery: Chalfin 0/38, Moreno 0/31 (10 list claims), reading without lists passed; old Chalfin rejected')


def fz3_standard():
    """The second content standard: a verdict with gap, design, consequence and status; required types; tense; heading."""
    record = claim_record.read(FIXTURES / 'fz3-standard-ja.json')['record']
    ordered = claim_record.validate(record)
    marked = '\n'.join(f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in ordered
                       if claim['type'] not in claim_record.EXHIBITS)
    body, trace = claim_record.check(record, marked)
    assert trace['pass'] and '## 5. トップジャーナルに載りそうか' in body, trace
    published = deepcopy(record)
    published['publication_status'] = 'published'
    published['bibliography']['venue'] = 'Review of Economic Studies'
    published['slots']['publication_verdict'][-1]['text'] = '本論文はReview of Economic Studiesに載り，実際の逮捕から判断の価値を推定した点が，その貢献に当たる．'
    published_body, published_trace = claim_record.check(
        published, '\n'.join(f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in claim_record.validate(published)
                             if claim['type'] not in claim_record.EXHIBITS))
    assert published_trace['pass'] and '## 5. なぜトップジャーナルに載ったか' in published_body, published_trace

    def verdict(record, subtype):
        return next(claim for claim in record['slots']['publication_verdict'] if claim['subtype'] == subtype)

    invalid = deepcopy(record)
    gap = verdict(invalid, 'gap')
    gap['text'], gap['numbers'] = '警察官が逮捕の費用を見積もって逮捕を選ぶ判断は，これまでの研究で残された．', []
    reject(invalid, 'the gap names a prior study with its year')
    invalid = deepcopy(record)
    invalid['slots']['publication_verdict'] = [claim for claim in invalid['slots']['publication_verdict']
                                               if claim['subtype'] != 'consequence']
    reject(invalid, 'give gap, design, consequence and status claims in that order')
    invalid = deepcopy(record)
    design = verdict(invalid, 'design')
    design['text'], design['numbers'] = 'ダラス警察の勤務表は，逮捕の費用が約35%変わる状況を作り，逮捕後の有罪率までその効果を確かめられる．', ['35%']
    design['units'] = sorted(claim_record.units_in(design['text']))
    reject(invalid, 'the publication verdict repeats a result or an exhibit')
    invalid = deepcopy(record)
    verdict(invalid, 'status')['text'] = '本論文は実際の逮捕から判断の価値を推定した点が，一流の経済誌が求める貢献に当たる．'
    reject(invalid, 'the status names the venue NBER Working Paper')
    invalid = deepcopy(record)
    invalid['slots']['economic_value'] = [claim for claim in invalid['slots']['economic_value'] if claim['type'] != 'question']
    reject(invalid, 'economic_value: record required types: question')
    invalid = deepcopy(record)
    invalid['slots']['case_selection'] = [claim for claim in invalid['slots']['case_selection'] if claim['type'] != 'mechanism']
    reject(invalid, 'case_selection: record required types: mechanism')
    invalid = deepcopy(record)
    invalid['publication_status'] = 'accepted'
    reject(invalid, 'publication_status: choose')

    present = marked.replace('勤務の中ほどより約35%低かった．', '勤務の中ほどより約35%低い．')
    assert present != marked
    _, trace = claim_record.check(record, present)
    assert any(item.get('code') == 'claim_content' and 'past form' in item.get('reason', '')
               for item in trace['removed']), trace
    print('FZ3 second content standard: verdict types, venue, required types, past form and headings by status passed')


def fz4_native_style():
    """Report native-style diagnostics for the selected genre, without blocking a reading."""
    old = claim_record.read(FIXTURES / 'fw9-round4-ja.json')['chalfin_delivered']
    hits = slop.delivery_rhythm(old, 'chalfin.md', genre='reading_notes', include_review=True)
    expected = {'ja-author-subject', 'ja-connective-share', 'ja-ending-copula', 'ja-passive-share'}
    found = {hit['rule'] for hit in hits if hit['rule'] in expected}
    assert found == expected, (found, hits)
    assert all(hit.get('advice') and hit['action'] == 'review' and hit['metrics']['denominator'] >= 20
               for hit in hits if hit['rule'] in expected), hits
    assert expected.isdisjoint(hit['rule'] for hit in slop.delivery_rhythm(old, 'chalfin.md', genre='reading_notes'))
    for name in ('reading-exemplar-empirical-ja.md', 'reading-theory-ja.md', 'reading-metrics-ja.md'):
        path = FIXTURES.parents[2] / EXEMPLAR.with_name(name)
        native = {hit['rule'] for hit in slop.delivery_rhythm(claim_record.text_file(path), path,
                                                            genre='reading_notes', include_review=True)
                  if hit['rule'] in expected | {'ja-ending-past'}}
        assert not native, (name, native)
    print('FZ4 native-style composition: diagnostic rates for author openers, connectives, passives and endings reported')


def main():
    record_path = FIXTURES / 'p15-heller-record.json'

    old = FIXTURES / 'p15-heller-old.md'
    record = claim_record.read(record_path)
    ordered = claim_record.validate(record)
    assert len(ordered) == 28
    baseline = regulated_prose.compare_deliverables(old, old)['old']
    # The legacy comparison counts blocking forms. The reclassified wording
    # remains detectable for editorial review, without requiring its deletion.
    assert baseline == {'block': 1, 'forms': {},
                        'prerequisites': {'必要': 0, '要る': 0, 'その他': 0}}, baseline
    original = old.read_text(encoding='utf-8')
    policy = slop.delivery_policy()
    candidates = list(slop.prose_matches(original, policy, 'review'))
    assert {rule['id'] for rule, _ in slop.prose_matches(original, policy, 'flag')} == {
        'ja-connection-construction'}
    forms = Counter(rule['id'] for rule, _ in candidates)
    expected = {'ja-prerequisite-deferral': 9, 'ja-separate-classification': 3,
                'ja-placement-predicate': 2, 'ja-entry-predicate': 5, 'ja-concession-review': 1,
                'ja-estimate-reservation': 1, 'ja-money-reservation': 1, 'ja-data-boundary-reservation': 1,
                'ja-distanced-argument': 2, 'ja-distanced-report': 2, 'ja-conditional-choice': 1,
                'ja-preemptive-explanation': 1, 'ja-simultaneous-concession': 1,
                'ja-reading-method-calque': 1, 'ja-vertical-reading-calque': 1,
                'ja-infer-reading-calque': 1, 'ja-takeaway-calque': 1}
    assert {name: forms[name] for name in expected} == expected, forms
    prerequisites = Counter(original[slice(*slop.match_span(rule, match))]
                            for rule, match in candidates if rule['id'] == 'ja-prerequisite-deferral')
    assert prerequisites == {'必要': 7, '要る': 2}, prerequisites

    for field, value, message in (
        ('type', 'reservation', 'invalid claim type'),
        ('source', '', 'cite a section, table or figure'),
        ('numbers', [], 'list every numeric occurrence'),
    ):
        invalid = deepcopy(record)
        invalid['slots']['question'][0][field] = value
        reject(invalid, message)
    invalid = deepcopy(record)
    invalid['slots']['question'] *= 3
    reject(invalid, 'expected 1 to 2 claims')
    invalid = deepcopy(record)
    del invalid['slots']['identification']
    reject(invalid, 'Record the required slots: identification')

    lines = [f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in ordered]
    good = '\n'.join(lines)
    body, trace = claim_record.check(record, good)
    assert trace['pass'] and len(trace['trace']) == len(ordered), trace
    assert '<!-- c:' not in body
    extra = '市はバスを走らせる。'
    question = record['slots']['question'][0]['text']
    for draft, code in (
        (extra + '\n' + good, 'untraced_sentence'),
        (good + '\n' + lines[0], 'duplicate_marker'),
        (good.replace(question, 'シカゴの警察記録から銃撃被害のリスクが高い人を見つけられるか。', 1), 'number_mismatch'),
        (good.replace(question, '市が今後18か月に走らせるバスは青い。', 1), 'low_overlap'),
    ):
        body, report = claim_record.check(record, draft)
        assert not report['pass'] and [hit['code'] for hit in report['removed']] == [code], report
        assert '<!-- c:' not in body and extra not in body

    path = 'p15-repair.md'
    fact = '一方、運賃の引き下げでバスの乗客が増える。'
    retained = '市は郊外の住民が駅までバスで移動できるように路線を延長した。'
    cleaned, (report,) = slop.fix_deliverables(fact + ' ' + retained, path)
    assert cleaned == fact + ' ' + retained and not report.get('deletion'), report
    filler = '念のため断っておく。'
    source = filler + ' ' + retained
    cleaned, (report,) = slop.fix_deliverables(source, path)
    assert cleaned == source and report['deletion']['deleted'] == [filler], report
    assert report['deletion']['proposed_text'] == retained, report
    prior = {path: report['deletion']}
    for repeat in (filler, '念のためお断りしておく。'):
        cleaned, (report,) = slop.fix_deliverables(repeat + ' ' + retained, path, previous=prior)
        assert cleaned == repeat + ' ' + retained, report
        assert [hit['text'] for hit in report['review'] if hit['rule'] == 'prose-paraphrase-return'] == [repeat], report
        assert 'prose-paraphrase-return' not in {hit['rule'] for hit in report['flagged']}, report
    _, (report,) = slop.fix_deliverables(retained, path, previous=prior)
    assert not report['flagged'], report
    print('P15 claim record, old-explainer forms, trace and deletion-first repair: passed')
    f5a(record, good)
    fr1()
    fr2()
    fw1_verdicts()
    fw1_magnitudes()
    fw1_prose_numbers()
    fw1_final_prose()
    fw1_table_units()
    fw1_replacements()
    fw1_assumption_slot()
    fw1_exemplar()
    fw3_structure()
    fw3_reading_instructions()
    fw3_model()
    fw3_wording()
    fw3_title_and_exemplars()
    fw5_reading_lists()
    fw5_genre_lists()
    fw7_round3()
    fw9_delivery()
    fz3_standard()
    fz4_native_style()


if __name__ == '__main__':
    main()
