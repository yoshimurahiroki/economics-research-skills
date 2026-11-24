#!/usr/bin/env python3
"""Check the claim validator, trace, and deletion-first repair."""
from copy import deepcopy
from fnmatch import fnmatchcase
from pathlib import Path

import claim_record
import regulated_prose
import slop


FIXTURES = Path(__file__).parent / 'tests/fixtures'


def reject(record, message):
    try:
        claim_record.validate(record)
    except ValueError as exc:
        assert message in str(exc), str(exc)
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
        ('interpretation', 'mechanism', '住宅価格を動かす他の要因との独立が因果解釈の条件である。', 'conditions belong'),
        ('results', 'estimate', '密度検定で境界の両側を比べる。', 'design diagnostics'),
        ('interpretation', 'mechanism', record['slots']['summary'][0]['text'].replace('達した', '達する'), 'restatement'),
        ('publication_verdict', 'verdict', '住宅価格の上昇率への換算では四半期固定効果を使う。', 'near the conclusion'),
        ('interpretation', 'mechanism', '予測の限界や注意点も網羅する。', 'editorial evaluation'),
        ('interpretation', 'mechanism', '識別戦略には説得力がある。', 'editorial evaluation'),
        ('policy_implication', 'implication', '推定値は住宅価格に反映された部分である。', 'ja-result-limitation'),
    ):
        invalid = deepcopy(record)
        invalid['slots'][slot] = [row('confession', kind, text)]
        reject(invalid, error)

    valid = deepcopy(record)
    valid['slots']['model'].append(row('assumption', 'mechanism', 'モデルでは世帯間の誤差は独立に分布する。'))
    valid['slots']['results'][0] = row('test', 'test', '著者の検定は二つの係数が等しいという仮定を棄却した。')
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
    for phrase in ('価格を動かす', '処置を動かす', '結果を動かす', '反映された部分', 'に限られる',
                   'の範囲で', 'に限った', '一部に過ぎない'):
        assert any(rule['id'] in {'ja-variable-move-calque', 'ja-result-limitation'}
                   for rule, _ in slop.prose_matches('結果は' + phrase + '。', lexicon, 'flag')), phrase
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
    lines['choice'] = fixture['combined'] + ' <!-- c:choice,service -->'
    del lines['service']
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
        (good.replace('c:choice,service', 'c:choice,missing'), 'unknown_marker'),
        (good.replace('c:choice,service', 'c:choice,choice'), 'duplicate_marker'),
        (good.replace(record['slots']['results'][0]['text'], fixture['too_many']),
         'too_many_numbers'),
        (good.replace(record['slots']['results'][0]['text'], fixture['unrelated']), 'low_overlap'),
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
        hits = slop.delivery_rhythm(text, 'reading.md')
        assert [hit['rule'] for hit in hits] == ['ja-read-calque'] and fixture['interpret'] in hits[0]['advice']
    for text in fixture['hedges']:
        assert 'ja-r3-hedges' in {rule['id'] for rule, _ in slop.prose_matches(text, lexicon, 'flag')}
    assert [hit['rule'] for hit in slop.opening_runs(fixture['opening_run'])] == ['ja-opening-run']
    for text in fixture['clean']:
        assert not (hits := slop.delivery_rhythm(text, 'reading.md')), hits
        assert not (hits := list(slop.prose_matches(text, lexicon, 'flag'))), hits
    print('FR2 theory and econometrics layouts, exhibits, result units and prose fixtures: passed')


def main():
    record_path = FIXTURES / 'p15-heller-record.json'
    old = FIXTURES / 'p15-heller-old.md'
    record = claim_record.read(record_path)
    ordered = claim_record.validate(record)
    assert len(ordered) == 28
    baseline = regulated_prose.compare_deliverables(old, old)['old']
    assert baseline['block'] > 0
    assert baseline['forms'] and all(baseline['forms'].values()), baseline
    assert baseline['prerequisites'] == {'必要': 7, '要る': 2, 'その他': 0}, baseline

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
    bad = '一方、運賃の引き下げでバスの乗客が増える。'
    retained = '市は郊外路線を延長した。'
    cleaned, (report,) = slop.fix_deliverables(bad + ' ' + retained, path)
    assert cleaned == retained and report['deletion']['deleted'] == [bad], report
    prior = {path: report['deletion']}
    _, (report,) = slop.fix_deliverables(retained + '\n\n運賃の引き下げでバスの乗客が増えた。', path, previous=prior)
    assert {hit['rule'] for hit in report['flagged']} == {'prose-paraphrase-return'}, report
    _, (report,) = slop.fix_deliverables(retained, path, previous=prior)
    assert not report['flagged'], report
    print('P15 claim record, old-explainer forms, trace and deletion-first repair: passed')
    f5a(record, good)
    fr1()
    fr2()
    for name, expected in (('fail', ['ja-da-ending']), ('pass', [])):
        path = FIXTURES / f'fz1-da-{name}-ja.md'
        hits = slop.delivery_rhythm(path.read_text(encoding='utf-8'), path)
        assert [hit['rule'] for hit in hits] == expected, (path, hits)
        print(f'FZ1 ja-da-ending {name} fixture: passed')


if __name__ == '__main__':
    main()
