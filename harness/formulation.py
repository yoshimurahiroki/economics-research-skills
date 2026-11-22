"""Validate formulation records shared by the worksheet and evaluation contract."""
import json
import re
from itertools import combinations

STAGES = (1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 4, 4)
AXES = ('existence', 'response', 'heterogeneity', 'interaction', 'counterfactual')
SCORE_PRIORITY = 'DMIPON'
HARD = tuple(f'H{i}' for i in range(1, 7))
PACKET = tuple(f'J{i:02}' for i in range(1, 13))
MODEL_IDS = {f'M{i:02}' for i in range(1, 31)}
OBSERVATIONS = ('observed', 'institutional', 'speaker_claim', 'assumption', 'hypothesis', 'value_judgment')
PREDICTIONS = ('level', 'comparative', 'heterogeneity', 'dynamic', 'incidental', 'welfare')
LEVELS = ('L0', 'L1', 'L2', 'L3', 'L4')
RECORD = re.compile(r'^\s*(G(?:[0-9]|1[01]))\s*:\s*(.*)$')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(row, names):
    require(isinstance(row, dict), 'supply an object')
    for key in names.split():
        value = row.get(key)
        require(isinstance(value, str) and bool(value.strip()), f'supply {key}')
    return row


def rows(value, names, low=1, high=None):
    require(isinstance(value, list) and len(value) >= low and (high is None or len(value) <= high),
            f'expected {low}–{high} rows' if high is not None else f'expected at least {low} rows')
    return [fields(row, names) for row in value]


def tokens(value, name, low=1):
    require(isinstance(value, list) and len(value) >= low
            and all(isinstance(x, str) and x.strip() for x in value), f'supply {name}')
    require(len(set(value)) == len(value), f'use unique entries in {name}')
    return set(value)


def index(value, pattern, names, low=1, high=None):
    result = {}
    for row in rows(value, 'id ' + names, low, high):
        key = row['id']
        require(re.fullmatch(pattern, key) and key not in result, f'use a unique {pattern} ID: {key}')
        result[key] = row
    return result


def compare(record, key, target):
    links = tokens(record.get(key), key)
    require(links <= target.keys(), f'unknown {key}: {sorted(links - target.keys())}')
    return links


def rank(scores):
    return (sum(scores.values()), *(scores[key] for key in SCORE_PRIORITY))


def eligible(row):
    scores = row['scores']
    return (all(row['hard'].values()) and scores['P'] >= 1 and scores['M'] == 2
            and scores['D'] >= 1 and scores['I'] >= 1 and sum(scores.values()) >= 9)


def gate0(row, _):
    fields(row, 'task unit place_time outcome domain profile evidence_scope population institution route')
    require(row['profile'] in ('full', 'short'), 'choose full or short')
    require(row['route'] in tuple('ABCDEF'), 'choose input route A–F')


def gate1(row, _):
    facts = index(row.get('facts'), '[FC][0-9]{2,}', 'type statement unit time source verification actor change outcome institution comparison scale')
    require(any(item['type'] in ('observed', 'institutional') for item in facts.values()),
            'record an observation or institutional fact')
    for key, item in facts.items():
        require(item['type'] in OBSERVATIONS, 'use an observation type')
        require(item['verification'] in ('verified', 'user_supplied', 'unverified'), 'use a verification status')
        if item['type'] in ('observed', 'institutional'):
            require(key.startswith('F') and item['verification'] != 'unverified',
                    'use a sourced F observation')
        if item['type'] == 'speaker_claim':
            require(key.startswith('C'), 'use a C ID for a speaker claim')
    tokens(row.get('measurement'), 'measurement')
    for key in ('needed_fact', 'decisive_evidence', 'other_evidence'):
        tokens(row.get(key, []), key, 0)
    return facts


