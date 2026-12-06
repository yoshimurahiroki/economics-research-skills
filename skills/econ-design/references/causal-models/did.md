# Difference-in-differences and synthetic control

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/causal-models/did.md SECTION` (its number or title).

- Design fixed before estimation
- Analysis sequence
- Regression event-study specifications
- Response to pre-treatment trends
- Which method
- Two-period and multiple-treatment designs
- Staggered adoption
- Switching and continuous treatments
- Distributional effects
- Local projections
- Synthetic control
- Extensions of synthetic controls
- Inference
- Sensitivity to parallel trends
<!-- END GENERATED CONTENTS -->

Method cards for the difference-in-differences, event-study and synthetic-control methods run by `python3 skills/econ-data/scripts/research_causal.py run SPEC.json --output RESULT.json`. The shared specification fields are in [specification and result](contract.md#specification-and-result); R methods take `inference={"type":"official"}` and supply native arguments through `options.args`. Each card gives when to use the method, its comparison with related methods, the estimand, the identifying conditions, the runner call and options (checked against the code), the native arguments that change the result, the outputs, the checks before reporting, documented pitfalls and sources.

## Design fixed before estimation

Follow the eight steps of [Baker et al. (2026), §6, pp. 550–551](https://doi.org/10.1257/jel.20251650). Steps 1–4 fix the design before any estimate is computed; the pre-treatment event-study coefficients are estimates as well. Step 5 estimates; Steps 6 and 7 assess sensitivity and heterogeneity; Step 8 changes the design when its assumptions are implausible or refuted.

When a policy change is known in advance, conduct the first wave of a prospective quasi-experimental study before the change: survey the treatment and comparison groups and fix the sample and the survey questions in this wave (Card 2022, p. 1776).

1. **Target and weights (Step 1).** Define the ATT(t) or ATT(g,t), the summary aggregation and the unit weights. Weights are part of the target: weighted and unweighted estimates answer different questions and are reported as different targets (§3.1, p. 504).
2. **Identification (Step 2).** Take the anticipation window from institutional dates (announcement, enactment, court decision). For group-time long differences set the reference at g−A−1, where g is the first treatment period and A is the adopted number of anticipation periods (Baker et al. 2026, p. 503 and 527–528); for regression event studies choose one unaffected event time or constrain the coefficients over an unaffected pre-event window to average to zero, balancing the suitability of the counterfactual baseline and the precision from more data (Miller 2023, p. 209–211). State the parallel-trends assumption and the comparison group. Choose covariates among the determinants of untreated outcome changes or of treatment assignment, measured before the anticipation window (§5.1.4, p. 533). Report a balance table of baseline levels and of pre-treatment changes with normalized differences, weighted and unweighted (§4.1, pp. 511–513). State the outcome scale; when several scales are reported, state parallel trends for each and apply Roth and Sant’Anna’s (2023b) falsification tests of functional-form invariance (§3.2, pp. 506–507).
Apply the basic design to other places or countries with comparable institutional variation; compare effects on common outcomes and record the changes in assignment and target population (Card 2022, p. 1777).

3. **Estimator and inference (Steps 3–4).** Fix the estimator, comparison group, base period and the source of randomness with its clustering level before estimation (§6, p. 551).
4. **One design across data sources.** When several data sources measure the same outcome, apply the same target definition, estimator, comparison group, anticipation window, reference period, covariate set and weighting rule to every source. Record each difference that the data structure forces, such as an unbalanced-panel option for a source published in some unit-years, with its reason.
5. **Pre-treatment fit and the reference period.** Fix the anticipation window, reference period, covariate set, comparison group, sample and estimator before estimation; where a dip is part of the process bundled with the event, place the counterfactual baseline before the beginning of the dip (Miller 2023, p. 211–212). Retain the initial estimates when evidence of such a process calls for a new design in Step 8; reference-period changes assessing sensitivity belong to Step 6. Conditioning the specification on a pre-trend test can exacerbate bias (Roth 2022, AER: Insights 4(3), p. 305; Baker et al. 2026, §5.1.2, p. 530).
6. **Reading pre-treatment coefficients.** Use the uniform band of the pre-treatment ATT(t), the power of the pre-test against an economically relevant violation, and bounds on the size of violations (Bilinski and Hatfield; Rambachan and Roth) (§5.1.2, pp. 529–530). Baker et al. caution against judging pre-trends by an eye test (p. 530); comparing the size of pre-treatment coefficients with the post-treatment estimate is such a test.
7. **Step 8.** When parallel trends require implausible restrictions or the evidence refutes them, explore other designs and record the change (§3.2, p. 507; §6, p. 551).

## Analysis sequence

Apply the six stages of the [empirical workflow](../../../econ-data/references/empirical.md) to DiD and synthetic control.

1. Develop the research question, hypotheses and storyline. Define the treatment, comparison group and economic outcome, the population, treatment history and counterfactual history, and the effect size relevant to the research question. For interference, define own treatment and exposure to other units, the direct and spillover effects and the relevant exposure comparison.
2. Compare group means, time series and conditional descriptive statistics, and update the storyline as the comparisons reveal changes in composition and trends. Save a unit-by-time treatment-status plot (untreated, treated, missing), outcome trajectories, adoption and reversal dates, untreated support, covariate support, observation windows and outcome scale. For synthetic control, compare common and unit-specific fluctuations, denominators, aggregation units and the expected effect with the outcome variation.
3. Reconsider the question, hypotheses and storyline in light of the descriptive evidence.
4. Choose the candidate specifications that identify the effects needed for the storyline. Set the population, outcome scale, weights, reference period, comparison groups and covariates. Define the last unaffected period, anticipation window, treatment history and clean comparison support. Ordinary ATT comparisons require that other units’ treatment leaves each unit’s potential outcomes unchanged; with spillovers, use an exposure comparison and account for contaminated controls. See [Networks and spillovers](../designs.md#networks-and-spillovers). Fix these choices under the [design fixed before estimation](#design-fixed-before-estimation); the candidates vary in target or outcome scale, and every other choice stays as fixed there. Prespecify economic equivalence margins for the relevant candidates. Follow the [response to pre-treatment trends](#response-to-pre-treatment-trends).
5. Run the candidate analyses, retain the results in the work record and adopt specifications for the corresponding claims and exhibits. Adoption follows the design fixed in Steps 1–4. Arrange the adopted results in the storyline. Save identified cells, actual weights and horizon counts, dropped coordinates and their reasons, and prediction fit or cross-validation choices required to estimate the adopted model.
6. After placing the main results in the exhibits, conduct [inference](#inference) and the minimum [sensitivity analysis](#sensitivity-to-parallel-trends) needed to support the conclusions. When the evidence changes the identifying argument or the target, retain the original results and return to stages 3–5 before repeating stage 6.

**Reference-period selection warning.** Defining the sample, weights or unit types from the outcome or outcome-related values in the event-study reference period can pull the coefficients into a V-shaped pattern with a trough at the reference period. A transitory low group difference in that period raises the measured differences on both sides after normalization. Use an earlier predetermined date or a justified multi-period pre-treatment measure for these definitions, fix them across event times and compare the group series under the adopted definitions. For example, with treatment in 2022 and 2021 as the reference year, selecting units by their 2021 outcome, weighting by 2021 outcome-related counts or classifying unit types by 2021 outcomes couples all three definitions to the reference. Use earlier information or pre-treatment averages and examine coverage under the resulting sample rules.

## Regression event-study specifications

For a regression event-study model, adopt the counterfactual, normalization and identifying restrictions at Step 2; save the model diagnostics and specification comparisons at Steps 5 and 6. These designs use the corresponding regression or a research-specific implementation of the explicit restrictions.

Under experimental assignment, when untreated units provide the counterfactual levels, use a full set of event-time dummies and set the unit effects to zero; with an intercept and unit and calendar-time effects, omit one category from each set of fixed effects (Miller 2023, p. 209).

When event-time dummies are collinear with the panel fixed effects or trend controls, make the additional restrictions on event coefficients explicit and choose restrictions supported by the economics of the setting, favoring restrictions on the pre-event coefficients (Miller 2023, p. 209–210).

Save the numbers of possible and estimated categories for each calendar-time, unit or unit-type and event-time dummy set, every imposed restriction and dropped term, and the rank of the relevant part of the design matrix (Miller 2023, p. 210).

With treated and untreated units balanced in calendar time, estimate a coefficient for each event time; end caps impose equality in each tail and are appropriate when underlying trends and trending effects in the pooled tail are implausible (Miller 2023, p. 215). Dropping observations outside the event window reduces power and in timing-based designs disrupts calendar-time balance; a reference category of distant pre-event observations keeps event time −1 and the post-event tail separate, and plotted end-cap estimates carry a distinct symbol or figure note (Miller 2023, p. 215–216).

For greater precision, pool adjacent event-time terms or use piecewise linear splines allowing a jump or break at the event; plot the unrestricted estimates alongside the pooled or spline estimates to reveal patterns obscured by the restrictions (Miller 2023, p. 216).

Inspect the pre-event coefficients in DiD-type and hybrid designs and assess their overall trend with a mean-zero pre-event window; in timing-based data the linear pre-trend is collinear with the fixed effects, so set a second pre-event coefficient to zero and inspect nonlinear departures, or use credible end-cap restrictions to identify the pre-event trend (Miller 2023, p. 211 and 217).

With three or fewer pre-event terms, judge the apparent trend in light of the variability of the estimates, consider extending the pre-event window, and plot the linear pre-trend from a parametric model on the coefficient graph (Miller 2023, p. 217).

Set the event-time dummies to zero in the fitted model and average the predicted outcomes of treated units by calendar time; plot these counterfactual outcomes with the actual averages for each treated unit type in timing-based and hybrid designs (Miller 2023, p. 212).

With unit-specific linear trends, impose at least one further restriction on the event-study coefficients to preserve the panel fixed effects, for example equality of two pre-event coefficients; examine the pivot in the estimated effects under alternative credible restrictions and the nonlinear departures from the imposed pre-trend (Miller 2023, p. 219–220).

Estimate the trend coefficients on pre-event data alone or estimate unrestricted coefficients on all post-event dummies; use a post-event end cap with trend controls when treatment effects are expected to be constant in that tail (Miller 2023, p. 219–220).

Space two equated event coefficients farther apart to reduce the influence of noise, or, with DiD-type or hybrid data, average across reference-period coefficients by imposing a zero slope: sum over j in [k1,k2] of (j − (k1+k2)/2) γ_j = 0 (Miller 2023, p. 220).

In timing-based data, linear trend controls with the extra identifying restriction can induce quadratic trends in the event-study coefficients; use a common trend for units sharing the same event date, since the remaining unit-specific trends are orthogonal to the event-time dummies (Miller 2023, p. 220–221).

In cohort studies with birth year as the time axis, specify age, cohort and survey-time effects when theory calls for all three, resolving their collinearity by parameter restrictions; examine a specification with age-by-cohort, cohort-by-survey-time or age-by-survey-time fixed effects, which absorbs more identifying variation (Miller 2023, p. 225–226).

When the thought experiment centers on birth cohorts, choose weights according to the target: weights based on sample size for statistical power or weights proportional to cohort population for representativeness, accounting for differences in the fractions sampled (Miller 2023, p. 226).

For a conventional event-study regression with heterogeneous effects, run the Sun–Abraham auxiliary regressions of cohort-by-event-time indicators on the original event-study regressors and fixed effects; save the implied weights on each unit-type and event-time effect and compare them with the desired weights (Miller 2023, p. 225).

## Response to pre-treatment trends

When the treatment and comparison groups have differential pre-treatment trends, apply the same response to every data source that measures the outcome. Items 1–3 change the identification condition; choose among them in Step 2 from the economics of the setting and the [design fixed before estimation](#design-fixed-before-estimation). Item 4 is Step 6 sensitivity.

1. **Conditional parallel trends.** Select covariates that explain differences in untreated outcome changes or treatment assignment, chosen from the setting. Fix their values before treatment and the anticipation window. Report unconditional and conditional pre-treatment group trends and assess overlap, then estimate the conditional ATT using regression adjustment, IPW or doubly robust estimation. [Baker et al. (2026), §5.1.2, p. 531](https://doi.org/10.1257/jel.20251650): “When pre-trends suggest that Assumption PT-ES fails, a way forward is to assume that it holds only after conditioning on covariates and proceeding similarly to Section 4.4; we discuss this path in detail in Section 5.1.4.” In §5.1.4, p. 533: “Figure 4 shows weighted event study estimates using our three preferred covariate strategies: regression adjustment, inverse propensity weighting, or doubly-robust estimation.”
2. **Unit- or group-specific linear trends.** [Baker et al. (2026), §5.1.2, p. 531](https://doi.org/10.1257/jel.20251650): “We note, however, that the practice of using unit-specific linear trends deviates from the standard DiD procedures: It relies on alternative identification assumptions involving an explicit parametric model for unit-specific trends.” Baker et al. list Mora and Reggio (2019), Wooldridge (2025, §7), Lee and Wooldridge (2023) and Freyaldenhoven et al. (2024). For an exponential mean, Wooldridge (2023, EJ 26, p. C53) adds cohort-specific linear trends to the index. The adjustment is valid when the difference in trends is exactly linear (Rambachan and Roth 2023, RES 90, p. 2558). State the parametric model, the fitting period, the extrapolated counterfactual, and the target and weights of each result; check the model on held-out pre-treatment periods (Liu et al. 2024, p. 168) or with the richer untreated model of Borusyak et al. (2024, Test 1).
3. **Measured confounder.** Freyaldenhoven, Hansen and Shapiro (2019) use a proxy affected by the confounder of treatment and outcome, with a zero direct treatment effect on that proxy and valid, relevant instruments for the proxy in the outcome equation. Derive the corresponding GMM or 2SLS moments from the timing and exclusion restrictions.
4. **Rambachan–Roth sensitivity (Step 6).** Use smoothness (SD) and relative magnitudes (RM) with the adopted event-study coefficients and their full covariance. Choose economically relevant bounds and report robust confidence sets for the target ATT. [Baker et al. (2026), §5.1.2, p. 530](https://doi.org/10.1257/jel.20251650): “Rambachan and Roth (2023) develop inference methods for an approach that bounds the ATT(t)s under assumptions about the maximum size of parallel trends violations based on pretreatment periods (see also Manski and Pepper 2018).” “We also note that sensitivity analysis procedures that do not rely on such models are available—Rambachan and Roth (2023) is one example—and we encourage practitioners to consider them.” See the [HonestDiD card](#honest_did) for both restrictions.

For example, condition on a predetermined policy status or baseline characteristic that predicts the outcome trend. When the adjusted group gap continues to slope before treatment, decide from the setting whether item 2 or 3 holds, apply it to every source, and assess SD and RM bounds in Step 6.

## Which method

| Treatment pattern and target | Method |
| --- | --- |
| Two periods, one treated group, panel; ATT with covariates | `drdid_panel`; [`dml_did`](ml-heterogeneity.md#dml_did) for flexible nuisance functions |
| Two periods, one treated group, repeated cross sections | `drdid_rc` |
| Two periods, several treatments switched on together | `multitreatment_did` |
| Staggered, absorbing, binary; cohort-time ATT(g,t) and aggregations | `staggered_did` for PT-GT-NEV/NYT; `did_imputation` or `did2s` for PT-GT-ALL; `sunab` with eligible reference cohorts |
| Several of these estimators side by side on one event-time axis | `fixes_event_study` |
| Horizon-specific effects using a clean control group at each horizon | `lp_did` |
| Where an inherited TWFE coefficient comes from | `bacon` (coefficient diagnostic) |
| Reversal or changing dose; effect of the observed path relative to the baseline dose | `did_multiplegt_dyn` (first-switch path effect); `nonabs_did` DCDH for binary switches |
| General binary panel with reversals; treated-cell ATT | `nonabs_did` FE/IFE/MC; see the counterfactual models below |
| Fixed continuous dose per unit with common or staggered adoption | [`continuous_did`](continuous-did.md#fixed-dose-continuous-did): ATT(d) or ACRT(d) under their respective restrictions |
| Effects on quantiles or the whole distribution | `quantile_did` (parallel trends in quantiles); `changes_in_changes` (monotone outcome model) |
| One treated aggregate unit, comparable eligible donors and sufficient unaffected pre-period data | `synthetic_control` (held-out contrast); `scm_diagnostics` (classic SCM) |
| Several treated units; separate case comparisons or common-onset block | Individual SCMs with explicit aggregation weights; [augmented SCM](extensions.md#did-and-synthetic-controls), `synthdid` or a factor model according to their assumptions |
| A treated block adopting at one date, many controls | `synthdid` |
| Several treated units, common absorbing adoption date, balanced consecutive integer panel, `never-treated` donors, at least five unaffected pre-periods, factor structure | `generalized_synth` (fixed rank) |
| Stage 6: Sensitivity of an adopted event study to violations of parallel trends | `honest_did` |

In stage 4 choose Callaway–Sant’Anna (CS) when the last unaffected period supports PT-GT-NEV or PT-GT-NYT. Borusyak–Jaravel–Spiess (BJS) imputation or two-stage estimation can improve precision when PT-GT-ALL holds and serial correlation is weak. PT-GT-ALL imposes parallel pre-trends; “If pre-trends are not parallel, then estimates of ATT(g, t) based on Assumption PT-GT-ALL can be biased” ([Baker et al. 2026, §5.2.2, p. 539](https://doi.org/10.1257/jel.20251650)). With strong serial correlation or doubtful trends over long horizons, CS uses the more local baseline comparison. Choose the assumption from the setting and keep it across data sources for the same outcome. Save cohort, horizon, comparison support and aggregation weights for either choice.

Use the assignment mechanism to select other designs. When adoption timing is random or quasi-random, a design-based estimator can exploit that stronger assignment assumption for efficiency; its inference belongs to stage 6. When past outcomes affect future treatment, consider a history-conditional design under sequential unconfoundedness. For triple differences (DDD), define the outcome as the difference between the target and comparison strata. Parallel trends must hold for that untreated difference; the estimand is the difference in stratum effects. A zero effect in the comparison stratum identifies the target stratum effect. For example, DiDs of 4 and 1 in two strata identify a difference of 3. These are design candidates; use a research-specific implementing method where the corresponding official runner is unavailable.

Sources: Roth et al. (2023), pp. 2221–2222, 2224, 2227–2228, 2240: “We note, however, that DDD can often be cast as a DiD with a transformed outcome.”

For a two-by-two DiD regression with effect modifier H, regress the outcome on D×Post×H, the three main effects and all two-way interactions D×Post, D×H and Post×H; interact the remaining adjustment covariates with H as well (Feigenberg et al. 2025, pp. 1260–1261).

## Two-period and multiple-treatment designs

### `drdid_panel`

**Use when.** Two periods, a panel of the same units, one treated group; the target is the ATT under conditional parallel trends with covariates.

**Versus.** `drdid_rc`: Uses matched pre/post unit outcomes.

**Estimand.** Average treatment effect on the treated (ATT) from a locally efficient doubly robust DiD estimator. Define the ATT as a mean of causal effects among treated units under the adopted nonnegative unit weights, with positive treated weight mass. Equal weights target the average effect across treated units; fixed baseline-population weights target a weighted mean of treated-unit effects with each unit’s weight proportional to its baseline population. Report the target for each weighting scheme. ([Baker et al. 2026, Section 3.1](https://doi.org/10.1257/jel.20251650)).

**Identification.** Conditional parallel trends for the untreated potential outcome, no anticipation and strong overlap: the weighted treatment propensity lies in [ε, 1−ε] for some ε>0 over the covariate support ([Baker et al. 2026, Section 4.2](https://doi.org/10.1257/jel.20251650)).

For nonparametric ATT identification, require positive treated probability and p(X) ≤ 1−ε on the treated support. The two-sided strong overlap condition used above is sufficient. Weak overlap produces extreme IPW/DR weights; outcome regression is a candidate when the economic model supports extrapolation. Where the comparison group has zero support for treated covariate values, retain the original ATT as unidentified absent an additional extrapolation restriction, or redefine the supported target explicitly.

In a two-period comparison with the baseline outcome in X, conditional parallel trends becomes conditional mean independence of the untreated post-period outcome given X (the baseline cancels). Choose that restriction using the economic account of treatment selection and regression to the mean. Source: Roth et al. (2023), pp. 2230–2232, 2235.

**Run.** `method="drdid_panel"` → `DRDID::drdid_panel` (1.4.0).

**Options.** Required: `entity`, `post`, `pre`, `time`, `treatment`. Optional: `args`, `columns`, `definitions`, `seed`.

**ATT scores.** For regression adjustment on a panel, fit the model for untreated outcome changes on comparison units and subtract its predictions from the changes of treated units; average over the treated covariate distribution with the target weights. Use the official `staggered_did` route with `est_method="reg"` for the corresponding group-time score. State the working model and the accuracy required for extrapolation outside the comparison group support. ([Baker et al. 2026, Section 4.4](https://doi.org/10.1257/jel.20251650)).

For the panel ATT IPW score, fit the weighted propensity p(X); the comparison-unit weights are proportional to the target weights times p(X)/(1−p(X)), normalized within the comparison group. Normalize the treated target weights within the treated group. Record the unit weights defining the target and the propensity weights used to achieve covariate balance. ([Baker et al. 2026, Section 4.4](https://doi.org/10.1257/jel.20251650)).

With a few discrete covariates estimate the treated share within each stratum using the target weights; with continuous covariates or many strata, fit a flexible weighted logit by maximum likelihood or inverse probability tilting (Baker et al. 2026, p. 520–522).

State the working models for untreated outcome changes and the propensity score. Choose flexibility based on sample size and knowledge of untreated changes and treatment selection. When flexible nuisance functions are justified, consider the two-period panel [DML DiD card](ml-heterogeneity.md#dml_did). Prefer doubly robust estimation; under the identifying conditions, consistency requires correct specification of at least one of the two working models for the customary parametric DR score. ([Baker et al. 2026, Section 4.4](https://doi.org/10.1257/jel.20251650)).

**Native arguments that change the result.** `covariates` and `i.weights` set the propensity-score and outcome-model covariates and normalized sampling weights through `options.args` (default none), using the pre period for panel data and each observation’s own period for repeated cross sections; `boot` (Bootstrap standard errors; default FALSE; via options.args); `boot.type` (Weighted or multiplier bootstrap; default weighted; via options.args); `nboot` (Number of bootstrap replications when enabled; default NULL; via options.args); `trim.level` (Propensity-score overlap trimming cutoff; default 0.995; via options.args). Use predetermined covariates for the baseline-conditioned ATT, holding their pre-anticipation values fixed across periods when the native route takes period-specific covariates. For a time-varying covariate, justify its evolution as exogenous to treatment. Treat variables affected by treatment as outcomes or mechanisms in the analysis of the total ATT. ([Baker et al. 2026, Sections 4.1 and 4.3](https://doi.org/10.1257/jel.20251650)).

**Outputs.** `ATT`: Average treatment effect on treated units; `se`: Estimated standard error; `att.inf.func`: Influence function when inffunc=TRUE.

**Checks before reporting.** Save baseline covariate means by treatment and comparison group and normalized mean differences under the adopted unit weights. Compute each normalized difference as the treated-minus-comparison mean divided by the square root of the average of the two group variances. An absolute value above 0.25 is a diagnostic benchmark; assess imbalance by the covariate’s contribution to untreated outcome changes. ([Baker et al. 2026, Section 4.1](https://doi.org/10.1257/jel.20251650)).

Plot fitted propensity scores by group and report extreme comparison weights and the units trimmed. The did and DRDID package default trims comparison units with propensity scores above 0.995. Choose a trimming rule using overlap and report the target after trimming, or use a justified bias correction to recover the original ATT. ([Baker et al. 2026, Section 4.4](https://doi.org/10.1257/jel.20251650)).

**Pitfalls.** Group indicators require 1 for treated and 0 for comparison units. A conventional covariate-adjusted TWFE coefficient is a weighted average of covariate-specific ATT terms with weights that can be negative plus terms due to model misspecification. A correctly specified model with constant conditional ATTs recovers the ATT; use an ATT-targeting score for heterogeneous effects or derive the restrictions and weights yielding the adopted ATT. ([Baker et al. 2026, Section 4.3](https://doi.org/10.1257/jel.20251650)).

In a two-period panel TWFE regression, interact baseline covariates with the post dummy; entering annual values of exogenous covariates corresponds to entering their first differences in the outcome-change regression. For heterogeneous conditional ATTs use a saturated group-by-period regression with covariate interactions by treatment group, period and their joint cell, and average the fitted effects over treated covariates, or use the ATT scores above (Baker et al. 2026, p. 515–517).

**Sources.** https://cran.r-project.org/web/packages/DRDID/refman/DRDID.html, https://cran.r-project.org/web/packages/DRDID/news/news.html.

### `drdid_rc`

**Use when.** Two periods observed as repeated cross sections with one treated group; the target is the ATT under conditional parallel trends with covariates.

**Versus.** `drdid_panel`: Uses independent pre/post cross-section observations.

Use the [panel card](#drdid_panel) for the shared ATT, identifying conditions, inference arguments, outputs and group coding.

Repeated cross sections sample stable group populations across periods, or use a justified adjustment to a fixed target population. Specify time-specific sampling and the conditional parallel-trends and overlap restrictions for that target.

For events at the group-year level measured in repeated individual cross sections, retain the individual regression with clustering on the group when individual covariates enter, or aggregate to group-year cells and weight by the population represented by each cell for the corresponding comparison when regressors vary at the group-year level (Miller 2023, p. 206).

**Run.** `method="drdid_rc"` → `DRDID::drdid_rc` (1.4.0).

**Options.** Required: `post`, `pre`, `time`, `treatment`. Optional: `args`, `columns`, `definitions`, `seed`.

**Sources.** https://cran.r-project.org/web/packages/DRDID/refman/DRDID.html, https://cran.r-project.org/web/packages/DRDID/news/news.html.

### `multitreatment_did`

**Use when.** Two periods and several treatments switched on between them; the target is each treatment's coefficient in the first-difference regression with pre-period controls.

**Estimand.** Coefficients of the treatment vector in the regression of post-minus-pre outcomes on the treatments and pre-period controls.

**Identification.** The linear specification requires conditional parallel trends, joint support, and the adopted conditional-mean restriction with additive constant treatment coefficients. For heterogeneous effects, derive the coefficient's projection weights or use an estimator targeting the specified treatment-specific ATT.

**Run.** `method="multitreatment_did"` → `statsmodels` `OLS.fit` (0.14.6). The runner differences the outcome, requires every treatment to be zero before, and uses pre-period controls.

**Options.** Required: `entity`, `post`, `pre`, `time`, `treatments`. Optional: None.

**Native arguments that change the result.** `endog` (Dependent response vector for OLS; default none; built by the runner (post minus pre outcome)); `exog` (Regression design matrix, with treatment doses and controls; default none; built by the runner (treatments and pre-period controls)).

**Outputs.** `params`: OLS coefficient estimates; `bse`: Standard errors of estimated regression coefficients.

**Sources.** https://www.statsmodels.org/v0.14.6/generated/statsmodels.regression.linear_model.OLS.html.

## Staggered adoption

### `staggered_did`

**Use when.** Binary treatment with staggered absorbing adoption; the target is the cohort-time ATT(g,t) and its event-time, cohort or overall aggregation.

**Versus.** `sunab`: Uses group-time ATT(g,t) identification and selectable `never-treated` or `not-yet-treated` comparison groups. `continuous_did`: Treatment is indexed by adoption cohort; contdid additionally indexes treatment effects by dose.

**Estimand.** Group-time average treatment effects ATT(g,t), aggregated by cohort, calendar period, event time, or overall. The direct runner defaults to `aggregation.type="dynamic"` and accepts `simple`, `group`, `dynamic` and `calendar`. Choose the aggregation, cohort and horizon weights for the adopted target; report the weighting rule of the native `overall.att` scalar and the weights of each identified ATT(g,t) entering the target. ([Baker et al. 2026, Sections 5.1.3 and 5.2.4](https://doi.org/10.1257/jel.20251650)).

Record the cohort-time weights for each aggregate. Compare dynamic effects at different event times on a common supported cohort population when the question concerns its evolution; the simple aggregate weights treated cohort-period cells by their specified population weights.

**Identification.** Conditional parallel trends in untreated potential outcomes for treated cohorts and comparison groups. Untreated potential outcomes apply up to the start of the specified anticipation period. Describe the adoption mechanism and the information on which units or policymakers choose adoption: permanent outcome components, recent outcomes and transitory shocks. Assess the joint restrictions on treatment selection and untreated outcome dynamics needed for parallel trends. ([Baker et al. 2026, Section 3.2](https://doi.org/10.1257/jel.20251650)).

When selection into treatment depends on time-varying pre-treatment unobservables, parallel trends calls for a martingale property of untreated potential outcomes under the selection condition; apply Ghanem, Sant’Anna and Wüthrich’s selection-aware benchmarks to the bias components and their theory-based templates to the selection mechanism (Baker et al. 2026, p. 529).

Require strong overlap in the adopted weighted population for each conditional cohort-time comparison: the propensity to belong to the treated cohort among that cohort and its eligible controls lies in [ε, 1−ε] for some ε>0 over their covariate support. Assess this condition using pretreatment covariates and the eligible comparison units. ([Baker et al. 2026, Sections 4.2 and 5.2.5](https://doi.org/10.1257/jel.20251650)).

The direct runner requires `control_group` (`nevertreated` or `notyettreated`). PT-GT-NEV uses `never-treated` controls for each treated cohort and the last unaffected preperiod as baseline; it restricts post-adoption untreated trends relative to those controls. Preperiod coefficients diagnose the plausibility of those restrictions. ([Baker et al. 2026, Section 5.2.2](https://doi.org/10.1257/jel.20251650)).

Choose group-time comparisons for PT-GT-NEV or PT-GT-NYT, saturated cohort-by-event-time interactions with `never-treated` references for PT-GT-NEV, and standard additive untreated-outcome imputation or extended regression with post-treatment cohort-time interactions for PT-GT-ALL. Match covariate specifications, comparison and target weights to the identifying restrictions of the adopted estimator. ([Baker et al. 2026, Section 5.2.3](https://doi.org/10.1257/jel.20251650)).

For PT-GT-NYT at each post-treatment t, use controls that remain unaffected through t and its anticipation window. Once the eligible comparison group is empty, ATT(g,t) loses point identification under the group-time design. Save each unidentified (g,t) coordinate and the reason, eligible controls, cohort and horizon counts and the actual aggregation weights on supported cells. Apply the one-sided treated-support condition in the panel card to each comparison; the stated two-sided condition is sufficient.

For a common comparison group over g through g+δ, use cohorts treated at least δ+1 periods after g, allowing for anticipation; estimate contrasts with individual eligible comparison cohorts and combine them with the chosen comparison weights for the target or for efficiency (Baker et al. 2026, p. 536–537). For PT-GT-NYT, cohort-specific long differences against G>t can also be estimated by local projections or stacked DiD with clean controls in each stack and weights reproducing the chosen group-time aggregation (Baker et al. 2026, p. 540).

For flexible nuisance models at stage 4, form one comparison per (g,t) between cohort g and eligible `never-treated` or `not-yet-treated` units. Use the outcome difference from the last unaffected baseline, predetermined covariates and an orthogonal AIPW ATT score. Aggregate these same group-time effects with adopted target weights. Set common unit-level folds in the candidate DML estimation so individual units retain the same fold across group-time comparisons. At stage 5 the current `dml_did` runner covers a two-period same-unit panel; the full staggered group-time DML and aggregation route is a separate research-specific implementation. The `staggered_did` option `est_method="dr"` supplies ordinary DR DiD. See [DML DiD](ml-heterogeneity.md#dml_did) and the stage 6 inference rules.

Sources: Roth et al. (2023), pp. 2224, 2226–2229, 2230; Ahrens et al. (2026), Section 5, PDF pp. 29–35.

**Run.** `method="staggered_did"` → `did::att_gt; aggte` (2.5.1).

**Options.** Required: `cohort`, `control_group`, `entity`, `time`. Optional: `aggregation`, `allow_unbalanced_panel`, `alp`, `anticipation`, `base_period`, `biters`, `bstrap`, `cband`, `clustervars`, `est_method`, `faster_mode`, `fix_weights`, `panel`, `seed`, `weightsname`.

**Native arguments that change the result.** `control_group` (Comparison cohort: `never-treated` or `not-yet-treated`; required; top-level option); `est_method` (First-step estimator: doubly robust, inverse-probability weighting, or regression; default dr; top-level option); `base_period` (Base period for pre-treatment comparisons; default universal for dynamic aggregation and varying otherwise; top-level option); `anticipation` (Number of periods before onset with possible anticipation; default 0; top-level option); `aggregation.type` (ATT(g,t) aggregation; default dynamic; options.aggregation); `clustervars` (One or two variables defining clustered inference; default NULL; top-level option); `bstrap` (Use multiplier bootstrap for inference; with inference options omitted, defaults to TRUE for dynamic aggregation with more than two periods and FALSE otherwise; top-level option); `cband` (Simultaneous confidence bands; same omitted-option default as bstrap; top-level option). Use the [panel card](#drdid_panel) for covariate timing, weighted ATT scores and overlap diagnostics. Supply `weightsname` for weighted estimation and choose the reference weight period with `fix_weights` or a fixed baseline-weight column.

**Outputs.** `att`: Estimated ATT(g,t) by cohort and period; `overall.att`: Overall aggregated average treatment effect; `egt`: Relative treatment times for dynamic aggregation.

**Checks before reporting.** Under no anticipation, common-base pre-treatment coefficients measure differences in untreated outcome changes between groups. Read them with their uniform band, the power against an economically relevant violation and the adoption mechanism; the identifying restriction concerns the post-treatment counterfactual. ([Baker et al. 2026, Section 5.1.2](https://doi.org/10.1257/jel.20251650)). The specification stays as fixed in Steps 1–4; apply the [response to pre-treatment trends](#response-to-pre-treatment-trends) through Step 2 and Step 6.

Set `base_period="universal"` for event-study coefficients relative to g−A−1, where A denotes the anticipation window (g−1 when A=0). The direct runner uses the universal reference by default for dynamic aggregation and varying for other aggregations. The varying reference supplies adjacent-period pretreatment diagnostics; post-treatment comparisons use the last unaffected baseline in either mode. ([Baker et al. 2026, Section 5.1.2](https://doi.org/10.1257/jel.20251650)).

**Pitfalls.** Conventional TWFE comparisons to already-treated cohorts mix changes in treatment effects with newly treated cohort effects. See the [Bacon card](#bacon) for the weights.

**Sources.** https://cran.r-universe.dev/did/doc/manual.html.

### `sunab`

**Use when.** Staggered absorbing adoption with unit and time fixed effects already in the specification; the target is cohort-weighted event-time effects from one fixest regression.

**Versus.** `staggered_did`: Creates Sun-Abraham cohort-by-event-time interactions; did computes ATT(g,t) using configurable comparison groups.

**Estimand.** Interaction-weighted cohort-relative-period treatment effects, aggregated to event-time average treatment effects.

**Identification.** For PT-GT-NEV use the `never-treated` reference cohort and saturated cohort-by-event-time interactions with g−1 as the baseline. The regression identifies each ATT(g,t) under no anticipation and the corresponding post-treatment parallel trends restriction; recover the adopted aggregation with its target weights ([Baker et al. 2026, Section 5.2.3](https://doi.org/10.1257/jel.20251650)).

When `never-treated` units are absent, the last-to-be-treated cohort can serve as reference while it is unaffected, through its anticipation window. Restrict the comparison to those calendar periods, preserve its actual adoption date in the work record, and drop unsupported (g,t) coordinates from the aggregate. The runner recodes the input `options.never_treated` (default 0) to max(time)+1 and accepts native reference cohorts and periods through `options.sunab` (with `ref.c` and `ref.p`). For a sample ending before the reference cohort is affected, set `options.never_treated` to its original cohort code (the runner recodes it beyond the observed time range), and save the actual date, retained sample and aggregation. Source: Roth et al. (2023), p. 2228.

**Run.** `method="sunab"` → `fixest::feols; sunab` (0.14.2).

**Options.** Required: `cohort`, `entity`, `time`. Optional: `aggregation`, `args`, `columns`, `confidence_level`, `definitions`, `fixed_effects`, `never_treated`, `seed`, `sunab`.

**Native arguments that change the result.** `ref.c` (Reference cohorts omitted from interaction dummies; default NULL; via options.sunab); `ref.p` (Reference relative periods; default -1; via options.sunab); `bin.rel` (Bin relative periods into specified categories; default none; via options.sunab); `att` (Aggregate event-study effects into an ATT; default FALSE; via options.sunab, requires aggregation=att); `no_agg` (Output raw cohort-by-period interaction coefficients; default FALSE; the aggregate runner requires FALSE).

**Outputs.** `coef`: Cohort-period or aggregated event-time coefficients in the fitted feols object.

**Pitfalls.** The fit drops always-treated cohorts. Use the correct cohort code for `never-treated` and always-treated units. At least two reference periods are required.

**Sources.** https://lrberge.github.io/fixest/reference/sunab.html.

### `did_imputation`

**Use when.** Staggered adoption where the untreated outcome model is fitted on untreated observations and imputed for treated cells; the target is a weighted average of treated-cell effects.

**Versus.** `did2s`: Imputes untreated potential outcomes before averaging treated residuals; did2s fits second-stage treatment-effect regressions.

**Estimand.** Weighted average treatment effects for treated observations using imputed untreated potential outcomes.

**Identification.** The model fitted on untreated observations identifies the mean untreated outcome for treated observations. The standard additive untreated-outcome imputation and two-stage models use PT-GT-ALL: untreated mean trends are common across all cohorts and all periods. Using multiple pretreatment periods as baselines relies on this stronger restriction. Specify the untreated-outcome model and its restrictions on covariate effects. ([Baker et al. 2026, Sections 5.2.2 and 5.2.3](https://doi.org/10.1257/jel.20251650)).

With weak serial correlation, additional unaffected periods can improve precision. With strong serial correlation or doubt about long-run parallel trends, prefer the CS comparison when its more local restriction holds. Save the supported treated cells and their target weights; time effects require untreated support at the corresponding times. Source: Roth et al. (2023), pp. 2227–2228.

Under PT-GT-ALL choose weights on eligible comparison cohorts and pre-treatment base periods for efficiency using the correlation structure of the outcome changes across the building-block comparisons; compare the precision of an equal-weight preperiod average with the variance under the selected weights (Baker et al. 2026, p. 538 and 540–541).

**Run.** `method="did_imputation"` → `didimputation::did_imputation` (0.6.0).

**Options.** Required: `cohort`, `entity`, `time`. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `first_stage` (Untreated-outcome regression specification; default NULL; via options.args); `wname` (Variable for observation estimation weights; default NULL; via options.args); `wtr` (Variables defining treatment-effect weights; default NULL; via options.args); `horizon` (Relative times over which to report treatment effects; default NULL; via options.args); `cluster_var` (Cluster variable for standard errors; default NULL; via options.args); `leaveout` (Leave-out variance correction; default FALSE; via options.args).

**Outputs.** `term`: Relative-time or aggregate treatment effect label; `estimate`: Imputation-based treatment effect estimate; `std.error`: Standard error of estimated treatment effect.

**Checks before reporting.** At stage 6 the pretrends option runs a pre-trend regression and preserves the primary estimates.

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

**Native arguments that change the result.** `estimator` (Event-study estimator: twfe, cs, sa, bjs, twm, or flex; required; top-level option); `control_group` (Untreated comparison: `never-treated` or `not-yet-treated`; default nevertreated; via options.args); `baseline` (Omitted reference relative period; default -1; via options.args); `cluster` (Cluster specification for covariance; default NULL; via options.args); `weights` (Optional estimation weights; default NULL; via options.args); `boot_reps` (Number of bootstrap replications for bootstrap inference; default 999; via options.args).

**Outputs.** `estimate`: Estimated treatment effect by relative period; `std.error`: Estimated standard error by relative period; `relative_time`: Event time relative to first treatment.

**Pitfalls.** With irregular calendar spacing, interval and time_transform affect event-time calculation. With heterogeneous treatment dynamics across cohorts, conventional staggered TWFE leads and lags can mix effects across cohorts and event times in both pre-treatment and post-treatment coefficients. Use clean cohort-time or interaction-weighted event studies to estimate the target. ([Baker et al. 2026, Section 5.3](https://doi.org/10.1257/jel.20251650)).

**Sources.** https://yo5uke.com/fixes/reference/event_study.html.

### `lp_did`

**Use when.** Staggered adoption where each horizon uses its clean control group; the target is the horizon-specific effect from local projections.

**Versus.** `bacon`: Employs horizon-specific clean controls, whereas Bacon decomposes TWFE coefficients into 2x2 comparison contributions.

**Estimand.** Horizon-specific local-projection difference-in-differences treatment effects based on clean treated-control comparisons.

**Identification.** Given the adopted controls, the mean untreated long difference over each horizon equals that for the eligible comparison units. Clean controls remain unaffected over that horizon and its anticipation window; establish support for each comparison. Save the horizon sample sizes and comparison populations.

For each h, project y_(i,t+h)−y_(i,t−1) on the treatment onset ΔD_it=1 and calendar-time effects, using clean controls whose prior treatment effects have dissipated and for whom ΔD_(i,t+k)=0 throughout k=−H,…,h (for an absorbing treatment, use units untreated through t+h). In a regression on the larger sample, add the unclean-sample indicator and its interactions with the regressors and time effects to recover the projection on the clean sample (Jordà 2023, p. 627–628).

**Run.** `method="lp_did"` → `StatsPAI` `statspai.did.lp_did.lp_did` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543).

**Options.** Required: `entity`, `time`, `treatment`. Optional: `args`, `definitions`. Use the regression-based variance-weighted average of group effects or estimate the clean-control contrasts and form their equally weighted or user-weighted average through a compatible implementation; the present `lp_did` binding uses native weights (Jordà and Taylor 2024, p. 51).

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

**Versus.** `nonabs_did`: Direct DCDH estimator for first-switch designs; nonabs_did also wraps PanelMatch and fect estimators. `staggered_did` covers binary absorbing adoption; [`continuous_did`](continuous-did.md#fixed-dose-continuous-did) covers a fixed dose with a separate adoption cohort.

**Estimand.** Horizon-specific intertemporal average treatment effects of the observed path after the first change relative to keeping the baseline dose, among eligible switchers. A normalized effect scales the path contrast by accumulated dose changes; it has a different target from the unnormalized path ATT or an immediate effect of current treatment.

**Identification.** Use parallel trends for potential outcomes under continuation of the baseline dose across eligible treatment-history comparison groups, and unaffected comparison units with the same baseline dose. Allow effects to vary with the entire treatment history. A comparison that identifies the immediate effect of current treatment requires an additional `no-carryover` restriction. For a path (0, 2, 1), the second post-change outcome can reflect the earlier dose of 2, so the baseline-path effect contrasts with the effect of dose 1 alone. Source: Roth et al. (2023), p. 2228.

For partial effects of repeated events, turn on the corresponding event-time dummies for all occurrences at once, holding the potential impacts of subsequent events fixed; for total effects encompassing induced later events, define a single event per unit (first, biggest or first big event), or use local projections or weighted partial effects with the corresponding total-effect weights; duplicating observations around each event can bias the estimates (Miller 2023, p. 223–224). Estimate event-time effects separately for first and subsequent events and by prior event history when that history affects the response (Miller 2023, p. 224).

**Run.** `method="did_multiplegt_dyn"` → `DIDmultiplegtDYN::did_multiplegt_dyn` (2.4.0).

**Options.** Required: `entity`, `time`, `treatment`. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `effects` (Number of post-switch horizons estimated; default 1; via options.args); `placebo` (Number of pre-switch placebo estimates; default 0; via options.args); `normalized` (Normalize effects by treatment-dose changes; default FALSE; via options.args); `controls` (Time-varying control variables; default NULL; via options.args); `only_never_switchers` (Restrict controls to units with a constant treatment; default FALSE; via options.args); `cluster` (Cluster variable; default NULL; via options.args); `same_switchers` (Use same switcher sample at all horizons; default FALSE; via options.args).

**Checks before reporting.** Compare pre-switch placebo event-time estimates with zero in the final [inference stage](#inference).

**Sources.** https://cran.r-project.org/web/packages/DIDmultiplegtDYN/refman/DIDmultiplegtDYN.html.

### `nonabs_did`

**Use when.** A binary longitudinal panel with reversals; choose one estimator at a time (DCDH, PanelMatch, IFE, FE, MC) and its target. The general counterfactual estimators accommodate balanced or unbalanced panels with sufficient unaffected support; confirm the native engine’s actual sample and eligibility.

**Versus.** `did_multiplegt_dyn`: Dispatches among several distinct estimators; did_multiplegt_dyn uses the DCDH event-study estimator.

**Estimand.** DCDH estimates the first-switch baseline-path contrast described above. PanelMatch uses its history-matched comparison. For FE/IFE/MC (fect), estimate the average of observed minus predicted untreated outcomes over treated cells of units that change treatment status, or the average over treated cells at each consecutive treatment duration. Drop always-treated units. Equal treated-cell weights, equal unit weights and equal duration weights generally define different targets. The event-time axis harmonizes presentation; the selected engines retain distinct estimands.

**Identification.** For FE/IFE/MC, write untreated outcomes as a function of exogenous covariates and additive unit/time effects (FEct), or those effects plus low-rank time-varying common factors and unit loadings (IFEct/MC). Require strict exogeneity of the error given the full treatment, covariate and latent-factor histories; rule out interference, anticipation and feedback from past outcomes to future treatment. For reversals require `no-carryover` into untreated cells, or drop the economically justified contamination window. Require sufficient untreated support for unit/time effects and the chosen factor structure; drop always-treated units and unsupported periods. Use untreated cells to learn Y(0), impute it for treated cells and average the differences. The factor structure is the identification restriction on confounding; predictive fit measures prediction quality. When treatment responds to past outcomes, consider a history-conditional design under sequential unconfoundedness. DCDH retains its baseline-dose history conditions; use PanelMatch with its history-matched identifying restrictions.

**Counterfactual model choice (stages 4–5).** Start with FEct as the additive candidate. With an economic reason for time-varying latent confounding captured by a low-rank structure, compare IFEct (retain rank r, the largest r singular values) and MC (nuclear-norm penalty shrinking singular values by λ). Few strong factors favor IFEct; MC can be useful with more diffuse factors. Rank zero or a sufficiently large penalty recovers FEct. Prespecify the prediction-loss comparison at stage 4. At stage 5, k-fold cross-validation holds out blocks of three consecutive untreated cells of the same eventually treated unit to preserve temporal correlations, fits on the remaining untreated cells and compares prediction error to select r or λ. Save the mask, remaining support, losses and chosen value. When contiguous untreated blocks are unavailable, record the support limitation. This model-fitting operation selects r or λ; the stage 6 holdout placebo diagnostic uses its own mask.

Sources: Liu et al. (2024), pp. 160–166, 171–172, 175: “Start with the simplest estimator, FEct”.

**Run.** `method="nonabs_did"` → `nonabsdid::nabs_event_study` (0.4.1.9000).

**Options.** Required: `entity`, `estimator`, `time`, `treatment`. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `estimator` (Choose DCDH, PanelMatch, IFE, FE, or MC estimation; required top-level option); `lags` (Number of periods after treatment transition; default 6; via options.args); `leads` (Number of periods before treatment transition; default 8; via options.args); `controls` (Optional covariates passed to compatible underlying estimators; default NULL; via options.args); `cluster` (Variable for clustered standard errors; default unit; via options.args).

**Outputs.** `time`: Unified relative event time; `estimate`: Underlying estimator treatment-effect estimate; `std.error`: Estimated standard error. The current runner extracts the native `fit$tidy` curve and point intervals. The native engine sample and aggregation vary by estimator. Obtain treated-cell weights/counts, selected rank/penalty/CV losses and holdout diagnostics from the appropriate official fit when required; these quantities need dedicated extraction beyond the current curve output. The general FEct/IFEct/MC procedure is described by Liu et al. (2024) for fect and panelView.

**Checks before reporting (stage 5).** Record the event-time convention (Liu et al. use duration s=1 for the first treated period, corresponding to event_time=0 under that convention), consecutive treatment spells with repeat adoption, left/right censoring, actual horizon membership and counts. Map the native axis to this definition before comparing estimates. For counterfactual estimators the reference is the predicted untreated outcome; the preperiod residual mean is on this same zero scale, unlike a TWFE omitted period. The average residual curve reports the mean effect at each duration. Report residuals for untreated cells used in fitting and predictions for held-out untreated cells as two series. See stage 6 for specification diagnostics. Sources: Liu et al. (2024), pp. 161, 163–168.

**Pitfalls.** Use the selected method’s estimand, comparison group and cohort coverage. In particular, assign the first-switch path and normalized dose targets to DCDH, and the treated-cell or spell-duration ATT to FE/IFE/MC. Pin versions to retain the matching estimator output structure.

**Sources.** https://takuma1102.r-universe.dev/nonabsdid/doc/manual.html, https://takuma1102.github.io/nonabsdid/.

### `continuous_did`

**Use when.** Each unit has a fixed treatment dose, adoption common or staggered; the target is the dose response ATT(d) or the marginal response ACRT(d).

**Versus.** `staggered_did`: Estimates dose-response ATT(d) or causal-response ACRT(d); staggered_did identifies cohort-time ATT(g,t).

**Estimand.** Dose-specific ATT(d) or average causal response ACRT(d), selected by target_parameter.

**Identification.** ATT(d) requires parallel trends in untreated outcomes; ACRT(d) additionally requires strong parallel trends across doses (Callaway, Goodman-Bacon and Sant'Anna).

**Run.** `method="continuous_did"` → `contdid::cont_did` (0.1.2). Use the [fixed-dose contract](continuous-did.md#fixed-dose-continuous-did) for the comparison group.

**Options.** Required: `cohort`, `definitions`, `dose`, `entity`, `seed`, `time`. Optional: `args`, `columns`, `plot`, `quantity`.

**Native arguments that change the result.** `target_parameter` (Dose-response level or causal-response slope; default level; via options.args); `aggregation` (Dose or event-study aggregation; the binding refuses `none`; default dose; via options.args); `dose_est_method` (Parametric B-spline or CCK nonparametric estimation; default parametric; via options.args); `degree` (Polynomial degree for dose-response splines; default 3; via options.args); `num_knots` (Number of dose spline knots; default 0; via options.args); `biters` (Multiplier bootstrap repetitions; default 1000; via options.args).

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

## Local projections

Page numbers refer to the PDF of Òscar Jordà and Alan M. Taylor, *Local Projections*, NBER Working Paper 32822 (2024), counting the cover and abstract as pages 1 and 2.

### Response and specification (A3–A4)

For a mean response, fit the conditional expectation at each horizon; for a binary outcome, compute the difference in predicted probabilities from a logit or probit, and for a quantile, fit a quantile local projection. A linear mean projection implies symmetry, proportionality to the size of the intervention and independence of the response from recent history (Jordà and Taylor 2024, p. 5–6).

To estimate the response of a variable w in first differences, take Δw(t+h) as the dependent variable; to estimate its cumulative response in levels, take w(t+h)−w(t−1), whose response is the sum of the difference responses from impact through horizon h (Jordà and Taylor 2024, p. 7–8).

Select the truncation lag k by applying an information criterion to the one-step-ahead projection, the corresponding equation of the VAR, and carry k through the other horizons. For semiparametric efficiency in a system with arbitrarily many lags, allow k to increase with the sample size; information criteria at h>1 require allowance for serial correlation in the projection errors (Jordà and Taylor 2024, p. 8–9, 18).

In persistent series, use pure long differences y(t+h)−y(t−1) on the left and lagged first differences of y among the controls to reduce finite-sample bias; the AR(1) example largely eliminates the leading O(1/T) bias in the stationary case and substantially reduces it at a unit root (Jordà and Taylor 2024, p. 9–11).

For a panel LP, fit a separate equation at each horizon with individual and calendar-time effects indexed by h, together with the intervention and controls, and record the dimensions N and T of the panel (Jordà and Taylor 2024, p. 49).

When N and T grow at the same rate (N/T→c, 0<c<∞), correct the incidental-parameter bias by the split-panel jackknife: divide the time dimension in half and compute 2β̂_full,h−(β̂_first,h+β̂_second,h)/2 for each horizon (Jordà and Taylor 2024, p. 11).

With short T and persistent outcomes, consider the Arellano–Bond difference GMM estimator for dynamic panel projections with lagged outcomes among the regressors, or system GMM under its additional moment restrictions (Jordà 2023, p. 626).

For a nonlinear response, specify the conditional mean μ_h(s,x;θ) and evaluate μ_h(s₀+δ,x;θ)−μ_h(s₀,x;θ) at the adopted baseline s₀, dose δ and conditioning set x. Least squares applies to polynomial and interaction models linear in their parameters (Jordà and Taylor 2024, p. 48–49).

### Identification (A4)

For a Cholesky ordering, use the contemporaneous values of variables preceding the intervention in the causal order as regressors, along with lags of all variables in the system (Jordà and Taylor 2024, p. 31–32).

For binary interventions and a nonlinear assignment rule, estimate e(x)=Pr(s=1|x) by logit or probit, use inverse propensity score weights s/e(x)+(1−s)/(1−e(x)) for each horizon regression, and enter linear covariates in the weighted regression for the doubly robust LP-IPWRA (Jordà and Taylor 2024, p. 32).

Adjust the covariance of the weighted local projections for estimation of the propensity score in the first step, using the covariance of the two-step estimator (Jordà and Taylor 2024, p. 32).

For Blanchard–Quah long-run identification in a system of output and unemployment, project the long difference in log output at a large H on current output growth, current unemployment and their lags. Use the linear combination of the two contemporaneous variables with their estimated coefficients as the second-step intervention (Jordà and Taylor 2024, p. 32–33).

Use LP-IV for an endogenous intervention, in invertible and non-invertible systems alike, with an instrument relevant to the intervention and exogenous at all leads and lags: after partialling out the controls, E[Z_t′S_t] has full column rank and E[Z_(t+l)′v_t(H)]=0 for every l (Jordà and Taylor 2024, p. 25, 33).

For nonlinear endogenous terms, impose E[z_t(y_(t+h)−μ_h(s_t,x_t;θ))]=0 on the function of the original intervention; instrument s, s² and sx by z, z² and zx respectively when these transformations satisfy the moment conditions, and estimate the coefficients jointly (Jordà and Taylor 2024, p. 48–49).

### Treatment persistence and multipliers (A3–A5)

Choose among the response to an initial shock with subsequent interventions following their usual path, the effect of a one-off intervention fixing subsequent interventions at zero, and the multiplier giving the cumulative outcome response per cumulative unit of intervention. With persistent interventions alone the one-off effect removes subsequent treatments; with internal propagation alone the one-off response is the dynamic outcome response itself, and with feedback the multiplier measures the overall effect per intervention (Jordà and Taylor 2024, p. 12–13).

With forward-looking agents, specify the anticipated treatment plan and the assignment of future interventions in a one-off experiment; for persistent interventions calculate the multiplier for the entire treatment plan (Jordà 2023, p. 621–623).

With internal propagation and independently randomized interventions, regress the outcome at t+H on the lagged outcome and the interventions at t,…,t+H; read the response coefficients at horizons 0,…,H in reverse order of intervention dates (Jordà 2023, p. 620–621).

For the multiplier, define W_t(h)=Σ_(j=0)^h w_(t+j) for w=y,s, and regress Y_t(h) on S_t(h), using the exogenous initial intervention itself or an external instrument z_t. With one instrument the coefficient is cov(Y_t(h),z_t)/cov(S_t(h),z_t) after partialling out controls; with several instruments use 2SLS (Jordà and Taylor 2024, p. 13–15).

Take the sampling variance of the multiplier from that single LP-IV regression of cumulative outcomes on cumulative interventions (Jordà and Taylor 2024, p. 13–14).

### Smoothing (A4–A5)

Fit horizon coefficients freely to reduce approximation bias; when sampling variation accounts for a jagged estimated response about a smooth underlying curve, use moving averages across horizons or a basis approximation with a tuning parameter selected to limit overfitting. Fit the basis by minimum distance weighted by the inverse covariance of the responses, or by GMM applied to the projections directly (Jordà and Taylor 2024, p. 16–17).

For a single-humped response of one sign, use a Gaussian basis function φ(h;Θ)=a exp(−(h−b)²/c²), where a gives the peak, b the time to the peak and c√ln(2) the time from peak to half its amplitude; for changes of sign or several humps, add terms or use penalized B-splines (Jordà and Taylor 2024, p. 17–18).

In minimum distance estimation of Θ, use covariance (Φ′Ω_β⁻¹Φ)⁻¹ with Φ the derivative of the response function with respect to Θ; direct GMM yields its own covariance. For penalized B-splines account for the selection of the regularization parameter in calculating standard errors (Jordà and Taylor 2024, p. 16–17).

### Inference for individual horizons (A4–A5)

For lag-augmented LPs, add one lag of the system variables to the selected truncation order so that the effective regressor of interest is stationary even under a unit root; this construction applies also to AR, VAR and VECM dynamics (Jordà and Taylor 2024, p. 20–21).

With lag augmentation and serially uncorrelated scores, use White heteroskedasticity-robust standard errors (preferably HC3); in the stated autoregressive setting the pointwise normal approximation is uniform across autoregressive roots in [−1,1] for horizons h_T with h_T/T→0 (Jordà and Taylor 2024, p. 20–21).

For bootstrap inference on a lag-augmented LP, estimate the corresponding VAR (optionally correcting its finite-sample bias), center the LP t-ratio at the estimated VAR response, draw wild bootstrap samples from that VAR and re-estimate the LP coefficients and their White standard errors in every sample. Use the resulting studentized quantiles for percentile-t intervals (Jordà and Taylor 2024, p. 21–22).

For feasible GLS, construct each horizon's moving-average error model from the first projection's residuals and later response coefficients; Bayesian LPs with time-varying parameters or a posterior distribution of the responses provide another estimator and inference procedure (Jordà and Taylor 2024, p. 30).

For strictly stationary data, remove the estimated moving-average component from the dependent variable using the impact residuals and the response estimates at shorter horizons; use the resulting covariance matrix or a wild bootstrap applied to the scores (Jordà 2023, p. 613).

For panel LPs with T→∞ and fixed N or N growing more slowly than T, use Driscoll–Kraay covariance, with lag setting appropriate to the time series (the xtscc default is floor(4(T/100)^(2/9))). For N→∞ with fixed T, cluster by individual to allow serial dependence and consider the wild cluster bootstrap in panels with short time series (Jordà and Taylor 2024, p. 49–50).

### Inference on the response path (A4–A5)

Collect all H+1 left-hand-side outcomes in Y_t(H) and all impulse response coefficients in β; after partialling out controls, set S_t=I_(H+1)⊗s_t, Z_t=I_(H+1)⊗z_t (Z_t=S_t for exogenous or conditionally exogenous interventions), and g_t=Z_t′(Y_t(H)−S_tβ). Fit GMM by minimizing ḡ′Λ̂⁻¹ḡ, initially with identity weighting and then with inverse estimated long-run moment covariance (Jordà and Taylor 2024, p. 24–25).

From the equally weighted fit calculate score autocovariances Γ̂_j=N⁻¹Σ_t ĝ_t ĝ_(t−j)′, and set Λ̂=Γ̂_0+Σ_(j=1)^J (1−j/(J+1))(Γ̂_j+Γ̂_j′), allowing for overlap across horizons. With A=N⁻¹Σ_t Z_t′S_t and b=N⁻¹Σ_t Z_t′Y_t(H), equations (30)–(33) yield β̂=(A′Λ̂⁻¹A)⁻¹A′Λ̂⁻¹b and full asymptotic covariance (A′Λ̂⁻¹A)⁻¹ for √N(β̂−β), so divide the latter by N for the fitted response covariance, retaining it for joint restrictions (Jordà and Taylor 2024, p. 24–26).

For simultaneous coverage on a specified set of horizons use Scheffé or preferably sup-t bands: draw normal vectors V^(m) with mean zero and fitted response covariance Ω_β, calculate the empirical 1−α quantile q of max_h |V_h^(m)|/√Ω_β,hh, and form the product of intervals β̂_h±q√Ω_β,hh. Bootstrap or posterior draws yield the analogous maximum statistic; evaluate a specified joint hypothesis directly using the joint covariance (Jordà and Taylor 2024, p. 26–27).

For scalar-IV LM bands under the null of zero response, (1) compute γ̂_sz as the sample mean of s_t z_t; (2) regress the auxiliary variable y_(t+h)z_t on a constant and take the Newey–West standard error a_h of the intercept; (3) calculate a_h/|γ̂_sz|; (4) multiply by the two normal critical values at the chosen coverage. Under stronger independence or homoskedasticity conditions the null covariance is constant across horizons; a wild block bootstrap provides an alternative reference distribution (Jordà and Taylor 2024, p. 28–30).

### Structural parameters and policy paths (A3–A5)

For projection minimum distance (PMD), first estimate the response vector R̂ and its covariance Ω_R, then fit the structural restrictions R=Gθ (for parameters entering linearly) by minimizing (R̂−Ĝθ)′W(R̂−Ĝθ), using W=Ω_R⁻¹ for optimal weighting. Under rational expectations, use the causal response relations implied by the model, estimating responses by LP-IV for endogenous interventions (Jordà and Taylor 2024, p. 34–36).

Choose the response horizon for matching by minimizing ln|Ω̂_θ|+h ln(√(T/k))/√(T/k) over candidate horizons h, with truncation lag k and structural parameter covariance Ω̂_θ (Jordà and Taylor 2024, p. 36).

For PMD use covariance (G′WG)⁻¹G′WΩ_R WG(G′WG)⁻¹, which becomes (G′Ω_R⁻¹G)⁻¹ under optimal weighting. For weak instruments use the corresponding system projection IV procedure (Jordà and Taylor 2024, p. 35–36).

In a linear-quadratic policy problem let η be the vector of deviations from targets over the relevant horizons, W the policy loss weights and R the matrix of causal responses to the policy variables estimated by LP-IV or another identified method. Compute δ̂=−(R̂′WR̂)⁻¹R̂′Wη̂ for the change in policy toward its optimum (Jordà and Taylor 2024, p. 38–39).

Use the joint response covariance Σ_R in equation (59) for the covariance of δ̂, substituting the estimates for the population quantities: (R′WR)⁻¹R′WΣ_R WR(R′WR)⁻¹; with W=Σ_R⁻¹ this is (R′Σ_R⁻¹R)⁻¹ (Jordà and Taylor 2024, p. 38–39).

For a modest counterfactual policy path β_r^c, obtain the modified outcome response from the joint distribution of the outcome and policy responses: β_u^c=β̂_u+Ω_ur Ω_rr⁻¹(β_r^c−β̂_r). Apply the same calculation to jointly distributed Gaussian basis coefficients for changes in the amplitude, timing or persistence of a response (Jordà and Taylor 2024, p. 39–41).

Obtain the conditional response covariance Ω_uu^c=Ω_uu−Ω_ur Ω_rr⁻¹ Ω_ru; the proposed policy path's Mahalanobis distance has approximate χ²_H reference distribution under the maintained joint normal model and H path coordinates (Jordà and Taylor 2024, p. 40).

### State-dependent responses (A3–A5)

For a predetermined state D_(t−r) with r>0 and assignment as good as random within states, fit separate long-difference LPs by state or interact the intervention and the full set of lagged controls with the state indicator. The response averages future trajectories allowing the state to change over the horizon (Jordà and Taylor 2024, p. 41–42).

When contemporaneous policy and state variables jointly determine one another, seek exogenous variation in both and in the interaction terms used to measure the differential response, using instruments for policy and state where needed. Interpret the derivative for an infinitesimal intervention under the conditions identifying the state and intervention effects (Jordà and Taylor 2024, p. 43).

For a continuous state x, enter s−s₀, x−x₀ and their interaction (s−s₀)(x−x₀) in each projection (sample means provide convenient baselines), with exogenous variation in both variables used for causal decomposition. For dose δs and state deviation δx, the direct effect is β_h δs and the indirect contribution is θ_h δs δx; evaluate the state at each date for the time-varying responses (Jordà and Taylor 2024, p. 44–47).

For a binary intervention s, regress the outcome on s, x−x̄ and s(x−x̄), where x̄ is the overall mean of x; with intercepts μ_jh and slopes γ_jh for the two groups, decompose their mean difference into μ_1h−μ_0h, (x̄₁−x̄)(γ_1h−γ_0h) and the composition effect (x̄₁−x̄₀)γ_0h, using x̄_j for the group means (Jordà 2023, p. 623–624).

### Diagnostic comparisons (A5–A6)

In a persistent or short series, compare projections in levels and pure long differences and examine their finite-sample bias under persistence calibrated to the series (Jordà and Taylor 2024, p. 9–11).

Save cumulative intervention and outcome responses alongside the one-step multiplier to display the denominator separately; the ratio becomes unstable as the cumulative intervention response approaches zero (Jordà and Taylor 2024, p. 13–15).

Compare raw and smoothed responses, recording the basis, parameters, tuning value and minimized distance Q; for k=dim(β)−dim(Θ)>0 the unpenalized optimal minimum-distance fit has a χ²_k reference distribution for overidentifying restrictions (Jordà and Taylor 2024, p. 16–18).

Record the persistence of the series, truncation and augmentation lags, and horizon-to-sample-size ratio; compare HAC and lag-augmented standard errors when persistence bears on precision. Horizons growing in proportion to sample size call for a long-horizon approximation appropriate to that limiting ratio (Jordà and Taylor 2024, p. 19–21).

After projecting the variables and instruments on the controls, examine correlations with leads and lags relevant to the claimed shock exclusion; save the first-stage and reduced-form comparisons along with the basis for dynamic exogeneity (Jordà and Taylor 2024, p. 25, 33).

To assess the modesty of a proposed policy path calculate M=(β_r^c−β̂_r)′Ω_rr⁻¹(β_r^c−β̂_r) against its reference distribution; small distance supports the modest intervention interpretation, and save both original and modified paths and their covariance (Jordà and Taylor 2024, p. 40–41).

For heterogeneous responses save overall and state-specific responses, multipliers and averages over the adopted horizons, together with the direct and indirect components evaluated at the specified state values (Jordà and Taylor 2024, p. 42–47).

Compare the covariate means x̄₁ and x̄₀ of treated and control observations in each horizon sample and calculate the composition effect (x̄₁−x̄₀)γ_0h; random assignment with respect to x implies equality of the population means (Jordà 2023, p. 624).

## Synthetic control

### `synthetic_control`

**Use when.** One treated aggregate unit, comparable untreated donors, sufficient unaffected pre-intervention information and adequate post-intervention coverage. At stage 2 compare trajectories, scale and denominator, common variation and unit-specific noise against the expected effect; substantial unit-specific noise or a short pre-period increases the risk of overfitting. Strong unaffected predictors can reduce that risk. Prespecify any filtering rule for all units and justify the resulting outcome scale at stage 4.

**Versus.** `scm_diagnostics` fits classic SCM with StatsPAI. The single-treated-unit runner below estimates a held-out-validation contrast. For a few treated units consider individual classic SCMs with explicit target weights, common-onset synthetic DiD, [augmented SCM](extensions.md#did-and-synthetic-controls) with an additional outcome model, or a factor model with its own assumptions and supported panel. Choose the aggregation and inference for the actual multiple-treatment design. Penalized SCM and general matrix completion are distinct extensions. Consult [extensions of synthetic controls](#extensions-of-synthetic-controls) for the corresponding loss functions and fitting procedures.

**Estimand.** Classic SCM estimates each period’s raw gap g(t)=Y₁t−ΣⱼwⱼYⱼt, with wⱼ≥0 and Σⱼwⱼ=1. The current `synthetic_control` runner saves this raw gap trajectory and reports a different scalar: mean(g(t) in post) − mean(g(t) in validation). Its causal interpretation requires a stable additive counterfactual prediction bias across the untreated validation and post periods; name its target as the post-period mean raw gap adjusted by the validation-period mean.

**Identification (stage 4).** Explain why the donor combination can reproduce untreated outcome dynamics, for example through comparable common-factor loadings and stable structure. Adequate pre-intervention fit and convex-hull proximity provide evidence for this comparison; causal interpretation requires the economic restrictions on common factors, stability and idiosyncratic shocks. Select comparable donors on institutional and pre-intervention information; drop other interventions, large idiosyncratic shocks, noncomparable and spillover-exposed units with reasons. When retaining an exposed donor, record its effect on the target and the signed bias −Σⱼwⱼ(spilloverⱼ). Determine the first period that announcement, anticipation or adoption can affect; training and validation use the unaffected periods. A false intervention date for inference belongs to stage 6. Use a common outcome scale and aggregation unit; when levels fit poorly, define the changed counterfactual for a change, growth rate or demeaned outcome and justify its dynamics and noise before choosing it. Allowing for a constant shift in levels is equivalent to demeaning when the entire predictor set consists of equally weighted pre-intervention outcomes (Abadie 2021, p. 412).

Prespecify unaffected outcome and other predictor measurement windows, training/validation split, transformations, donors and fit criteria in outcome units. Use lagged outcomes together with other unaffected predictors; with substantial co-movement and good pre-intervention fit, summary measures of lagged outcomes can yield a sparse synthetic control (Abadie 2021, p. 401–402). Where structure changes, justify weighting recent information or a restricted window. Fix donors and predictors, calculate weights from pre-intervention data, and, when feasible, register or publicize the weights before the realization of post-intervention outcomes (Abadie 2021, p. 402–406). Source: Abadie (2021), pp. 395–401, 405–413.

**Run.** `method="synthetic_control"` → `pysyncon; statsmodels` `Synth.fit; OLS.fit` (pysyncon=1.7.0; statsmodels=0.14.6). The runner uses training up to training_end, validation after training_end through pre_end and post after pre_end, with at least four observed periods in each partition, one treated unit and at least two balanced donors. Its regressors consist of the time column. For a classic SCM fit, one choice of the diagonal elements of V is the inverse variance of each predictor across units; choose V also by minimizing pre-intervention MSPE or by out-of-sample validation (Abadie 2021, p. 396). Abadie’s training/validation procedure compares candidate predictor weights V on validation loss and refits W using the selected V; with multiple minimizing V, add the penalty γ∑ₕvₕ² with γ>0 to the validation criterion or examine sensitivity to the choice of V (Abadie 2021, p. 397). The `synthetic_control` runner fits W once on training outcomes with fixed V=1 and uses the validation period for prediction gaps and the baseline of the gap regression.

**Options.** Required: `entity`, `pre_end`, `time`, `training_end`, `treated`. Optional: None. Set `inference={"type":"synthetic_holdout"}`.

**Native arguments that change the result.** `X0` (Donor-unit pre-intervention predictor matrix; default none; built by the runner from the panel); `X1` (Treated-unit pre-intervention predictor vector; default none; built by the runner from the panel); `Z0` (Donor-unit pre-intervention outcomes; default none; built by the runner from the panel); `Z1` (Treated-unit pre-intervention outcomes; default none; built by the runner from the panel); `custom_V` (User-specified predictor importance matrix; default None; fixed by the runner as `custom_V=np.ones(...)` on training outcomes).

**Checks before reporting (stage 5).** Save donor weights, pre-intervention predictor differences, training and validation trajectories and RMSPE, and the raw gap and validation-adjusted scalar. Adopt classic SCM as a main specification when the unaffected data meet the prespecified fit and support criteria. Consider an alternative target or model at stages 3–4. Interpret post-treatment effect sizes and precision after selection. With exact predictor balance, weights can be nonunique or combine distant donors (e.g., predictors 0 and 10 match 5); assess individual donor characteristics and interpolation bias. For k predictors and donors in general position, a treated predictor vector outside their convex hull yields a unique solution with at most k positive weights; inside the hull a solution with at most k+1 positive weights exists, and an explicit bound on the number of positive weights can be imposed (Abadie 2021, p. 407–408). At stage 6 assess sensitivity to plausible alternative combinations when consequential. Source: Abadie (2021), pp. 399–408, 411–413, 416–419.

**Outputs.** The period gap is in `displays.scm_gap`; the adopted scalar is the post coefficient from OLS of held-out gaps on a post indicator and intercept. Training and validation RMSPE and donor weights are saved in diagnostics. HC1 inference concerns that regression given the fitted weights; see stage 6.

**Sources.** https://sdfordham.github.io/pysyncon/synth.html.

### `scm_diagnostics`

**Use when.** A single treated unit, sufficient unaffected periods and eligible untreated donors; use the classic fit with `inference.type="none"` in stage 5 and request native placebo diagnostics in stage 6 as needed.

**Versus.** `synthetic_control`: Uses StatsPAI classic synthetic control and native placebo diagnostics; synthetic_control fits pysyncon donor weights.

**Estimand.** Post-treatment treated-minus-synthetic-control gap for a single treated unit.

**Identification.** Apply the classic SCM donor selection, unaffected-period and fit criteria in the [synthetic control card](#synthetic_control).

**Run.** `method="scm_diagnostics"` → `StatsPAI` `statspai.synth.scm.synth` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543).

**Options.** Required: `entity`, `time`, `treated`, `treatment_time`. Optional: `args`, `definitions`, `weights`.

**Native arguments that change the result.** `method` (classic synthetic control; fixed to classic by the runner); `treatment_time` (Intervention onset separating pre- and post-treatment observations; default none; top-level option); `covariates` (Outcome-predictor covariate list; supplied by spec.regressors).

**Checks before reporting (stage 5).** Save the donor weights, pre-intervention fit and omitted-donor reasons in the work record. Use the prespecified pre-intervention fit criteria for adoption. The native warning comparing pre-treatment RMSPE with the post-treatment effect gives interpretive information for stage 6.

**Pitfalls.** With few unaffected pre-periods and transient shocks, close fit can arise by chance. Prefer sufficiently long, stable pre-intervention trajectories and informative unaffected predictors. Source: Abadie (2021), pp. 400–401, 413.

**Sources.** https://brycewang-stanford.github.io/StatsPAI/guides/synth/.

### `synthdid`

**Use when.** A block of treated units adopting at one date, a balanced panel, and many control units and pre-periods; the target is the average effect over the treated block.

**Versus.** `generalized_synth`: Requires simultaneous adoption in treated block; the current generalized_synth runner also requires one absorbing adoption date, a balanced consecutive integer panel, at least five common unaffected pre-periods and `never-treated` donors. `synthetic_control`: Combines control-unit and pre-period time weights. Synthetic control uses donor-unit weights.

**Estimand.** Average treatment effect over the treated unit-by-post-period block using synthetic difference-in-differences.

**Identification.** Specify the untreated-outcome factor or additive model, the treatment selection mechanism and the conditions under which estimated unit and time weights remove the systematic untreated-outcome difference in the adopted design.

**Run.** `method="synthdid"` → `synthdid::panel.matrices; synthdid_estimate` (0.0.9).

**Options.** Required: `entity`, `time`, `treatment`, `variance`. Optional: `args`, `columns`, `confidence_level`, `definitions`, `seed`.

**Native arguments that change the result.** `N0` (Count of control units in panel matrix; default none; via options.args); `T0` (Number of pre-treatment periods; default none; via options.args); `X` (Time-varying covariate array; default empty array; via options.args); `eta.omega` (Regularization scale for unit weights; default (Ntr*Tpost)^(1/4); via options.args); `eta.lambda` (Regularization scale for time weights; default 1e-6; via options.args); `weights` (Optionally pre-specified donor-unit and pre-treatment time weights; default list(omega=NULL,lambda=NULL); via options.args).

**Outputs.** `estimate`: Average treatment effect estimate over treated block; `weights`: Unit and time weights attached as estimate attributes; `setup`: Panel matrix and treatment-block structure attached as attributes.

**Checks before reporting.** The weights are fitted to the pre-treatment periods, so the in-sample criterion is minimized by construction; check held-out pre-treatment periods instead (see [counterfactual-model diagnostics](#inference)). Check the sample-size conditions of Arkhangelsky et al. (2021, arXiv v4, Assumption 2, p. 24): many control units and many pre-periods with their ratio at least some fixed c>0, and control units far more numerous than treated units times post-periods. Placebo variance is designed for few treated units (pp. 28–29). Baker et al. (2026, n. 33, p. 552) leave synthetic DiD outside their guide. Treated unit and donor pool fixed before estimation, with each omitted donor and its reason saved in `definitions`. The saved effect curve reports period-specific results.

**Pitfalls.** panel.matrices requires a balanced panel and simultaneous treatment adoption.

**Sources.** https://synth-inference.github.io/synthdid/reference/synthdid_estimate.html, https://synth-inference.github.io/synthdid/reference/panel.matrices.html, https://doi.org/10.1257/aer.20190159.

### `generalized_synth`

**Use when.** Treated units share one absorbing adoption date and have at least five pretreatment periods, the balanced consecutive integer panel has `never-treated` donors, and untreated outcomes are driven by a few common factors; the target is the ATT from interactive-fixed-effects imputation.

**Versus.** `synthdid`: Both use a common adoption date. `synthetic_control`: Uses donor weights for a single treated unit. Generalized synthetic control imputes untreated outcomes using interactive fixed effects.

**Estimand.** Average treatment effect on treated units from observed outcomes minus interactive-fixed-effects counterfactual predictions.

**Identification.** Untreated potential outcomes follow a linear interactive-fixed-effects model with strict exogeneity of errors given the full histories of treatment, covariates and latent factors; unaffected outcomes require `no anticipation`, `no interference` and `no feedback` from lagged outcomes to treatment. See the [counterfactual model choice](#nonabs_did) for rank truncation, matrix completion, untreated support and the distinct FEct benchmark. Generalized SCM is a special case of counterfactual factor imputation on staggered or simultaneous absorbing designs in the literature; the present runner implements the common-date contract above. Source: Liu et al. (2024), pp. 160–166.

**Run.** `method="generalized_synth"` → `gsynth::gsynth` (1.4.0); set `inference={"type":"gsynth"}`. The runner calls gsynth with force="two-way", CV=FALSE, r=options.factors, se=TRUE, inference="parametric" and nboots=options.bootstraps.

**Options.** Required: `bootstraps`, `entity`, `factors`, `seed`, `time`, `treatment`. Optional: None.

**Native arguments that change the result.** `r` (Number or candidate range of interactive factors; default 0; set by options.factors); `CV` (Select factor rank using cross-validation; default TRUE; fixed by the runner at FALSE); `force` (Choice of unit, time, or two-way fixed effects; default unit; fixed by the runner at two-way); `criterion` (Factor-rank selection criterion; default mspe; fixed by the runner); `nboots` (Bootstrap replications when se=TRUE; default 200; set by options.bootstraps); `inference` (Parametric or nonparametric bootstrap; default NULL; fixed by the runner at parametric); `min.T0` (Minimum untreated periods required for treated unit inclusion; default 5; fixed by the runner).

**Outputs.** `att.avg`: Overall average treatment effect on treated units; `att`: Estimated treated-group effects by time; `Y.ct`: Estimated untreated counterfactual outcomes for treated units; `r.cv`: Selected or supplied number of factors.

**Checks before reporting.** Pre-treatment fit of the imputed counterfactual for treated units at the chosen number of factors; in-sample fit rises with the rank, so add the held-out and leave-one-period-out predictions under [counterfactual-model diagnostics](#inference). Treated unit and donor pool fixed before estimation, with each omitted donor and its reason saved in `definitions`.

**Pitfalls.** The runner requires at least five common pretreatment periods, a common absorbing date, `never-treated` donors and a balanced consecutive integer panel. Fixed rank with CV=FALSE contrasts with prediction-based IFEct/MC rank or penalty selection. General fect procedures can accommodate unbalanced support under their own restrictions. The gsynth runner uses a fixed parametric bootstrap; its inference contrasts with fect unit-level block resampling.

**Sources.** https://cran.r-project.org/web/packages/gsynth/refman/gsynth.html.

## Extensions of synthetic controls

Use these estimators with the [synthetic control design](#synthetic-control) and select an implementation of the adopted estimator and inference procedure.

### Estimation

For nonunique weights or interpolation bias, the penalized synthetic control minimizes ‖Xᵢ−X₀W‖²+λ∑ⱼwⱼ‖Xᵢ−Xⱼ‖² over nonnegative weights summing to one, selecting λ>0 by cross-validation, with unit-specific λ for individual fits. For donors in general quadratic position the positive penalty yields a unique sparse solution; as λ tends to zero it selects among the best aggregate fits, and as λ tends to infinity it approaches one-to-one matching (Abadie 2021, p. 417).

For a single synthetic control of a sample of treated units, match a specified set of moments of their predictors exactly and minimize the distance of the donor weights from constant weights, using nonnegative weights and a sum of one for averages or the number of treated units for totals (Abadie 2021, p. 418).

For regression-based synthetic controls fit the pre-intervention outcome on donor outcomes with an intercept and unrestricted weights, choosing the magnitude λ₁≥0 and mixing parameter 0≤λ₂≤1 of the elastic net by cross-validation (λ₂=1 gives lasso, λ₁=0 gives least squares). With additional covariates, regress the outcome on those covariates first and fit the synthetic control to the least-squares residuals (Abadie 2021, p. 419–420).

For robust synthetic control, estimate the low-rank signal matrix by singular value thresholding to remove noise and impute missing entries, then regress the treated signal on donor signals using ridge regression. With additional variables, estimate the signal using their common latent factors; for matrix completion of untreated outcomes recover the missing treated post-intervention cells from the low-rank outcome matrix, with covariates and unit and time effects as specified (Abadie 2021, p. 420–421).

### Inference for synthetic control extensions

For I treated and J untreated units, enumerate the binomial(I+J,I) assignments for a tractable assignment set, or draw assignments at random from the assignment distribution. Compute I raw, bias-corrected, standardized, absolute or directional effect statistics per assignment, with the observed assignment as a member of the reference set; rank the pooled statistics and compare the rank sum for the observed assignment with the other rank sums (Abadie 2021, p. 417–418).

For stationary data and a long pre-intervention period, compare the statistic for the post-intervention period of length T−T₀ with the statistics calculated over every contiguous pre-intervention block of the same length (Abadie 2021, p. 421).

For conformal inference with stationary weakly dependent mean-zero errors, subtract a hypothesized treatment-effect path (zero in the pre-intervention periods), estimate the weights by constrained least squares over all adjusted periods, and compare a function of the post-intervention residuals with its time-permutation distribution. Use the exchangeability of residuals under the hypothesized path for the reference distribution and invert the tests to obtain a set of paths (Abadie 2021, p. 421–422).

When both pre- and post-intervention periods are long, split pre-intervention observations into K folds, fit the weights leaving out each fold and subtract its mean gap from the corresponding mean post-intervention gap; use the average of the K bias-corrected treatment-effect estimates and the Studentized statistic with its asymptotic Student t reference distribution for inference (Abadie 2021, p. 422).

Construct prediction intervals for the difference between observed and untreated potential outcomes accounting for estimation error in the prediction-model parameters and the irreducible prediction error in the post-intervention period (Abadie 2021, p. 422).

## Inference

Conduct the inference below in stage 6, after the selection and placement of the main specifications and exhibits. Native runners can return standard errors during estimation; choose and evaluate the inferential procedures for the adopted results at this final stage.

**Conditional DiD.** Account for nuisance estimation in inference. Ordinary bootstrap is generally invalid for nearest-neighbor matching with a fixed number of matches; use inference that accounts for matching or an appropriate ATT score. For separately implemented staggered DML, use common unit-level folds across group-time comparisons and the joint covariance of the scores with the adopted aggregation weights. The aggregation requires the off-diagonal covariances as well as the two-period variances. Compare the same target with parametric AIPW when the conclusion is sensitive to nuisance flexibility. Sources: Roth et al. (2023), pp. 2230–2232; Ahrens et al. (2026), PDF pp. 29–35.

**Staggered DiD.** Report the magnitude and precision of preperiod contrasts against economically relevant trend deviations. Choose the sample and main specification on substantive grounds before the pretrend check; a selection rule based on its result can exacerbate bias. ([Baker et al. 2026, Section 5.1.2](https://doi.org/10.1257/jel.20251650)). Save the comparison group, base period and the `pretreatment_test` record (`statistic`, `p_value`) from `att_gt`, and put them in the exhibits. The preperiod estimates document the evidence on flat pretrends; post-treatment counterfactual trends require their own justification. These statistics go to the exhibits and the saved result, while the text states estimates and magnitudes.

Assess the power against an economically relevant pretrend departure (e.g., a pretrends calculation), or use a non-inferiority/equivalence test with a margin set in stage 4. Larger standard errors reduce power at a given departure and make equivalence harder to establish. A successful equivalence test speaks to the preperiod. Apply these stage 6 calculations to the adopted specification. Source: Roth et al. (2023), pp. 2233–2236.

For dynamic aggregation with more than two observed periods, the direct runner defaults to `bstrap=true` and `cband=true` when inference options are omitted. For joint inference on the event-study curve, set both to true, supply a seed and bind the adopted cluster labels when clustering is used. Report the pointwise intervals and simultaneous bands with their respective coverage targets. ([Baker et al. 2026, Sections 5.1.3 and 5.2.4](https://doi.org/10.1257/jel.20251650)).

For an event-study curve with an estimated joint covariance, obtain the sup-t critical value by simulation from the estimated joint distribution or by a multiplier, nonparametric or weighted/Bayesian bootstrap suited to the sampling units (Baker et al. 2026, p. 531–532 and 544–545). Under parallel trends imposed on all pre- and post-treatment periods (PT-ES over all periods or PT-GT-ALL), the pre-treatment parallel-trend restrictions are overidentifying restrictions; test the corresponding contrasts jointly and consider additional overidentification tests of the untreated-outcome model (Baker et al. 2026, p. 529–530).

**Cluster inference.** Treat assignment-based, sampling-based and model-based variation as three sources. Cluster at the independent assignment level for assignment-based variation, the independent sampling level for sampling variation, and account for dependent shocks in model-based inference. With many independently treated and untreated clusters, ordinary cluster-robust inference can use the corresponding large-cluster approximation. With few treated or control clusters, especially unequal size or atypical leverage, wild cluster bootstrap and CR2 require applicable small-sample assumptions. For example, two independently treated regions and many unequal-sized control regions require more justification than clustering by individual observations.

With many controls and few treated clusters consider Conley–Taber under comparable shock distributions or Ferman–Pinto under a justified model of heteroskedasticity; Donald–Lang requires homogeneous Gaussian shocks for its small-sample reference. With an exchangeable assignment mechanism use a randomization test reproducing the actual assignment for a sharp null (every individual effect zero), which contrasts with a zero average ATT. Long time-series approaches require restrictions on serial dependence; fixed cluster shocks can motivate sensitivity to deviations from parallel trends. The [inference card](inference.md) gives the compatible saved-model routes. These conditional alternatives require their own implementation where the current estimator binding omits them. For fect consider unit-block bootstrap or jackknife under independently sampled/assigned units (jackknife is a candidate with few treated units); account for the relevant assignment level when it varies. gsynth uses its distinct parametric bootstrap. Sources: Roth et al. (2023), pp. 2236–2239; Liu et al. (2024), pp. 166, 172.

With exchangeable event dates, randomly reassign pseudo-event dates across the eligible units according to the assignment mechanism, re-estimate the event-study model on each draw, and compare the observed statistic, using a studentized statistic when adopted, with the permutation distribution (Miller 2023, p. 221–222).

**Switching treatments.** Compare DCDH pre-switch placebo estimates with zero as a test of the design's implications. For counterfactual models, a preperiod residual curve from fitted cells measures in-sample fit; departures in a holdout curve can reflect model misspecification, anticipation, confounding or feedback. Use the adoption mechanism and outcome model to assess the cause.

**Counterfactual-model diagnostics (stage 6).** Select the minimum diagnostics that can change the conclusion. Refit the adopted estimator on the remaining unaffected training cells and save separate diagnostic results. Holdout tests require an additional procedure beyond the current `nonabs_did` curve extraction.

- Hold out S unaffected periods immediately before treatment onset, refit on the remaining untreated cells and predict the hidden Y(0). Save the mask, S, remaining support and fake ATT (observed minus predicted). This assesses out-of-sample prediction of the untreated outcome.
- Use a leave-one-period-out approach over all pretreatment event periods to detect cyclic departures. Save each held-out period's prediction error and save the joint F `statistic` and `p_value` or the two one-sided `tost` result as appropriate. The equality `statistic` centers on a zero difference; the `tost` result is built around nonequivalence outside the economic margin θ set in stage 4. At 5%, equivalence requires the corresponding 90% confidence interval inside (−θ, θ). The infimum symmetric margin for all preperiods is the maximum absolute endpoint across the intervals (e.g., intervals [−0.1, 0.2] and [−0.3, 0.1] give 0.3, so θ=0.25 falls short). Liu et al. illustrate 0.36 times the residual SD from a TWFE fit on untreated cells; choose an economic margin for the study.
- For reversals, hold out S periods immediately after treatment ends, refit and estimate the residual effect using a difference in means or TOST. When persistence contaminates learning cells, retain the old results, return to stages 3–5, drop an economically defined contamination window, extend the treatment spell or redefine the design as ever-treated with the changed target, and repeat stage 6. Absorbing designs keep every unit treated after entry, so their effects carry persistent responses to earlier treatment.

Sources: Liu et al. (2024), pp. 167–173, 175.

**Synthetic control (stage 6).** Choose the inferential framework for the adopted effect and assignment. For in-space placebos use the same donor eligibility rules, training windows, predictors, weight-selection procedure and statistic for each hypothetical assignment. Adjust for varying pre-intervention fit with the ratio of post/pre RMSPE over the same windows, or a predeclared poor-fit exclusion rule; report the zero-denominator rule and eligible assignments. For zero pre-RMSPE and positive post-RMSPE the ratio is infinite; predeclare how to handle a zero/zero ratio and apply the rule symmetrically across assignments. Under uniform assignment among J+1 eligible units, the treated one among them, p equals the count with statistics at least as large as the observed statistic (counting ties) divided by J+1. The minimum p is 1/(J+1); with five eligible units it is 0.2. Under random assignment hold the sample fixed and use the randomization distribution; in observational studies use the uniform assignment benchmark or, with institutional grounds for other assignment probabilities, examine the sensitivity of inference to departures from uniformity (Abadie 2021, p. 404–405). For directional alternatives form the post-intervention statistic from the positive or negative parts of the gaps (Abadie 2021, p. 404). A native AssumptionWarning at p≥0.1 gives rank/precision information and leaves identification failure and adoption to other evidence.

Use `scm_diagnostics` for its classic SCM in-space placebos (`args.placebo_units`), in-time placebo (`args.placebo_time`, a false date wholly inside unaffected periods) and, when consequential, leave-one-out donors (`args.loo`). A StatsPAI classic SCM placebo distribution has a different estimator from the pysyncon held-out-validation scalar. Recompute the same held-out estimator and statistic for each assignment when drawing inference for that scalar; otherwise label the classic placebo as a separate analysis. The current pysyncon runner supplies HC1 over held-out time gaps, given fixed training weights; its approximate interval depends on time-gap dependence and omits training-weight estimation error. Ordinary SCM intervals require an adopted assignment-model test inversion or an applicable time-series inference method; unavailable intervals require a separate implementation. For multiple treated units and time-series inference consult [extensions of synthetic controls](#inference-for-synthetic-control-extensions).

For minimum sensitivity, consider false intervention dates, removing one positively weighted donor at a time, or changing predictors/importance weights. Assess how fit and estimates change; a large change after removal motivates investigating donor-specific shocks and estimate direction. When the evidence changes the conclusion, retain the original result and return to stages 3–5. Sources: Abadie (2021), pp. 397, 402–405, 414–416, 421–422.

For `synthdid`, set the variance in `options.variance` (`method` placebo, bootstrap or jackknife, and `replications`) and report both; placebo variance needs more control units than treated units. Joint bands require cross-period covariance. For `generalized_synth`, assess sensitivity of the ATT to the number of factors (one lower and one higher) when the conclusion is sensitive to that choice.

## Sensitivity to parallel trends

At stage 6 consider partial identification when two credible comparison groups bracket the untreated trend of the treated group; the restriction also applies with few preperiods. For treated change ΔY_T and comparison changes ΔY_Ca and ΔY_Cb, the ATT lies in [ΔY_T−max(ΔY_Ca, ΔY_Cb), ΔY_T−min(ΔY_Ca, ΔY_Cb)] under that bracketing restriction. For changes 5, 1 and 3 the identification interval is [2, 4]. Justify the ordering economically and use inference for the bounds under the chosen method; the bounds alone are an identification interval. Source: Roth et al. (2023), p. 2235.

### `honest_did`

**Use when.** An event study is estimated and the conclusion must be checked against bounded violations of parallel trends.

**Versus.** `staggered_did`: Constructs sensitivity confidence sets from existing event-study coefficients. Staggered DiD estimates ATT(g,t) from panel observations.

**Estimand.** Scalar target theta = l_vec'tau with robust confidence sets under smoothness (SD) or relative magnitudes (RM) restrictions.

**Identification.** SD bounds the change in the slope of the untreated group gap between successive periods by M. At M=0 the gap is linear over time. RM bounds each post-treatment period-to-period change in the untreated gap by Mbar times the largest absolute pre-treatment period-to-period change.

**Run.** `method="honest_did"` → `HonestDiD::createSensitivityResults` for `restriction="smoothness"` (SD); `HonestDiD::createSensitivityResults_relativeMagnitudes` for `restriction="relative_magnitudes"` (RM; version 0.2.8 for both). Use the saved event-study coefficients with their full joint covariance, ordered from pre-treatment through post-treatment; from staggered_did they require `base_period="universal"`.

**Options.** Required: `post_terms`, `pre_terms`, `restriction`, `target`, `aggregation_population`. Optional: `args`, `columns`, `definitions`, `seed`. `target` is `{"event_times": [...], "weights": [...]}`: distinct post-treatment event times with their weights. The runner derives `l_vec` from `target` over the saved post-term event times; an `args.l_vec` given beside it must equal that derived vector. `aggregation_population` is `"event_time_specific"` (each term keeps the cohort mix aggregated at its event time) or `{"cohorts": [...]}` (every pre and post term aggregates exactly those cohorts); the runner checks it against the saved cohort contributions. The runner also reads the saved `event_time` of every term and the `reference_event_time`, requires pre terms, reference and post terms to increase with a constant step, and stores the checked binding in `options.binding`.

**Native arguments that change the result.** `Mvec` (SD bounds; via options.args; evaluate M=0 and positive bounds); `bound` (Use deviations from parallel or linear trends; default deviation from parallel trends; via options.args); `method` (Robust interval construction method; default C-LF; via options.args); `Mbarvec` (Sensitivity bounds to evaluate; default NULL; via options.args); `l_vec` (Linear combination of post-treatment effects defining target parameter; default first basis vector; via options.args); `monotonicityDirection` (Optional monotonicity restriction on deviations; default NULL; via options.args); `biasDirection` (Optional sign restriction on deviations; default NULL; via options.args); `alpha` (Complement of confidence coverage for robust sets; default 0.05; via options.args).

**Outputs.** `lb`: Lower bound of robust confidence interval; `ub`: Upper bound of robust confidence interval; `M`: Corresponding sensitivity magnitude.

**Checks before reporting.** For the adopted target and economically relevant regions of the SD and RM grids, read the runner's `breakdown` field: the smallest grid value of M or Mbar at which the robust confidence set has `ci_low <= 0 <= ci_high`, the sample breakdown point of [Rambachan and Roth (2023), p. 29, n.](https://doi.org/10.1093/restud/rdad018), with the largest grid value that still has `ci_low > 0` or `ci_high < 0` and the grid maximum. Report that value as the breakdown value. Report the bounds, their units and the intervals. SD M=0 corresponds to a linear untreated group gap; a parametric linear-trend model is a separate identification condition under the [response to pre-treatment trends](#response-to-pre-treatment-trends), item 2.

**Pitfalls.** Linear-trend-deviation bounds require more than one pre-treatment period.

**Sources.** https://cran.r-project.org/web/packages/HonestDiD/refman/HonestDiD.html.
