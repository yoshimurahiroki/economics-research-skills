"""Fixed worksheet and rubric fixtures for formulation."""
from copy import deepcopy
import importlib.util
import json
import re
import sys
from pathlib import Path

from formulation import HARD, PACKET, SCORE_PRIORITY, STAGES, validate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EXAMPLES = ROOT / 'skills/econ-design/examples'
WORKSHEET = EXAMPLES / 'formulation-worksheet.md'


def replace(text, gate, row):
    pattern = rf'(?m)^G{gate}: .*\n'
    replacement = '' if row is None else f'G{gate}: {json.dumps(row, ensure_ascii=False)}\n'
    return re.sub(pattern, lambda _: replacement, text)


def check_worksheet(text):
    records = {int(gate): json.loads(value) for gate, value in re.findall(r'^G(\d+): (.+)$', text, re.M)}
    ledger = re.findall(r'^\| S[12] \|.*?\| (\d+) / (\d+) \| (\d+) \|$', text, re.M)
    assert len(ledger) == 2
    costs = [tuple(map(int, row)) for row in ledger]
    before = sum(benefit >= old for old, _, benefit in costs)
    after = sum(benefit >= new for _, new, benefit in costs)
    assert (before, after) == (2, 1)
    assert records[8]['predictions'][0]['direction'] == f'−{before - after} store'
    assert set(records) == set(range(12))
    assert validate(text, required=True) == []
    template = (ROOT / 'runtime/WORKSHEET.md').read_text()
    assert validate(template) == []
    assert validate(template, required=True)[0].startswith('G0:')
    for gate in range(12):
        missing = replace(text, gate, None)
        errors = validate(missing, required=(gate == 9))
        if gate == 9:
            assert errors and all(error.startswith('G9:') for error in errors), errors
        else:
            assert errors[0].startswith(f'G{gate}:'), gate
        if STAGES[gate] > 1:
            assert not validate(missing, upto=STAGES[gate]-1), gate

    def check_change(gate, mutate, reason):
        row = deepcopy(records[gate])
        mutate(row)
        assert any(f'G{gate}:' in problem and reason in problem
                   for problem in validate(replace(text, gate, row))), (gate, reason)

    check_change(0, lambda r: r.update(route='Z'), 'input route')
    check_change(1, lambda r: r['facts'][0].update(verification='unverified'), 'sourced F')
    check_change(2, lambda r: r.update(facts=['F99']), 'unknown facts')
    check_change(3, lambda r: r['questions'][1].update(axis='response'), 'question axes')
    check_change(4, lambda r: r.update(endogenous=r['exogenous']), 'variables once')
    check_change(5, lambda r: r['mechanisms'].pop(), '3–3 rows')
    check_change(5, lambda r: r['mechanisms'][1].update(
        margin=r['mechanisms'][0]['margin'], choice=r['mechanisms'][0]['choice']), 'own margin')
    check_change(6, lambda r: r['candidates'][0]['hard'].update(H5=False), 'Q02')
    check_change(6, lambda r: r['candidates'][0]['scores'].update(M=1), 'Q02')
    check_change(6, lambda r: r['candidates'][0]['scores'].update(O=0), 'Q02')
    check_change(6, lambda r: r['candidates'][0]['scores'].update(N=1), 'zero without evidence')
    check_change(6, lambda r: r['candidates'][0]['scores'].update(N=True), 'from 0 to 2')
    check_change(6, lambda r: r['candidates'][0]['discriminators'].pop(), 'contrast for each D point')

    def change_tie(row):
        row['candidates'][1]['scores'].update(D=2, O=1)
        row['candidates'][1]['discriminators'].append('program receipts at the same baseline stock gap')
        row['candidates'][0]['scores']['D'] = 1

    check_change(6, change_tie, 'Q02')
    check_change(7, lambda r: r['expressions'][0]['symbols'].append('undefined'), 'unknown symbols')
    check_change(7, lambda r: r.pop('threshold'), 'supply an object')
    check_change(7, lambda r: r.update(method='continuous'), 'supply an object')
    check_change(8, lambda r: r['predictions'][1].update(kind='level'), 'incidental prediction')
    check_change(8, lambda r: r['predictions'][0].update(mechanisms=['H99']), 'unknown')
    check_change(9, lambda r: r['tests'].pop(), 'each pair')
    check_change(9, lambda r: r['tests'][0]['rivals'][0].update(contrast=r['tests'][0]['rivals'][1]['contrast']),
                 'contrasting predictions')
    check_competing_predictions(text, records[9])
    check_change(10, lambda r: r.update(evidence=r['evidence'][:1]), 'discriminating prediction')
    check_change(10, lambda r: r['propositions'][-1].update(level='L3'), 'estimand')
    check_change(11, lambda r: r['checks']['J06'].update(status='na'), 'requires pass')
    check_change(11, lambda r: r['checks'].pop('J12'), 'twelve packet')
    check_change(11, lambda r: r['next'].update(target=''), 'target')
    misplaced = replace(text, 7, None) + '\nG7: ' + json.dumps(records[7]) + '\n'
    assert validate(misplaced)[0].startswith('G7: save one record')
    duplicate = text.replace('G0: {', 'G0: {"route": "A", ', 1)
    assert validate(duplicate)[0] == 'G0: use distinct JSON keys'
    return records