def gate2(row, state):
    fields(row, 'id baseline gap explanation')
    require(re.fullmatch(r'GAP[0-9]{2,}', row['id']), 'use a GAP ID')
    facts = compare(row, 'facts', state[1])
    require(any(state[1][key]['type'] in ('observed', 'institutional') for key in facts),
            'base the puzzle on a recorded fact')
    tokens(row.get('conditions'), 'conditions')


def gate3(row, state):
    minimum = 3 if state[0]['profile'] == 'full' else 1
    questions = index(row.get('questions'), 'Q[0-9]{2,}',
                      'axis question gap x choice y population period institution comparison observability decision', minimum, 5)
    for item in questions.values():
        require(item['axis'] in AXES, 'use a question axis')
        require(item['gap'] == state[2]['id'], 'use the recorded puzzle')
        tokens(item.get('actors'), 'actors')
        tokens(item.get('mechanisms'), 'mechanisms')
    require(len({item['axis'] for item in questions.values()}) >= minimum, 'cover the required question axes')
    return questions


def gate4(row, state):
    require(isinstance(row.get('environment'), dict), 'supply environment')
    fields(row['environment'], 'market institution')
    actors = index(row['environment'].get('actors'), 'A[0-9]{2,}', 'name choice objective feasible information time')
    fields(row.get('primitives'), 'preferences technology endowments heterogeneity')
    fields(row.get('conditions'), 'exogenous constraints origin')
    fields(row.get('choices'), 'objective choices timing state')
    fields(row.get('interaction'), 'interaction solution aggregation')
    require(tokens(row.get('endogenous'), 'endogenous').isdisjoint(
        tokens(row.get('exogenous'), 'exogenous')), 'assign endogenous and exogenous variables once')
    for item in state[3].values():
        compare(item, 'actors', actors)
    return actors


def gate5(row, state):
    kinds = ('direct', 'alternative', 'indirect')
    minimum = 2 if state[0]['profile'] == 'short' else 3
    mechanisms = index(row.get('mechanisms'), 'H[0-9]{2,}',
                       'kind x direction margin choice aggregate y conditions direct incidental', minimum, minimum)
    require({m['kind'] for m in mechanisms.values()} == set(kinds[:minimum]), 'use one mechanism per required kind')
    for item in mechanisms.values():
        compare(item, 'actors', state[4])
    pathways = {(m['margin'].strip(), m['choice'].strip()) for m in mechanisms.values()}
    require(len(pathways) == minimum, 'assign each mechanism its own margin or choice')
    contrast = {(m['direct'].strip(), m['incidental'].strip()) for m in mechanisms.values()}
    require(len(contrast) >= 2, 'record at least two prediction signatures')
    for item in state[3].values():
        compare(item, 'mechanisms', mechanisms)
    return mechanisms


def gate6(row, state):
    fields(row, 'selected reason')
    candidates = index(row.get('candidates'), 'Q[0-9]{2,}', 'decision reason chain falsifier comparison changed_choice changed_decision', 1)
    require(candidates.keys() == state[3].keys(), 'screen every question exactly once')
    for item in candidates.values():
        require(item['decision'] in ('adopt', 'revise', 'reject'), 'use a screening decision')
        hard = item.get('hard')
        require(isinstance(hard, dict) and set(hard) == set(HARD)
                and all(type(x) is bool for x in hard.values()), 'record H1–H6 judgments')
        fields(item.get('grounds'), ' '.join(HARD))
        q = state[3][item['id']]
        require(not hard['H4'] or len(set(q['mechanisms'])) >= 2, 'H4 requires two linked mechanisms')
        scores = item.get('scores')
        require(isinstance(scores, dict) and set(scores) == set(SCORE_PRIORITY)
                and all(type(x) is int and 0 <= x <= 2 for x in scores.values()), 'score P/M/D/O/I/N from 0 to 2')
        fields(item.get('score_grounds'), ' '.join(SCORE_PRIORITY))
        discriminators = tokens(item.get('discriminators'), 'discriminators', 0)
        require(scores['D'] <= len(discriminators), 'record an observable contrast for each D point')
        for key in ('O', 'N'):
            availability = item.get(f'{key}_evidence')
            require(availability in ('available', 'needed'), f'record {key}_evidence availability')
            require(availability == 'available' or scores[key] == 0, f'score {key} at zero without evidence')
    qualified = sorted((key for key in candidates if eligible(candidates[key])),
                       key=lambda key: rank(candidates[key]['scores']), reverse=True)
    require(bool(qualified), 'revise a question to reach the adoption threshold')
    require(row['selected'] == qualified[0], f'adopt the first ranked eligible question {qualified[0]}')
    require([key for key, item in candidates.items() if item['decision'] == 'adopt'] == [row['selected']],
            'record exactly one adopted question')
    fields(row.get('abstract'), 'motivation mechanism comparison evidence expected_result contribution')


