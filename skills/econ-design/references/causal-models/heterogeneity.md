## Official DoubleML fits

Use these bindings for the adopted DoubleML score and the [DoubleML analysis sequence](ml-heterogeneity.md#doubleml-analysis-sequence). Generalized random forests below estimate conditional effects; A6 evaluates heterogeneity claims with direct contrasts or calibration tests.

### A4. Target, orthogonal score and learner specification

- Select `design="orthogonal_score"` and its native `score`; `implementation="doubleml"` also connects sample-selection and quantile-effect targets.
- Retain the chosen population contrast before selecting learners.
- These models share the causal run schema and official fitting owner.
- Neyman orthogonality reduces first-order nuisance-estimation bias; cross-fitting controls own-observation overfitting. When estimating nuisance functions from data, ordinary IPW, outcome regression alone and PLR residualizing Y alone generally use nonorthogonal plug-in scores. Ahrens et al. (2026), [pp. 11–12, 43–44](https://arxiv.org/abs/2504.08324), p. 44: “the IPW score is not Neyman orthogonal.” Use the orthogonal scores below with flexible nuisance estimation.
- For unweighted ATE, set e(X)=P(D=1|X), g_d(X)=E[Y|D=d,X]; the AIPW moment is E[g_1(X)−g_0(X)+D(Y−g_1(X))/e(X)−(1−D)(Y−g_0(X))/(1−e(X))−θ]=0 (Ahrens et al., p. 12, Eq. 12). The `ATTE` score averages over the treated population and follows its own native weighting.
- Average structural derivatives and fixed-effect partially linear slopes based on within-unit differences use the separate research-specific scores in Ahrens et al. (pp. 19, 50–51); the registered PLR and DiD bindings below target their stated coefficients and ATT.

| Method | Official score and target | Required nuisance learners |
| --- | --- | --- |
| `dml_plr` | `partialling out`: E[(D−m(X)){Y−l(X)−θ(D−m(X))}]=0; `IV-type`: E[(D−m(X)){Y−Dθ−g(X)}]=0. E[Dζ]=E[ζ|X]=0 and E[Var(D|X)]>0 identify the statistical slope. The causal constant-slope model adds conditional exogeneity. For binary treatment with heterogeneous effects, residual-treatment weighting defines the target; the causal constant-effect model yields a population ATE. | `ml_l`: E[Y given X], `ml_m`: E[D given X]; `IV-type` also requires `ml_g`: E[Y−Dθ given X]. `ml_m` accepts a classifier for binary D. |
| `dml_did` | `observational`: two-period ATT under no anticipation, conditional parallel trends and treatment-group overlap. `experimental` adds independence of treatment and pretreatment covariates. | `ml_g`: E[Y_post−Y_pre given D=0,X] for the observational score. The official fit also learns E[Y_post−Y_pre given D=1,X], used by the experimental score. `observational` also requires classifier `ml_m`: P(D=1 given X). |
| `dml_irm` | `ATE`: E[Y(1)−Y(0)]; `ATTE`: E[Y(1)−Y(0) given D=1]. Conditional exchangeability and strong overlap across the population identify ATE; ATTE requires eligible controls over the treated support. | `ml_g`: E[Y given D,X]; classifier `ml_m`: P(D=1 given X). |
| `dml_pliv` | `partialling out` uses residualized Y, D and Z. With one Z its moment is E[(Z−m(X)){Y−l(X)−θ(D−r(X))}]=0. `IV-type` uses E[(Z−m(X)){Y−Dθ−g(X)}]=0 and one instrument. E[Zζ]=E[ζ|X]=0 and full column rank of E[Cov(Z,D|X)] identify the partially linear IV coefficient. A flexible generated instrument requires the stronger E[ζ|Z,X]=0. | Regressors `ml_l`: E[Y given X], `ml_m`: E[Z given X], `ml_r`: E[D given X]; `IV-type` also requires `ml_g`: E[Y−Dθ given X]. |
| `dml_iivm` | `LATE`: the complier effect under conditional instrument independence, exclusion, monotonicity, instrument overlap and a nonzero first stage. | `ml_g`: E[Y given Z,X]; classifiers `ml_m`: P(Z=1 given X), `ml_r`: P(D=1 given Z,X). |
| `dml_ssm` | `missing-at-random` or `nonignorable`: E[Y(1)−Y(0)] in the retained selection population. Both scores require treatment exchangeability and treatment/selection overlap. MAR adds outcome-selection exchangeability given D,X. Nonignorable selection uses an excluded selection instrument, scalar threshold/rank conditions and conditional effect homogeneity. | `ml_g` learns outcomes among S=1 by treatment; classifier `ml_m` learns treatment propensity; classifier `ml_pi` learns selection propensity. Nonignorable fitting augments X with the estimated selection propensity and requires a regression `ml_g`. |
| `dml_qte` | `PQ`: Q_Y(1)(τ)−Q_Y(0)(τ) under conditional treatment exchangeability and overlap. `LPQ`: the corresponding marginal quantile contrast among compliers under binary-IV independence, exclusion, monotonicity, overlap and positive complier probability. `CVaR`: C_τ(1)−C_τ(0), the contrast in upper-tail means. | `ml_g` and `ml_m` are classifiers for PQ/LPQ; CVaR uses regression `ml_g` and classifier `ml_m`. Native paired potential-outcome models share the outer folds, and native framework subtraction forms their effect and joint inference. |
| `dml_pq` | `PQ`: the marginal potential-outcome quantile Q_Y(d)(τ) at the declared binary treatment level d, under conditional exchangeability, overlap and the native density regularity conditions. | Classifier `ml_g` estimates the conditional outcome CDF at the first-stage quantile; classifier `ml_m` estimates treatment propensity. The native derivative uses its weighted Gaussian KDE with Silverman bandwidth. |
| `dml_cvar` | `CVaR`: C_τ(d)=q_τ(d)+E[(Y(d)−q_τ(d))_+]/(1−τ), the upper-tail potential-outcome mean. | Regression `ml_g` learns the threshold-transformed outcome; classifier `ml_m` learns treatment propensity. Native first-stage potential-quantile estimation supplies the threshold. |
| `dml_apo` | `APO`: E[Y(d)] at one observed numeric treatment level d in a binary or multivalued treatment, under conditional exchangeability and overlap for that level. | `ml_g` learns conditional outcomes at d and its complement; classifier `ml_m` learns P(D=d given X). Binary outcomes also permit a classifier `ml_g`. |
- `regressors` names covariates.
- PLIV uses one endogenous treatment and excluded instruments; IIVM uses one endogenous binary treatment and binary instrument.
- Other models use `options.treatment`, with empty `endogenous`; use instruments for nonignorable SSM and LPQ.
- Binary variables contain 0/1 and column roles are distinct.
- DID takes one row per unit for two periods of the same units, post outcome and `options.outcome_pre`; it supplies their difference to `DoubleMLDIDData` using pretreatment covariates. See the [DML DiD card](ml-heterogeneity.md#dml_did) for the group-time ATT design and its separate staggered fitting route.

- Common options are `score`, `n_folds>=2`, nonnegative integer `seed` and official-name `learners`.
- Each learner supplies `type` and optional native constructor `params`: `linear`, `ridge`, `lasso`, `logistic`, `random_forest_regressor`, `random_forest_classifier`, `hist_gradient_boosting_regressor`, or `hist_gradient_boosting_classifier`.
- IRM/IIVM permit classifier `ml_g` for binary outcomes; the runner retains effective settings, supplies omitted stochastic seeds and one worker, and the official class validates regression/classification interfaces.
- For each nuisance, choose a prediction loss and a set of candidate learners with simple parametric benchmarks. Ahrens et al. (p. 39): “Appropriate tools for evaluating these choices include cross-fitted performance metrics such as R2, the CVC test, and model averaging approaches.” Cross-validation comparison (CVC) compares predictive risk; stacking combines predictions using nonnegative weights summing to one in the guide's example (pp. 38–39). The current runner accepts one declared learner per nuisance; CVC, stacking and adaptive tuning require a supported research-specific fitting procedure. Fit adaptive tuning and learned transformations within the training fold; evaluate on the held-out fold. Fixed native `params` pass constructor arguments.

- SSM adds binary `selection`.
- MAR uses the treatment and covariates for selection; nonignorable selection requires excluded selection instruments, relevance, outcome exclusion/conditional independence, scalar-threshold selection S=1{V≤ξ(D,X,Z)}, V independent of D,Z given X, treatment overlap conditional on X/selection propensity and conditional effect homogeneity.
- Consult the [official SSM model](https://docs.doubleml.org/stable/guide/models.html#sample-selection-models-ssm) for that adopted model.
- Keep S=0 rows with missing Y; substitute Y=0 in the estimator frame and preserve the source values, since the score multiplies their outcome residual by S. Save selection/observed/unselected IDs.
- Native `ml_pi` stays untrimmed; nonignorable `ml_g` is a regressor, while MAR permits a classifier for binary Y. Heckman retains its separate joint-Gaussian coefficient target.

- QTE takes strictly increasing `quantiles` in (0,1); LPQ adds one binary instrument.
- PQ/CVaR take a scalar `quantile` and binary `treatment_level`.
- APO's finite observed numeric treatment level needs another level and at least five selected-level observations.
- Retain each potential-quantile, upper-tail or potential-mean coordinate; other distributional/DID routes preserve their own targets.

- Choose 5 or 10 folds as practical candidates and multiple repetitions for main DML estimates (e.g. 5; Ahrens et al., pp. 31–32, 37, 40). Native `n_folds=5` and `n_rep=1` remain the defaults; the runner requires an explicit `n_folds>=2`.
- Official folds split independent units: DID/IRM/APO/quantile models stratify by D, IIVM by D+2Z, SSM by D+2S; clustering splits labels. Fixed-T panel units retain their complete time histories (Ahrens et al., p. 21). Use the registered one- or two-way cluster split where supported; other dependence structures require a research-specific partition and score.
- `inference.type="official"` uses independent observations; `cluster` registers one `cluster` or two `clusters` columns.
- QTE/PQ/CVaR and nonignorable SSM require independent rows because native first-stage splits operate within training samples.
- MAR SSM/APO support clustering.
- `n_folds` is per cluster dimension.

- Adopted `sample_splitting` supplies repetitions of fold objects with string `train_ids`/`test_ids`; cluster folds also bind `train_clusters`/`test_clusters`.
- Their row sets equal the intersection of partitioned cluster dimensions.
- Official `set_sample_splitting` validates them.
- Preserve nested half-sample seed 42, strata, propensity folds and actual observation IDs in the result.

- IRM/IIVM/SSM/quantile/APO families expose `ps_processor_config`, `trimming_rule`, `trimming_threshold` and `normalize_ipw`; IIVM preserves `subgroups={"always_takers":true,"never_takers":true}` or the adopted one-sided restriction.
- IRM ATE and APO accept a weight column or native input-order vector/dictionary.
- A dictionary supplies `weights` by input row and `weights_bar` by input row/repetition; a dictionary containing just `weights` becomes the native vector.
- Take the original weights for the recorded sample.
- Native `psi_a=-weights/mean(weights)` and outcome/correction weights define the adopted target; propensity normalization is separate.
- The SSM, quantile/tail, PLR and DID bindings require their unweighted interfaces.
- PLR retains residual-treatment weighting; DID retains native ATT normalization (`in_sample_normalization=true`) and clipping (`clipping_threshold=.01`, strictly between 0 and .5).

On pinned 0.11.4, IIVM and SSM reject `normalize_ipw=true` pending their official corrections: [IIVM e31e61e](https://github.com/DoubleML/doubleml-for-py/commit/e31e61efe8864c160c04488d91f1306e1e25c129), [SSM 7d2225b](https://github.com/DoubleML/doubleml-for-py/commit/7d2225b6756f4329ce7fe47a3002f48eb3b30dff). Use the registered unnormalized IIVM and SSM setting on that pin.

### A5. Fit, save and adopt estimates

- Run the specified learners and folds. Compare the out-of-fold loss for each nuisance on its relevant prediction sample; select learners by the A4 criterion, independently of the sign or `p_value` of the target estimate. Save candidate fits and adoption decisions, then place the main exhibits.
- Saved results record model/score/target, sample, treatment/quantile coordinates, selection/exclusion, weight equation and splitting role in `orthogonal_score`.
- They retain IDs, folds/clusters, score components, out-of-fold predictions, effective learners, repeated estimates (`diagnostics.all_coef`, `diagnostics.all_se`), normalization/clipping/subgroups and actual package/API versions.
- Retain the native aggregate and returned inference for the adopted fit. DoubleML 0.11.4 `_aggregate_coefs_and_ses` uses θ_med = median(θ_s) and se_native = (median(θ_s + 1.96 se_s) − θ_med)/1.96; see [the pinned aggregation code](https://github.com/DoubleML/doubleml-for-py/blob/0.11.4/doubleml/utils/_estimation.py).
- `statistics` and `display.rows` report every requested quantile; `definitions` supplies adopted display interpretation. Reuse those results through the existing gallery.

### A6. Minimal robustness

- Inference comes from the A5 fit. With the primary exhibits placed, read the adopted native score variance and confidence interval using the design's independent sampling units. Under strong identification, regularity and sufficient nuisance convergence, Ahrens et al. (p. 22, Eq. 19) use the independent-unit sandwich covariance `J^-1 mean(score score') J^-T / n`; clustered or panel units require the appropriate cluster score covariance. Match the choice to the recorded dependence and supported native interface.
- For the cross-fitted AIPW mean-effect score, sufficient regularity comprises overlap, finite variance and L2 errors of outcome and propensity estimates whose product is o_p(n^(-1/2)) for n independent sampling units. Match any TMLE influence-function inference to its corresponding remainder and nuisance-fit conditions.
- For repeated splitting, Ahrens et al. (p. 32) “suggest median aggregation as a simple and practical strategy for summarizing results.” Eq. (23) defines θ_med = median(θ_s), se_guide = sqrt(median(se_s² + (θ_s − θ_med)²)), elementwise for vector parameters. This guide summary accounts for sampling and split variability; keep it separately labelled from the native 0.11.4 aggregate saved in A5. Examine split variability and candidate learner sensitivity when they affect the main claim; predictive accuracy evaluates the nuisance predictions, whereas identification and rates follow from the model and design. See [DoubleML analysis sequence](ml-heterogeneity.md#doubleml-analysis-sequence) for overlap, weak identification and revision of claims.
- Use official repeated-split estimates and inference; `confidence_level` defaults to .95.
- `joint=true` requires `bootstrap={"method":"normal","n_rep_boot":500}` (also `Bayes`/`wild`); retain returned native `t_statistic` values and official `coef`, `se`, `pval`, `confint(level=...)`. These statistics go to the exhibits and the saved result, while the text states estimates and magnitudes.
- Version 0.11.4's bootstrap supports independent observations; clustered estimates use native analytical score variance.
- QTE uses paired potential-outcome models and the native joint framework.
- Unexported cross-quantile covariance is JSON `null`, while joint intervals use the actual native bootstrap.

The causal requirements pin supplies the [official 0.11.4 implementation](https://github.com/DoubleML/doubleml-for-py/tree/0.11.4/doubleml). Its constructor, propensity processing, native scores and framework remain the API authority.

## DiD heterogeneity by pretreatment partition

- Define policy-relevant partitions of pretreatment characteristics. For each partition, target the ATT among its treated units under no anticipation, conditional parallel trends and overlap with its eligible comparison units. The DiD target uses parallel trends in untreated outcome changes; the CATE in the forest cards uses conditional exchangeability in potential outcomes. ([Baker et al. (2026), Sections 4.5 and 6](https://doi.org/10.1257/jel.20251650))
- Estimate each partition ATT within its partition using the two-period difference in mean outcome changes for saturated discrete covariates or the adopted regression-adjustment, IPW or DR DiD estimator. Assess overlap and treated and comparison sample sizes within each partition. Aggregate the partition ATTs using their shares of the target-weighted treated population; use the adopted inference framework for the aggregate and partition contrasts, accounting for dependence among partition estimates and variation in estimated treated shares. ([Baker et al. (2026), Section 4.5](https://doi.org/10.1257/jel.20251650))

## GRF heterogeneous treatment effects

- `research_design.py select` associates `design="heterogeneous_effect"` with the adopted target.
- `cate`, `conditional_iv_effect` and `multi_arm_cate` select conditional output; `ate`, `att`, `aclate` and `multi_arm_ate` select their population aggregate.
- `survival_effect` also associates `target.quantity` to `conditional` or `average`.
- The proposal records target-implied option changes before adoption.

- The existing official R path calls the pinned GRF 2.6.1 functions directly.
- `inference={"type":"official"}` and `regressors` bind the pretreatment effect covariates.
- `options.args` supplies native options, and `options.columns` binds vectors or ordered matrices to analysis columns.
- `quantity="average"` is the default: the main rows contain the native population aggregate and its standard error, with out-of-bag conditional predictions saved separately.
- `quantity="conditional"` makes the out-of-bag conditional predictions, native pointwise variances and normal intervals the main rows . Use the average-effect setting to calculate the average effect.
- A CATE prediction estimates a conditional mean of potential-outcome differences. To establish heterogeneity, use a calibrated out-of-fold contrast or a preselected subgroup comparison with its joint inference; evaluate data-selected groups on independent data.
- The existing `grf` default and the separate EconML `causal_forest` path retain their targets.

| Method | Required role bindings | Conditional target and aggregate |
| --- | --- | --- |
| `grf` | `treatment` | `causal_forest`: binary treatment identifies `E[Y(1)-Y(0) | X=x]` under conditional exchangeability and overlap. Continuous treatment estimates `Cov[Y,W | X=x]/Var[W | X=x]`. Native `aggregation.target.sample` selects `all`, `treated`, `control` or `overlap` where supported; `aggregation.method` selects `AIPW` or `TMLE` under the native sample/cluster restrictions. |
| `grf_instrumental` | `treatment`, `instrument`, `definitions.iv_estimand` | `instrumental_forest`: `tau(x)=Cov[Y,Z | X=x]/Cov[W,Z | X=x]`. `iv_estimand="conditional_late"` requires binary 0/1 treatment and instrument plus a nonempty `definitions.compliance_population`; relevance, exclusion, conditional instrument exogeneity and monotonicity identify this conditional complier effect. `"conditional_iv_ratio"` retains the ratio target and its adopted structural interpretation. |
| `grf_multi_arm` | `treatment`, `arms` | `multi_arm_causal_forest`: `E[Y(a)-Y(reference) | X=x]` for every nonreference arm under conditional exchangeability and arm overlap. `arms` contains distinct strings in adopted order; its first element is the reference factor level. Every arm occurs in the fitted sample. The common run has one outcome, matching native pointwise variance support. |
| `grf_survival` | `treatment`, `status`, `definitions.time_unit`, `definitions.censoring`, `args.target`, `args.horizon` | `causal_survival_forest`: `target="RMST"` estimates the effect on `min(T,horizon)`; `"survival.probability"` estimates the survival-probability difference at that horizon. `status` is 1 for an observed event and 0 for right censoring. The positive finite horizon has `time_unit`. Conditional treatment exchangeability, overlap, independent right censoring given treatment and covariates, and follow-up support identify the target. Continuous treatment uses the corresponding conditional covariance-to-variance slope. |
- The three additional forests aggregate through `average_treatment_effect(method="AIPW", target.sample="all")`.
- Instrumental aggregation requires a binary 0/1 instrument in the native `get_scores` implementation.
- Its complier aggregate is ACLATE, `E_X[tau(X)]`, using the declared covariate population and observation weights.
- A pooled compliance-share-weighted LATE has a different population weighting.
- Numeric instruments are supported for `quantity="conditional"`.
- Native `compliance.score`, `debiasing.weights` and `num.trees.for.weights` remain available through `aggregation`.
- The result labels the target as a conditional IV ratio or conditional complier LATE according to the adopted identification conditions.
- These R role bindings use empty top-level `endogenous` and `instruments` lists; the treatment and instrument columns are explicit options.

- Multi-arm `columns.W.hat` names one propensity column per arm in `arms` order; the runner assigns those native matrix labels and checks positive probabilities summing to one.
- Native estimates retain their contrast labels.
- `predict.multi_arm_causal_forest` supplies a pointwise variance per contrast and `average_treatment_effect` supplies each contrast's standard error.
- The saved joint covariance is unavailable for multiple contrasts because those native outputs contain marginal variances.
- A single contrast retains its scalar covariance.
- The survival result preserves event coding, horizon, native target, supplied failure-time grid and the adopted censoring definition.
- Binary survival-probability contrasts use probability-difference units; RMST and continuous-treatment slopes retain the adopted coefficient unit.

- All four forests forward native honesty, nuisance predictions, tree settings, sample weights and clusters.
- Cluster columns are loaded as text and then factored, preserving their original labels.
- `equalize.cluster.weights=TRUE` gives every cluster equal weight and requires absent `sample.weights`; the default gives observations equal weight, or uses the supplied sample weights.
- Native `observation_weights` normalizes the resulting weights.
- `aggregation.subset` identifies a prespecified covariate-defined population; its IDs and target IDs are retained.
- The treated/control/overlap aggregate applies its own native score weights after this observation weighting.
- A conditional prediction, ATE, ATT, ACLATE and independently evaluated policy value keep their own definitions.

- `result.heterogeneity` and `display.metadata.heterogeneity` save the conditional target, chosen output quantity, treatment type and contrasts, reference arm, IV/compliance population or survival target, aggregation, population, units, observation weights and identifying conditions.
- `diagnostics.cate` retains the original `grf` prediction owner; the added methods use `diagnostics.conditional_effects`.
- Predictions and weights reference `sample.included_ids`.
- Native forest options, aggregate subset IDs, cluster count, function signatures, package version and serialized forest accompany the results.
- The official R program lives in `research_causal.R`; Python loads it at execution, prefixes the existing shared-table reader and records the executed companion and reader-prelude hashes.

Versioned sources: GRF 2.6.1 [`causal_forest`](https://github.com/grf-labs/grf/blob/5bee99b51471f76cb2d63acbc8a9b0ffec408ba0/r-package/grf/R/causal_forest.R), [`instrumental_forest`](https://github.com/grf-labs/grf/blob/5bee99b51471f76cb2d63acbc8a9b0ffec408ba0/r-package/grf/R/instrumental_forest.R), [`multi_arm_causal_forest`](https://github.com/grf-labs/grf/blob/5bee99b51471f76cb2d63acbc8a9b0ffec408ba0/r-package/grf/R/multi_arm_causal_forest.R), [`causal_survival_forest`](https://github.com/grf-labs/grf/blob/5bee99b51471f76cb2d63acbc8a9b0ffec408ba0/r-package/grf/R/causal_survival_forest.R), [`average_treatment_effect`](https://github.com/grf-labs/grf/blob/5bee99b51471f76cb2d63acbc8a9b0ffec408ba0/r-package/grf/R/average_treatment_effect.R), [`get_scores`](https://github.com/grf-labs/grf/blob/5bee99b51471f76cb2d63acbc8a9b0ffec408ba0/r-package/grf/R/get_scores.R) and [observation weights](https://github.com/grf-labs/grf/blob/5bee99b51471f76cb2d63acbc8a9b0ffec408ba0/r-package/grf/R/input_utilities.R).
