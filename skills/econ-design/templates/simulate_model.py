#!/usr/bin/env python3
"""Template: a complexity ladder of nested economic models for one case, run from the simplest rung upward.
Copy this file to work/<topic>_model.py and replace the four marked blocks.

Each rung adds one feature to the rung below and reduces to it when that feature is switched off. The run
  (a) solves every rung over the parameter ranges, simplest first;
  (b) checks nesting: with the new feature off, the rung reproduces the rung below;
  (c) reports how far the decision changes from rung to rung and stops climbing once two consecutive rungs leave
      the decision unchanged or the time budget is spent.

Worked case: how strongly should a bonus depend on a measured KPI?
  Rung 0, single task (LEN): output e + noise, pay a + b*KPI, CARA risk aversion r, effort cost c*e^2/2.
  Rung 1, multitask: the firm also values a second task with partial KPI coverage (f2, g2); off when f2 = g2 = 0.
  Rung 2, relational cap: the firm’s credible payment caps the bonus, b <= cap; off when cap = inf.
  Decision: KPI bonus (b > 0) or flat pay (b = 0) when measuring the KPI costs K per worker.
"""
import itertools
import json
import sys
import time

import numpy as np

# 1. PARAMETERS: every parameter the decision depends on, with its range from the case, the knowledge library or
#    published estimates. Keep the grid small enough for each rung to finish within about a minute.
RANGES = {
    'r': [0.5, 1.0, 2.0],            # risk aversion (CARA coefficient)
    'c': [1.0],                      # effort cost scale
    'sigma2': [0.1, 0.5, 1.0, 2.0],  # KPI noise variance
    'f1': [1.0], 'g1': [1.0],        # value of and KPI loading on the measured task
    'f2': [1.0], 'g2': [0.0, 0.5],   # value of and KPI loading on the second task (rung 1)
    'cap': [0.3, 0.6],               # largest credible bonus rate (rung 2)
    'K': [0.05, 0.2],                # cost of measuring the KPI per worker
}
OFF = {'multitask': {'f2': 0.0, 'g2': 0.0}, 'relational_cap': {'cap': float('inf')}}  # feature switched off
BUDGET_SECONDS = 60


# 2. LADDER: one rung per model, simplest first. Each rung gives the surplus at bonus rate b after the worker's best
#    response, and its optimal b. A rung must reduce to the rung below under OFF[its feature].
def outcomes(p, b):
    f, g = np.array([p['f1'], p.get('f2', 0.0)]), np.array([p['g1'], p.get('g2', 0.0)])
    e = b * g / p['c']                                      # worker's best response on each task
    cost = float(p['c'] * e @ e / 2)
    risk = p['r'] * b ** 2 * p['sigma2'] / 2
    expected_pay = cost + risk                              # binding participation, outside utility zero
    return {'effort': e.tolist(), 'expected_kpi': float(g @ e),
            'fixed_pay': float(expected_pay - b * g @ e), 'expected_pay': float(expected_pay),
            'agent_certainty_equivalent': float(expected_pay - cost - risk),
            'principal_payoff': float(f @ e - expected_pay),
            'best_response_residual': float(np.max(np.abs(p['c'] * e - b * g)))}


def rung_single_task(p):
    q = {**p, **OFF['multitask']}
    return max(0., q['f1'] * q['g1'] / (q['g1'] ** 2 + q['r'] * q['c'] * q['sigma2'])), q


def rung_multitask(p):
    f, g = np.array([p['f1'], p['f2']]), np.array([p['g1'], p['g2']])
    return max(0., float(f @ g) / (float(g @ g) + p['r'] * p['c'] * p['sigma2'])), p


def rung_relational_cap(p):
    b, q = rung_multitask(p)
    return min(b, p['cap']), q


LADDER = [('single_task', rung_single_task, None),
          ('multitask', rung_multitask, 'multitask'),
          ('relational_cap', rung_relational_cap, 'relational_cap')]


# 3. CHECKS: the gradient and curvature establish optimality within the cap, and the rung with its feature
#    off reproduces the rung below.
def optimum_verified(p, b_star, q, upper=float('inf')):
    f, g = np.array([q['f1'], q.get('f2', 0.)]), np.array([q['g1'], q.get('g2', 0.)])
    slope = float(f @ g) / q['c']
    curvature = float(g @ g) / q['c'] + q['r'] * q['sigma2']
    gradient = slope - curvature * b_star
    if upper == 0:                                   # the feasible set is the single point b = 0
        residual = 0.
    elif b_star == 0:
        residual = max(gradient, 0.)
    elif b_star == upper:
        residual = min(gradient, 0.)
    else:
        residual = gradient
    return bool(0 <= b_star <= upper and curvature > 0 and abs(residual) < 1e-9)