def gate7(row, state):
    fields(row, 'card routing mechanism decision_rule form method constraints information timing shocks solution aggregation outcomes baseline derivation')
    require(row['card'] in MODEL_IDS or row['card'] == 'custom', 'use a catalog ID or custom')
    require(row['mechanism'] in state[3][state[6]['selected']]['mechanisms'], 'model a mechanism of the adopted question')
    require(row['form'] in ('equation', 'rule'), 'use an equation or decision rule')
    compare(row, 'actors', state[4])
    for key in ('conditions', 'fixed'):
        tokens(row.get(key), key)
    expressions = rows(row.get('expressions'), 'rule', int(row['form'] == 'equation'))
    require(bool(expressions) == (row['form'] == 'equation'), 'use equation form for expressions')
    symbols = index(row.get('symbols'), r'\S+', 'definition unit role sign observable', int(bool(expressions)))
    used = set()
    for expression in expressions:
        used.update(compare(expression, 'symbols', symbols))
    require(used == symbols.keys(), 'list and use every declared symbol in the equation records')
    for symbol in symbols.values():
        require(symbol['role'] in ('state', 'exogenous', 'choice', 'payoff', 'outcome', 'parameter', 'endogenous'),
                'use a symbol role')
    require(row['method'] in ('discrete', 'continuous', 'market', 'game', 'dynamic', 'matching', 'accounting'),
            'record the solution method')
    for key in ('has_threshold', 'claims_unique'):
        require(type(row.get(key)) is bool, f'record {key} as a boolean')
    if row['method'] == 'continuous' or row.get('optimization') is not None:
        fields(row.get('optimization'), 'interior boundary curvature')
    if row['claims_unique']:
        fields(row.get('unique'), 'condition')
    if row['has_threshold']:
        fields(row.get('threshold'), 'crossing')


def gate8(row, state):
    predictions = index(row.get('predictions'), 'P[0-9]{2,}',
                        'kind baseline change response outcome direction group time falsifier', 2)
    linked = {key: set() for key in state[5]}
    for item in predictions.values():
        require(item['kind'] in PREDICTIONS, 'use a prediction type')
        tokens(item.get('conditions'), 'prediction conditions')
        for mechanism in compare(item, 'mechanisms', state[5]):
            linked[mechanism].add(item['kind'])
    require(all('incidental' in kinds and kinds - {'incidental'} for kinds in linked.values()),
            'derive a main and incidental prediction for every mechanism')
    main = tokens(row.get('main'), 'main')
    require(main <= predictions.keys() and all(predictions[key]['kind'] != 'incidental'
            and state[7]['mechanism'] in predictions[key]['mechanisms'] for key in main),
            'use primary predictions of the adopted mechanism')
    return predictions


