#!/usr/bin/env python3
"""Template: a specification ladder for one estimand, run from the simplest comparison upward.
Copy to work/<topic>_estimate.py, replace the three marked blocks and run:
    python3 work/<topic>_estimate.py [DATA.csv] [OUT.json]
The default input is a simulated staggered-adoption panel whose effect grows with exposure, so the ladder shows the
two-way fixed effects estimate drifting away from the heterogeneity-robust estimates.

Each rung changes one thing (comparison, fixed effects, controls, estimator). The report gives each rung's
estimate, standard error, 95% interval and cluster count, flags the inference rules that apply, and states whether
the estimate moved outside the previous rung's interval.
"""
import json
import sys
import time

import numpy as np
import pandas as pd
import pyfixest as pf

# 1. DATA AND ROLES: unit id, time, outcome, first treated period (0 = never-treated cohort), cluster, controls.
ROLES = {'unit': 'unit', 'time': 'year', 'outcome': 'y', 'cohort': 'first_treat', 'cluster': 'unit',
         'controls': ['x']}


def simulate(seed=0, units=300, years=range(2000, 2012)):
    rng = np.random.default_rng(seed)
    cohorts = rng.choice([0, 2004, 2006, 2008], size=units, p=[.4, .2, .2, .2])
    rows = []
    for i, g in enumerate(cohorts):
        alpha = rng.normal()
        for t in years:
            exposure = t - g + 1 if g and t >= g else 0
            effect = 0.5 * exposure                      # effect grows with exposure: TWFE is biased here
            x = rng.normal()
            rows.append({'unit': i, 'year': t, 'first_treat': int(g), 'x': x,
                         'y': alpha + 0.1 * (t - 2000) + 0.3 * x + effect + rng.normal()})
    data = pd.DataFrame(rows)
    data['treat'] = ((data.first_treat > 0) & (data.year >= data.first_treat)).astype(int)
    treated = data[data.treat == 1]
    return data, float((0.5 * (treated.year - treated.first_treat + 1)).mean())


# 2. LADDER: one rung per change, simplest first. Each returns (estimate, standard error, observations used).
def coef(fit, name='treat'):
    nobs = getattr(fit, '_N', None)
    return float(fit.coef()[name]), float(fit.se()[name]), None if nobs is None else int(nobs)


def rung_raw_difference(d, r):
    fit = pf.feols(f"{r['outcome']} ~ treat", data=d, vcov={'CRV1': r['cluster']})
    return coef(fit)


def rung_twfe(d, r):
    fit = pf.feols(f"{r['outcome']} ~ treat | {r['unit']} + {r['time']}", data=d, vcov={'CRV1': r['cluster']})
    return coef(fit)


def rung_twfe_controls(d, r):
    controls = ' + '.join(r['controls'])
    fit = pf.feols(f"{r['outcome']} ~ treat + {controls} | {r['unit']} + {r['time']}", data=d,
                   vcov={'CRV1': r['cluster']})
    return coef(fit)


def first_stage_formula(r):
    """Untreated-outcome model of did2s: the adopted pre-treatment controls and the fixed effects."""
    controls = ' + '.join(r['controls']) if r['controls'] else '0'
    return f"~ {controls} | {r['unit']} + {r['time']}"


def rung_imputation(d, r):
    fit = pf.did2s(d, yname=r['outcome'], first_stage=first_stage_formula(r), second_stage='~ treat',
                   treatment='treat', cluster=r['cluster'])
    return coef(fit)


def ladder(r):
    """The controls rung exists only when controls are adopted; the imputation rung then uses the same controls."""
    rungs = [('raw difference', rung_raw_difference), ('two-way fixed effects', rung_twfe)]
    if r['controls']:
        rungs.append(('+ pre-determined controls', rung_twfe_controls))
    return rungs + [('imputation (did2s)', rung_imputation)]


# 3. INFERENCE RULES that apply to this design and sample.
def flags(d, r):
    clusters = d[r['cluster']].nunique()
    treated_clusters = d.loc[d.treat == 1, r['cluster']].nunique()
    out = []
    largest = d[r['cluster']].value_counts(normalize=True).iloc[0]
    out.append(f'{clusters} clusters ({treated_clusters} treated; largest holds {largest:.1%} of rows)')
    if d[r['cohort']].replace(0, np.nan).nunique() > 1:
        out.append('staggered adoption: report the heterogeneity-robust rungs as the estimate; TWFE is rung 1 only')
    return clusters, out


def main(path=None, out=None):
    if path:
        data, truth = pd.read_csv(path), None
        data['treat'] = ((data[ROLES['cohort']] > 0) & (data[ROLES['time']] >= data[ROLES['cohort']])).astype(int)
    else:
        data, truth = simulate()
    clusters, notes = flags(data, ROLES)
    report, previous = [], None
    for name, rung in ladder(ROLES):
        t0 = time.time()
        estimate, se, nobs = rung(data, ROLES)
        low, high = estimate - 1.96 * se, estimate + 1.96 * se
        moved = None if previous is None else not (previous[0] <= estimate <= previous[1])
        report.append({'rung': name, 'estimate': round(estimate, 4), 'se': round(se, 4),
                       'ci95': [round(low, 4), round(high, 4)], 'nobs': nobs, 'moved_outside_previous_ci': moved,
                       'seconds': round(time.time() - t0, 2)})
        previous = (low, high)
    diagnostics = {}
    result = {'n': len(data), 'clusters': clusters, 'flags': notes, 'ladder': report, 'diagnostics': diagnostics,
              'true_att_simulated': truth}
    if out:
        open(out, 'w').write(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else None, sys.argv[2] if len(sys.argv) > 2 else None)