def nesting_verified(level, p):
    """With its feature off, a rung reproduces the rung below in reward rate and in every outcome."""
    if level == 0:
        return True
    name, rung, feature = LADDER[level]
    off = {**p, **OFF[feature]}
    (b_hi, q_hi), (b_lo, q_lo) = rung(off), LADDER[level - 1][1](off)
    hi, lo = outcomes(q_hi, b_hi), outcomes(q_lo, b_lo)
    keys = ('expected_kpi', 'fixed_pay', 'expected_pay', 'principal_payoff')
    return bool(abs(b_hi - b_lo) < 1e-9 and all(abs(hi[k] - lo[k]) < 1e-9 for k in keys)
                and np.allclose(hi['effort'], lo['effort'], atol=1e-9))


# 4. DECISION: the action at each parameter point and the gain that decides it.
def decide(p, b_star, q):
    bonus, flat = outcomes(q, b_star), outcomes(q, 0.)
    gain = bonus['principal_payoff'] - flat['principal_payoff']
    active = gain > p['K']
    chosen = b_star if active else 0.
    result = bonus if active else flat
    value = result['principal_payoff'] - (p['K'] if active else 0.)
    alternatives = [{'b': 0., 'objective': flat['principal_payoff']},
                    {'b': b_star, 'objective': bonus['principal_payoff'] - p['K']}]
    return {'b': chosen, 'b_unit': 'payoff per KPI unit', 'candidate_b': b_star,
            'gain': gain, 'action': 'KPI bonus' if active else 'flat pay',
            'parameters': q, 'actor_response': result, 'objective': float(value),
            'objective_unit': 'normalized payoff per worker', 'alternatives': alternatives,
            'objective_loss': float(max(row['objective'] for row in alternatives) - value),
            'switching_threshold': {'quantity': 'measurement_cost_per_worker', 'value': gain,
                                    'unit': 'normalized payoff per worker'}}


def main(out=None):
    keys = list(RANGES)
    points = [dict(zip(keys, v)) for v in itertools.product(*(RANGES[k] for k in keys))]
    report, previous, unchanged, start = [], None, 0, time.time()
    for level, (name, rung, feature) in enumerate(LADDER):
        t0, rows = time.time(), []
        for p in points:
            b_star, q = rung(p)
            upper = p['cap'] if feature == 'relational_cap' else float('inf')
            rows.append({**decide(p, b_star, q), 'optimum_ok': optimum_verified(p, b_star, q, upper),
                         'nesting_ok': nesting_verified(level, p)})
        actions = [r['action'] for r in rows]
        decisions = [r['b'] for r in rows]
        changed = None if previous is None else sum(not np.isclose(a, b, rtol=1e-9, atol=1e-12)
                                                    for a, b in zip(decisions, previous)) / len(points)
        report.append({'rung': name, 'adds': feature, 'b_range': [min(r['b'] for r in rows), max(r['b'] for r in rows)],
                       'share_bonus': sum(a == 'KPI bonus' for a in actions) / len(points),
                       'decisions_changed_vs_previous': changed,
                       'checks_ok': all(r['optimum_ok'] and r['nesting_ok'] and r['objective_loss'] < 1e-9
                                        and r['actor_response']['best_response_residual'] < 1e-9 for r in rows),
                       'cases': rows,
                       'seconds': round(time.time() - t0, 3)})
        unchanged = unchanged + 1 if changed == 0 else 0
        previous = decisions
        if unchanged >= 2 or time.time() - start > BUDGET_SECONDS:
            break
    result = {'evidence_type': 'model_calculation', 'knowledge_ids': ['CONTRACT-01', 'CONTRACT-07'],
              'ladder': report, 'stopped_at': report[-1]['rung']}
    if not all(rung['checks_ok'] for rung in report):
        raise ArithmeticError('Repair the model: optimality, best-response or nesting check failed')
    if out:
        with open(out, 'w') as output:
            json.dump(result, output, indent=1, allow_nan=False)
    print(json.dumps({**result, 'ladder': [{k: v for k, v in rung.items() if k != 'cases'}
                                         for rung in report]}, indent=1))
    return result


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else None)
