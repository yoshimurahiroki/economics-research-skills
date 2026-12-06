# Machine learning, heterogeneous effects and policy

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/causal-models/ml-heterogeneity.md SECTION` (its number or title).

- DoubleML analysis sequence
- Which method
- Orthogonal scores (DoubleML)
  - `dml_plr`
  - `dml_irm`
  - `dml_apo`
  - `dml_iivm`
  - `dml_pliv`
  - `dml_did`
  - `dml_qte`
  - `dml_pq`
  - `dml_cvar`
  - `dml_ssm`
- Generalized random forests
  - `grf`
  - `grf_instrumental`
  - `grf_multi_arm`
  - `grf_survival`
  - `causal_forest`
- Meta-learners and targeted estimation
  - `metalearner`
  - `tmle`
- Treatment rules
  - `policy_tree`
  - `policy_learning`
- Post-estimation quantities
  - `marginaleffects`
<!-- END GENERATED CONTENTS -->

Method cards for orthogonal-score (DoubleML), generalized-random-forest, meta-learner, TMLE, policy-learning and post-estimation methods run by `python3 skills/econ-data/scripts/research_causal.py run SPEC.json --output RESULT.json`. The shared specification fields are in [specification and result](contract.md#specification-and-result); runner details are in [heterogeneity](heterogeneity.md), [policy](policy.md) and [extensions](extensions.md). Each card gives when to use the method, its comparison with related methods, the estimand, the identifying conditions, the runner call and options (checked against the code), the native arguments that change the result and how they are set, the results, the checks before reporting, documented pitfalls and sources.

## DoubleML analysis sequence

Follow the [six stages](../../../econ-data/references/workflow.md#six-stages-of-data-analysis) when selecting and using a DoubleML score (`dml_*`). [Ahrens et al. (2026), arXiv:2504.08324v2](https://arxiv.org/abs/2504.08324), p. 6: “with a well-defined target parameter and corresponding identifying assumptions, DML can aid in obtaining estimates of the target parameter in the presence of complex data structures”.

1. **A1.** Define the economic question, hypothesis, target population and contrast. Establish the source of identifying variation in the research design.
2. **A2.** Compare treatment, outcome, pre-treatment covariates and their joint support across eligible comparison groups. Assess the amount and complexity of covariate variation: nonlinearities and interactions among a few covariates can require flexible nuisance functions (Ahrens et al., pp. 3–5).
3. **A3.** Reconsider the hypothesis and storyline using those comparisons.
4. **A4.** Choose the target and identifying conditions, then the orthogonal score, then the nuisance learners and their adoption criteria. Use DML when flexible nuisance estimation serves the selected target; a credible parametric specification can serve as the main estimate. Neyman orthogonality reduces first-order regularization bias; cross-fitting separates nuisance fitting from evaluation to reduce own-observation overfitting bias (Ahrens et al., p. 4: “using Neyman orthogonal scores to alleviate regularization bias and using cross-fitting to alleviate overfitting bias”). Strong identification requires a unique moment solution and a regular, nonsingular Jacobian. The adopted score also needs its model-specific moment, overlap and nuisance-rate conditions. An L2 nuisance error of `o_p(n^−1/4)` is a representative sufficient rate for a quadratic remainder; consult the score-specific product-rate conditions (pp. 9–10, 15–17, 22, 41–42).
   - `regressors` lists pre-treatment covariates and requires at least one covariate. Specify each nuisance function's prediction target, loss (e.g. squared error for conditional means, Brier loss for probabilities), candidate families and selection criterion. Consider linear or logistic benchmarks, regularized regression and tree-based candidates. The runner maps each nuisance name (`ml_l`, `ml_m`, `ml_g`, `ml_r`, `ml_pi`, as required by the score) to `{"type": ..., "params": {...}}`: `linear`, `ridge`, `lasso`, `logistic`, `random_forest_regressor`, `random_forest_classifier`, `hist_gradient_boosting_regressor` or `hist_gradient_boosting_classifier`. `seed` supplies omitted stochastic `random_state` values. Neural networks and XGBoost require a direct research-specific fitting route.
   - Choose estimators that exploit the structure of the underlying data generating process: sparse regression functions for lasso, compositional or smoothness assumptions for neural networks, honesty and regularity conditions for random forests. Assess the convergence rate for the particular combination of assumptions and tuning (tree depth and subsampling for forests) (Ahrens et al. 2026, p. 15–16, 41).
   - The true conditional mean minimizes mean squared prediction error over transformations of that mean; use this property to assess empirical calibration of its estimate. Exploit known functional restrictions and economically motivated constraints to reduce the complexity of nuisance estimation (Ahrens et al. 2026, p. 42).
   - Choose folds by independent sampling or assignment units; retain all periods of a fixed-T panel unit and all observations of a cluster together. Within each repetition, fit each nuisance and any learned feature transformation or data-driven hyperparameter choice on the training data, then predict the held-out fold. Fixed constructor `params` specify learner settings; adaptive tuning requires an actual inner training-fold procedure outside the evaluation fold, through a supported learner or direct fitting route. See [Official DoubleML fits](heterogeneity.md#official-doubleml-fits).
   - Under the special data structures for which a carefully tailored nuisance estimator has a result controlling overfitting bias with full-sample nuisance estimates, use the corresponding research-specific procedure with its stated conditions (Ahrens et al. 2026, p. 21–22).
   - Ahrens et al. (p. 40): “choices like K = 5 or 10 work well in many settings.” Choose 5 or 10 folds as practical candidates, with larger K for small samples when feasible; choose multiple cross-fitting repetitions for main DML estimates (e.g. 5). The native defaults remain `n_folds=5` and `n_rep=1`; the runner requires `n_folds` at least 2 and an explicit seed. Record folds, repetitions and the actual dependence structure.
   - `dml_pliv` and `dml_iivm` take treatment from `endogenous`; the other models use `options.treatment`. The runner requires binary treatment except for PLR, PLIV and APO. Record the eligible comparison support for the adopted score.
5. **A5.** Run specified candidates and save nuisance predictions, score elements, effective learner settings, actual fold and cluster IDs, repeat-specific estimates and standard errors, and the native aggregate result. Select nuisance learners by the specified prediction loss for each nuisance function. Select the main result against the target and exhibit's adoption criteria and place the exhibits. Retain native estimates, standard errors and intervals returned by the fit.
6. **A6.** The inference option is set in A4 and read from the A5 fit; after the loop stops, choose the minimal robustness and sensitivity exercises that affect the claim. Evaluate the adopted fit's `coef`, `se`, `pval` and `confint()` for the applicable sampling design. `inference` is `{"type":"official"}` or `{"type":"cluster","cluster":...}` (one cluster column; use `clusters` for two). Quantile and tail models and nonignorable selection require independent rows; the multiplier `bootstrap` also requires independent observations. `joint=true` needs `bootstrap={"method":"normal"|"Bayes"|"wild","n_rep_boot":...}`. For fixed-T panels and clusters, use the supported independent-unit score variance and assess the effective number of independent units.
   - Assess relevant overlap and extreme weights using saved out-of-fold predictions (`diagnostics.nuisance_predictions` where available). Clipping changes probabilities in a score; trimming restricts the sample and can change the target population. For a needed threshold comparison, report the thresholds, affected observations, population and target. The guide recommends examining overlap and split variability (pp. 12, 32, 40–41); thresholds follow the research setting.
   - Examine prediction losses, split variability, alternative learners or K when those choices change the adopted result's interpretation. Predictive loss measures nuisance prediction performance; identification and convergence rates follow from the design and score-specific conditions. Compare a credible parametric fit and DML for the same target when functional form affects the claim. Use the score's weak-identification procedure when relevance is weak (see IIVM and PLIV below). Revisit A3–A5 and retain the history when A6 changes a claim.

GRF cards (`grf*`) take `inference={"type":"official"}`, native arguments through `options.args`, and column bindings through `options.columns`.

## Which method

| Treatment, target and data | Method |
| --- | --- |
| One partially linear slope of a continuous or binary treatment with flexible covariate adjustment | `dml_plr` |
| Binary treatment, population average effect or effect on the treated with flexible covariate adjustment | `dml_irm` |
| Mean outcome at one level of a multivalued treatment | `dml_apo` |
| Binary instrument and binary take-up; complier effect | `dml_iivm` |
| Binary, continuous or multivalued instrument, partially linear structural slope | `dml_pliv` |
| Two periods of the same units, parallel trends conditional on covariates | `dml_did` |
| Effects on quantiles of the outcome distribution | `dml_qte`; one arm's quantile `dml_pq`; upper-tail mean `dml_cvar` |
| Outcomes observed through selection into a group | `dml_ssm` |
| How the effect varies with covariates; binary or continuous treatment | `grf` (R, full options); `causal_forest` (Python, fixed settings) |
| Heterogeneous effects with an instrument | `grf_instrumental` |
| Several arms; which works better for whom | `grf_multi_arm` |
| Censored time-to-event outcome | `grf_survival` |
| CATE from a chosen learner family, AIPW average | `metalearner` |
| Targeted average effect with bounded estimates | `tmle` |
| A treatment rule and its held-out gain, binary treatment | `policy_tree` |
| Rules over several arms, with costs or constraints, and their value | `policy_learning` |
| Slopes, predictions or contrasts on the outcome scale from a fitted model | `marginaleffects` |

For group-time ATT under staggered adoption, see [DiD](did.md#staggered_did) and the two-period card below. Use a separately specified research fitting route for the following targets; the registered PLR coefficient and two-period ATT have the contracts below.

For the average structural derivative of a continuous treatment, take ℓ₀(d,X)=E[Y|D=d,X] and f₀(d|X) as the conditional density of D given X; target E[∂ℓ₀(d,X)/∂d|_{d=D}]. With α₀(D,X)=−∂log f₀(d|X)/∂d|_{d=D}, use the orthogonal score ∂ℓ(d,X)/∂d|_{d=D}+α(D,X)(Y−ℓ(D,X))−θ (Ahrens et al. 2026, p. 19).

For IV regression with individual fixed effects, difference Y, D and Z within each unit, take B_t=(X_t,X_{t−1}), and establish E[Σ_t ΔZ_t Δε_t]=0, E[Δε_t|B_t]=0 at each t and full column rank of E[Cov(ΔZ_t,ΔD_t|B_t)] for at least some t, with full column rank of the summed Jacobian for the common coefficient. Estimate the three time-specific conditional means given B_t, then sum the corrected scores (ΔZ_t−E[ΔZ_t|B_t])[ΔY_t−E[ΔY_t|B_t]−θ'(ΔD_t−E[ΔD_t|B_t])] over t=1,…,T for each unit; set Z=D for fixed-effects partially linear regression (Ahrens et al. 2026, p. 50–51).

## Orthogonal scores (DoubleML)

### `dml_plr`

**Use when.** One partially linear slope for a continuous or binary policy variable (training hours, a tax rate, a subsidy amount), with flexible adjustment for covariates.

**Versus.** `dml_irm` targets the population or treated-group mean of heterogeneous effects. PLR adopts a partially linear coefficient. `dml_pliv` identifies a structural slope through excluded instrument variation.

**Estimand.** Y = D θ₀ + g₀(X) + ζ; D = m₀(X) + V.

**Identification.** The statistical PLR coefficient follows from E[Dζ]=E[ζ|X]=0 and E[Var(D|X)]>0 (Ahrens et al., p. 11, Eq. 6). For a causal constant slope under selection on observables, establish the conditional exogeneity restriction E[ζ|D,X]=0 and the causal treatment model. E[V|X]=0 by construction.

**Run.** `method="dml_plr"` → `DoubleML` `doubleml.DoubleMLPLR` (0.11.4).

**Options.** Required: `learners`, `n_folds`, `score`, `seed`, `treatment`. Optional: `bootstrap`, `confidence_level`, `definitions`, `joint`, `n_rep`, `sample_splitting`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `score` (Orthogonal score construction: partialling out or IV-type; default partialling out; top-level `score`: `partialling out` or `IV-type` (the latter adds `learners.ml_g`)); `ml_l` (Estimator of E[Y|X]; default none; `learners.ml_l`); `ml_m` (Estimator of E[D|X]; default none; `learners.ml_m`); `ml_g` (Outcome learner required for IV-type scoring; default None; `learners.ml_g`).

**Checks before reporting.** A4 uses pre-treatment covariates. A6 follows the [DoubleML analysis sequence](#doubleml-analysis-sequence) for the adopted slope.

**Pitfalls.** For binary treatment with heterogeneous conditional effects, θ is their average weighted by Var(D|X). Use `dml_irm` for the population ATE or ATTE. For a general continuous treatment, the PLR coefficient is a partially linear projection; the average structural derivative uses its own score (Ahrens et al., p. 19).

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.plm.DoubleMLPLR.html, https://doi.org/10.1111/ectj.12097.

### `dml_irm`

**Use when.** Binary treatment (a programme, a policy adoption) with flexible covariate adjustment and unit-level effect heterogeneity; the target is the average effect (`ATE`) or the effect on the treated (`ATTE`).

**Versus.** `dml_plr`: Allows fully heterogeneous treatment effects. PLR uses a constant D coefficient. `dml_apo`: ATE subtracts two potential outcome means; APO targets a specified potential outcome level.

**Estimand.** With g₀(d,X)=E[Y|D=d,X], `ATE`: θ₀ = E[g₀(1,X) − g₀(0,X)]; `ATTE`: θ₀ = E[g₀(1,X) − g₀(0,X)|D=1].

**Identification.** ATE requires conditional exchangeability (Y(1),Y(0)) independent of D given X and strong overlap ε ≤ P(D=1|X) ≤ 1−ε for some ε>0 throughout the target population. For ATTE adopt the [ATT-specific conditional independence restriction](heterogeneity.md#covariate-adjustment-and-experimental-benchmarks) (Imbens and Xu 2025, p. 182) and positive probability of treatment overall with P(D=1|X) bounded away from one on the treated support (Ahrens et al., pp. 12, 48). See the [ATE AIPW moment](heterogeneity.md#official-doubleml-fits).

**Run.** `method="dml_irm"` → `DoubleML` `doubleml.DoubleMLIRM` (0.11.4).

**Options.** Required: `learners`, `n_folds`, `score`, `seed`, `treatment`. Optional: `bootstrap`, `confidence_level`, `definitions`, `joint`, `n_rep`, `normalize_ipw`, `ps_processor_config`, `sample_splitting`, `trimming_rule`, `trimming_threshold`, `weights`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `score` (ATE or ATTE target score; default ATE; top-level `score`: `ATE` or `ATTE`); `ml_g` (Outcome regression learner E[Y|D,X]; default none; `learners.ml_g`); `ml_m` (Propensity score classifier E[D|X]; default none; `learners.ml_m`); `weights` (Optional score weights for ATE; default None; top-level `weights` (for the ATE score)); `normalize_ipw` (Normalize inverse propensity weights; default False; top-level `normalize_ipw`); `trimming_threshold` (Propensity-score truncation threshold; deprecated; default 0.01; top-level; deprecated in favour of `ps_processor_config`).

**Checks before reporting.** A6 follows the [DoubleML analysis sequence](#doubleml-analysis-sequence) for overlap, weight and learner comparisons relevant to the adopted ATE or ATTE.

**Pitfalls.** The trimming_rule and trimming_threshold arguments are deprecated; ps_processor_config replaces them.

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.irm.DoubleMLIRM.html, https://doi.org/10.1111/ectj.12097, https://doi.org/10.1093/biomet/asn055.

### `dml_apo`

**Use when.** Multivalued treatment (dose levels, programme intensities); the target is the mean outcome at one level, run once per level to compare levels.

**Versus.** `dml_irm`: Targets one potential outcome mean. IRM targets an ATE or ATTE contrast.

**Estimand.** E[Y(d)] at treatment level d.

For a contrast of two saved potential-outcome means, use their joint covariance or a joint influence-function or resampling calculation on the same target population.

**Identification.** Outcome regression is a function of treatment and observed X under the interactive regression model. Conditional exchangeability and overlap at the selected treatment level.

With known weighting function ω(X), the target is θ₀=E[ω(X)E[Y|D=d,X]]; writing g_d(X)=E[Y|D=d,X], p_d(X)=P(D=d|X), augment the IPW score 1{D=d}Yω(X)/p_d(X)−θ by α(X)(1{D=d}−p_d(X)) with α(X)=−g_d(X)ω(X)/p_d(X). This score also covers E[ω(X)]=0: fit it through a separate research route using its constant coefficient −1 on θ, and use the native weight normalization described in [Official DoubleML fits](heterogeneity.md#official-doubleml-fits) for compatible weights with nonzero mean (Ahrens et al. 2026, p. 48).

**Run.** `method="dml_apo"` → `DoubleML` `doubleml.DoubleMLAPO` (0.11.4). `treatment_level` must be an observed numeric level with at least five observations and another level present.

**Options.** Required: `learners`, `n_folds`, `score`, `seed`, `treatment`, `treatment_level`. Optional: `bootstrap`, `confidence_level`, `definitions`, `joint`, `n_rep`, `normalize_ipw`, `ps_processor_config`, `sample_splitting`, `trimming_rule`, `trimming_threshold`, `weights`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `treatment_level` (Observed treatment value defining the potential outcome; default none; top-level `treatment_level`); `ml_g` (Learner for conditional outcome regression; default none; `learners.ml_g`); `ml_m` (Learner for treatment propensity; default none; `learners.ml_m`); `weights` (Optional weighting scheme; default None; top-level `weights`); `normalize_ipw` (Normalize inverse propensity weights; default False; top-level `normalize_ipw`).

**Checks before reporting.** A6 follows the [DoubleML analysis sequence](#doubleml-analysis-sequence) for overlap and learner comparisons relevant to the selected level.

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.irm.DoubleMLAPO.html, https://doi.org/10.1111/ectj.12097.

### `dml_iivm`

**Use when.** A binary instrument (a lottery offer, a randomized encouragement) moves a binary take-up, with covariates; the target is the local average effect for compliers.

**Versus.** `dml_irm`: Targets a Wald-ratio local effect under binary instrumental variation. IRM targets a population ATE. `dml_pliv`: Uses binary instrument and treatment with nonlinear conditional response functions.

**Estimand.** θ₀ = {E[g₀(1,X)] − E[g₀(0,X)]}/{E[r₀(1,X)] − E[r₀(0,X)]}.

**Identification.** Conditional instrument independence of potential outcomes and potential take-up, exclusion (Z affects Y through D), monotonicity D(1)≥D(0), instrument overlap ε ≤ P(Z=1|X) ≤ 1−ε and a nonzero average first stage E[E[D|Z=1,X]−E[D|Z=0,X]]>0 (Ahrens et al., p. 49).

**Run.** `method="dml_iivm"` → `DoubleML` `doubleml.DoubleMLIIVM` (0.11.4). Requires one endogenous treatment and exactly one 0/1 instrument. `normalize_ipw=true` is refused on DoubleML 0.11.4 (a documented normalization error).

**Options.** Required: `learners`, `n_folds`, `score`, `seed`. Optional: `bootstrap`, `confidence_level`, `definitions`, `joint`, `n_rep`, `normalize_ipw`, `ps_processor_config`, `sample_splitting`, `subgroups`, `trimming_rule`, `trimming_threshold`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `ml_g` (Learner for E[Y|Z,X]; default none; `learners.ml_g`); `ml_m` (Learner for E[Z|X]; default none; `learners.ml_m`); `ml_r` (Learner for E[D|Z,X]; default none; `learners.ml_r`); `subgroups` (Restrictions concerning always-takers and `never-takers`; default None; top-level `subgroups`); `normalize_ipw` (Normalize inverse propensity weights; default False; top-level; refused as true on 0.11.4); `trimming_threshold` (Propensity-score truncation threshold; deprecated; default 0.01; top-level; deprecated in favour of `ps_processor_config`).

**Outputs.** For A6, the official fitted IIVM object provides `robust_confset()` for weak instruments via the direct DoubleML route; the runner saves native `confint()` and score components.

**Checks before reporting.** A6 evaluates the adopted first stage. For weak instruments, use the direct fitted IIVM `robust_confset()` under its applicable sampling conditions. Apply the [DoubleML analysis sequence](#doubleml-analysis-sequence) for remaining needed checks.

**Pitfalls.** Trimming arguments are deprecated in favor of ps_processor_config.

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.irm.DoubleMLIIVM.html, https://doi.org/10.1111/ectj.12097.

### `dml_pliv`

**Use when.** A binary, continuous or multivalued excluded instrument, flexible covariate adjustment and one partially linear structural slope as the target.

**Versus.** `dml_plr` uses the residualized treatment as its own instrument under the adopted exogeneity restriction. PLIV uses excluded instrument variation to identify the structural coefficient. `dml_iivm` targets the complier LATE with binary encouragement and take-up.

**Estimand.** Y − D θ₀ = g₀(X) + ζ; Z = m₀(X) + V.

**Identification.** For the given instruments Z, E[Zζ]=E[ζ|X]=0 and E[Cov(Z,D|X)] has full column rank (nonzero for scalar Z,D). E[V|X]=0 by construction. A flexible generated instrument such as E[D|Z,X] requires the stronger conditional mean E[ζ|Z,X]=0 and positive residualized first-stage variance E[Var(E[D|Z,X]|X)]>0. That generated-instrument score is a separate fitting specification (Ahrens et al., pp. 49–50).

For the unconditional linear IV model Y=θ₀D+ε, mean independence E[ε|Z]=0 makes any function g(Z) with E[g(Z)D]≠0 a valid instrument. Under homoskedasticity, choose the optimal instrument η₀(Z)=E[D|Z] and use score (Y−θD)η(Z) through a separate fitting specification (Ahrens et al. 2026, p. 11–12, 19).

For many instruments, DML with a linear first-stage regression corresponds to split-sample IV (SSIV), and with K=n independent-observation folds it is jackknife IV (JIVE). Consider flexible first-stage estimators such as gradient boosted trees when the first-stage functional form or the instruments carrying signal are to be learned from the data; choose among them by cross-fitted prediction performance (Ahrens et al. 2026, p. 24–26).

**Run.** `method="dml_pliv"` → `DoubleML` `doubleml.DoubleMLPLIV` (0.11.4). Requires one endogenous treatment and at least one instrument.

**Options.** Required: `learners`, `n_folds`, `score`, `seed`. Optional: `bootstrap`, `confidence_level`, `definitions`, `joint`, `n_rep`, `sample_splitting`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `ml_l` (Learner for E[Y|X]; default none; `learners.ml_l`); `ml_m` (Learner for E[Z|X]; default none; `learners.ml_m`); `ml_r` (Learner for E[D|X]; default none; `learners.ml_r`); `score` (Partialling-out or IV-type orthogonal score; default partialling out; top-level `score`: `partialling out` or `IV-type`); `ml_g` (Outcome regression learner for IV-type score; default None; `learners.ml_g`).

**Checks before reporting.** A6 assesses residualized instrument strength. Weak relevance calls for an applicable weak-IV-robust inference procedure through a research-specific route; the registered PLIV fit provides conventional native intervals. Apply the [DoubleML analysis sequence](#doubleml-analysis-sequence) for remaining needed checks.

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.plm.DoubleMLPLIV.html, https://doi.org/10.1111/ectj.12097.

### `dml_did`

**Use when.** Two periods of the same units, treated and comparison groups, parallel trends after flexible adjustment for pre-treatment covariates; the target is the effect on the treated in the post period.

**Versus.** `dml_irm`: Two-period changes identify the treated-group post-period effect. IRM targets an outcome-level ATE.

**Estimand.** E[Y_post(1) − Y_post(0) | D=1].

**Identification.** No anticipation. Parallel trends conditional on pre-treatment covariates. Overlap: P(D = 1 | X) < 1. The `experimental` score adds independence of treatment and covariates.

**Run.** `method="dml_did"` → `DoubleML` `doubleml.did.DoubleMLDID` (0.11.4). One row per unit, with the post outcome as `outcome` and the pre outcome in `outcome_pre`; the runner supplies their difference.

**Staggered adoption.** For each group-time ATT, use the treated cohort and eligible `never-treated` or `not-yet-treated` comparison units, outcomes differenced from the last period unaffected by treatment or anticipation, and pre-treatment covariates in an orthogonal AIPW score. Aggregate using the adopted group-time weights. The registered two-period runner estimates a single ATT; `staggered_did` with `est_method="dr"` implements its own doubly robust group-time estimator. A full staggered DML fit requires a research-specific procedure. Specify common unit-level folds in A4 and fit the common group-time comparisons in A5. In A5, use joint group-time score covariance with the adopted aggregation weights (Ahrens et al., pp. 30–35); see [DiD](did.md#staggered_did).

**Options.** Required: `learners`, `n_folds`, `outcome_pre`, `score`, `seed`, `treatment`. Optional: `bootstrap`, `clipping_threshold`, `confidence_level`, `definitions`, `in_sample_normalization`, `joint`, `n_rep`, `sample_splitting`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `score` (Observational or experimental DID orthogonal score; default observational; top-level `score`: `observational` or `experimental`); `ml_g` (Learner for E[Y₁−Y₀|D=d,X]; default none; `learners.ml_g`); `ml_m` (Treatment propensity learner under observational score; default None; `learners.ml_m`); `in_sample_normalization` (Normalize treatment propensity weighting in sample; default True; top-level; runner keeps true); `clipping_threshold` (Propensity clipping threshold; default 0.01; top-level; runner default 0.01).

**Checks before reporting.** A4 uses pre-treatment covariates and eligible comparison support. A6 follows the [DoubleML analysis sequence](#doubleml-analysis-sequence) for the adopted ATT.

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.did.DoubleMLDID.html, https://doi.org/10.1111/ectj.12097.

### `dml_qte`

**Use when.** The target is the effect on quantiles of the outcome distribution (lower and upper wages, test-score tails) under selection on observables; `LPQ` with a binary instrument gives complier quantile effects.

**Versus.** `dml_pq`: Subtracts potential outcome quantiles between treatment states. `dml_cvar`: Targets quantile differences. CVaR targets a conditional tail mean.

**Estimand.** Q_τ(Y(1)) − Q_τ(Y(0)).

**Identification.** `PQ`: conditional exchangeability and overlap. `LPQ`: binary-instrument independence, exclusion, monotonicity and overlap.

**Run.** `method="dml_qte"` → `DoubleML` `doubleml.DoubleMLQTE` (0.11.4). Clustered inference is refused for quantile models. `quantiles` is a strictly increasing list in (0, 1).

**Options.** Required: `learners`, `n_folds`, `quantiles`, `score`, `seed`, `treatment`. Optional: `bootstrap`, `confidence_level`, `definitions`, `joint`, `n_rep`, `normalize_ipw`, `ps_processor_config`, `sample_splitting`, `trimming_rule`, `trimming_threshold`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `quantiles` (Quantile levels to estimate; default 0.5; top-level `quantiles`); `score` (Potential-quantile, local-potential-quantile, or CVaR scoring; default PQ; top-level `score`: `PQ`, `LPQ` or `CVaR`); `normalize_ipw` (Normalize inverse propensity weights; default True; top-level `normalize_ipw`); `kde` (Kernel density estimator for score derivative; default None; package default); `trimming_threshold` (Propensity-score threshold; deprecated; default 0.01; top-level; deprecated in favour of `ps_processor_config`).

**Checks before reporting.** Compute quantile effects as differences of marginal quantiles. A5 reports pointwise intervals for individual quantile effects; a joint statement needs `joint=true` with `bootstrap`. Select needed overlap diagnostics under the [DoubleML analysis sequence](#doubleml-analysis-sequence).

**Pitfalls.** Trimming parameters are deprecated in favor of ps_processor_config.

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.irm.DoubleMLQTE.html, https://doi.org/10.1111/ectj.12097.

### `dml_pq`

**Use when.** The level of one quantile of the potential-outcome distribution in one arm, as an input to a distributional comparison.

**Versus.** `dml_qte`: Estimates an arm-specific potential quantile. QTE uses the cross-arm quantile difference. `dml_cvar`: PQ estimates a quantile level. CVaR averages outcomes in the corresponding tail.

**Estimand.** Q_τ(Y(d)) for treatment d∈{0,1}.

**Identification.** Conditional exchangeability and overlap.

**Run.** `method="dml_pq"` → `DoubleML` `doubleml.DoubleMLPQ` (0.11.4).

**Options.** Required: `learners`, `n_folds`, `quantile`, `score`, `seed`, `treatment`, `treatment_level`. Optional: `bootstrap`, `confidence_level`, `definitions`, `joint`, `n_rep`, `normalize_ipw`, `ps_processor_config`, `sample_splitting`, `trimming_rule`, `trimming_threshold`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `treatment` (Potential outcome treatment level, zero or one; default 1; top-level `treatment_level` (0 or 1)); `quantile` (Potential outcome quantile level; default 0.5; top-level `quantile`); `normalize_ipw` (Normalize inverse propensity weights; default True; top-level `normalize_ipw`); `kde` (Kernel density estimator for score derivative; default None; package default); `trimming_threshold` (Propensity-score threshold; deprecated; default 0.01; top-level; deprecated in favour of `ps_processor_config`).

**Checks before reporting.** A6 follows the [DoubleML analysis sequence](#doubleml-analysis-sequence) for overlap and other checks relevant to the selected quantile.

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.irm.DoubleMLPQ.html, https://doi.org/10.1111/ectj.12097.

### `dml_cvar`

**Use when.** The mean outcome above the τ quantile in one arm (an upper-tail mean, such as spending among the heaviest users).

**Versus.** `dml_pq`: Estimates potential-outcome CVaR. PQ estimates the potential-outcome quantile.

**Estimand.** C_τ(d) = q_τ(d) + E[(Y(d) − q_τ(d))_+]/(1 − τ), the upper-tail potential-outcome mean.

**Identification.** Conditional exchangeability and overlap.

**Run.** `method="dml_cvar"` → `DoubleML` `doubleml.DoubleMLCVAR` (0.11.4).

**Options.** Required: `learners`, `n_folds`, `quantile`, `score`, `seed`, `treatment`, `treatment_level`. Optional: `bootstrap`, `confidence_level`, `definitions`, `joint`, `n_rep`, `normalize_ipw`, `ps_processor_config`, `sample_splitting`, `trimming_rule`, `trimming_threshold`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `treatment` (Selected potential outcome treatment state; default 1; top-level `treatment_level` (0 or 1)); `quantile` (Tail quantile level; default 0.5; top-level `quantile`); `normalize_ipw` (Normalize inverse propensity weights; default True; top-level `normalize_ipw`); `trimming_threshold` (Propensity-score threshold; deprecated; default 0.01; top-level; deprecated in favour of `ps_processor_config`).

**Checks before reporting.** A6 follows the [DoubleML analysis sequence](#doubleml-analysis-sequence) for overlap and other checks relevant to the upper-tail mean.

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.irm.DoubleMLCVAR.html, https://doi.org/10.1111/ectj.12097.

### `dml_ssm`

**Use when.** Outcomes are observed through selection (wages of employed people, survey follow-up); `missing-at-random` when selection depends on observed D and X, `nonignorable` with an excluded selection instrument.

**Versus.** `dml_irm`: Models outcome attrition with an additional selection probability nuisance model.

**Estimand.** E[Y(1) − Y(0)].

**Identification.** The ATE requires conditional treatment exchangeability, treatment overlap and consistency. Missing-at-random additionally requires Y independent of selection given D and X and positive observation probability. Nonignorable selection uses the adopted selection instrument, its relevance and exclusion, and the additional conditional selection and outcome restrictions of the SSM score; use them to derive identification of the same ATE.

**Run.** `method="dml_ssm"` → `DoubleML` `doubleml.DoubleMLSSM` (0.11.4). `selection` is a 0/1 column. `normalize_ipw=true` is refused on DoubleML 0.11.4; the nonignorable score refuses clustered inference and needs a regression `ml_g`.

**Options.** Required: `learners`, `n_folds`, `score`, `seed`, `selection`, `treatment`. Optional: `bootstrap`, `confidence_level`, `definitions`, `joint`, `n_rep`, `normalize_ipw`, `ps_processor_config`, `sample_splitting`, `trimming_rule`, `trimming_threshold`.

**Native arguments that change the result.** `n_folds` (Number of cross-fitting folds; default 5; top-level `n_folds` (at least 2)); `n_rep` (Repeated sample splittings; default 1; top-level `n_rep`); `score` (Missing-at-random or nonignorable selection score; default missing-at-random; top-level `score`); `ml_g` (Learner for E[Y|S,D,X]; default none; `learners.ml_g`); `ml_m` (Learner for P(D=1|X); default none; `learners.ml_m`); `ml_pi` (Learner for P(S=1|D,X); default none; `learners.ml_pi`); `normalize_ipw` (Normalize inverse propensity weights; default False; top-level; refused as true on 0.11.4); `trimming_threshold` (Propensity-score threshold; deprecated; default 0.01; top-level; deprecated in favour of `ps_processor_config`).

**Checks before reporting.** A6 evaluates selection overlap using the saved selection probabilities and selects treatment-overlap and learner checks under the [DoubleML analysis sequence](#doubleml-analysis-sequence).

**Sources.** https://docs.doubleml.org/stable/api/generated/doubleml.irm.DoubleMLSSM.html, https://doi.org/10.1111/ectj.12097.

## Generalized random forests

### `grf`

**Use when.** Binary or continuous treatment, many covariates, and the question is how the effect varies across units (by firm size, worker age), with the average or the effect on a subpopulation as the aggregate.

**Versus.** `grf_instrumental`: Uses conditional unconfoundedness. The instrumental forest uses instrument Z. `grf_multi_arm`: This path uses binary or continuous treatment. The multi-arm forest uses factor-valued treatment arms. `causal_forest`: This path uses R generalized random forest. The EconML path uses DML-residualized CausalForestDML.

**Estimand.** For binary W, τ(x)=E[Y(1)−Y(0)|X=x]. For continuous W, the forest targets Var(W|X=x)^(-1)Cov(W,Y|X=x), a conditional partial-linear slope.

**Identification.** Binary W is unconfounded conditional on X for a causal treatment effect interpretation. Overlap in treatment given X.

For the slope's causal interpretation, specify conditional exchangeability and the treatment-response restriction connecting that slope to the adopted causal marginal effect.

**Run.** `method="grf"` → `grf::causal_forest`, `grf::predict.causal_forest`, `grf::average_treatment_effect` (2.6.1). `quantity="average"` (default) saves the aggregate and its standard error; `quantity="conditional"` saves out-of-bag τ(x) with pointwise intervals. `aggregation` sets `target.sample` and `method`.

**Options.** Required: `treatment`. Optional: `aggregation`, `args`, `columns`, `confidence_level`, `definitions`, `quantity`, `seed`.

**Native arguments that change the result.** `num.trees` (Number of trees in fitted forest; default 2000; via options.args); `sample.weights` (Observation-level training weights; default NULL; via options.args); `clusters` (Cluster membership for forest splitting and inference; default NULL; via options.args); `equalize.cluster.weights` (Weight sampled clusters equally; default FALSE; via options.args); `honesty` (Use disjoint samples for splitting and leaf estimation; default TRUE; via options.args); `min.node.size` (Minimum approximate node size; default 5; via options.args); `ci.group.size` (Number of trees grouped for variance estimation; default 2; via options.args); `tune.parameters` (Optional data-driven parameter tuning; default none; via options.args); `W.hat` (Supplied estimated treatment propensities; default NULL; via options.args); `target.sample` (Sample population for aggregate effect; default all; `aggregation.target.sample`); `method` (AIPW or TMLE for aggregate effect; default AIPW; `aggregation.method`).

**Outputs.** `predictions`: Estimated conditional treatment effects from predict(); `variance.estimates`: Estimated prediction variances when estimate.variance=TRUE; `estimate`: Doubly robust aggregate treatment effect; `std.err`: Standard error for aggregated treatment effect.

**Checks before reporting.** Forest excess error: Add trees when excess.error exceeds the adopted tolerance. Overlap: range of the forest's propensity estimates. The intervals cover τ(x) pointwise; claims about who gains more rest on a comparison of groups fixed before results.

For forest heterogeneity claims, treat conditional predictions as conditional averages. Use a prespecified group contrast with joint inference or out-of-fold calibration or ranking validation; assess data-selected subgroups in independent evaluation data.

**Pitfalls.** Confidence interval estimation generally requires more trees than point prediction. Training weights must be independent of potential outcomes conditional on X.

**Sources.** https://grf-labs.github.io/grf/reference/causal_forest.html, https://grf-labs.github.io/grf/reference/average_treatment_effect.html, https://grf-labs.github.io/grf/reference/predict.causal_forest.html, https://doi.org/10.1214/18-AOS1709.

### `grf_instrumental`

**Use when.** An instrument and a treatment with unit-level effect heterogeneity; the target is the conditional IV effect, or the complier effect with binary treatment and instrument.

**Versus.** `grf`: Instrumental forest estimates conditional IV ratio; when Z=W it equals causal forest.

**Estimand.** τ(x) = Cov[Y,Z | X=x] / Cov[W,Z | X=x].

**Identification.** Relevance, exclusion and conditional instrument exogeneity. Monotonicity for the complier interpretation.

**Run.** `method="grf_instrumental"` → `grf::instrumental_forest`, `grf::predict.instrumental_forest`, `grf::average_treatment_effect` (2.6.1). `definitions.iv_estimand` is `conditional_late` (binary 0/1 treatment and instrument, with `definitions.compliance_population`) or `conditional_iv_ratio`. The average aggregate requires a binary instrument and uses AIPW over all units.

**Options.** Required: `definitions`, `instrument`, `treatment`. Optional: `aggregation`, `args`, `columns`, `confidence_level`, `quantity`, `seed`.

**Native arguments that change the result.** `num.trees` (Number of trees in fitted forest; default 2000; via options.args); `sample.weights` (Observation-level training weights; default NULL; via options.args); `clusters` (Cluster membership for forest splitting and inference; default NULL; via options.args); `equalize.cluster.weights` (Weight sampled clusters equally; default FALSE; via options.args); `honesty` (Use disjoint samples for splitting and leaf estimation; default TRUE; via options.args); `min.node.size` (Minimum approximate node size; default 5; via options.args); `ci.group.size` (Number of trees grouped for variance estimation; default 2; via options.args); `Z` (Instrumental variable vector; default none; top-level `instrument`); `Z.hat` (Supplied instrument conditional-mean estimates; default NULL; via options.args); `reduced.form.weight` (Weight on reduced-form objective in splitting; default 0; via options.args); `tune.parameters` (Optional parameter tuning; default none; via options.args).

**Outputs.** `predictions`: Estimated conditional treatment effects from predict(); `variance.estimates`: Estimated prediction variances when estimate.variance=TRUE; `estimate`: Aggregate conditional IV effect estimate.

**Checks before reporting.** Strength of the instrument within covariate groups; a small conditional covariance makes τ(x) imprecise. The intervals cover τ(x) pointwise; claims about who gains more rest on a comparison of groups fixed before results.

**Pitfalls.** A small conditional covariance Cov[W,Z|X=x] weakens identification of the local IV ratio.

**Sources.** https://grf-labs.github.io/grf/reference/instrumental_forest.html, https://doi.org/10.1214/18-AOS1709.

### `grf_multi_arm`

**Use when.** Several treatment arms (alternative programme designs, price levels) and the question is which arm works better for whom, relative to a reference arm.

**Versus.** `grf`: Produces arm-k effects relative to factor baseline arm 1. The binary forest produces one contrast. `grf_survival`: Targets contemporaneous outcomes across factor levels. The survival forest estimates horizon-specific survival contrasts.

**Estimand.** τ_k(x) = E[Y(k) − Y(1) | X=x].

**Identification.** Treatment W is unconfounded conditional on X.

**Run.** `method="grf_multi_arm"` → `grf::multi_arm_causal_forest`, `grf::predict.multi_arm_causal_forest`, `grf::average_treatment_effect` (2.6.1). `arms` lists distinct labels in order; the first is the reference. Every arm occurs in the fitted sample. The average aggregate uses AIPW over all units.

**Options.** Required: `arms`, `treatment`. Optional: `aggregation`, `args`, `columns`, `confidence_level`, `definitions`, `quantity`, `seed`.

**Native arguments that change the result.** `num.trees` (Number of trees in fitted forest; default 2000; via options.args); `sample.weights` (Observation-level training weights; default NULL; via options.args); `clusters` (Cluster membership for forest splitting and inference; default NULL; via options.args); `equalize.cluster.weights` (Weight sampled clusters equally; default FALSE; via options.args); `honesty` (Use disjoint samples for splitting and leaf estimation; default TRUE; via options.args); `min.node.size` (Minimum approximate node size; default 5; via options.args); `ci.group.size` (Number of trees grouped for variance estimation; default 2; via options.args); `W` (Treatment factor with baseline defined by first level; default none; top-level `treatment` with `arms` order); `W.hat` (Treatment propensity matrix; default NULL; via options.args).

**Outputs.** `predictions`: Estimated conditional treatment effects from predict(); `variance.estimates`: Estimated prediction variances when estimate.variance=TRUE.

**Checks before reporting.** Treatment factor baseline: First factor level determines reference arm. Overlap for every arm. Report effects for every non-reference arm. The intervals cover τ(x) pointwise; claims about who gains more rest on a comparison of groups fixed before results.

**Pitfalls.** Multiple outcomes must be on the same scale.

**Sources.** https://grf-labs.github.io/grf/reference/multi_arm_causal_forest.html, https://doi.org/10.1214/18-AOS1709.

### `grf_survival`

**Use when.** Time-to-event outcomes with right censoring (time to re-employment, firm exit); the target is the effect on restricted mean time to a horizon or on survival at that horizon.

**Versus.** `grf`: Estimates restricted survival-time or survival-probability treatment contrasts under censoring. The ordinary causal forest targets outcomes observed directly. `grf_multi_arm`: Targets two treatment conditions with time-to-event censoring. The multi-arm forest targets outcomes across treatment arms.

**Estimand.** τ(x) = E[min(T(1),horizon) − min(T(0),horizon) | X=x].

**Identification.** Conditional exchangeability and overlap. Censoring independent of event times given treatment and covariates. Follow-up reaches the horizon.

**Run.** `method="grf_survival"` → `grf::causal_survival_forest`, `grf::predict.causal_survival_forest`, `grf::average_treatment_effect` (2.6.1). `status` is 1 for an observed event and 0 for censoring; `args.target` and `args.horizon` are required, with `definitions.time_unit` and `definitions.censoring`.

**Options.** Required: `definitions`, `status`, `treatment`. Optional: `aggregation`, `args`, `columns`, `confidence_level`, `quantity`, `seed`.

**Native arguments that change the result.** `num.trees` (Number of trees in fitted forest; default 2000; via options.args); `sample.weights` (Observation-level training weights; default NULL; via options.args); `clusters` (Cluster membership for forest splitting and inference; default NULL; via options.args); `equalize.cluster.weights` (Weight sampled clusters equally; default FALSE; via options.args); `honesty` (Use disjoint samples for splitting and leaf estimation; default TRUE; via options.args); `min.node.size` (Minimum approximate node size; default 5; via options.args); `ci.group.size` (Number of trees grouped for variance estimation; default 2; via options.args); `D` (Event indicator: zero censored, one observed failure; default none; top-level `status`); `target` (Restricted mean survival time or survival probability difference; default RMST; via options.args; required); `horizon` (Required horizon defining the treatment-effect estimand; default NULL; via options.args; required); `failure.times` (Selected survival-time grid; default NULL; via options.args).

**Outputs.** `predictions`: Estimated conditional treatment effects from predict(); `variance.estimates`: Estimated prediction variances when estimate.variance=TRUE.

**Checks before reporting.** The horizon lies inside the follow-up of both arms; report the share censored before it. Overlap: range of the forest's propensity estimates. The intervals cover τ(x) pointwise; claims about who gains more rest on a comparison of groups fixed before results.

**Pitfalls.** Survival splits use the unweighted criterion.

**Sources.** https://grf-labs.github.io/grf/reference/causal_survival_forest.html, https://doi.org/10.1214/18-AOS1709.

### `causal_forest`

**Use when.** A quick Python estimate of heterogeneous effects of a binary treatment with fixed settings; for clusters, weights, tuning or other targets use `grf`.

**Versus.** `grf`: DML-cross-fitted nuisance residualization with the EconML forest. The R path uses `grf::causal_forest`.

**Estimand.** E[(Y − E[Y|X,W] − ⟨θ(x),T−E[T|X,W]⟩ − β(x))(T;1) | X=x] = 0.

**Identification.** Conditional exchangeability and overlap.

**Run.** `method="causal_forest"` → `econml.dml.CausalForestDML.fit`, `.effect_inference`, `.ate_inference` (0.17.0). `trees` is at least 40 and divisible by 4, `min_leaf` at least 2, and each arm has at least 10 units. Requires `inference={"type":"forest"}`. The saved aggregate variance is an upper bound.

**Options.** Required: `min_leaf`, `seed`, `treatment`, `trees`. Optional: None.

**Native arguments that change the result.** `discrete_treatment` (Declare treatment categorical; default False; fixed by the runner at True); `cv` (First-stage cross-fitting scheme; default 2; fixed by the runner: stratified two-fold); `n_estimators` (Forest tree count; default 100; top-level `trees`); `min_samples_leaf` (Minimum examples at each leaf; default 5; top-level `min_leaf`); `honest` (Split and estimation samples separated within each tree; default True; fixed by the runner); `inference` (Enable confidence interval inference; default True; fixed by the runner); `model_t` (Treatment nuisance prediction model; default auto; fixed by the runner: random-forest classifier, 50 trees); `model_y` (Outcome nuisance prediction model; default auto; fixed by the runner: random-forest regressor, 50 trees).

**Outputs.** `effect_inference()`: Conditional treatment-effect estimates with confidence intervals; `ate_inference()`: Average treatment effect on supplied X with its standard error and interval; `stderr_mean`: Estimated standard error of population-average mean effect.

**Checks before reporting.** Overlap: the runner requires at least 10 units per arm. Assess overlap from the adopted covariates and propensities. Individual CATE intervals are pointwise.

**Sources.** https://www.pywhy.org/EconML/_autosummary/econml.dml.CausalForestDML.html, https://doi.org/10.1080/01621459.2017.1319839.

## Meta-learners and targeted estimation

### `metalearner`

**Use when.** Conditional effects of a binary treatment from a chosen learner family (S, T, X, R or DR), with the average effect from AIPW pseudo-outcomes; useful to compare CATE fits across learners.

**Versus.** `tmle`: Meta-learners produce learner-specific CATE predictions; ATE uses AIPW pseudo-outcomes. `causal_forest`: Uses selectable S/T/X/R/DR meta-learners. The causal forest solves local moments.

**Estimand.** φ_i = μ̂₁(X_i) − μ̂₀(X_i) + D_i(Y_i−μ̂₁(X_i))/ê(X_i) − (1−D_i)(Y_i−μ̂₀(X_i))/(1−ê(X_i)); ÂTE=mean_i φ_i.

**Identification.** Conditional exchangeability and overlap.

**Run.** `method="metalearner"` → `StatsPAI` `statspai.metalearners.metalearners.metalearner` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543). Inference is `official` or `cluster`; `learners` maps `outcome_model`, `propensity_model` and `cate_model`, and `fold` sets fixed fold labels.

**Options.** Required: `treatment`. Optional: `args`, `definitions`, `fold`, `learners`, `seed`, `weights`.

**Native arguments that change the result.** `learner` (Meta-learner family: S/T/X/R/DR; default dr; via options.args); `n_folds` (Cross-fitting fold count; default 5; via options.args; replaced by top-level `fold` labels); `outcome_model` (Prediction model for outcomes; default None; `learners.outcome_model`); `propensity_model` (Treatment propensity learner; default None; `learners.propensity_model`); `cate_model` (CATE prediction learner; default None; `learners.cate_model`); `weights` (Optional observation weighting; default None; top-level `weights`); `cluster` (Optional clustered inference index; default None; from `inference.cluster`).

**Outputs.** `estimate`: AIPW treatment effect point estimate; `se`: Standard error for ATE; `ci`: Confidence interval; `model_info`: Learner-specific CATE predictions and nuisance metadata.

**Checks before reporting.** Propensity clipping frequency: Warning when more than 5% of scores are clipped. Report the propensity clipping warning and its share. The reported interval is for the AIPW average effect; CATE summaries report point predictions.

**Pitfalls.** The AIPW standard error corresponds to the AIPW average effect. Learner-specific cate_mean intervals require their own inference. n_bootstrap is deprecated and ignored as of StatsPAI v1.11.4.

**Sources.** https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/metalearners/metalearners.py, https://doi.org/10.1111/ectj.12097.

### `tmle`

**Use when.** Binary treatment and the average effect (or ATT, ATC, risk ratio) with a targeted, bounded estimator; useful when outcomes are bounded or rates.

**Versus.** `metalearner`: Targets an updated outcome regression using a fluctuation submodel. The meta-learner predicts CATE.

**Estimand.** ATE = E[Q*(1,W) − Q*(0,W)].

**Identification.** TMLE is doubly robust: consistent under correct specification of either outcome nuisance Q or propensity nuisance g. Conditional exchangeability and overlap.

**Run.** `method="tmle"` → `StatsPAI` `statspai.tmle.tmle.tmle` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543). Inference is `official` or `cluster`; `learners` maps `outcome_model` and `propensity_model` to the libraries; `seed` sets `random_state`.

**Options.** Required: `treatment`. Optional: `args`, `definitions`, `fold`, `learners`, `seed`, `weights`.

**Native arguments that change the result.** `estimand` (Target quantity such as ATE/ATT/ATC or a risk measure; default ATE; via options.args); `n_folds` (Cross-fitting fold count; default 5; via options.args); `propensity_bounds` (Allowed range for estimated propensity; default (0.025, 0.975); via options.args); `outcome_library` (Outcome prediction model library; default None; `learners.outcome_model`); `propensity_library` (Propensity prediction model library; default None; `learners.propensity_model`); `se_method` (Influence-function or bootstrap standard error calculation; default influence; via options.args); `n_boot` (Bootstrap iterations when bootstrap SE selected; default 200; via options.args); `cluster` (Optional clustered inference index; default None; from `inference.cluster`).

**Outputs.** `estimate`: TMLE parameter estimate; `se`: Influence-function or bootstrap standard error; `ci`: Confidence interval; `model_info`: Nuisance models and targeting metadata.

**Checks before reporting.** Propensity clipping fraction: Warning when propensity truncation affects more than 5% of observations. Report the share of propensities truncated at the bounds; above 5% the estimate depends on the bounds. In A6 assess overlap and compare thresholds when the adopted effect is sensitive to extreme propensities; report any changed sample and target.

**Pitfalls.** Extreme estimated propensities are truncated to propensity_bounds.

**Sources.** https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/tmle/tmle.py, https://doi.org/10.1093/biomet/asn055.

## Treatment rules

### `policy_tree`

**Use when.** Choose a simple treatment rule (who gets the programme) from covariates and evaluate its gain on held-out data, with a binary treatment and known assignment probabilities.

**Versus.** `policy_learning`: PolicyTree selects an assignment rule, whereas off-policy estimators evaluate a supplied rule.

**Estimand.** 1/n ∑_i ∑_j a_j(X_i) * y_ij.

**Identification.** Consistent well-defined actions, no interference, randomized assignment with known propensities and overlap for the evaluated policy.

**Run.** `method="policy_tree"` → `econml.policy.PolicyTree.fit`, `econml.policy.DRPolicyTree.fit`, `statspai.policy_learning.ope.doubly_robust`, `ips` (econml 0.17.0; StatsPAI git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543). Requires `inference={"type":"policy"}`. The four-option form learns a depth-2 `DRPolicyTree` on the training partition and evaluates the inverse-probability-weighted gain over assigning everyone to control on the evaluation partition. Adding `options.policy` switches to `policy_learning`.

**Options.** Required: `partition`, `propensity`, `seed`, `treatment`. Optional: None.

**Native arguments that change the result.** `max_depth` (Maximum number of split levels; default None; fixed by the runner at 2); `min_samples_leaf` (Minimum leaf sample count; default 5; fixed by the runner at 20); `min_samples_split` (Minimum observations for an internal split; default 10; package default); `honest` (Use disjoint samples for splitting and reward estimation; default True; fixed by the runner at True); `min_balancedness_tol` (Balancedness tolerance of policy splits; default 0.45; package default).

**Outputs.** `predict()`: Selected treatment arm per covariate row; `predict_value()`: Predicted value of selected treatment arm; `value`: Off-policy evaluation estimate via auxiliary StatsPAI estimators.

**Checks before reporting.** Evaluate gain on the held-out evaluation partition. Report the treated share under the rule and the propensity range.

**Sources.** https://www.pywhy.org/EconML/_autosummary/econml.policy.PolicyTree.html, https://doi.org/10.3982/ECTA15732.

### `policy_learning`

**Use when.** Several arms, costs or constraints, and the question is which rule maximizes welfare (outcome or net benefit) and what its value is, with known or estimated propensities.

**Versus.** `policy_tree`: Evaluates a supplied policy on logged data. Policy-tree learning optimizes a new assignment tree.

**Estimand.** V = mean_i[∑_a π_e(a|X_i)Q(X_i,a) + w_i(R_i−Q(X_i,A_i))].

**Identification.** Consistent well-defined actions, no interference, conditional action exchangeability, known or consistently estimated propensities, and overlap for every evaluated arm.

**Run.** `method="policy_tree"` → `statspai.policy_learning.ope.doubly_robust`, `statspai.policy_learning.ope.ips` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543). Add `options.policy` (arms, baseline, `value_method` ipw or aipw, propensity, evaluation target) and `inference={"type":"policy"}`; see [multi-arm policy learning](policy.md#multi-arm-policy-learning-and-evaluation). Tree defaults: depth 2, minimum leaf 10, honest false, set in `policy.tree`.

**Options.** Required: `partition`, `policy`, `seed`, `treatment`. Optional: `weights`.

**Native arguments that change the result.** `pi_target` (Evaluation policy assigning action probabilities; default none; the learned rule on the evaluation partition); `pi_behavior` (Logged behavior action probabilities; default None; `policy.propensity` (known columns or estimated)); `q_hat` (Supplied potential reward regression; default None; fitted on the training partition); `clip` (Maximum importance weight; default 50.0; set by the runner); `n_folds` (Cross-fitting folds for reward model; default 1; set by the runner); `alpha` (Confidence interval test size; default 0.05; from `inference.confidence_level`).

**Outputs.** `value`: Estimated target-policy reward; `se`: Estimated standard error of policy value; `ci`: Policy value confidence interval; `diagnostics`: Importance-weight diagnostics.

**Checks before reporting.** Importance-weight effective sample size: Retrieve diagnostics['ess']; the default threshold applies. Fallback to uniform propensities: Review diagnostics['propensity_fallback'] after behavior-model failure. Estimated propensities require `value_method="aipw"`. A fallback to uniform propensities is a failed check.

**Pitfalls.** Behavior-model failure can cause propensity fallback to uniform 1/K with a ConvergenceWarning.

**Sources.** https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/policy_learning/ope.py, https://doi.org/10.3982/ECTA15732.

## Post-estimation quantities

### `marginaleffects`

**Use when.** Calculate quantities on the outcome scale from a fitted model (average slopes, predicted differences between scenarios, elasticities) for the decision of section 6.

**Versus.** `dml_plr`: Reports post-estimation functions of a fitted model. PLR estimates a treatment coefficient by orthogonal score.

**Estimand.** ∂E[Y|X=x]/∂x_j; average slopes aggregate these model-based derivatives over newdata.

**Identification.** A causal interpretation inherits the identification of the fitted model.

**Run.** `method="marginaleffects"` → `marginaleffects::slopes`, `avg_slopes`, `predictions`, `avg_predictions`, `comparisons`, `avg_comparisons` (1.0.0.10005). `data` is the saved fit; `function` names the call; `evaluation_data` and `evaluation_id` supply the grid.

**Options.** Required: `function`. Optional: `args`, `columns`, `definitions`, `evaluation_data`, `evaluation_id`, `seed`.

**Native arguments that change the result.** `newdata` (Predictor grid or observations at which to evaluate fitted effects; default NULL; top-level `evaluation_data`); `variables` (Focal regressors for slopes and contrasts; default NULL; via options.args); `type` (Model-specific response scale to predict; default NULL; via options.args); `slope` (Derivative or elasticity functional for slopes; default dydx; via options.args); `by` (Grouping or aggregation for slopes; default FALSE (slopes); TRUE (avg_slopes); via options.args); `vcov` (Coefficient covariance matrix or covariance estimator; default TRUE; via options.args); `wts` (Weighting for aggregation; default FALSE; via options.args); `conf_level` (Confidence level; default 0.95; via options.args).

**Outputs.** `estimate`: Model-based prediction, contrast, or slope estimate; `std.error`: Delta-method standard error when requested; `conf.low`: Lower confidence limit; `conf.high`: Upper confidence limit.

**Checks before reporting.** State the evaluation grid and the scale (`type`). For nonlinear models, identify the returned target as sample-average effects or effects at the mean covariates.

**Pitfalls.** Slopes for categorical or binary variables automatically use prediction comparisons. With newdata=NULL, the routine retrieves model data from its environment. Supply newdata explicitly when that environment's data have changed.

**Sources.** https://marginaleffects.com/man/r/slopes.html.