def check_competing_predictions(text, record):
    # A contrast is a planned discriminator, not evidence that a mechanism
    # has been identified. The existing worksheet has both dispositions.
    pending = deepcopy(record)
    test = pending['tests'][0]
    test['verdict'] = 'requires_evidence'
    test.pop('observed')
    test.pop('winning_mechanism')
    assert validate(replace(text, 9, pending), upto=3) == []

    def rejects(mutate, reason):
        candidate = deepcopy(record)
        mutate(candidate['tests'][0])
        errors = validate(replace(text, 9, candidate), upto=3)
        assert any(error.startswith('G9:') and reason in error for error in errors), errors

    rejects(lambda t: t.update(predictions=['P99', 'P04']), 'unknown')
    rejects(lambda t: t.update(predictions=['P02']), 'both rivals')
    rejects(lambda t: t.pop('observed'), 'supply observed')
    rejects(lambda t: t.update(winning_mechanism='H03'), 'tested mechanism')
    rejects(lambda t: t['rivals'][0].update(contrast=t['rivals'][1]['contrast']),
            'contrasting predictions')


def check_rubric():
    text = (ROOT / 'skills/econ-design/references/formulation.md').read_text(encoding='utf-8')
    _, _, section = text.partition('\n## Rubric examples\n')
    table = section.partition('\n## ')[0]
    examples = re.findall(r'^\| (G[0-9A-Z-]+) \| `([^`\n]+)` \| `([^`\n]+)` \|$', table, re.M)
    expected = {*(f'G6-{key}' for key in (*HARD, *SCORE_PRIORITY)), *(f'G11-{key}' for key in PACKET),
                'G0', 'G1', 'G2', 'G4', 'G5', 'G7', 'G8', 'G9', 'G10'}
    assert {key for key, _, _ in examples} == expected and len(examples) == len(expected)
    assert all(positive != negative for _, positive, negative in examples)
    return len(examples)


def check_catalog():
    from scripts.route_registry import load_routes, read_selected

    routes = load_routes(ROOT)

    def read_route(stage, conditions=()):
        result = read_selected(routes, ROOT, 'econ-design:design', stage=stage,
                               conditions=conditions)
        parts = [result['text']]
        while result['next_offset'] is not None:
            result = read_selected(routes, ROOT, 'econ-design:design', stage=stage,
                                   conditions=conditions, offset=result['next_offset'],
                                   expected_hash=result['content_sha256'])
            parts.append(result['text'])
        return ''.join(parts)

    for condition, stage, heading in [
        ('formulation_situation', 'contract', 'G0–G1'),
        ('formulation_question', 'contract', 'G2–G6'),
        ('formulation_model', 'compose', 'G7–G9'),
        ('formulation_evidence', 'compose', 'G10–G11'),
    ]:
        text = read_route(stage, (condition,))
        assert f'## {heading}' in text, condition
        assert sum(f'## {tag}' in text for tag in ('G0–G1','G2–G6','G7–G9','G10–G11')) == 1, condition
    ordinary = read_route('contract')
    assert '## G2–G6' not in ordinary
    table = (ROOT / 'skills/econ-design/references/formulation-models.md').read_text()
    routes_by_model = {}
    for trigger, primary, rivals in re.findall(r'^\| (.+?) \| (M[\dM/]+) \| (M[\dM/]+) \|', table, re.M):
        for model in primary.split('/'):
            routes_by_model.setdefault(model, []).append(trigger)
        for model in rivals.split('/'):
            assert re.fullmatch(r'M[0-9]{2}', model), model
    base = ROOT / 'skills/econ-knowledge/references'
    spec = importlib.util.spec_from_file_location('formulation_knowledge', ROOT / 'skills/econ-knowledge/scripts/knowledge.py')
    knowledge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(knowledge)
    reader = knowledge.Reader(base)
    contracts = {record['id']: record for record in json.loads((base / 'model-contracts.json').read_text())['contracts']}
    assert set(routes_by_model) == {f'M{i:02}' for i in range(1, 31)}
    for model, triggers in routes_by_model.items():
        owner = contracts[f'MC-form-{model}']['owner']
        body = reader.units([owner], only=[owner])['units'][0]['body']
        assert all(trigger in body for trigger in triggers), model
    return len(routes_by_model)


if __name__ == '__main__':
    text = WORKSHEET.read_text(encoding='utf-8')
    records = check_worksheet(text)
    print(f'Formulation: {len(records)} worksheet gates, {check_rubric()} rubric pairs, {check_catalog()} model routes')
