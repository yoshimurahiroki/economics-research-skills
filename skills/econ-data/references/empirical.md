# Empirical analysis, step by step

Use this for steps 4 to 6 of the [economist's procedure](../../../runtime/ECONOMIST.md). For an estimate, fix the target in E1, select and run the adopted specification in E4–E5, and report the saved result in E7. For a new DiD study, carry out E3 and E6 (Baker et al. 2026, §6). E2 applies to explicit data audits; other uses of E3 and E6 follow explicit audit or diagnostic requests. Reproduction of a fixed estimate retains its specified scope. A review of saved evidence follows [review R2–R3](../../econ-review/references/review.md).

## Step E1. Estimand

```
Estimand:            requested coefficient or causal effect, with population, period and units
Model link:          which parameter or prediction of section 3 it measures
Competing predictions and the estimate that separates them:
Decision threshold:  the action informed by this quantity; for a coefficient-table request, the requested specification and interpretation
```

## Step E2. Data audit

For an explicitly requested data audit, use [data preparation P1](data-preparation.md#p1-inventory-and-audit-of-received-files) on the affected inputs and report the requested fields:

```
Unit / time / keys:         unique on (unit, time)? duplicates dropped how?
Coverage:                   units, periods, balanced panel?
Treatment:                  coding, timing (one date or staggered), share treated, switches off?
Outcome:                    distribution, zeros, outliers, units, transformations
Missing values:             per variable and by treatment status
Sample rule:                written before seeing estimates; post-treatment variables excluded from the rule
```

## Step E3. Raw facts

For an explicit audit of the raw comparison, produce the requested exhibits from saved data. Use group-period means for adoption trends, the raw first stage for IV, and the outcome against the running variable for RD. State what the requested comparison shows about assignment or untreated outcomes.

For a new DiD design, save raw outcome trajectories by treatment group or adoption cohort with the adopted weights. In E5, save the separate time-specific or cohort-time effects before aggregation. Label the reference period, anticipation window, pretreatment diagnostic contrasts and post-treatment ATT (Baker et al. 2026, §§5.1–5.1.2, 5.2.3).

For a new DiD design, report baseline covariate means by treatment and comparison group using the adopted weights. Divide their difference by the square root of the mean of the two group variances computed with the same weights. Use an absolute normalized difference above 0.25 as a rule of thumb for detecting imbalance; assess its economic importance for untreated outcome trends (Baker et al. 2026, §4.1). Report group means and normalized differences of changes in covariates that treatment leaves unaffected. Interpret differential changes through their relation to untreated outcome trends. Treat changes in treatment-affected variables as outcomes or mechanisms whose observed differences combine treatment effects and untreated trends (Baker et al. 2026, §4.1).

## Step E4. Design and method: decision rules

Choose the row that matches the requested quantity and the economic model of assignment and untreated outcomes. When several rows apply, select their comparison and target population explicitly. Threshold assignment and common timing can support different targets; table order gives each row equal standing.

| Variation | Design | Estimator references |
| --- | --- | --- |
| Random assignment | experiment | difference in means with the adopted strata and covariate adjustment |
| One adoption date, one preperiod and one postperiod | 2×2 difference-in-differences | group-period contrast or the adopted fixed-effects regression |
| One adoption date, treated and control groups over more than two periods | 2×T difference-in-differences | estimate the ATT(t) for each adopted post-treatment period relative to the last unaffected period and aggregate with the adopted horizon weights (Baker et al. 2026, §§5.1.1, 5.1.3) |
| Staggered adoption dates with absorbing treatment | staggered difference-in-differences | imputation, two-stage DiD or `did::att_gt` for the adopted target |
| Treatment switches on and off, or dose varies | treatment paths | `DIDmultiplegtDYN`, `contdid` (R) |
| Eligibility by a threshold of a score | regression discontinuity | `rdd_sharp` or `rdd_fuzzy` (robust bias-corrected local linear, MSE-optimal bandwidth); `rdd_localrand` when few units lie near the threshold. An explicit user instruction authorizes bandwidth sensitivity analysis. |
| An excluded instrument | instrumental variables | 2SLS for the adopted endogenous coefficient, with inference matched to instrument strength and dependence |
| Few treated aggregate units | synthetic control | `synthetic_control` or `scm_diagnostics` (one treated unit), `synthdid` (a treated block) |
| Exposure built from shares and shocks | shift-share | `shift_share` → `shift_share_inference` with the identification basis (shocks or shares) fixed first; [shift-share design](../../econ-design/references/designs.md#shift-share-designs) |
| Selection on observables | conditional independence | adopted regression, cross-fitted `dml_irm` or `dml_plr`, or `grf` for a conditional effect |

For an unconditional 2×T design on a balanced panel with fixed unit weights, use the saturated group-by-time event study or separate long differences with the same reference period. Aggregate the postperiod estimates directly. A pooled post coefficient subtracts the average preperiod contrast; the two sample estimates coincide when the average preperiod contrast equals zero. Identification of the same average ATT requires the additional parallel-pretrend restriction (Baker et al. 2026, §5.1.3).

Select the inference needed by the adopted comparison and sampling structure:

1. Choose clustering from the stochastic process and dependence structure. In DiD, state what varies across hypothetical replications. For design-based inference, cluster at treatment assignment units when justified by the allocation mechanism; for sampling-based inference, cluster at independently sampled units. Model-based inference uses the adopted model of shock dependence (Baker et al. 2026, §3.3).
2. Few clusters, few treated clusters or very unequal cluster sizes: select an appropriate small-cluster method from wild cluster bootstrap (`wild_cluster_bootstrap`) or CR2 with Satterthwaite degrees of freedom (`club_sandwich`), using the counts of clusters and treated clusters.
3. Several outcomes testing one hypothesis: name the primary outcome in advance and report family-wise adjusted p values for the family (`romano_wolf`; `holm` for p values from separate saved results).
4. For a new DiD study, use inference for the adopted event-study contrasts and sensitivity analysis in E6 (Baker et al. 2026, §§5.1.2, 6). Other estimates and requested diagnostics use their adopted contrasts.

Method cards with options, checks and pitfalls: [DiD and synthetic control](../../econ-design/references/causal-models/did.md), [RD, IV, experiments and inference](../../econ-design/references/causal-models/rd-iv-experiments.md), [ML, heterogeneity and policy](../../econ-design/references/causal-models/ml-heterogeneity.md), [outcomes, bounds and sensitivity](../../econ-design/references/causal-models/outcomes-bounds-sensitivity.md), [regression foundations and engines](../../econ-design/references/causal-models/regression-engines.md). The full list of package calls is the [implementation table](implementation-engines.md).

## Step E5. Specification ladder

Run the adopted specification through the existing implementation and save the estimate, covariance and interval. Use `templates/estimate_ladder.py` when the requested result compares specifications. Reuse saved fits.

## Step E6. Diagnostics

Use the [fitted-sample example](empirical-analysis.md#bk-23-and-ot-25-use-diagnostics-to-select-a-transformation) for residuals, leverage, support and saved prediction contrasts. Select the [official API](empirical-sources.md#official-api-references) for the adopted estimator and inference unit.

For a new DiD study, use available pretreatment differential trends to assess the credibility of the adopted parallel trends condition, accounting for their precision and the selection mechanism. Evaluate sensitivity to substantively plausible departures from the adopted parallel trends, no-anticipation and other identification conditions; specify their magnitudes, using the joint covariance of event-study estimates when adopting a procedure that requires it (Baker et al. 2026, §§5.1.2, 6). For an explicit request for other diagnostics, select its null, contrast and result. Reproduce a fixed estimate within its specified scope. Ordinary estimation or design review outside a new DiD study completes the requested estimate or derived comparison under ECONOMIST Requested work.

## Step E6b. Specification changes after the first result

The first specification, fixed in step E4 before seeing results, is the baseline and stays in the report. Repair an evident producing error from actual inputs or calculations. An explicitly requested diagnostic can inform such a repair. Record the determining change by class:

| Class | Examples | Action |
| --- | --- | --- |
| 1. Implementation or data error | wrong transformation, misaligned sample, mislabelled series, coding slip | fix and rerun automatically; record the fix |
| 2. Explicitly adopted statistical rule | lag length or selection criterion specified for this task | apply the adopted rule; record its resulting specification |
| 3. Economically motivated change | different controls, sample period, outcome definition, identification, clustering, anything that would move results toward expected signs | derive its economic reason from the fixed target; execute within the authorized scope, preserve the baseline and record the specification actually used |
| 4. Unexpected but clean result | sign or size against the prior with the design and calculation verified | report and interpret the result |

Rules:

1. The calculation's owner repairs direct contradictions with a definition or input contract at the producing step. Rerun affected dependents and record the determining change in the worksheet.
2. Pre-specify the design. Use its substantive criteria to choose specifications before estimation.
3. Keep specification-change counts and work history in worksheet section 6 (`Specification changes:`). The answer gives the requested estimate, actual specification and saved numerical uncertainty. Report determining comparisons when they establish the economic conclusion.
4. Judge unexpected results by Economic priority and their actual derivation. An unexpected sign or difference from prior estimates can be the substantive finding.

Explore an alternative identifying design for the substantive target when the parallel trends, no-anticipation or other conditions required by the chosen DiD design are implausible on substantive grounds or undermined by evidence or sensitivity analysis (Baker et al. 2026, §6).

## Step E7. Interpretation

For completed estimation, fill the actual saved numeric values below. A design review delivers its strongest substantive judgment on the original question and its determining economic reason. Routine reporting arrangements stay in the worksheet.

```
Headline estimate:     <value> (SE <value>), 95% interval [<low>, <high>], <units>, <population>, <period>
Magnitude:             relative to the baseline mean, per unit of treatment, elasticity, cost per outcome
Specification changes: number after the first result, each with its class (E6b) and reason
Against predictions:   which mechanism of section 3 the estimate supports and which it rejects
Decision:              the requested estimate, or the action supported by the result
Switches when:         changed economic setting, induced response and different action; optional for estimates
```

Copy these lines into section 6 of the worksheet.
