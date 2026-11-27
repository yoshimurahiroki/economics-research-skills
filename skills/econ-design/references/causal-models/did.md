# Difference-in-differences and synthetic control

Method cards for the difference-in-differences, event-study and synthetic-control methods run by `python3 skills/econ-data/scripts/research_causal.py run SPEC.json --output RESULT.json`. The shared specification fields are in [specification and result](contract.md#specification-and-result); R methods take `inference={"type":"official"}` and supply native arguments through `options.args`. Each card gives when to use the method, its comparison with related methods, the estimand, the identifying conditions, the runner call and options (checked against the code), the native arguments that change the result, the outputs, the checks before reporting, documented pitfalls and sources.

## Analysis sequence

Apply the six stages of the [empirical workflow](../../../econ-data/references/empirical.md) to DiD and synthetic control.

1. Develop the research question, hypotheses and storyline. Define the treatment, comparison group and economic outcome.
2. Compare group means, time series and conditional descriptive statistics, and update the storyline as the comparisons reveal changes in composition and trends.
3. Reconsider the question, hypotheses and storyline in light of the descriptive evidence.
4. Choose the candidate specifications that identify the effects needed for the storyline. Set the population, outcome scale, weights, reference period, comparison groups and covariates. Follow the [response to pre-treatment trends](#response-to-pre-treatment-trends).
5. Run the candidate analyses, retain the results in the work record and adopt specifications for the corresponding claims and exhibits. Arrange the adopted results in the storyline.
6. After placing the main results in the exhibits, conduct [inference](#inference) and the minimum [sensitivity analysis](#sensitivity-to-parallel-trends) needed to support the conclusions.

**Reference-period selection warning.** Defining the sample, weights or unit types from the outcome or outcome-related values in the event-study reference period can pull the coefficients into a V-shaped pattern with a trough at the reference period. A transitory low group difference in that period raises the measured differences on both sides after normalization. Use an earlier predetermined date or a justified multi-period pre-treatment measure for these definitions, fix them across event times and compare the group series under the adopted definitions. For example, with treatment in 2022 and 2021 as the reference year, selecting units by their 2021 outcome, weighting by 2021 outcome-related counts or classifying unit types by 2021 outcomes couples all three definitions to the reference. Use earlier information or pre-treatment averages and examine coverage under the resulting sample rules.

## Response to pre-treatment trends

When the treatment and comparison groups have differential pre-treatment trends, use the following order. The first step guides specification choice in stage 4; the second and third steps belong to inference and sensitivity in stage 6.

1. **Conditional parallel trends.** Select covariates that explain differences in untreated outcome changes or treatment assignment. Fix their values before treatment and the anticipation window. Compare unconditional and conditional pre-treatment group trends and assess overlap, then estimate the conditional ATT using regression adjustment, IPW or doubly robust estimation. [Baker et al. (2026), §5.1.2, p. 531](https://doi.org/10.1257/jel.20251650): “When pre-trends suggest that Assumption PT-ES fails, a way forward is to assume that it holds only after conditioning on covariates and proceeding similarly to Section 4.4; we discuss this path in detail in Section 5.1.4.” In §5.1.4, p. 533: “Figure 4 shows weighted event study estimates using our three preferred covariate strategies: regression adjustment, inverse propensity weighting, or doubly-robust estimation.”
2. **Rambachan–Roth sensitivity analysis.** When differential pre-treatment trends remain after conditioning, use both smoothness (SD) and relative magnitudes (RM) with the adopted event-study coefficients and their full covariance. Choose economically relevant bounds and report robust confidence sets for the target ATT. [Baker et al. (2026), §5.1.2, p. 530](https://doi.org/10.1257/jel.20251650): “Rambachan and Roth (2023) develop inference methods for an approach that bounds the ATT(t)s under assumptions about the maximum size of parallel trends violations based on pretreatment periods (see also Manski and Pepper 2018).” See the [HonestDiD card](#honest_did) for both restrictions.
3. **Unit-specific linear trends.** Present linear trend extrapolation as an alternative identification restriction alongside the SD case M=0, which fixes the slope of the untreated group gap across periods. [Baker et al. (2026), §5.1.2, p. 531](https://doi.org/10.1257/jel.20251650): “We note, however, that the practice of using unit-specific linear trends deviates from the standard DiD procedures: It relies on alternative identification assumptions involving an explicit parametric model for unit-specific trends.” The next sentence recommends sensitivity analysis: “We also note that sensitivity analysis procedures that do not rely on such models are available—Rambachan and Roth (2023) is one example—and we encourage practitioners to consider them.” SD M=0 imposes linearity on the untreated group gap; unit-specific linear regressions impose a parametric restriction at the unit level. State the extrapolated counterfactual, the fitting period, and the target and weights for each reported result.

For example, condition on a predetermined policy status or baseline characteristic that predicts the outcome trend. When the adjusted group gap continues to slope before treatment, retain the adopted estimates and assess SD and RM bounds in stage 6, with linear extrapolation displayed alongside SD M=0.

## Which method

| Treatment pattern and target | Method |
| --- | --- |
| Two periods, one treated group, panel; ATT with covariates | `drdid_panel` |
| Two periods, one treated group, repeated cross sections | `drdid_rc` |
| Two periods, several treatments switched on together | `multitreatment_did` |
| Staggered, absorbing, binary; cohort-time ATT(g,t) and aggregations | `staggered_did` (headline); `did_imputation` or `did2s` (imputation-based); `sunab` (fixest regression) |
| Several of these estimators side by side on one event-time axis | `fixes_event_study` |
| Horizon-specific effects using a clean control group at each horizon | `lp_did` |
| Where an inherited TWFE coefficient comes from | `bacon` (coefficient diagnostic) |
| Treatment switches on and off, or is non-binary | `did_multiplegt_dyn`; `nonabs_did` to compare estimators |
| Fixed continuous dose per unit | `continuous_did` |
| Effects on quantiles or the whole distribution | `quantile_did` (parallel trends in quantiles); `changes_in_changes` (monotone outcome model) |
| One treated unit, donor pool, long pre-period | `synthetic_control`; `scm_diagnostics` for fit and placebo checks |
| A treated block adopting at one date, many controls | `synthdid` |
| Several treated units, different dates, factor structure | `generalized_synth` |
| Sensitivity of an event study to violations of parallel trends | `honest_did` |

## Two-period and multiple-treatment designs

### `drdid_panel`

**Use when.** Two periods, a panel of the same units, one treated group; the target is the ATT under conditional parallel trends with covariates.

**Versus.** `drdid_rc`: Uses matched pre/post unit outcomes.

**Estimand.** Average treatment effect on the treated (ATT) from a locally efficient doubly robust DiD estimator. Define the ATT as a mean of causal effects among treated units under the adopted nonnegative unit weights, with positive treated weight mass. Equal weights target the average effect across treated units; fixed baseline-population weights target a weighted mean of treated-unit effects with each unit’s weight proportional to its baseline population. Report the target for each weighting scheme. ([Baker et al. 2026, Section 3.1](https://doi.org/10.1257/jel.20251650)).

**Identification.** Conditional parallel trends for the untreated potential outcome, no anticipation and strong overlap: the weighted treatment propensity is uniformly bounded away from zero and one over the covariate support ([Baker et al. 2026, Section 4.2](https://doi.org/10.1257/jel.20251650)).

**Run.** `method="drdid_panel"` → `DRDID::drdid_panel` (1.4.0).

**Options.** Required: `entity`, `post`, `pre`, `time`, `treatment`. Optional: `args`, `columns`, `definitions`, `seed`.

**ATT scores.** For regression adjustment on a panel, fit the model for untreated outcome changes on comparison units and subtract its predictions from the changes of treated units; average over the treated covariate distribution with the target weights. Use the official `staggered_did` route with `est_method="reg"` for the corresponding group-time score. State the working model and the accuracy required for extrapolation outside the comparison group support. ([Baker et al. 2026, Section 4.4](https://doi.org/10.1257/jel.20251650)).

For the panel ATT IPW score, fit the weighted propensity p(X); the comparison-unit weights are proportional to the target weights times p(X)/(1−p(X)), normalized within the comparison group. Normalize the treated target weights within the treated group. Record the unit weights defining the target and the propensity weights used to achieve covariate balance. ([Baker et al. 2026, Section 4.4](https://doi.org/10.1257/jel.20251650)).

State the working models for untreated outcome changes and the propensity score. Choose flexibility based on sample size and knowledge of untreated changes and treatment selection. Prefer doubly robust estimation; under the identifying conditions, consistency requires correct specification of at least one of the two working models for the customary parametric DR score. ([Baker et al. 2026, Section 4.4](https://doi.org/10.1257/jel.20251650)).

**Native arguments that change the result.** `covariates` and `i.weights` set the propensity-score and outcome-model covariates and normalized sampling weights through `options.args` (default none), using the pre period for panel data and each observation’s own period for repeated cross sections; `boot` (Bootstrap standard errors; default FALSE; via options.args); `boot.type` (Weighted or multiplier bootstrap; default weighted; via options.args); `nboot` (Number of bootstrap replications when enabled; default NULL; via options.args); `trim.level` (Propensity-score overlap trimming cutoff; default 0.995; via options.args). Use predetermined covariates for the baseline-conditioned ATT, holding their pre-anticipation values fixed across periods when the native route takes period-specific covariates. For a time-varying covariate, justify its evolution as exogenous to treatment. Treat variables affected by treatment as outcomes or mechanisms in the analysis of the total ATT. ([Baker et al. 2026, Sections 4.1 and 4.3](https://doi.org/10.1257/jel.20251650)).

**Outputs.** `ATT`: Average treatment effect on treated units; `se`: Estimated standard error; `att.inf.func`: Influence function when inffunc=TRUE.

**Checks before reporting.** Save baseline covariate means by treatment and comparison group and normalized mean differences under the adopted unit weights. Compute each normalized difference as the treated-minus-comparison mean divided by the square root of the average of the two group variances. An absolute value above 0.25 is a diagnostic benchmark; assess imbalance by the covariate’s contribution to untreated outcome changes. ([Baker et al. 2026, Section 4.1](https://doi.org/10.1257/jel.20251650)).

Plot fitted propensity scores by group and report extreme comparison weights and the units trimmed. The did and DRDID package default trims comparison units with propensity scores above 0.995. Choose a trimming rule using overlap and report the target after trimming, or use a justified bias correction to recover the original ATT. ([Baker et al. 2026, Section 4.4](https://doi.org/10.1257/jel.20251650)).

**Pitfalls.** Group indicators require 1 for treated and 0 for comparison units. A conventional covariate-adjusted TWFE coefficient is a weighted average of covariate-specific ATT terms with weights that can be negative plus terms due to model misspecification. A correctly specified model with constant conditional ATTs recovers the ATT; use an ATT-targeting score for heterogeneous effects or derive the restrictions and weights yielding the adopted ATT. ([Baker et al. 2026, Section 4.3](https://doi.org/10.1257/jel.20251650)).

**Sources.** https://cran.r-project.org/web/packages/DRDID/refman/DRDID.html, https://cran.r-project.org/web/packages/DRDID/news/news.html.

### `drdid_rc`

**Use when.** Two periods observed as repeated cross sections with one treated group; the target is the ATT under conditional parallel trends with covariates.

**Versus.** `drdid_panel`: Uses independent pre/post cross-section observations.

Use the [panel card](#drdid_panel) for the shared ATT, identifying conditions, inference arguments, outputs and group coding.

**Run.** `method="drdid_rc"` → `DRDID::drdid_rc` (1.4.0).

**Options.** Required: `post`, `pre`, `time`, `treatment`. Optional: `args`, `columns`, `definitions`, `seed`.

**Sources.** https://cran.r-project.org/web/packages/DRDID/refman/DRDID.html, https://cran.r-project.org/web/packages/DRDID/news/news.html.

### `multitreatment_did`

**Use when.** Two periods and several treatments switched on between them; the target is each treatment's coefficient in the first-difference regression with pre-period controls.

**Estimand.** Coefficients of the treatment vector in the regression of post-minus-pre outcomes on the treatments and pre-period controls.

**Identification.** Conditional parallel trends for each treatment, joint support of the treatment combinations, and additive effects.

**Run.** `method="multitreatment_did"` → `statsmodels` `OLS.fit` (0.14.6). The runner differences the outcome, requires every treatment to be zero before, and uses pre-period controls.

**Options.** Required: `entity`, `post`, `pre`, `time`, `treatments`. Optional: None.

**Native arguments that change the result.** `endog` (Dependent response vector for OLS; default none; built by the runner (post minus pre outcome)); `exog` (Regression design matrix, with treatment doses and controls; default none; built by the runner (treatments and pre-period controls)).

**Outputs.** `params`: OLS coefficient estimates; `bse`: Standard errors of estimated regression coefficients.

**Sources.** https://www.statsmodels.org/v0.14.6/generated/statsmodels.regression.linear_model.OLS.html.

## Staggered adoption

### `staggered_did`

**Use when.** Binary treatment with staggered absorbing adoption; the target is the cohort-time ATT(g,t) and its event-time, cohort or overall aggregation.

**Versus.** `sunab`: Uses group-time ATT(g,t) identification and selectable never-treated or not-yet-treated comparison groups. `continuous_did`: Treatment is indexed by adoption cohort; contdid additionally indexes treatment effects by dose.

**Estimand.** Group-time average treatment effects ATT(g,t), aggregated by cohort, calendar period, event time, or overall. The direct runner defaults to `aggregation.type="dynamic"` and accepts `simple`, `group`, `dynamic` and `calendar`. Choose the aggregation, cohort and horizon weights for the adopted target; report the weighting rule of the native `overall.att` scalar and the weights of each identified ATT(g,t) entering the target. ([Baker et al. 2026, Sections 5.1.3 and 5.2.4](https://doi.org/10.1257/jel.20251650)).

**Identification.** Conditional parallel trends in untreated potential outcomes for treated cohorts and comparison groups. Untreated potential outcomes apply up to the start of the specified anticipation period. Describe the adoption mechanism and the information on which units or policymakers choose adoption: permanent outcome components, recent outcomes and transitory shocks. Assess the joint restrictions on treatment selection and untreated outcome dynamics needed for parallel trends. ([Baker et al. 2026, Section 3.2](https://doi.org/10.1257/jel.20251650)).

Require strong overlap in the adopted weighted population for each conditional cohort-time comparison: the propensity to belong to the treated cohort among that cohort and its eligible controls is uniformly bounded away from zero and one over their covariate support. Assess this condition using pretreatment covariates and the eligible comparison units. ([Baker et al. 2026, Sections 4.2 and 5.2.5](https://doi.org/10.1257/jel.20251650)).

The direct runner requires `control_group` (`nevertreated` or `notyettreated`). PT-GT-NEV uses never-treated controls for each treated cohort and the last unaffected preperiod as baseline; it restricts post-adoption untreated trends relative to those controls. Preperiod coefficients diagnose the plausibility of those restrictions. ([Baker et al. 2026, Section 5.2.2](https://doi.org/10.1257/jel.20251650)).

Choose group-time comparisons for PT-GT-NEV or PT-GT-NYT, saturated cohort-by-event-time interactions with never-treated references for PT-GT-NEV, and standard additive untreated-outcome imputation or extended regression with post-treatment cohort-time interactions for PT-GT-ALL. Match covariate specifications, comparison and target weights to the identifying restrictions of the adopted estimator. ([Baker et al. 2026, Section 5.2.3](https://doi.org/10.1257/jel.20251650)).

**Run.** `method="staggered_did"` → `did::att_gt; aggte` (2.5.1).

**Options.** Required: `cohort`, `control_group`, `entity`, `time`. Optional: `aggregation`, `allow_unbalanced_panel`, `alp`, `anticipation`, `base_period`, `biters`, `bstrap`, `cband`, `clustervars`, `est_method`, `faster_mode`, `fix_weights`, `panel`, `seed`, `weightsname`.

**Native arguments that change the result.** `control_group` (Comparison cohort: never-treated or not-yet-treated; required; top-level option); `est_method` (First-step estimator: doubly robust, inverse-probability weighting, or regression; default dr; top-level option); `base_period` (Base period for pre-treatment comparisons; default universal for dynamic aggregation and varying otherwise; top-level option); `anticipation` (Number of periods before onset with possible anticipation; default 0; top-level option); `aggregation.type` (ATT(g,t) aggregation; default dynamic; options.aggregation); `clustervars` (One or two variables defining clustered inference; default NULL; top-level option); `bstrap` (Use multiplier bootstrap for inference; with inference options omitted, defaults to TRUE for dynamic aggregation with more than two periods and FALSE otherwise; top-level option); `cband` (Simultaneous confidence bands; same omitted-option default as bstrap; top-level option). Use the [panel card](#drdid_panel) for covariate timing, weighted ATT scores and overlap diagnostics. Supply `weightsname` for weighted estimation and choose the reference weight period with `fix_weights` or a fixed baseline-weight column.

**Outputs.** `att`: Estimated ATT(g,t) by cohort and period; `overall.att`: Overall aggregated average treatment effect; `egt`: Relative treatment times for dynamic aggregation.

**Checks before reporting.** Under no anticipation, common-base pre-treatment coefficients measure differences in untreated outcome changes between groups. Interpret their magnitude using the adoption mechanism and the relevance of the preperiods to post-treatment untreated trends; the identifying restriction concerns the post-treatment counterfactual. ([Baker et al. 2026, Section 5.1.2](https://doi.org/10.1257/jel.20251650)). Follow the [response to pre-treatment trends](#response-to-pre-treatment-trends) in selecting the specification.

Set `base_period="universal"` for event-study coefficients relative to g−1 (the last unaffected period before anticipation in designs with anticipation). The direct runner uses the universal reference by default for dynamic aggregation and varying for other aggregations. The varying reference supplies adjacent-period pretreatment diagnostics; post-treatment comparisons use the last unaffected baseline in either mode. ([Baker et al. 2026, Section 5.1.2](https://doi.org/10.1257/jel.20251650)).

**Pitfalls.** Conventional TWFE comparisons to already-treated cohorts mix changes in treatment effects with newly treated cohort effects. See the [Bacon card](#bacon) for the weights.

**Sources.** https://cran.r-universe.dev/did/doc/manual.html.

### `sunab`

**Use when.** Staggered absorbing adoption with unit and time fixed effects already in the specification; the target is cohort-weighted event-time effects from one fixest regression.

**Versus.** `staggered_did`: Creates Sun-Abraham cohort-by-event-time interactions; did computes ATT(g,t) using configurable comparison groups.

**Estimand.** Interaction-weighted cohort-relative-period treatment effects, aggregated to event-time average treatment effects.

**Identification.** For PT-GT-NEV use the never-treated reference cohort and saturated cohort-by-event-time interactions with g−1 as the baseline. The regression identifies each ATT(g,t) under no anticipation and the corresponding post-treatment parallel trends restriction; recover the adopted aggregation with its target weights ([Baker et al. 2026, Section 5.2.3](https://doi.org/10.1257/jel.20251650)).

**Run.** `method="sunab"` → `fixest::feols; sunab` (0.14.2).

**Options.** Required: `cohort`, `entity`, `time`. Optional: `aggregation`, `args`, `columns`, `confidence_level`, `definitions`, `fixed_effects`, `never_treated`, `seed`, `sunab`.

**Native arguments that change the result.** `ref.c` (Reference cohorts omitted from interaction dummies; default NULL; via options.args); `ref.p` (Reference relative periods; default -1; via options.args); `bin.rel` (Bin relative periods into specified categories; default none; via options.args); `att` (Aggregate event-study effects into an ATT; default FALSE; via options.args); `no_agg` (Output raw cohort-by-period interaction coefficients; default FALSE; via options.args).

**Outputs.** `coef`: Cohort-period or aggregated event-time coefficients in the fitted feols object.

**Pitfalls.** The fit drops always-treated cohorts. Use the correct cohort code for never-treated and always-treated units. At least two reference periods are required.

**Sources.** https://lrberge.github.io/fixest/reference/sunab.html.

### `did_imputation`

**Use when.** Staggered adoption where the untreated outcome model is fitted on untreated observations and imputed for treated cells; the target is a weighted average of treated-cell effects.

**Versus.** `did2s`: Imputes untreated potential outcomes before averaging treated residuals; did2s fits second-stage treatment-effect regressions.

**Estimand.** Weighted average treatment effects for treated observations using imputed untreated potential outcomes.

**Identification.** The model fitted on untreated observations identifies the mean untreated outcome for treated observations. The standard additive untreated-outcome imputation and two-stage models use PT-GT-ALL: untreated mean trends are common across all cohorts and all periods. Using multiple pretreatment periods as baselines relies on this stronger restriction. Specify the untreated-outcome model and its restrictions on covariate effects. ([Baker et al. 2026, Sections 5.2.2 and 5.2.3](https://doi.org/10.1257/jel.20251650)).

**Run.** `method="did_imputation"` → `didimputation::did_imputation` (0.6.0).

**Options.** Required: `cohort`, `entity`, `time`. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `first_stage` (Untreated-outcome regression specification; default NULL; via options.args); `wname` (Variable for observation estimation weights; default NULL; via options.args); `wtr` (Variables defining treatment-effect weights; default NULL; via options.args); `horizon` (Relative times over which to report treatment effects; default NULL; via options.args); `cluster_var` (Cluster variable for standard errors; default NULL; via options.args); `leaveout` (Leave-out variance correction; default FALSE; via options.args).

**Outputs.** `term`: Relative-time or aggregate treatment effect label; `estimate`: Imputation-based treatment effect estimate; `std.error`: Standard error of estimated treatment effect.

**Checks before reporting.** The pretrends option runs a pre-trend regression and preserves the primary estimates.

**Sources.** https://kylebutts.r-universe.dev/didimputation/doc/manual.html.

### `did2s`

**Use when.** Staggered adoption where untreated observations identify unit and time effects; the target is the treated-observation average or event-time effects, with the two-stage variance correction.

**Versus.** `did_imputation`: Second-stage treatment regressors use first-stage residualized outcomes; did_imputation imputes untreated potential outcomes for treated cells.

**Estimand.** Treatment or event-time coefficients from a two-stage regression residualizing outcomes with untreated observations.

**Identification.** Untreated observations identify the first-stage fixed-effects and covariate model. Use PT-GT-ALL for the standard additive first stage, as in the [imputation card](#did_imputation) ([Baker et al. 2026, Section 5.2.3](https://doi.org/10.1257/jel.20251650)).

**Run.** `method="did2s"` → `did2s::did2s` (1.3.0).

**Options.** Required: `cluster_var`, `first_stage`, `second_stage`, `treatment`. Optional: `args`, `columns`, `confidence_level`, `definitions`, `event_variable`, `reference_event_time`, `seed`.

**Native arguments that change the result.** `first_stage` (Fixed effects and covariates fitted on untreated observations; default none; top-level option); `second_stage` (Treatment or event-time regression specification; default none; top-level option); `weights` (Optional estimation weights; default NULL; via options.args); `bootstrap` (Select bootstrap covariance over the default analytic correction; default FALSE; via options.args); `n_bootstraps` (Number of bootstrap replications; default 250; via options.args); `vcov_method` (Analytic covariance computation backend; default sparse; via options.args).

**Outputs.** `fixest`: A fixest model containing treatment coefficients with two-stage-adjusted standard errors.

**Pitfalls.** Fit the first stage on untreated observations.

**Sources.** https://kylebutts.r-universe.dev/did2s/doc/manual.html.

### `fixes_event_study`

**Use when.** Event studies where several estimators (TWFE, CS, SA, BJS, TWM, FLEX) are compared on one interface with the same timing and reference period. Use an estimator that targets the adopted ATT under heterogeneous effects for the headline staggered DiD; retain ordinary TWFE as a coefficient diagnostic. The `fixes_event_study` runner requires the estimator choice. ([Baker et al. 2026, Section 5.3](https://doi.org/10.1257/jel.20251650)).

**Versus.** `sunab`: The estimator selects SA or one of five other methods. The SA path constructs Sun-Abraham interactions.

**Estimand.** Dynamic event-time treatment effects from a selected TWFE or staggered-adoption estimator.

**Identification.** Comparison cohorts and anticipation are specified for supported staggered-adoption estimators.

**Run.** `method="fixes_event_study"` → `fixes::event_study` (1.0.0).

**Options.** Required: `cohort`, `entity`, `estimator`, `time`. Optional: `args`, `columns`, `definitions`, `fixed_effects`, `never_treated`, `seed`.

**Native arguments that change the result.** `estimator` (Event-study estimator: twfe, cs, sa, bjs, twm, or flex; required; top-level option); `control_group` (Untreated comparison: never-treated or not-yet-treated; default nevertreated; via options.args); `baseline` (Omitted reference relative period; default -1; via options.args); `cluster` (Cluster specification for covariance; default NULL; via options.args); `weights` (Optional estimation weights; default NULL; via options.args); `boot_reps` (Number of bootstrap replications for bootstrap inference; default 999; via options.args).

**Outputs.** `estimate`: Estimated treatment effect by relative period; `std.error`: Estimated standard error by relative period; `relative_time`: Event time relative to first treatment.

**Pitfalls.** With irregular calendar spacing, interval and time_transform affect event-time calculation. With heterogeneous treatment dynamics across cohorts, conventional staggered TWFE leads and lags can mix effects across cohorts and event times in both pre-treatment and post-treatment coefficients. Use clean cohort-time or interaction-weighted event studies to estimate the target. ([Baker et al. 2026, Section 5.3](https://doi.org/10.1257/jel.20251650)).

**Sources.** https://yo5uke.com/fixes/reference/event_study.html.

### `lp_did`

**Use when.** Staggered adoption where each horizon uses its clean control group; the target is the horizon-specific effect from local projections.

**Versus.** `bacon`: Employs horizon-specific clean controls, whereas Bacon decomposes TWFE coefficients into 2x2 comparison contributions.

**Estimand.** Horizon-specific local-projection difference-in-differences treatment effects based on clean treated-control comparisons.

**Identification.** Clean controls must remain untreated over the horizon of each comparison.

**Run.** `method="lp_did"` → `StatsPAI` `statspai.did.lp_did.lp_did` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543).

**Options.** Required: `entity`, `time`, `treatment`. Optional: `args`, `definitions`, `weights`.

**Pitfalls.** The StatsPAI documentation records a pending comparison of its LP-DiD implementation with the published paper.

**Sources.** https://www.nber.org/papers/w31184, https://github.com/brycewang-stanford/StatsPAI/blob/main/docs/guides/choosing_did_estimator.md.

### `bacon`

**Use when.** A two-way fixed effects DiD coefficient is reported or inherited and the question is which 2x2 comparisons and weights produce it.

**Versus.** `staggered_did`: Decomposes a TWFE coefficient. Staggered DiD directly estimates cohort-time ATT(g,t).

**Estimand.** TWFE difference-in-differences coefficient as a weighted average of all two-group, two-period DID estimates.

**Identification.** Assess no anticipation, parallel trends and within-cohort constancy of treatment effects over time to recover a causal average from TWFE. The adopted target additionally requires its cohort weights to match those of TWFE ([Baker et al. 2026, Section 5.3](https://doi.org/10.1257/jel.20251650)).

**Run.** `method="bacon"` → `StatsPAI` `statspai.did.bacon.bacon_decomposition` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543).

**Options.** Required: `entity`, `time`, `treatment`. Optional: `args`, `definitions`, `weights`.

**Outputs.** `beta_twfe`: TWFE coefficient reconstructed from the decomposition; `decomposition`: Component 2x2 comparisons with weights and estimated effects.

**Checks before reporting.** Decomposition weight shares: Inspect weights for already-treated-versus-later-treated comparisons.

**Pitfalls.** The Bacon decomposition has nonnegative weights on the 2×2 comparisons; the implied weights on individual cohort-time treatment effects can be negative. Under parallel trends and no anticipation, comparing a newly treated cohort to an already-treated cohort subtracts the change in the latter cohort’s treatment effect from the newly treated cohort’s effect. ([Baker et al. 2026, Section 5.3](https://doi.org/10.1257/jel.20251650)).

**Sources.** https://doi.org/10.1016/j.jeconom.2021.03.014, https://brycewang-stanford.github.io/StatsPAI/guides/mixtape_castle_replication/.

## Switching and continuous treatments

### `did_multiplegt_dyn`

**Use when.** Treatment that is non-binary or switches on and off; the target is the effect of the first treatment change at each horizon among switchers.

**Versus.** `nonabs_did`: Direct DCDH estimator for first-switch designs; nonabs_did also wraps PanelMatch and fect estimators. `staggered_did`: Allows nonbinary and nonabsorbing treatments alongside staggered absorbing adoption.

**Estimand.** Horizon-specific intertemporal average treatment effects of a first treatment change, among switchers.

**Identification.** Parallel trends for untreated potential outcomes within the relevant treatment-history comparison groups.

**Run.** `method="did_multiplegt_dyn"` → `DIDmultiplegtDYN::did_multiplegt_dyn` (2.4.0).

**Options.** Required: `entity`, `time`, `treatment`. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `effects` (Number of post-switch horizons estimated; default 1; via options.args); `placebo` (Number of pre-switch placebo estimates; default 0; via options.args); `normalized` (Normalize effects by treatment-dose changes; default FALSE; via options.args); `controls` (Time-varying control variables; default NULL; via options.args); `only_never_switchers` (Restrict controls to units with a constant treatment; default FALSE; via options.args); `cluster` (Cluster variable; default NULL; via options.args); `same_switchers` (Use same switcher sample at all horizons; default FALSE; via options.args).

**Checks before reporting.** Compare pre-switch placebo event-time estimates with zero in the final [inference stage](#inference).

**Sources.** https://cran.r-project.org/web/packages/DIDmultiplegtDYN/refman/DIDmultiplegtDYN.html.

### `nonabs_did`

**Use when.** Binary treatment that switches on and off; one estimator at a time (DCDH, PanelMatch, IFE, FE, MC) on a common event-time axis.

**Versus.** `did_multiplegt_dyn`: Dispatches among several distinct estimators; did_multiplegt_dyn uses the DCDH event-study estimator.

**Estimand.** Event-time estimates from a selected DCDH, PanelMatch, or fect estimator, harmonized to one relative-time scale.

**Identification.** Underlying identification assumptions depend on the selected DCDH, PanelMatch, or fect estimator.

**Run.** `method="nonabs_did"` → `nonabsdid::nabs_event_study` (0.4.1.9000).

**Options.** Required: `entity`, `estimator`, `time`, `treatment`. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `method` (Choose DCDH, PanelMatch, IFE, FE, or MC estimation; default DCDH; via options.args); `lags` (Number of periods after treatment transition; default 6; via options.args); `leads` (Number of periods before treatment transition; default 8; via options.args); `controls` (Optional covariates passed to compatible underlying estimators; default NULL; via options.args); `cluster` (Variable for clustered standard errors; default unit; via options.args).

**Outputs.** `time`: Unified relative event time; `estimate`: Underlying estimator treatment-effect estimate; `std.error`: Estimated standard error.

**Pitfalls.** Use the selected method's estimand, comparison group and cohort coverage. Pin versions to retain the matching estimator output structure.

**Sources.** https://takuma1102.r-universe.dev/nonabsdid/doc/manual.html, https://takuma1102.github.io/nonabsdid/.

### `continuous_did`

**Use when.** Each unit has a fixed treatment dose, adoption common or staggered; the target is the dose response ATT(d) or the marginal response ACRT(d).

**Versus.** `staggered_did`: Estimates dose-response ATT(d) or causal-response ACRT(d); staggered_did identifies cohort-time ATT(g,t).

**Estimand.** Dose-specific ATT(d) or average causal response ACRT(d), selected by target_parameter.

**Identification.** ATT(d) requires parallel trends in untreated outcomes; ACRT(d) additionally requires strong parallel trends across doses (Callaway, Goodman-Bacon and Sant'Anna).

**Run.** `method="continuous_did"` → `contdid::cont_did` (0.1.2). Use the [fixed-dose contract](continuous-did.md#fixed-dose-continuous-did) for the comparison group.

**Options.** Required: `cohort`, `definitions`, `dose`, `entity`, `seed`, `time`. Optional: `args`, `columns`, `plot`, `quantity`.

**Native arguments that change the result.** `target_parameter` (Dose-response level or causal-response slope; default level; via options.args); `aggregation` (Dose or event-study aggregation; the binding rejects `none`; default dose; via options.args); `dose_est_method` (Parametric B-spline or CCK nonparametric estimation; default parametric; via options.args); `degree` (Polynomial degree for dose-response splines; default 3; via options.args); `num_knots` (Number of dose spline knots; default 0; via options.args); `biters` (Multiplier bootstrap repetitions; default 1000; via options.args).

**Pitfalls.** The dose variable must be constant over time within each unit, even before adoption. The aggregation=none mode and treatment_type=discrete are currently unsupported.

**Sources.** https://cran.r-project.org/web/packages/contdid/refman/contdid.html, https://arxiv.org/abs/2107.02637.

## Distributional effects

### `quantile_did`

**Use when.** Staggered or two-period adoption and the target is the effect on quantiles of the treated group's outcome distribution.

**Versus.** `changes_in_changes`: Uses Quantile Difference-in-Differences identifying strategy for counterfactual outcome distributions.

**Estimand.** Quantile treatment effect on the treated, QTT(τ), and the group-time ATT.

**Identification.** Parallel trends in the untreated outcome quantiles at each rank, no anticipation, and stable comparison populations.

**Run.** `method="quantile_did"` → `qte::qdid` (2.0.0). The [distributional execution contract](contrasts.md#marginal-quantile-and-counterfactual-distribution-effects) defines the arguments and saved outputs for both distributional DiD methods.

**Sources.** https://cran.r-project.org/web/packages/qte/refman/qte.html.

### `changes_in_changes`

**Use when.** Staggered or two-period adoption, a continuous outcome, and the target is the treated group's counterfactual distribution under a monotone outcome model.

**Versus.** `quantile_did`: Uses Change in Changes identifying strategy for counterfactual outcome distributions.

**Estimand.** Quantile treatment effect on the treated, QTT(τ), from the changes-in-changes counterfactual distribution.

**Identification.** Untreated outcome strictly increasing in a scalar unobservable whose distribution is time-invariant within each group, with support conditions (Athey and Imbens 2006).

**Run.** `method="changes_in_changes"` → `qte::cic` (2.0.0). Use the [quantile DiD card](#quantile_did) for the shared execution contract.

**Sources.** https://cran.r-project.org/web/packages/qte/refman/qte.html, https://doi.org/10.1111/j.1468-0262.2006.00668.x.

## Synthetic control

### `synthetic_control`

**Use when.** One treated unit, a donor pool and a long pre-period; the target is the post-treatment gap between the treated unit and its synthetic control.

**Versus.** `generalized_synth`: Uses donor-weighted synthetic control for a single treated unit. Generalized synthetic control fits interactive fixed effects for several treated units.

**Estimand.** Treated-minus-synthetic-control outcome gap using a convex combination of untreated donor units.

**Identification.** A weighted combination of untreated donors approximates treated-unit preintervention predictors and outcomes.

**Run.** `method="synthetic_control"` → `pysyncon; statsmodels` `Synth.fit; OLS.fit` (pysyncon=1.7.0; statsmodels=0.14.6). The runner splits the pre-period into training (up to training_end) and validation (up to pre_end) for the predictor weights.

**Options.** Required: `entity`, `pre_end`, `time`, `training_end`, `treated`. Optional: None.

**Native arguments that change the result.** `X0` (Donor-unit pre-intervention predictor matrix; default none; built by the runner from the panel); `X1` (Treated-unit pre-intervention predictor vector; default none; built by the runner from the panel); `Z0` (Donor-unit pre-intervention outcomes; default none; built by the runner from the panel); `Z1` (Treated-unit pre-intervention outcomes; default none; built by the runner from the panel); `custom_V` (User-specified predictor importance matrix; default None; fixed by the runner (data-driven V)).

**Checks before reporting.** Pre-intervention donor fit: Compare preintervention treated outcomes with the synthetic control. Treated unit and donor pool fixed before estimation, with each omitted donor and its reason saved in `definitions`. See [inference](#inference) for placebos.

**Sources.** https://sdfordham.github.io/pysyncon/synth.html.

### `scm_diagnostics`

**Use when.** A single treated unit and the question is whether the synthetic control fit and placebo distribution support the estimated gap.

**Versus.** `synthetic_control`: Uses StatsPAI classic synthetic control and native placebo diagnostics; synthetic_control fits pysyncon donor weights.

**Estimand.** Post-treatment treated-minus-synthetic-control gap for a single treated unit.

**Identification.** Classic synthetic control requires a credible donor-weighted pre-treatment match.

**Run.** `method="scm_diagnostics"` → `StatsPAI` `statspai.synth.scm.synth` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543).

**Options.** Required: `entity`, `time`, `treated`, `treatment_time`. Optional: `args`, `definitions`, `weights`.

**Native arguments that change the result.** `method` (Select classic synthetic control; default classic; via options.args); `treatment_time` (Intervention onset separating pre- and post-treatment observations; default none; top-level option); `covariates` (Optional outcome-predictor covariate list; default none; via options.args).

**Checks before reporting.** Pre-treatment RMSPE: Poor fit flagged when pre-treatment RMSPE exceeds post-treatment effect. Treated unit and donor pool fixed before estimation, with each omitted donor and its reason saved in `definitions`. Save the donor weights and the pre-treatment fit statistics.

**Pitfalls.** Classic SCM is listed for one treated unit, few pre-periods, and good donor fit.

**Sources.** https://brycewang-stanford.github.io/StatsPAI/guides/synth/.

### `synthdid`

**Use when.** A block of treated units adopting at one date, a balanced panel, and many control units and pre-periods; the target is the average effect over the treated block.

**Versus.** `generalized_synth`: Requires simultaneous adoption in treated block; generalized_synth accommodates multiple treatment-onset dates. `synthetic_control`: Combines control-unit and pre-period time weights. Synthetic control uses donor-unit weights.

**Estimand.** Average treatment effect over the treated unit-by-post-period block using synthetic difference-in-differences.

**Identification.** Untreated outcomes follow a model in which unit and time weights balance pre-treatment trends (Arkhangelsky et al. 2021).

**Run.** `method="synthdid"` → `synthdid::panel.matrices; synthdid_estimate` (0.0.9).

**Options.** Required: `entity`, `time`, `treatment`, `variance`. Optional: `args`, `columns`, `confidence_level`, `definitions`, `seed`.

**Native arguments that change the result.** `N0` (Count of control units in panel matrix; default none; via options.args); `T0` (Number of pre-treatment periods; default none; via options.args); `X` (Time-varying covariate array; default empty array; via options.args); `eta.omega` (Regularization scale for unit weights; default (Ntr*Tpost)^(1/4); via options.args); `eta.lambda` (Regularization scale for time weights; default 1e-6; via options.args); `weights` (Optionally pre-specified donor-unit and pre-treatment time weights; default list(omega=NULL,lambda=NULL); via options.args).

**Outputs.** `estimate`: Average treatment effect estimate over treated block; `weights`: Unit and time weights attached as estimate attributes; `setup`: Panel matrix and treatment-block structure attached as attributes.

**Checks before reporting.** Pre-treatment fit of the weighted controls. Treated unit and donor pool fixed before estimation, with each omitted donor and its reason saved in `definitions`. The saved effect curve reports period-specific results.

**Pitfalls.** panel.matrices requires a balanced panel and simultaneous treatment adoption.

**Sources.** https://synth-inference.github.io/synthdid/reference/synthdid_estimate.html, https://synth-inference.github.io/synthdid/reference/panel.matrices.html, https://doi.org/10.1257/aer.20190159.

### `generalized_synth`

**Use when.** Treated units share one absorbing adoption date and have at least five pretreatment periods, the balanced consecutive panel has never-treated donors, and untreated outcomes are driven by a few common factors; the target is the ATT from interactive-fixed-effects imputation.

**Versus.** `synthdid`: Both use a common adoption date. `synthetic_control`: Uses donor weights for a single treated unit. Generalized synthetic control imputes untreated outcomes using interactive fixed effects.

**Estimand.** Average treatment effect on treated units from observed outcomes minus interactive-fixed-effects counterfactual predictions.

**Identification.** Untreated potential outcomes follow a linear interactive-fixed-effects model.

**Run.** `method="generalized_synth"` → `gsynth::gsynth` (1.4.0). The runner calls gsynth with force="two-way", CV=FALSE, r=options.factors, se=TRUE, inference="parametric" and nboots=options.bootstraps.

**Options.** Required: `bootstraps`, `entity`, `factors`, `seed`, `time`, `treatment`. Optional: None.

**Native arguments that change the result.** `r` (Number or candidate range of interactive factors; default 0; set by options.factors); `CV` (Select factor rank using cross-validation; default TRUE; fixed by the runner at FALSE); `force` (Choice of unit, time, or two-way fixed effects; default unit; fixed by the runner at two-way); `criterion` (Factor-rank selection criterion; default mspe; fixed by the runner); `nboots` (Bootstrap replications when se=TRUE; default 200; set by options.bootstraps); `inference` (Parametric or nonparametric bootstrap; default NULL; fixed by the runner at parametric); `min.T0` (Minimum untreated periods required for treated unit inclusion; default 5; fixed by the runner).

**Outputs.** `att.avg`: Overall average treatment effect on treated units; `att`: Estimated treated-group effects by time; `Y.ct`: Estimated untreated counterfactual outcomes for treated units; `r.cv`: Selected or supplied number of factors.

**Checks before reporting.** Pre-treatment fit of the imputed counterfactual for treated units at the chosen number of factors. Treated unit and donor pool fixed before estimation, with each omitted donor and its reason saved in `definitions`.

**Pitfalls.** The runner rejects panels with fewer than five common pretreatment periods before calling the native estimator.

**Sources.** https://cran.r-project.org/web/packages/gsynth/refman/gsynth.html.

## Inference

Conduct the inference below in stage 6, after the selection and placement of the main specifications and exhibits. Native runners can return standard errors during estimation; choose and evaluate the inferential procedures for the adopted results at this final stage.

**Conditional DiD.** Account for nuisance estimation in inference.

**Staggered DiD.** Report the magnitude and precision of preperiod contrasts against economically relevant trend deviations. Choose the sample and main specification on substantive grounds before the pretrend test; a selection rule based on its p-value can exacerbate bias. ([Baker et al. 2026, Section 5.1.2](https://doi.org/10.1257/jel.20251650)). Report the comparison group, base period and pre-treatment test p-value from att_gt. A large pretrend-test p-value indicates compatibility of the preperiod evidence with flat pretrends; post-treatment counterfactual trends require their own justification.

For dynamic aggregation with more than two observed periods, the direct runner defaults to `bstrap=true` and `cband=true` when inference options are omitted. For joint inference on the event-study curve, set both to true, supply a seed and bind the adopted cluster labels when clustering is used. Report the pointwise intervals and simultaneous bands with their respective coverage targets. ([Baker et al. 2026, Sections 5.1.3 and 5.2.4](https://doi.org/10.1257/jel.20251650)).

**Switching treatments.** Compare pre-switch placebo event-time estimates with zero, the identifying restriction.

**Synthetic control.** Use `scm_diagnostics` for in-space placebos (`args.placebo_units`) and in-time placebos (`args.placebo_time`, a false treatment date inside the pre-period). Report the relevant placebo distribution and, when needed, leave-one-out donors (`args.loo`). Placebo p-value >= 0.1 triggers AssumptionWarning even with a visible gap. Conformal inference requires a separate implementation.

For `synthdid`, set the variance in `options.variance` (`method` placebo, bootstrap or jackknife, and `replications`) and report both; placebo variance needs more control units than treated units. Joint bands require cross-period covariance. For `generalized_synth`, assess sensitivity of the ATT to the number of factors (one lower and one higher) when the conclusion depends on that choice.

## Sensitivity to parallel trends

### `honest_did`

**Use when.** An event study is estimated and the conclusion must be checked against bounded violations of parallel trends.

**Versus.** `staggered_did`: Constructs sensitivity confidence sets from existing event-study coefficients. Staggered DiD estimates ATT(g,t) from panel observations.

**Estimand.** Scalar target theta = l_vec'tau with robust confidence sets under smoothness (SD) or relative magnitudes (RM) restrictions.

**Identification.** SD bounds the change in the slope of the untreated group gap between successive periods by M. At M=0 the gap is linear over time. RM bounds each post-treatment period-to-period change in the untreated gap by Mbar times the largest absolute pre-treatment period-to-period change.

**Run.** `method="honest_did"` → `HonestDiD::createSensitivityResults` for `restriction="smoothness"` (SD); `HonestDiD::createSensitivityResults_relativeMagnitudes` for `restriction="relative_magnitudes"` (RM; version 0.2.8 for both). Use the saved event-study coefficients with their full joint covariance, ordered from pre-treatment through post-treatment; from staggered_did they require `base_period="universal"`.

**Options.** Required: `post_terms`, `pre_terms`, `restriction`. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `Mvec` (SD bounds; via options.args; evaluate M=0 and positive bounds); `bound` (Use deviations from parallel or linear trends; default deviation from parallel trends; via options.args); `method` (Robust interval construction method; default C-LF; via options.args); `Mbarvec` (Sensitivity bounds to evaluate; default NULL; via options.args); `l_vec` (Linear combination of post-treatment effects defining target parameter; default first basis vector; via options.args); `monotonicityDirection` (Optional monotonicity restriction on deviations; default NULL; via options.args); `biasDirection` (Optional sign restriction on deviations; default NULL; via options.args); `alpha` (Complement of confidence coverage for robust sets; default 0.05; via options.args).

**Outputs.** `lb`: Lower bound of robust confidence interval; `ub`: Upper bound of robust confidence interval; `M`: Corresponding sensitivity magnitude.

**Checks before reporting.** For the adopted target and economically relevant regions of the SD and RM grids, find the M and Mbar values at which the robust confidence interval reaches or spans the null value. Report the bounds, their units and the intervals. Present linear trend extrapolation alongside SD M=0 under the [identifying restriction above](#response-to-pre-treatment-trends).

**Pitfalls.** Linear-trend-deviation bounds require more than one pre-treatment period.

**Sources.** https://cran.r-project.org/web/packages/HonestDiD/refman/HonestDiD.html.