def gate9(row, state):
    tests = index(row.get('tests'), 'T[0-9]{2,}', 'change measurement unit period source comparable verdict')
    covered = set()
    for item in tests.values():
        rivals = index(item.get('rivals'), 'H[0-9]{2,}', 'assumption activity direct incidental contrast', 2, 2)
        require(rivals.keys() <= state[5].keys(), 'compare known mechanisms')
        links = compare(item, 'predictions', state[8])
        require(all(any(key in state[8][prediction]['mechanisms'] for prediction in links) for key in rivals),
                'link both rivals to predictions')
        require(item['verdict'] in ('selected', 'requires_evidence'), 'record a comparison verdict')
        if item['verdict'] == 'selected':
            fields(item, 'observed winning_mechanism')
            require(item['winning_mechanism'] in rivals, 'select a tested mechanism')
        require(len({entry['contrast'].strip() for entry in rivals.values()}) == 2,
                'give contrasting predictions for the measured outcome')
        covered.add(frozenset(rivals))
    require(covered == {frozenset(pair) for pair in combinations(state[5], 2)}, 'compare each pair of mechanisms')
    return tests


def gate10(row, state):
    records = rows(row.get('evidence'), 'prediction concept observable unit period group availability source proxy_gap comparison')
    linked = set()
    for item in records:
        key = item['prediction']
        require(key in state[8], 'map a known prediction')
        require(item['availability'] in ('observed', 'proxy', 'needed'), 'record measurement availability')
        linked.add(key)
    discriminating = {key for test in state[9].values() for key in test['predictions']
                      if state[8][key]['kind'] == 'incidental'}
    require(linked & set(state[8, 'record']['main']) and linked & discriminating,
            'map a main prediction and a discriminating prediction')
    levels = set()
    for item in rows(row.get('propositions'), 'level statement basis scope'):
        level = item['level']
        require(level in LEVELS, 'use proposition level L0–L4')
        levels.add(level)
        if level == 'L3':
            fields(item, 'estimand assignment identifying_restriction')
        if level == 'L4':
            fields(item, 'criterion incidence externality fiscal')
    require({'L1', 'L2'} <= levels, 'supply a theoretical proposition and an empirical hypothesis')


def gate11(row, state):
    fields(row, 'question status')
    require(row['status'] == 'research_ready', 'complete the packet through G11')
    require(row['question'] == state[6]['selected'], 'use the G6 question')
    fields(row.get('next'), 'operation target completion decision')
    fields(row.get('scope'), 'behavior causal welfare')
    checks = row.get('checks')
    require(isinstance(checks, dict) and set(checks) == set(PACKET), 'record all twelve packet criteria')
    for key in PACKET:
        verdict = fields(checks[key], 'status basis')
        applicable = key != 'J06' or state[7]['form'] == 'equation'
        if verdict['status'] == 'na':
            require(not applicable, f'{key} requires pass')
        else:
            require(verdict['status'] == 'pass', f'repair {key} before delivering the packet')


VALIDATORS = (gate0, gate1, gate2, gate3, gate4, gate5, gate6, gate7, gate8, gate9, gate10, gate11)


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 'use distinct JSON keys')
    return result


def validate(worksheet, *, required=False, upto=4):
    """Report gate repair messages. An ordinary worksheet has empty gate labels."""
    records = {}
    errors = []
    stage = 0
    active = False
    for line in worksheet.splitlines():
        if heading := re.match(r'^##\s+(\d+)\.', line):
            stage = int(heading[1])
        if line.strip() == 'Formulation: active':
            active = True
        match = RECORD.match(line)
        if not match or not match[2]:
            continue
        active = True
        gate = int(match[1][1:])
        if STAGES[gate] > upto:
            continue
        if gate in records or stage != STAGES[gate]:
            errors.append(f'G{gate}: save one record in worksheet section {STAGES[gate]}')
        records[gate] = match[2]
    if not (active or required):
        return []
    state = {}
    for gate, validate_gate in enumerate(VALIDATORS):
        if STAGES[gate] > upto:
            break
        try:
            require(gate in records, 'supply the gate record')
            row = json.loads(records[gate], object_pairs_hook=unique_object)
            require(isinstance(row, dict), 'supply a JSON object')
            result = validate_gate(row, state)
            state[gate] = result if result is not None else row
            if gate == 8:
                state[8, 'record'] = row
        except ValueError as error:
            errors.append(f'G{gate}: {error}')
            break
    return errors
