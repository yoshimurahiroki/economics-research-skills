#!/usr/bin/env python3
"""Check the binding of claims to their sources and numbers, and the rejection of unbound claims."""
from copy import deepcopy
from pathlib import Path

import claim_record


FIXTURES = Path(__file__).parent / 'tests/fixtures'
ROUND1 = claim_record.read(FIXTURES / 'fw1-round1-ja.json')


def reject(record, message):
    try:
        claim_record.validate(record)
    except ValueError as exc:
        assert message in str(exc), str(exc)
    else:
        raise AssertionError(f'Accepted invalid record: {message}')


def row(key, kind, text, source='§III', **fields):
    return {'id': key, 'type': kind, 'text': text, 'source': source, 'numbers': claim_record.numbers(text), **fields}


def marked(record):
    return '\n'.join(f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in claim_record.validate(record)
                     if claim['type'] not in claim_record.EXHIBITS)


def check_codes(record, drafts):
    for draft, code in drafts:
        _, report = claim_record.check(record, draft)
        assert not report['pass'] and [hit['code'] for hit in report['removed']] == [code], (code, report)


def heller():
    """Claim fields, trace and the rejection of untraced, repeated or mismatched claims."""
    record = claim_record.read(FIXTURES / 'p15-heller-record.json')
    ordered = claim_record.validate(record)
    assert len(ordered) == 28
    for field, value, message in (
        ('type', 'reservation', 'invalid claim type'),
        ('source', '', 'cite a section, table or figure'),
        ('numbers', [], 'list every numeric occurrence'),
    ):
        invalid = deepcopy(record)
        invalid['slots']['question'][0][field] = value
        reject(invalid, message)
    # One run names every invalid claim: two broken sources give two problems.
    invalid = deepcopy(record)
    broken = [claim['id'] for slot in ('question', 'summary') for claim in invalid['slots'][slot][:1]]
    for slot in ('question', 'summary'):
        invalid['slots'][slot][0]['source'] = ''
    try:
        claim_record.validate(invalid)
    except ValueError as exc:
        assert all(f'{key}: cite a section, table or figure' in str(exc) for key in broken), str(exc)
    else:
        raise AssertionError('Accepted two invalid sources')
    invalid = deepcopy(record)
    invalid['slots']['question'] *= 3
    reject(invalid, 'expected 1 to 2 claims')
    invalid = deepcopy(record)
    del invalid['slots']['identification']
    reject(invalid, 'Record the required slots: identification')

    lines = [f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in ordered]
    good = '\n'.join(lines)
    body, trace = claim_record.check(record, good)
    assert trace['pass'] and len(trace['trace']) == len(ordered) and '<!-- c:' not in body, trace
    question = record['slots']['question'][0]['text']
    check_codes(record, (
        ('市はバスを走らせる。\n' + good, 'untraced_sentence'),
        (good + '\n' + lines[0], 'duplicate_marker'),
        (good.replace(question, 'シカゴの警察記録から銃撃被害のリスクが高い人を見つけられるか。', 1), 'number_mismatch'),
        (good.replace(question, '市が今後18か月に走らせるバスは青い。', 1), 'low_overlap'),
    ))
    # An equation in the draft must equal the recorded equation.
    equation = record['slots']['estimation'][0]['text']
    check_codes(record, ((good.replace(equation, equation.replace('=G', '=2G')), 'equation_mismatch'),))
    invalid = deepcopy(record)
    invalid['slots']['estimation'] = [row('method', 'data', '著者は予測誤差を評価した。')]
    reject(invalid, 'Record a display equation in estimation')


def reading():
    """A reading record binds each sentence to claims; one marker may cite several claims."""
    fixture = claim_record.read(FIXTURES / 'fr1-reading-ja.json')
    record = fixture['record']
    ordered = claim_record.validate(record)
    lines = {claim['id']: f"{claim['text']} <!-- c:{claim['id']} -->" for _, claim in ordered
             if claim['type'] not in claim_record.EXHIBITS}
    separate = '\n'.join(lines.values())
    lines['effect'] = ROUND1['combined_results'] + ' <!-- c:effect,mechanism -->'
    del lines['mechanism']
    good = '\n'.join(lines.values())
    _, report = claim_record.check(record, good)
    assert report['pass'] and len(report['trace']) == len(ordered), report
    check_codes(record, (
        (fixture['untraced'] + '\n' + good, 'untraced_sentence'),
        (good.replace('c:effect,mechanism', 'c:effect,missing'), 'unknown_marker'),
        (good.replace('c:effect,mechanism', 'c:effect,effect'), 'duplicate_marker'),
        (separate.replace(lines['choice'] + '\n' + lines['service'], fixture['combined'] + ' <!-- c:choice,service -->'),
         'combined_topics'),
        (separate.replace(record['slots']['results'][0]['text'], fixture['too_many']), 'too_many_numbers'),
        (separate.replace(record['slots']['results'][0]['text'], fixture['unrelated']), 'low_overlap'),
    ))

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
    invalid['slots']['publication_verdict'].append(row('extra', 'verdict', fixture['extra_verdict']))
    reject(invalid, 'expected 1 to 3 claims')
    invalid = deepcopy(record)
    invalid['slots']['economic_policy'][1]['topic'] = 'economics'
    reject(invalid, 'one economics claim and one policy claim')


def readings():
    """Theory and econometrics records: trace, required claim types and table values bound to source units."""
    fixture = claim_record.read(FIXTURES / 'fr2-readings-ja.json')
    for record in fixture['records']:
        layout = claim_record.framework_layout(record)
        ordered = claim_record.validate(record)
        _, report = claim_record.check(record, marked(record))
        assert report['pass'] and len(report['trace']) == len(ordered), report
        for slot, kinds in layout['required_types'].items():
            for kind in kinds:
                invalid = deepcopy(record)
                invalid['slots'][slot] = [claim for claim in invalid['slots'][slot] if claim['type'] != kind]
                reject(invalid, 'required types: ' + kind if invalid['slots'][slot] else 'required slots: ' + slot)
        invalid = deepcopy(record)
        equation = next(claim for claims in invalid['slots'].values() for claim in claims if claim['type'] == 'equation')
        equation['symbols'].pop()
        reject(invalid, 'undefined equation symbols')
    metrics = fixture['records'][1]
    for estimate in fixture['invalid_estimates']:
        invalid = deepcopy(metrics)
        table = next(claim for claim in invalid['slots']['results'] if claim['type'] == 'table')
        table['rows'][0][2] = estimate
        reject(invalid, 'source unit')


def main():
    heller()
    print('P15 claim record: fields, trace, untraced, repeated and mismatched claims, equations')
    reading()
    print('FR1 reading record: union trace, old claims, required slots and types, symbols')
    readings()
    print('FR2 theory and econometrics records: trace, required types, source units')


if __name__ == '__main__':
    main()
