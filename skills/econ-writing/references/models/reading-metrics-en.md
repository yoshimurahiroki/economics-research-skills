# Reading notes: Frandsen, Lefgren and Leslie (2023), "Judging Judge Fixed Effects," *American Economic Review* 113(1): 253–277

ERS: econ-literature (passages from the saved paper) → econ-writing reading notes, econometrics type → harness/slop.py fix

Model reading notes for an econometrics paper (English). Sections follow the econometrics variant of the reading rubric; [reading-metrics-ja.md](reading-metrics-ja.md) carries the same content.

<!-- ers-structure {"genre":"reading_notes","research_type":"econometrics","language":"en","format":"markdown","exhibit_ids":[],"storyline_id":"judge_iv"} -->

## 1. Research question

<!-- ers-slot {"slot":"question","primary_message_id":"question","message_role":"question","exhibit_ids":[],"quantities":[]} -->

When judges' treatment propensities and their ordering must be estimated, what observable restriction tests whether a judge IV design identifies a treatment effect?

## 2. Why it matters

<!-- ers-slot {"slot":"economic_importance","primary_message_id":"economic_importance","message_role":"motivation","exhibit_ids":[],"quantities":[],"supporting_slots":["policy_importance","case_selection"]} -->

**2.1 The inference problem and the work it changes.** Random assignment of cases to judges identifies the effect of being assigned a judge. Interpretation the 2SLS estimate as an effect of the treatment also needs the exclusion restriction for judge assignment and monotonicity (every judge pair orders treatment the same way for every case). Applied work built on this design covers incarceration, disability benefits and foster care (Table 1). Standard overidentification tests require a constant effect. Earlier nonparametric tests require a known ordering of the instrument. The paper tests the restrictions with heterogeneous effects and an estimated ordering. A valid test decides whether that literature measures treatment effects at all.

**2.2 Why this model class and data.** A binary treatment and a categorical judge instrument expose, judge by judge, the mean outcome and the treatment rate, while treatment effects stay heterogeneous. The application uses 244,750 New York City felony cases for 183,612 defendants and 256 arraignment judges, 2009–2013, with at least 50 arraignments per judge. The treatment is pretrial detention and the outcome is conviction; the design conditions on court and calendar variation in shift assignments.

## 3. How it answers

<!-- ers-slot {"slot":"estimand","primary_message_id":"estimand","message_role":"definition","exhibit_ids":[],"quantities":[],"supporting_slots":["estimator","asymptotics"]} -->

**3.1 Setup and assumptions.** Potential outcomes $Y_i(d)$, binary potential treatments $D_i(j)$, the assigned judge $J_i$, pretreatment covariates $X_i$ and the propensity $p_{j,x}=E[D_i(j)\mid X_i=x]$. Condition 1, conditional on $X_i=x$: assignment is independent of the potential variables; the direct effect of the judge on outcomes is zero; the range of judge propensities is positive and comes from at least two judges; and for each judge pair treatment statuses are ordered in the same direction for every case.

$$
p_{j,x}=E[D_i\mid J_i=j,X_i=x]
$$

Here $p_{j,x}$ is the detention rate for cases with characteristics $x$ assigned to judge $j$, and $E$ denotes an expectation. $i$ indexes cases, $D_i$ indicates detention, $J_i$ identifies the assigned judge, and $X_i$ denotes characteristics measured before assignment.

**3.2 The test.** Compute judge means of $Y$ and $D$. Search for population means that satisfy the pairwise slope bound and minimize the maximum absolute standardized error in the two combinations $Y-KD$ and $Y+KD$; the minimization is a linear program. The critical value comes from the maximum of judge-level bivariate normal discrepancies. Covariates enter through an additive linear model or saturated cells.

**3.3 Identification and asymptotics.** Under exclusion and monotonicity, the slope between two judges with unequal propensities equals the LATE for the cases on which they disagree. Theorem 2: with an i.i.d. sample, compact outcome support, a fixed finite set of judges and assignment shares bounded away from zero, the asymptotic rejection probability under Condition 1 is at most $\alpha$. Theorem 3: under random assignment, 2SLS equals a weighted average of treatment effects plus a term from direct judge effects; average monotonicity makes the weights nonnegative, and average exclusion sets the direct-effect term to zero.

## 4. Results

<!-- ers-slot {"slot":"summary","primary_message_id":"summary","message_role":"answer","exhibit_ids":[],"quantities":[],"supporting_slots":["guarantees","simulation","application","interpretation","practice"]} -->

**The testable implication (Theorem 1).** Under Condition 1, for every $x$ there is a $K$-Lipschitz function $\varphi_x$ on $[0,1]$ with
$$E[Y_i\mid J_i=j,X_i=x]=\varphi_x(p_{j,x}),\qquad K=\sup\mathcal Y-\inf\mathcal Y .$$

$Y_i$ denotes the outcome, $\varphi_x$ maps detention rates to mean outcomes at $x$, $K$ bounds its slope, and $\mathcal Y$ is the set of outcome values.
Judge mean outcomes lie on a curve in judge propensities whose slope is bounded by the outcome range; for a binary outcome $K=1$, and judges with equal propensities have equal mean outcomes.

**Simulation and application.**

| | Result |
|---|---|
| Size, NYC-calibrated design, 2,000 iterations | rejection 4.65–7.00% at nominal 5%; 5.90% with 256 judges and 1,000 cases each |
| Caseload | size near nominal at a 30-case minimum per judge; overrejection below |
| First stage (leave-out severity) | 1.00 (SE 0.02) |
| 2SLS, detention on conviction | +15 percentage points (SE 3) |
| Test $p$-value at $K=1,\ 0.8,\ 0.6,\ 0.4$ | 0.882, 0.400, 0.090, 0.013 |

With LATE bounded at ±40 percentage points, the NYC design yields a p value below 5%. The verdict on the design turns on the bound the researcher places on the detention effect on conviction.

**Practical recommendation.** Report the caseload per judge and justify the LATE bound $K$. A rejection gives a verdict on the joint restrictions. A component-specific verdict requires a component-specific test. Nonnegative first stages within observed subgroups follow from average monotonicity and are worth reporting. With average monotonicity and average exclusion, 2SLS identifies a properly weighted average of treatment effects.

## 5. Why a top journal published it

<!-- ers-slot {"slot":"publication_verdict","primary_message_id":"publication_verdict","message_role":"judgment","exhibit_ids":[],"quantities":[],"supporting_slots":["design_evaluation"]} -->

It gave the judge-IV literature its first test that allows heterogeneous effects and estimated judge propensities, and paired it with a size theorem, simulations, a flagship application and the conditions under which 2SLS still estimates a weighted treatment effect.

The test works with as few as two judges and allows the instrument ordering to be estimated, so every judge design in Table 1 can run it on data it already has.
