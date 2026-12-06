# Regression discontinuity, instrumental variables, experiments and inference

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/causal-models/rd-iv-experiments.md SECTION` (its number or title).

- Analysis sequence
- Which method
- Regression discontinuity
  - `rdd_sharp`
  - `rdd_fuzzy`
  - `rdd_localrand`
  - `rdrobust_r`
  - `rddensity`
  - `rdpower`
  - Further RD designs and estimation methods
- Instrumental variables
  - Instrument strength and point estimation
  - Assignment leniency
  - `iv_gmm`
  - `iv_ar`
  - `iv_ar_robust`
- Experiments
  - `rct`
  - `rct_design`
- Shift-share designs
  - `shift_share`
  - `shift_share_inference`
- Inference: clusters, space and multiple outcomes
  - `wild_cluster_bootstrap`
  - `club_sandwich`
  - `spatial_conley`
  - `romano_wolf`
  - `holm`
<!-- END GENERATED CONTENTS -->

Method cards for the regression-discontinuity, instrumental-variable, experimental, shift-share and inference methods run by `python3 skills/econ-data/scripts/research_causal.py run SPEC.json --output RESULT.json`. The shared specification fields are in [specification and result](contract.md#specification-and-result); R methods take `inference={"type":"official"}` and supply native arguments through `options.args`. Methods that adjust a saved result take its JSON in `data`. Each card gives when to use the method, its comparison with related methods, the estimand, the identifying conditions, the runner call and options (checked against the code), the native arguments that change the result, the results, the checks before reporting, documented pitfalls and sources.

## Analysis sequence

- **A1.** Define the research question, competing hypotheses, population, assignment, treatment receipt and outcome. Define the assignment effect (ITT) and receipt effect as separate targets.
- Specify treatment versions and interference restrictions for individual potential outcomes. When other units' assignments affect outcomes, define exposures and the direct, spillover and policy-saturation effects.
- **A2.** Describe the variation on which the comparison rests: scores and their support, assignment and receipt rates, outcome means, counts by assignment unit, instruments and exposure. Save the descriptive comparisons separately from formal tests.
- **A3.** Reconsider the question, hypotheses and comparison in view of those facts.
- **A4.** Select the estimand, identifying conditions, population, sample, controls, candidate estimators and conditions for adoption. For RD, record the score, cutoff, treatment side, effective date and outcome unit. For IV, record the population and the variation the instrument induces. For an experiment, record the assignment mechanism and sampling units.
- **A5.** Run the candidates and save their estimates, samples and adopted exhibits. Take the inference from the package output under the option chosen in A4.
- **A6.** Choose the minimal identification checks, robustness and sensitivity comparisons for the adopted results. Record the question, comparison, result and interpretation. When evidence changes the identifying comparison, target or point estimator, return to A3–A5 and retain the original results.

## Which method

| Source of variation and target | Method |
| --- | --- |
| Deterministic treatment at a score threshold, continuity and support at the cutoff | `rdd_sharp`; `rdrobust_r` for covariates, clusters, mass points, kinks or plots |
| A threshold changes assignment or receipt; effect of assignment (ITT) | `rdd_sharp` on outcome and receipt separately |
| A threshold changes treatment probability; complier effect at the cutoff under exclusion, monotonicity and a nonzero first stage | `rdd_fuzzy`; `rdrobust_r` with `fuzzy` |
| Finite window with a defensible local randomization mechanism; window average effect | `rdd_localrand` for complete randomization with fixed arm counts |
| Discrete score with fixed support | Window effect under local randomization, or local-polynomial cutoff effect under additional extrapolation conditions; `masspoints="adjust"` addresses estimation |
| Multiple cutoffs or assignment boundaries | Cutoff-specific or boundary-specific comparisons; centered pooled scores with a defined pooled target |
| Power at a decision-relevant effect before fielding | `rdpower` |
| Linear structural coefficient or constant effect with valid moments | Single IV: 2SLS with AR; overidentified single-endogenous IV: LIML or CUE under the [strength and estimator criteria](#instrument-strength-and-point-estimation) |
| Binary instrument and treatment; LATE with conditional independence, exclusion, relevance, monotonicity and overlap | Standardized within-stratum differences or [`dml_iivm`](ml-heterogeneity.md#dml_iivm); `dml_pliv` targets a partially linear coefficient |
| Assignment to decision makers with different treatment propensities | Assignment leniency designs below; UJIVE, FEJIV or cluster jackknife candidates with verified official implementations |
| Two-arm individual complete randomization, mean assignment effect | `rct_design` with `difference_in_means` (Imbens 2020, p. 1151) |
| Blocked, clustered, multiarm or factorial experiment | `rct_design` |
| Shift-share exposure (common shifts × unit shares) | `shift_share` for point estimation; define the identification basis (shocks or shares) |

**Inference (A4–A5).** For a single IV and one endogenous regressor, use the Anderson–Rubin (AR) set at any first-stage strength: `iv_ar` under homoskedastic independent errors or `iv_ar_robust` for its supported dependence structures. Use assumption-specific methods for overidentification, multiple endogenous regressors, estimated leniency, many instruments and heterogeneous effects. For RD, use `rddensity` when a density diagnostic addresses the manipulation hypothesis; choose counts appropriate to the declared mechanism for a finite window. For shift-share, use `shift_share_inference` on its supported inputs. For applicable one-way clustered linear OLS, compare CV1, CV3 and null-imposed `wild_cluster_bootstrap`; add `club_sandwich` (CR2) when reliability or coefficient-specific precision warrants it. Choose clustering from the assignment, sampling process and score dependence: cluster assignment sets a lower bound when it generates dependence, and shared shocks can require a coarser unit. Known random assignment supports design-based inference. Use `spatial_conley` for applicable distance-dependent errors and `romano_wolf` or `holm` for the relevant outcome family. Select the checks that address the adopted comparison in A6. See [inference](inference.md).

## Regression discontinuity

**Descriptive comparisons (A2).** Describe the score and its distribution on either side of the cutoff: observations, distinct score values, nearest attainable values, assignment and receipt rates, outcomes and predetermined covariates. Plot the means at the midpoints of disjoint bins on each side; start with evenly spaced mimicking-variance (MV) bins, ordinary y-axis scaling and a vertical cutoff line. Use quantile-spaced (QS) bins where sparse observations warrant equal-count bins; draw the initial scatter without fitted curves and save the bin rule and plot range separately from the estimation bandwidth (Korting et al. 2023, pp. 1987–1989, 1999–2002, 2013–2014). Compare MV and IMSE bins and show fitted curves in separate figures using the same observations (Korting et al. 2023, pp. 2000–2002, 2013).

**Design (A4).** The institutional rule and cutoff specify assignment; identification also requires a credible comparison of potential outcomes. Record coincident policy, selection and measurement rules, manipulation and appeals procedures, and support on both sides. For a threshold every unit eventually crosses, define anticipation, delay and the effect horizon before treating nearby observations as comparable. Describe whether treatment lies above or below the cutoff; the runner's right-side assignment uses score >= cutoff, so record any sign reversal. For a discontinuity or kink at a cutoff to be estimated, estimate its location by a threshold estimator before defining the cutoff comparison (Cattaneo and Titiunik 2022, p. 832). Select continuity at the cutoff or local randomization within a window according to the assumptions and target.

For fixed discrete support, point identification of the continuity-based cutoff effect rests on an extrapolation restriction on the conditional means between observed scores and the cutoff. Increasing the number of observations at the same score values reduces variance while leaving that gap in support unchanged. When enough distinct values span either side, a local polynomial with an explicit extrapolation assumption is a candidate. Aggregating to score means can clarify the support; record the weights: equal score weights target score means and observation weights target units. A window consisting of the nearest mass point on each side can identify a window average under a credible assignment mechanism. The existing local-randomization runner requires a symmetric window and right-side assignment. Inspect the frequency of each distinct score for rounding and heaping, and record the number of mass points as well as the number of observations on each side (Cattaneo and Titiunik 2022, p. 841–842).

With several cutoffs, define cutoff-specific effects, then a centered pooled effect with its weights and support for a pooled target. Bound separate windows so that adjacent cutoffs are outside the comparison; in cumulative designs, identify eligibility at each threshold. In a multidimensional score or geographic boundary, define point-specific and pooled boundary effects, record the original scores, location and signed distance, and examine sorting and other treatments at the boundary. Extrapolation beyond a cutoff rests on restrictions on the untreated outcome functions across groups (for example, a constant difference at noncumulative cutoffs). Single-cutoff runners can use a centered score with a declared pooled target; `rdmulti` is an external implementation candidate. For extrapolating sharp RD effects, use a pre-intervention outcome with parametric imputation, derivatives of the cutoff effect for local extrapolation, conditional ignorability given pretreatment covariates under local randomization, or multiple measures of an underlying latent score factor (Cattaneo and Titiunik 2022, p. 831). For fuzzy RD, extrapolate under independence of potential outcomes and compliance types; for multiple cutoffs, use ignorable cutoff assignment, cutoff-group heterogeneity invariant to the score, or homogeneous cutoff-specific treatment effects. For geographic RD, specify the restrictions on the variation in potential outcomes along the boundary (Cattaneo and Titiunik 2022, p. 831).

**Estimation (A5).** Use local linear point estimation with a triangular kernel and an MSE bandwidth as the default. Choose the order p from 0, 1, 2 and 3 by minimizing asymptotic MSE when polynomial selection is warranted. Triangular weighting with the MSE-optimal bandwidth has an MSE optimality property; a uniform kernel has an asymptotic variance and Wald interval-length optimality property (Cattaneo and Titiunik 2022, p. 833–834). Cattaneo, Idrobo and Titiunik (2020, PDF pp. 46–47, 50–55, 75) supersede the earlier rectangular-kernel and cross-validation recommendations in Imbens and Lemieux (2008, PDF pp. 18, 21). Save the MSE conventional point estimate, bias-corrected center, robust SE, `p_value` and confidence interval as separate quantities, along with h, b and effective counts on both sides. The Python runner stores the conventional coefficient in `diagnostics.conventional_estimate` and the Robust center as `treatment_effect`. Keep the latter name and meaning. Retrieve the conventional coefficient from the official R fit whenever the saved result contains the Robust row alone. These statistics go to the exhibits and the saved result, while the text states estimates and magnitudes.

**Checks before reporting (A5).** Select the robust bias-corrected (RBC) interval for the adopted point estimate using the MSE bandwidth or a coverage-error-optimal (CER) bandwidth. For bandwidth selection aimed at inference, also consider the bandwidth that optimizes the trade-off between coverage error and interval length (Cattaneo and Titiunik 2022, p. 834). A separate R run with `options.args.bwselect="cerrd"` can supply CER inference; keep the MSE point estimate and the RBC center, robust SE and interval from the chosen inference run separately. Reporting the interval as symmetric about the conventional coefficient changes its meaning. Select dependence units from sampling, shocks and assignment; repeated score values describe the support, while sampling and shocks establish dependence. When clustering changes the optimal bandwidth or point estimate, return to A4–A5.

For the adopted RD comparison, choose the density, predetermined-covariate, placebo-cutoff, bandwidth or donut comparisons that address the economic mechanism and competing explanations. At a placebo cutoff use windows entirely on one side of the true cutoff. Interpret a density or covariate jump using its magnitude, precision, multiple comparisons and the institutional mechanism for sorting or selection; nonrejection is compatible with both continuity and low power. For density, first-stage and covariate comparisons retain the assignment sides. For direct evidence of covariate similarity, test a null of differences in covariate distributions against equivalence; use local polynomial distributional comparisons or asymptotic permutation tests when equality of entire distributions is the object (Cattaneo and Titiunik 2022, p. 843). When evidence of manipulation or inconsistent measurement concerns the cutoff neighborhood, consider a donut exclusion, recording the radius, diminished support, additional extrapolation, reselected bandwidth and target. A band of credible bandwidths near the adopted MSE bandwidth can reveal changes in economic magnitude and precision. Judge changes in economic magnitude and precision relative to the substantive conclusion. When the evidence undermines the adopted comparison, revise A3–A5.


For an RD conditional-mean function in a Taylor class with a specified bound on its second derivative, use the Armstrong–Kolesár local-linear interval with the worst-case bias allowance and the corresponding folded-normal critical value (Korting et al. 2023, p. 2008).

When comparing visual and econometric inference, tabulate the joint classification frequencies on the same draws at each imposed discontinuity, and the frequency with which both methods report a jump (Korting et al. 2023, pp. 2009–2012).

Methodological sources: Cattaneo, Idrobo and Titiunik (2020, *Foundations*, PDF pp. 23–44, 43–89, 91–110; 2024, *Extensions*, PDF pp. 13–41, 46–63, 68–81, 84–111); Imbens and Lemieux (2008, PDF pp. 18–25, 28–29); Lee and Lemieux (2010, PDF pp. 53–57, 65–67).

### `rdd_sharp`

**Use when.** Treatment switches on for everyone at a known score threshold; continuity and support identify an effect at the cutoff. Use `rdrobust_r` for required covariates, clustered observations, mass points or a kink; use `rdd_localrand` for a defensible finite-window assignment mechanism and window effect. For partial receipt, running sharp RD separately on outcome and receipt gives the two assignment effects (ITT).

**Versus.** `rdd_fuzzy`: Rescales the outcome jump by the uptake jump for the receipt effect. Sharp RD uses continuity at the cutoff; `rdd_localrand` uses complete-randomization inference in a defensible finite window.

**Estimand.** τ = lim_{x↓c} E[Y | X = x] − lim_{x↑c} E[Y | X = x], the average effect for units with score X = c. With binary assignment and a continuous score, choose quantile treatment effects, models for limited dependent variables, or treatment effects by pretreatment covariate value when those are the parameters of interest (Cattaneo and Titiunik 2022, p. 825).

**Identification.** Potential-outcome conditional means are continuous at the cutoff with support on both sides. The institutional assignment rule, absence of other discontinuous influences and imprecise sorting support that comparison. For an inherently discrete score, a separate parameter is E[Y(1) | X=c] − E[Y(0) | X=x₋₁], where x₋₁ is the closest untreated score; choose this observed-score contrast when it answers the substantive question (Cattaneo and Titiunik 2022, p. 841–842). Predetermined covariates provide evidence about the comparison in A6.

**Run.** `method="rdd_sharp"` → `rdrobust` `rdrobust.rdrobust` (2.1.1). Requires `inference={"type":"rdrobust"}` and `regressors` equal to `[running]`. The saved coefficient, SE and interval come from the Robust row; `diagnostics` keep the conventional estimate and SE, h and b on each side, and the effective counts.

**Options.** Required: `bandwidth`, `cutoff`, `running`. Optional: None.

**Native arguments that change the result.** `c` (Running-variable cutoff; default 0; top-level `cutoff`); `fuzzy` (Observed treatment uptake vector for fuzzy RD; default NULL; none for the sharp design); `p` (Local-polynomial order; default 1; fixed by the runner at 1); `q` (Bias-estimation polynomial order; default p+1; fixed by the runner at 2); `h` (Cutoff estimation bandwidths, automatic by default; default NULL; top-level `bandwidth`: "mserd" or a positive number); `kernel` (Kernel weighting observations around the cutoff; default tri; fixed by the runner at tri); `bwselect` (Data-driven bandwidth selection rule; default mserd; fixed by the runner at mserd); `vce` (Variance estimator: nearest-neighbor or other supported choice; default nn; fixed by the runner at nn).

**Outputs.** `coef`: Conventional, bias-corrected, and robust point estimates; `se`: Standard errors for the reported estimators; `pv`: Inference `p_value` entries; `ci`: Confidence intervals; `bws`: Chosen estimation and bias-correction bandwidths; `N_h`: Effective observations within bandwidth by cutoff side.

**Checks before reporting.** In A5 report the selected RBC estimate and interval separately from the A5 conventional point estimate, with h, b and effective counts on each side. Select the density, covariate, placebo or bandwidth comparisons that address the identifying conditions described above.

**Pitfalls.** Conventional local-polynomial confidence intervals can have substantial smoothing bias; robust bias correction addresses this. The estimate is local to c; effects away from the threshold need a model. Global high-order polynomials in the score give misleading estimates; the runner uses local linear fits.

**Sources.** https://cran.r-project.org/web/packages/rdrobust/refman/rdrobust.html, https://www.annualreviews.org/content/journals/10.1146/annurev-economics-051520-021409, https://doi.org/10.3982/ECTA11757, https://doi.org/10.1080/07350015.2017.1366909.

### `rdd_fuzzy`

**Use when.** Crossing the threshold changes probability of receipt; select the effect of assignment (ITT) when that is the question, or the effect of receipt for compliers at the threshold when the ratio assumptions hold.

**Versus.** `rdd_sharp`: The outcome jump itself estimates the assignment effect. Fuzzy RD uses continuity at the cutoff and normalizes the outcome jump by the uptake jump for the receipt effect. `rdd_localrand` uses a finite-window assignment mechanism.

**Estimand.** τ_F = [lim_{x↓c} E[Y | X = x] − lim_{x↑c} E[Y | X = x]] / [lim_{x↓c} E[D | X = x] − lim_{x↑c} E[D | X = x]], a local average effect for compliers at c.

**Identification.** Continuity applies to assignment-indexed potential receipt and outcomes. Treatment probability has a nonzero jump at the cutoff. A receipt-effect ratio further requires monotonicity in the stated treatment direction and exclusion of direct assignment effects. ITT outcome and receipt jumps follow from continuity of assignment-indexed potential variables. Exclusion and monotonicity identify the receipt-effect ratio. Specify compliance types at each score with monotonicity near c, constant types in a neighborhood with monotonicity at c, or receipt decisions determined by the assignment indicator. Local conditional independence of potential outcomes and potential receipt identifies the cutoff ATE (Cattaneo and Titiunik 2022, p. 828).

**Estimation (A5).** Save the first-stage receipt jump before adopting a ratio candidate. The fraction uses the same estimation sample and bandwidth on numerator and denominator; for ITT alone, use the outcome- and receipt-specific optimal bandwidths. An economically negligible receipt jump in A2/A5 favors an assignment-effect exhibit. Keep a ratio candidate as such until its precision and identifying conditions are assessed in A6.

**Run.** `method="rdd_fuzzy"` → `rdrobust` `rdrobust.rdrobust` (2.1.1). Requires `inference={"type":"rdrobust"}` and `regressors` equal to `[running]`; `treatment` must be coded 0/1. The saved estimate is the `Robust` row. The [sharp RD card](#rdd_sharp) defines the shared outputs.

**Options.** Required: `bandwidth`, `cutoff`, `running`, `treatment`. Optional: None.

**Native arguments that change the result.** `c` (Running-variable cutoff; default 0; top-level `cutoff`); `fuzzy` (Observed treatment uptake vector for fuzzy RD; default NULL; top-level `treatment`); `p` (Local-polynomial order; default 1; fixed by the runner at 1); `q` (Bias-estimation polynomial order; default p+1; fixed by the runner at 2); `h` (Cutoff estimation bandwidths, automatic by default; default NULL; top-level `bandwidth`: "mserd" or a positive number); `kernel` (Kernel weighting observations around the cutoff; default tri; fixed by the runner at tri); `bwselect` (Data-driven bandwidth selection rule; default mserd; fixed by the runner at mserd); `vce` (Variance estimator: nearest-neighbor or other supported choice; default nn; fixed by the runner at nn).

**Checks before reporting.** In A6 assess the magnitude and precision of the first stage estimated by `rdd_sharp` with receipt as outcome. The guide discusses F ≥ 20 as a descriptive benchmark; base adoption on the magnitude and precision of the first stage and economic assumptions. Weak receipt variation leaves conventional ratio inference unreliable; choose ITT where supported and return to A3–A5 when the target changes. A weak-identification-robust method must respect the RD local polynomial or window assignment; the generic linear IV AR set has different conditions. Use the ITT precision and select falsification checks by assignment side: placebo outcomes, predetermined covariates and density. Use RD procedures accounting for sample selection in sharp or fuzzy designs and measurement error in scores when those features arise; apply RD-specific specification tests for fuzzy designs (Cattaneo and Titiunik 2022, p. 837). See the sharp RD checks.

**Pitfalls.** Conventional local-polynomial confidence intervals can have substantial smoothing bias; robust bias correction addresses this. The effect is for compliers at c; always-taker effects and effects away from the cutoff require their own identification.

**Sources.** https://cran.r-project.org/web/packages/rdrobust/refman/rdrobust.html, https://www.annualreviews.org/content/journals/10.1146/annurev-economics-051520-021409, https://doi.org/10.3982/ECTA11757.

### `rdd_localrand`

**Use when.** A finite window around the cutoff has a credible local randomization mechanism and the target is its average effect. For small samples and discrete scores, choose the method on the evidence for the assignment mechanism. A tie-breaker design randomizes treatment in a small neighborhood of c and follows the RD rule outside it; exogenous score measurement error can also generate local randomization under a model for that error (Cattaneo and Titiunik 2022, p. 839).

**Versus.** `rdd_sharp`: Uses continuity and local-polynomial estimation at the cutoff. Local randomization compares outcomes under a specified finite-window assignment mechanism. `rct`: Randomizes across the entire declared sample.

**Estimand.** The mean assignment effect for units in the local-randomization window [c−w,c+w]. For imperfect compliance with exclusion and monotonicity, define the window complier effect as ΔY_W/ΔD_W, where ΔV_W = N_W⁻¹ Σ_i [T_i V_i/π_i − (1−T_i)V_i/(1−π_i)] estimates the assignment contrast for V=Y or D and π_i is the within-window assignment probability. Use the same assignment weights for both contrasts (Cattaneo and Titiunik 2022, p. 828–829). The observed mean difference estimates it under the adopted complete randomization; permutation inference tests the individual sharp null.

**Identification.** Specify the potential-outcome restriction within the window (score-invariant potential outcomes or a modeled score dependence) and its assignment mechanism. The registered runner requires complete randomization with the observed fixed arm counts. Bernoulli, blocked or clustered assignment requires a method reproducing that mechanism. Choose Fisherian inference holding the units and their potential outcomes fixed, Neyman inference treating potential outcomes as fixed with the population of units sampled from an infinite population, or superpopulation inference treating potential outcomes as randomly sampled. In large windows use normal approximations for average effects, with conservative coverage under the Neyman variance bound and sampling-based variance in the superpopulation framework (Cattaneo and Titiunik 2022, p. 826–827, 838–839).

**Design (A4).** Declare nested candidate windows, left and right minimum counts, predetermined covariates, a window-selection rule and assignment mechanism before examining outcome effects. Choose the window using the declared covariates alone, with roughly 10 units per side and balance level 0.15 as illustrative values. Record the chosen window and selection inputs. Save the balance assessments for each predetermined covariate or unaffected outcome in every nested window; start from the largest window and shrink it until the prespecified balance criterion holds for that window and all smaller windows (Cattaneo and Titiunik 2022, p. 837). For formal balance selection in A6, fix the rule and candidates in A4, make the choice from predetermined covariates before using outcomes and return to A3–A5 when the window changes. `rdlocrand::rdwinselect` and `rdlocrand::rdrandinf` are external candidates; use a verified implementation or a recorded window selection based on predetermined covariates. The registered runner uses a symmetric window and score >= cutoff. The implementation accepts at least two complete observations per arm; the design determines the sample minimum. For a discrete score use the nearest untreated mass point and c when each has enough observations; with sparse mass points expand candidate windows by one mass point on each side at a time and apply the predetermined-variable balance criterion (Cattaneo and Titiunik 2022, p. 841).

**Run.** `method="rdd_localrand"` → `scipy.stats.permutation_test`, `statsmodels.OLS.fit` (scipy 1.17.0; statsmodels 0.14.6). Requires `inference={"type":"randomization"}` and `regressors` equal to `[running]`. The window is [cutoff − bandwidth, cutoff + bandwidth]; units outside it are recorded as outside the window. The saved coefficient is the HC1 regression difference in means; the permutation `p_value` is in `diagnostics.randomization_test`.

**Options.** Required: `bandwidth`, `cutoff`, `permutations`, `running`, `seed`. Optional: None.

**Native arguments that change the result.** `n_resamples` (Monte Carlo reassignments for the permutation `p_value`; default 9999; top-level `permutations`, at least 1000); `permutation_type` (Randomly permute observations between independent samples; default independent; fixed by the runner at independent); `alternative` (Upper, lower, or two-sided randomization test; default two-sided; fixed by the runner at two-sided); `rng` (Random generator controlling Monte Carlo draws; default None; top-level `seed`); `cov_type` (Regression covariance estimator; default nonrobust; fixed by the runner at HC1).

**Outputs.** `statistic`: Observed difference-in-means statistic; `pvalue`: Permutation `p_value`; `null_distribution`: Simulated or enumerated null randomization distribution; `params`: OLS intercept and cutoff assignment coefficient.

**Checks before reporting.** In A5 record the declared mechanism, window, arm counts, permutation statistic, sharp null and actual permutations. For fixed margins use the ordinary difference in means; for independent Bernoulli assignment use the known probability in the weighted contrast above, applying individual inverse assignment probabilities with heterogeneous assignment probabilities. For superpopulation estimation normalize each arm by its sum of weights (Cattaneo and Titiunik 2022, p. 838). The Fisher sharp-null `p_value` and the HC1 mean-difference standard error and confidence interval refer to different inference targets; label the latter as an average-effect interval with its sampling/variance assumptions. For a Fisher interval, invert a constant-effect sharp-null test using a verified implementation. Choose smaller windows than the covariate-selected maximum where the assignment mechanism still holds. Use a count comparison matching that mechanism: a binomial count test uses Bernoulli assignment with specified probabilities, whereas fixed-count complete randomization conditions on those counts.

**Pitfalls.** The permutation `p_value` is valid under the declared assignment and sharp null. The registered runner provides a complete-randomization `p_value` and an HC1 interval. Other mechanisms and Fisher confidence-set inversion use verified external paths.

**Sources.** https://doi.org/10.1515/jci-2013-0010, https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.stats.permutation_test.html, https://www.statsmodels.org/v0.14.6/generated/statsmodels.regression.linear_model.OLS.fit.html.

### `rdrobust_r`

**Use when.** RD needs covariates, clustered observations, mass-point adjustments, a kink (`deriv=1`), other supported polynomial orders, kernels or bandwidth rules, or a binned `rdplot`. For fixed discrete support, mass-point adjustment handles estimation, while cutoff identification requires extrapolation or a different window estimand.

**Versus.** `rdd_sharp`: R implementation also exposes fuzzy and kink variants through function parameters. `rddensity`: Estimates a cutoff outcome effect, whereas rddensity tests the running-variable density itself.

**Estimand.** Discontinuity in the conditional outcome regression at cutoff; fuzzy designs rescale by treatment discontinuity.

**Identification.** The continuity and support conditions for cutoff effects apply. For precision improvement, use predetermined covariates with common additive linear coefficients across assignment sides, starting from the unadjusted comparison; the adjustment has one common slope for each pretreatment covariate. The identifying comparison continues to rest on the institutional rule and continuity, with separate evidence for coincident policies. When many pretreatment covariates are available, use the RD-specific high-dimensional covariate selection procedure for precision improvement (Cattaneo and Titiunik 2022, p. 836–837).

**Run.** `method="rdrobust_r"` → `rdrobust::rdrobust` (4.1.1). The saved estimate is the `Robust` row. `plot={}` also calls `rdrobust::rdplot` and saves its bins.

**Options.** Required: `running`. Optional: `args`, `columns`, `definitions`, `plot`, `seed`.

**Native arguments that change the result.** `c` (Treatment assignment cutoff; default 0; via options.args); `fuzzy` (Treatment variable for fuzzy RD; default NULL; via options.args); `p` (Order of local-polynomial point estimator; default 1; via options.args); `q` (Order of bias estimator; default p+1; via options.args); `h` (Estimation bandwidths; default NULL; via options.args); `kernel` (Kernel used in weighting; default tri; via options.args); `vce` (Variance estimation scheme; default nn; via options.args); `masspoints` (Handling of repeated running-variable values; default adjust; via options.args); `covs` (predetermined covariate matrix; via `options.columns.covs`); `cluster` (cluster identifiers; via `options.columns.cluster`); `bwselect` (bandwidth selector, default mserd; via options.args, e.g. cerrd for A5).

**Outputs.** `coef`: Conventional, bias-corrected and robust point estimates; `se`: Associated standard errors; `ci`: Confidence interval matrix; `bws`: Estimation and bias bandwidths.

**Checks before reporting.** In A2 record distinct values and side counts and use `rdplot` bins appropriate to the descriptive purpose. In A4 specify supported `masspoints="adjust"` when repeated scores warrant the adjustment, and any extrapolation assumption. In A5 obtain the conventional coefficient for MSE point estimation separately from the saved Robust row. In A5 choose the RBC interval and record h, b and effective counts; for `cluster`, report effective cluster counts using the actual dependence units. With repeated units, match scores and pretreatment covariates to the assignment observation. Fixed effects are optional; the institutional rule and continuity identify the contrast. Select density and covariate diagnostics as in the sharp RD card.

**Pitfalls.** Repeated running-variable values affect the bandwidth-selection and standard-error procedures.

**Sources.** https://cran.r-project.org/web/packages/rdrobust/refman/rdrobust.html, https://www.annualreviews.org/content/journals/10.1146/annurev-economics-051520-021409.

### `rddensity`

**Use when.** In A6 test a continuous-score density jump when the adopted RD comparison depends on the absence of sorting and the score support permits a density comparison. In A2 first describe the score distribution; finite-window designs choose counts appropriate to the declared assignment mechanism.

**Versus.** `rdrobust_r`: Tests density continuity of the score. RD robust estimates a discontinuity in outcomes. `rdpower`: Tests an observed assignment-score distribution. RD power evaluates power for a treatment-effect alternative.

**Estimand.** Density jump f(c+) - f(c-) of the running variable at assignment cutoff.

**Identification.** Continuity of running-variable density at the cutoff under the null of smooth sorting.

**Run.** `method="rddensity"` → `rddensity::rddensity` (3.0).

**Options.** Required: `running`. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `c` (Discontinuity cutoff; default 0; via options.args); `p` (Local-polynomial density estimator order; default 2; via options.args); `q` (Bias-correction polynomial order; zero requests automatic selection; default 0; via options.args); `h` (Bandwidths below and above cutoff; default automatic; via options.args); `kernel` (Kernel for local density estimation; default triangular; via options.args); `massPoints` (Account for repeated running-variable observations; default TRUE; via options.args).

**Outputs.** `test`: Asymptotic and jackknife density-discontinuity test results; `hat`: Local-polynomial density estimates on each cutoff side; `bino`: Local binomial test results when requested.

**Checks before reporting.** In A6 report the density estimates and their difference, precision, `p_value` and effective counts on both sides. For manipulation testing, consider local polynomial empirical likelihood; with discrete scores or an asymptotic binomial-like test, use uniform-in-bias inference with a theoretically chosen smoothness bound (Cattaneo and Titiunik 2022, p. 844). Interpret them with the institutional evidence of sorting, support, and power. An imprecise estimate provides limited information. When the evidence undermines the identifying comparison, revisit A3–A5.

**Pitfalls.** Repeated running-variable values require attention to mass-point and unique-value bandwidth options.

**Sources.** https://cran.r-project.org/web/packages/rddensity/refman/rddensity.html.

### `rdpower`

**Use when.** For sample planning before collecting data or fielding an RD design: power to detect the effect size that would change the decision. A4–A5 address inference on the adopted estimate.

**Versus.** `rdrobust_r`: Computes power at a declared alternative. RD robust estimates a treatment effect from observed outcomes. `rddensity`: Evaluates rejection probability for RD effects. The density test evaluates running-variable density jumps.

**Estimand.** Power: the probability that the saved `p_value` falls below the size alpha under a specified RD alternative effect tau.

**Identification.** Specified alternative tau, test size and variance/bandwidth inputs define a power calculation.

**Run.** `method="rdpower"` → `rdpower::rdpower` (3.0).

**Options.** Required: `running`. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `tau` (Alternative treatment-effect magnitude; default NULL (half untreated-group outcome SD); via options.args; required by the runner); `alpha` (Test size; default 0.05; via options.args); `samph` (Alternative bandwidth or effective sample-size input; default NULL; via options.args); `fuzzy` (Treatment uptake values in fuzzy RD; default NULL; via options.args); `kernel` (Kernel used for RD power calculations; default triangular; via options.args).

**Outputs.** `power.rbc`: Power of robust bias-corrected RD inference; `power.conv`: Power of conventional RD inference; `se.rbc`: Robust bias-corrected standard-error input or estimate.

**Checks before reporting.** For planning, set `tau` to the effect that would change the decision in A1, report its power and sample requirements, and compare feasible collection plans. For ex-post analysis compute the minimum detectable effect at a stipulated power using the adopted RBC procedure for continuity designs and the cluster-specific variance and bandwidth procedure for clustered RD (Cattaneo and Titiunik 2022, p. 842). In A6, assess the density and balance diagnostics for their own alternatives; evaluate the density and balance alternatives in their own units.

**Pitfalls.** Power varies with the specified alternative effect and bandwidth configuration.

**Sources.** https://cran.r-project.org/web/packages/rdpower/refman/rdpower.html.

### Further RD designs and estimation methods

**Design (A4).** For a continuously varying treatment, identify effects from the change in the distribution of treatment at the cutoff; for treatment with finite multivalued support, apply the corresponding continuity-based identification conditions (Cattaneo and Titiunik 2022, p. 830).

For two periods, use difference-in-discontinuities to compare the two outcome jumps under a stable counterfactual discontinuity. For dynamic RD with the score drawn anew each period, define effects of assignment histories allowing repeated treatment assignment and reassignment to control (Cattaneo and Titiunik 2022, p. 830).

For treatment assigned once with survival, censored duration or discrete duration outcomes, choose the RD identification and estimation method specific to that outcome and its censoring process (Cattaneo and Titiunik 2022, p. 830).

When predetermined covariates are discontinuous, define the RD-like parameter identified by nonparametric covariate adjustment; for one-sided endogenous sorting, use RD partial identification. A semiparametric alternative models the score as a function of observed covariates (Cattaneo and Titiunik 2022, p. 841).

**Estimation and inference (A5).** Under continuity, local polynomial empirical likelihood uses undersmoothing for asymptotic likelihood-ratio inference, or a higher polynomial order for robust bias correction; impose known parameter restrictions in the empirical likelihood, which obviates explicit estimation of asymptotic variance (Cattaneo and Titiunik 2022, p. 839).

For Bayesian RD specify priors on the potential-outcome regression functions; Gaussian process regression allows prior information on their shape and smoothness (Cattaneo and Titiunik 2022, p. 839–840).

For uniform-in-bias inference, specify a theoretical curvature bound manually, select its implied bandwidth and enlarge the interval critical value to account for the worst-case smoothing bias (Cattaneo and Titiunik 2022, p. 840).

When the potential-outcome regressions are monotone near the cutoff, use monotone regression with a boundary tuning parameter; for monotonicity of conditional treatment effects, use the local polynomial test with robust bias correction by increasing polynomial order (Cattaneo and Titiunik 2022, p. 840–841).

These methods require verified external implementations with the associated identification, estimation and inference conditions.

## Instrumental variables

**Design (A4).** Moment orthogonality identifies a linear structural coefficient; conditional IV assumptions identify the average causal effect for units whose treatment the instrument changes. For binary Z and D, the unconditional Wald ratio identifies LATE with independence, exclusion, relevance and monotonicity. For conditional independence given pretreatment X, add overlap and conditional versions of these conditions. Define ΔY(X) and ΔD(X) as the within-X differences by Z. The conditional-LATE target is E[ΔY(X)] / E[ΔD(X)] using the target population distribution of X. In saturated strata j with population shares p_j, first-stage jumps π_j and instrument variance v_j, the LATE weights are proportional to p_j π_j; ordinary adjusted IV uses p_j π_j v_j, whereas 2SLS using interacted instruments and first stages uses p_j π_j² v_j. State the target and weights. Non-saturated linear adjustment needs a correctly linear conditional mean E[Z|X] for the weighted causal interpretation; otherwise the structural moment coefficient has its own restrictions.

For binary threshold-crossing choice, select the weights on the marginal treatment effect corresponding to the ATE, effect on the treated, effect on the untreated, LATE, or the instrument used for TSLS, and establish propensity-score support over the range of integration (Heckman and Pinto 2022, pp. 905, 910–911).

For discrete instruments and multiple choices form the response vector of choices at all instrument values and restrict feasible types by monotonicity or revealed preference. Form the matrix of observed choice probabilities as sums of type probabilities; compare its rank with the number of admissible types and determine which type probabilities and weighted effects it identifies (Heckman and Pinto 2022, pp. 905–906).

In experiments with noncompliance and other IV studies, examine the exclusion restriction separately for never-takers and always-takers, and trace the treatments chosen in the event of noncompliance; use supplementary analyses and sensitivity exercises for plausible direct effects of the instrument (Imbens 2020, p. 1160).

**Estimation (A5).** For conditional LATE, standardize the stratum reduced forms and first stages before taking the ratio. With non-saturated adjustment consider normalized IPW, regression adjustment or doubly robust estimation. See [machine learning cards](ml-heterogeneity.md) for `dml_iivm` (binary instrument and treatment, LATE) versus `dml_pliv` (partially linear coefficient); cross-fit at independent units with adjustments learned inside training folds. Respect the current IIVM option contract (`normalize_ipw=true` is unsupported in 0.11.4). External conditional-LATE packages require verification of the target and available arguments. For a policy which changes receipt at other margins, see [heterogeneous effects](heterogeneity.md) for marginal treatment effects (MTE), with the required exclusion, monotonicity and support.

Under the binary choice control-function model, estimate P(Z) and fit conditional outcome means as functions of that propensity within each treatment group. Examine support at P=0 for the untreated and P=1 for the treated, specifying any functional restriction that identifies those endpoint means; take the treated mean at 1 minus the untreated mean at 0 for the ATE (Heckman and Pinto 2022, pp. 907–908).

For a single excluded instrument and one endogenous regressor, fix one sample, controls, fixed effects, weights and functional form for the first stage (D on Z), reduced form (Y on Z), and 2SLS. After applying the [first-stage assessment](#instrument-strength-and-point-estimation), save all three point estimates for an adopted IV: δ = βπ for reduced form δ, 2SLS coefficient β and first stage π. In A5 save the SE of each along with the estimates of β and π (five statistics), the dependence specification, test reference and first-stage statistic.

Methodological sources: Słoczyński et al. (2026, PDF pp. 3–13, 16–19, 22); Lee and Porter (2026, PDF pp. 3–4, 7–12, 16–19); Andrews, Stock and Sun (2019, PDF pp. 10–22); Keane and Neal (2024, PDF pp. 24–25).

### Instrument strength and point estimation

**Design and first-stage assessment (A4–A5).** For the single-instrument model, first-stage F combines N and R², approximately as NR²/(1−R²); use the sample excluded-instrument F with the appropriate degrees of freedom and covariance. Stock–Yogo cutoffs for the homoskedastic model address maximum size distortion of the two-sided test based on the conventional 2SLS standard error; power is asymmetric, favoring estimates on the OLS side (Keane and Neal 2024, p. 191–193, 197).

For a single instrument, estimate the three equations and invert the AR statistic at every F; for the asymptotic 95% set, solve the quadratic inequality in the candidate coefficient in [ECON-15](../../../econ-knowledge/references/chapters/10-econometrics.md#econ-15), retaining the unbounded set when F<1.96² and solving the linear inequality at equality (Lee and Porter 2026, pp. 202–204).

Choose the excluded instrument using the economic design and fix the inferential procedure before observing F. For point-estimation loss, the F=50 benchmark for one instrument and 50/K^(3/4) for K instruments concern the comparison with OLS (Keane and Neal 2024, pp. 203–205, 208, 210); when the instrument is selected by realized F, account for the resulting truncation in the reference distribution of the chosen estimate and interval (Lee and Porter 2026, pp. 208–209).

For a hypothesized structural coefficient βp, compute ρ(βp) = Corr(resid(Y−βp D on Z and controls), resid(D on Z and controls)); βp=0 gives the reduced-form residual correlation and βp=βOLS gives zero. On the resulting plausible range of ρ, specify a prior and evaluate Pr(|β2SLS−β| < |βOLS−β|) at the candidate F threshold (Keane and Neal 2024, p. 203–205).

The reference values below give the sample F cutoff, 95% lower bound for population F, and maximum size of the conventional two-sided 2SLS test in the single-instrument model, respectively (Keane and Neal 2024, p. 192).

| Sample F | Population F | Maximum size |
| --- | --- | --- |
| 8.96 | 1.82 | 15% |
| 10 | 2.30 | 13.5% |
| 16.38 | 5.78 | 10% |
| 23.10 | 10 | 8.6% |
| 50 | 29.44 | 6.4% |
| 104.70 | 73.75 | 5% |

Use the probability (%) that the absolute 2SLS estimation error is smaller than that of OLS, by sample F and uniform prior on ρ, from Table 5 to assess the loss from point estimation (Keane and Neal 2024, pp. 203–205).

| Sample F | [0,1] | [0,0.45] | [0.35,0.45] | [0.5,1] |
| --- | --- | --- | --- | --- |
| 8.96 | 45 | 24 | 41 | 65 |
| 10 | 48 | 26 | 45 | 69 |
| 13 | 56 | 32 | 55 | 77 |
| 16.38 | 62 | 38 | 64 | 84 |
| 23.10 | 70 | 47 | 77 | 91 |
| 50 | 83 | 65 | 95 | 99 |
| 104.70 | 89 | 76 | 100 | 100 |

At population F=2.30 (sample cutoff 10), estimation errors exceeding the worst-case OLS bias occur with probability 22–25% in their simulation; at population F=29.44 (sample cutoff 50), such outliers are virtually eliminated (Keane and Neal 2024, p. 202, 205).

**Point estimation (A5).** With multiple instruments for a single endogenous regressor, choose LIML under homoskedasticity or continuously updated GMM (CUE) under heteroskedasticity. Two-step GMM and 2SLS suffer from bias toward OLS in this setting (Keane and Neal 2024, p. 208, 210).

**Diagnostics (A6).** Read the proximity of 2SLS to OLS together with its standard error: shifts toward OLS induce artificially small standard errors, while shifts away from OLS inflate them (Keane and Neal 2024, p. 189–190, 206–207).

For overidentified nonhomoskedastic models with one endogenous regressor fitted by CUE or LIML, compute and save the Montiel Olea–Pflueger effective F with its maximum-bias critical values using the matching first stage (e.g., `weakivtest`); use that statistic for instrument-strength assessment in place of conventional or ordinary robust F (Keane and Neal 2024, p. 209).

### Assignment leniency

**Descriptive comparisons (A2).** For assignment to examiners, reviewers or other decision makers, define the assignment population and eligible decision-maker sets, assignment strata, decision-maker/assignment unit and independent assignment clusters, possible reassignment, repeated observations, receipt and outcome missingness. Describe within-stratum overlap, receipt rates and decision-maker case counts and independent cluster counts, and the first-stage sample relative to the outcome sample. Reconsider contrasts with disjoint eligible groups within strata in A3.

**Design (A4).** Within assignment strata, quasi-random assignment and exclusion support using the decision maker's relative treatment propensity as an instrument. Use assignment controls (required stratum interactions) for conditional exogeneity and optional controls for precision. Specify the same necessary adjustments at both stages, the leave-out unit and any minimum case-count rule based on design and counts; the guides use application-specific minimum counts (such as 200 cases in some applications). For different first-stage and outcome samples, justify transport of the first stage. Define binary treatment, ordered intensity or multiple treatments; the last requires sufficient rank for the vector of endogenous variables and explicit effect restrictions. Pairwise monotonicity requires a common ranking of decision makers for all affected units; average monotonicity requires individual covariance of treatment and relative leniency to be nonnegative. Under weak monotonicity within strata, signs can vary across strata and interacted estimators target another weighted effect. MTE identification for policy effects rests on stricter exclusion, pairwise monotonicity and support in addition to average monotonicity.

**Estimation (A5).** Estimate relative propensities using leave-out of the independent assignment unit. For cluster assignment, leave the whole focal assignment cluster out (CJIVE or cluster-UJIVE). With many decision makers and controls, UJIVE is the primary independent-unit candidate; IJIVE residualizes controls before jackknifing and requires conditions for that procedure. FEJIV or UJIVE can also address many interacted instruments; choose by target and independent unit. Avoid leakage of the focal unit or cluster through residualization. Save the first stages, leniency distribution, estimates and controlled sample. Chyn et al. (2025, PDF pp. 10–11, 30) discuss Stata [manyiv](https://github.com/gphk-metrics/stata-manyiv), and Goldsmith-Pinkham et al. (2026, PDF pp. 7–10, 18) describe R [ManyIV](https://github.com/kolesarm/ManyIV) for UJIVE. Verify implementation, version, controls, clustering and inference for the chosen estimator. UJIVE, IJIVE, FEJIV and CJIVE are external candidates outside the registered runner. Use their official estimators for both point estimates and standard errors.

**Checks before reporting (A6).** Select necessary within-stratum covariate balance, exclusion pathways, monotonicity implications, first-stage signs, complier characteristics, and case-count or leave-out sensitivity. Record changes in the population after restricting sparse decision makers; for retained sparse groups, use inference allowing propensity estimation error and many instruments. A prespecified positive first stage for a single jackknife IV can support sign-based screening under its single-IV approximation; screening on F > 10 inflates error rates. Retain the estimator-specific interval at every F. The dispersion of estimated propensity reflects estimation error as well as variation in true propensities. Use the estimator-specific strength and inference. For many estimated instruments with heterogeneous effects, use a heterogeneity-robust jackknife test of the null residual Y−β₀D (residualized using necessary controls, with covariance against the relative UJIVE propensity, as in Yap); ordinary AR and some many-IV AR tests address a homogeneous-effect model. Heterogeneity-robust jackknife inference is an external candidate. Select average-monotonicity implications or joint exclusion/pairwise-monotonicity tests (e.g. testjfe when applicable) for estimands identified by those assumptions. The absence of rejection is compatible with a violation and low power.



### `iv_gmm`

**Use when.** For a strongly identified vector of endogenous coefficients with valid moments and a justified efficient two-step GMM objective, use this runner. For overidentified IV with one endogenous regressor, follow the [strength and estimator criteria](#instrument-strength-and-point-estimation) (Keane and Neal 2024, p. 208, 210).

**Versus.** `iv_ar`: Fits GMM point estimates and a J overidentification statistic; iv_ar inverts the Anderson–Rubin test. `shift_share`: Uses supplied excluded instruments. Shift-share constructs a Bartik exposure-weighted instrument.

**Estimand.** β in Y = Xβ + u with E[Z_i u_i(β)] = 0, estimated by two-step efficient GMM.

**Identification.** Instruments satisfy moment orthogonality with the structural regression disturbance. The first-stage coefficient matrix has sufficient rank conditional on exogenous regressors. State the effect restriction and whether the target is a coefficient vector or subvector; heterogeneous-effect targets require the weights and conditions above.

**Run.** `method="iv_gmm"` → `linearmodels` `linearmodels.iv.IVGMM.fit` (7.0). Clustering comes from `inference={"type":"cluster","cluster":"<column>"}`; otherwise use `{"type":"robust"}`. Efficient clustered GMM requires both clustered `weight_type` with the cluster IDs at construction and the matching clustered `cov_type` at fit. Confirm the runner implements both before adopting its J statistic as cluster-valid. The baseline runner uses robust weights with clustered coefficient covariance. Cluster-efficient GMM and its J test use cluster weights. Save the actual weight and covariance type, cluster IDs, moment dimension/rank and J degrees of freedom; verify these quantities against the official fitted model. A change in weighting changes point estimation and calls for A4–A5 revision.

**Options.** Required: None. Optional: None.

**Native arguments that change the result.** `weight_type` (GMM weighting matrix; native robust or clustered with the cluster IDs); `cov_type` (postestimation covariance; robust or clustered according to inference); `debiased` (finite-sample covariance adjustment; default False; runner True); `clusters` (cluster IDs from `inference.cluster`, required for both clustered weighting and covariance); `iter_limit` (default 2); `tol` (default 0.0001). Read the effective weight and covariance options directly.

**Outputs.** `params`: GMM coefficient vector; `std_errors`: Estimated coefficient standard errors; `j_stat`: Overidentifying moment restrictions test; `iterations`: Completed iterations of GMM weighting.

**Checks before reporting.** In A6 evaluate first-stage rank and strength against the adopted estimator and dependence structure. For multiple endogenous variables, select first-stage rank and strength statistics calibrated for the adopted estimator; for single-endogenous models use the [first-stage assessment](#instrument-strength-and-point-estimation). Under cluster dependence use the cluster-robust first-stage statistic and critical values for that statistic; Stock–Yogo values use i.i.d. assumptions; the excluded-instrument count must be below G and the restriction covariance full rank. For efficient clustered GMM require G greater than the full moment count (exogenous regressors, intercept, and excluded instruments) and full-rank moment covariance; otherwise omit efficient clustered GMM and its J test and reconsider partialling out exogenous regressors or a 2SLS specification in A4–A5. Report the J statistic with its matched moment weighting, covariance and degrees of freedom; rejection or an empty AR set can indicate inconsistent common-coefficient moments from invalid instruments or heterogeneous effects. Use weak-identification-robust tests for weak IV; J evaluates moment restrictions and Wald uses strong identification. For overidentified single-endogenous models use the CLR procedures in [weak-IV inference](inference.md#weak-iv-inference-a4a5). For multiple endogenous regressors assess the first-stage matrix rank and use a joint confidence set or projection for a subvector, with possible conservatism. These CLR, conditional and subvector paths need verified implementations; the registered AR runners require one endogenous regressor. For a claim resting on an endogeneity/fixed-effect comparison, choose a cluster-robust residual-inclusion Wald (Hausman-type) test ; nonrejection is compatible with exogeneity and low power. Compare OLS, 2SLS or alternatives for claims about their respective targets.

**Pitfalls.** Strong identification and valid moment weighting support conventional GMM inference. A cluster-valid overidentification statistic uses a matching cluster moment-weight matrix. The J test is uninformative under exact identification.

**Version notes.** 7.0 → 7.1: Kernel-weighted GMM covariance bandwidth defaults changed from nobs-2 to data-driven selection. 7.0 → 7.1: IVGMM now raises ValueError when moment covariance is singular, for cases such as too few clusters for full rank.

**Sources.** https://bashtage.github.io/linearmodels/iv/iv/linearmodels.iv.model.IVGMM.html, https://bashtage.github.io/linearmodels/iv/iv/linearmodels.iv.model.IVGMM.fit.html, https://bashtage.github.io/linearmodels/iv/iv/linearmodels.iv.results.IVGMMResults.html.

### `iv_ar`

**Use when.** In A5, use AR inversion as the main confidence set regardless of first-stage strength for a single excluded instrument and one endogenous regressor under independent homoskedastic errors. For heteroskedastic errors or the supported clustered dependence, use `iv_ar_robust`. For overidentification with one endogenous regressor, the AR statistic at β=0 is the reduced-form statistic F for the joint restriction on the excluded instruments; choose CLR under homoskedasticity for its greater power, using a verified implementation (Keane and Neal 2024, p. 201).

**Versus.** `iv_ar_robust`: Homoskedastic F reference versus heteroskedastic and cluster-robust AR inversion. `iv_gmm`: Estimates a GMM coefficient and J overidentification statistic, whereas AR inverts null-specific tests to construct a confidence set.

**Estimand.** Set of IV coefficients beta with an Anderson–Rubin `Fstat` at or below the critical value for size alpha.

**Identification.** Excluded instruments satisfy exogeneity and exclusion. The exact conditional F reference requires independent homoskedastic normal errors under the null and fixed instruments and controls. The registered route requires one endogenous regressor.

**Run.** `method="iv_ar"` → `IV2SLS.fit`, `OLS.fit`, `scipy.stats.f.ppf` (linearmodels 7.0; statsmodels 0.14.6; scipy 1.17.0). The Anderson–Rubin set is computed by solving a quadratic inequality in β; `diagnostics.anderson_rubin.intervals` holds one interval, two rays, the whole line or nothing. The point estimate is IV2SLS with unadjusted covariance. Requires exactly one endogenous column and `inference.type="homoskedastic"`.

**Options.** Required: `alpha`. Optional: None.

**Native arguments that change the result.** `cov_type` (IV2SLS covariance type; default robust; fixed by the runner at unadjusted); `debiased` (Use degrees-of-freedom adjustment in IV2SLS; default False; fixed by the runner at True); `q` (Excluded-instrument count used as AR numerator degrees of freedom; default number of instruments; number of excluded instruments, set by the data); `alpha` (Test size used in AR inversion; default 0.05; top-level `alpha`).

**Outputs.** `params`: 2SLS estimated regression coefficients; `confidence_set`: Inverted AR set: bounded interval, rays, real line, or empty set.

**Checks before reporting.** In A5 invert the test of the excluded instruments in the reduced form for Y−β₀D at each null β₀. Report the 2SLS estimate and the exact AR topology and endpoints: bounded interval, two rays, whole line or empty set. An unbounded set reflects limited information about β at the selected confidence level. With overidentification, an empty set rejects the common coefficient and moment restrictions; examine incompatible effects or invalid moments and return to A3–A5 when the design changes.

**Pitfalls.** The AR set generally has its own center and topology. Weak identification can produce unbounded or disconnected sets. An empty overidentified set rejects the common-coefficient moment restrictions.

**Sources.** https://doi.org/10.1257/jep.20251464, https://bashtage.github.io/linearmodels/iv/iv/linearmodels.iv.model.IV2SLS.html.

### `iv_ar_robust`

**Use when.** In A5 use AR as the main interval for ordinary single-instrument linear IV with one endogenous regressor, regardless of the first-stage F; heteroskedastic or supported clustered errors, fixed effects and weights are supported. For overidentified nonhomoskedastic single-endogenous models, use the generalized CLR with CUE as specified in [weak-IV inference](inference.md#weak-iv-inference-a4a5). For estimated leniency, many-IV heterogeneous-effects or multiple-endogenous models, select estimator-specific inference.

**Versus.** `iv_ar`: Uses heteroskedastic or clustered inference. `iv_ar` inverts the homoskedastic `Fstat`.

**Estimand.** Anderson–Rubin confidence set obtained by inverting robust tests across candidate treatment coefficients.

**Identification.** Excluded instruments satisfy IV exclusion and exogeneity. The chosen covariance and reference are valid for the sampling and score dependence. Weak-identification robustness concerns IV strength; assess the accuracy of the cluster approximation separately.

**Run.** `method="iv_ar_robust"` → `ivDiag::AR_test` (1.0.8). The runner also calls `ivDiag::ivDiag` with bootstrap disabled and saves the first-stage statistics in `stages`.

**Options.** Required: None. Optional: `args`, `columns`, `definitions`, `fixed_effects`, `seed`.

**Native arguments that change the result.** `FE` (Fixed-effect covariates to absorb; default NULL; top-level `fixed_effects`); `cl` (Optional grouping for clustered variance estimates; default NULL; via options.args); `weights` (Observation weights; default NULL; via options.args); `CI` (Compute the confidence set by inversion; default TRUE; set to TRUE by the runner); `alpha` (Test size; default 0.05; via options.args; runner default 0.05); `prec` (Rounding precision for reported results; default 4; via options.args; runner default 12).

**Outputs.** `Fstat`: AR statistic; `ci`: confidence set; `ci.print`: formatted representation; `bounded`: boundedness; saved `diagnostics.anderson_rubin` records intervals and topology. The stage estimates and SEs come from `stages` and the `iv_first_stage`, `iv_reduced_form`, `iv_2sls` displays.

**Checks before reporting.** In A5 report the same-sample IV coefficient and SE, first-stage coefficient and SE, and reduced-form SE; confirm the single-IV ratio and use the same controls, fixed effects, weights and dependence across stages. Save the first-stage statistic with its definition; for one endogenous regressor and one instrument the robust F equals the squared first-stage `t_statistic` (with matching normalization). Use the effective F for the supported single-endogenous 2SLS/LIML strength question. The observed F and residual correlation estimate population strength and endogeneity with sampling error. Retain AR as the main interval even at F > 10. Invert the AR test with the supported dependence and preserve all confidence-set endpoints and topology. Overidentified empty sets have the moment-restriction interpretation above. For serial or other dependence, verify an engine supporting that structure. For leniency and many instruments under heterogeneous effects, choose the jackknife test described above. For an estimate reported with limited statistics, consider a verified tF critical-value reanalysis. Raw-data AR inversion uses the observations or the sufficient statistics.

**Pitfalls.** AR confidence sets can be unbounded under weak identification.

**Sources.** https://www.rdocumentation.org/packages/ivDiag/versions/1.0.8/topics/AR_test, https://doi.org/10.1146/annurev-economics-080218-025643.

## Experiments

**Design (A4).** Define assignment and receipt separately, the eligible population and observation, sampling and assignment units; record strata, clusters, assignment probabilities and their joint mechanism before analysis. Use a design-stage power simulation for sample planning before fielding; A4 selects inference for the observed estimate and A5 runs it.

**Checks before reporting (A4–A5).** Choose inference for the adopted assignment effect using the declared design. With few treated or control clusters, conventional cluster variance tests can overreject and WCR can underreject; the bootstrap `p_value` can reflect the poor approximation. For plausible known random assignment, use randomization inference (RI) reproducing the actual assignment of clusters within strata, its probabilities, fixed counts where applicable and the statistic for a sharp null. Save the assignment set or sampling scheme, statistic, null, `p_value`, discreteness and inversion conditions. Arbitrary individual permutations change the assignment mechanism of a clustered trial. See [randomization](randomization.md) for the supported declaration and tests.

### `rct`

**Use when.** For a sharp-null permutation exercise in a two-arm individually randomized experiment, use `rct`; for design-based inference on the mean assignment effect use `rct_design` (Imbens 2020, p. 1151).

**Versus.** `rdd_localrand`: Analyzes two-arm randomization across the full sample. Local-randomization RD uses a running-score cutoff window. `rct_design`: Use the design declaration for average assignment effects (Imbens 2020, p. 1151).

**Estimand.** The finite-population mean assignment effect E_N[Y(1)−Y(0)] for the randomized roster. The observed arm mean difference is its estimator.

**Identification.** Treatment assignment follows individual complete randomization with fixed arm counts; assignment indicators are jointly constrained by these counts.

**Run.** `method="rct"` → `scipy.stats.permutation_test`, `statsmodels.OLS.fit` (scipy 1.17.0; statsmodels 0.14.6). Requires `inference={"type":"randomization"}`. `regressors` must be exactly `[treatment]`, coded 0/1. The saved coefficient is the HC1 regression difference in means; the permutation `p_value` for the sharp null is in `diagnostics.randomization_test`.

**Options.** Required: `permutations`, `seed`, `treatment`. Optional: None.

**Native arguments that change the result.** `n_resamples` (Number of random reassignments; default 9999; top-level `permutations`, at least 1000); `permutation_type` (Permutation design for two independent groups; default independent; fixed by the runner at independent); `alternative` (One- or two-sided alternative; default two-sided; fixed by the runner at two-sided); `rng` (Randomization pseudorandom generator; default None; top-level `seed`); `cov_type` (OLS covariance specification; default nonrobust; fixed by the runner at HC1).

**Outputs.** `statistic`: Observed statistic on randomized arms; `pvalue`: Assignment permutation `p_value`; `null_distribution`: Randomization-based reference statistics; `params`: OLS arm-difference coefficient and constant.

**Checks before reporting.** In A5 save the fixed-count sharp-null permutation `p_value`, actual draws and accompanying HC1 regression covariance; obtain the mean-effect interval from the design-based procedure below (Imbens 2020, p. 1151). Use the selected predetermined-covariate and attrition comparisons; consider `lee_bounds` when the attrition mechanism warrants it. With partial take-up the assignment contrast remains ITT; treatment receipt effects require separate IV assumptions. Cluster-randomized trials use `rct_design` to reassign clusters as units; `rct` permutes individual assignments.

**Pitfalls.** When the permutation count is below the possible distinct reallocations, the saved `p_value` uses randomized Monte Carlo approximation.

**Sources.** https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.stats.permutation_test.html, https://www.statsmodels.org/v0.14.6/generated/statsmodels.regression.linear_model.OLS.fit.html.

### `rct_design`

**Use when.** Designing or analysing an experiment with complete randomization, blocks, clusters, several arms, factorial cells or unequal assignment probabilities: assignment, simulated diagnosis and design-based analysis from one declaration. For complete randomization with fixed arm sizes N_t and N_c, select `difference_in_means` and use the conservative Neyman variance Σ_{i:D_i=1}(Y_i−Ȳ_t)²/[N_t(N_t−1)] + Σ_{i:D_i=0}(Y_i−Ȳ_c)²/[N_c(N_c−1)] (Imbens 2020, p. 1151).

**Versus.** `rct`: Supports declared multiarm, blocked and clustered assignments and design-based weighting.

**Estimand.** The adopted roster-population average assignment contrast of potential outcomes; estimate it by means, regression adjustment or Horvitz–Thompson contrasts matched to the assignment.

**Identification.** Known treatment assignment probabilities follow the declared randomization mechanism.

Match the estimator to the assignment probabilities and target weights. With unequal probabilities π_i, the unit-average ITT uses N^(-1) sum_i[D_i Y_i/π_i−(1−D_i)Y_i/(1−π_i)] or a justified design-adjusted estimator. Cluster means target equal cluster weights; use unit-population weights for the individual-average target.

**Run.** `method="rct_design"` → `randomizr::declare_ra`, `randomizr::conduct_ra`, `estimatr::difference_in_means`, `estimatr::lm_robust`, `estimatr::horvitz_thompson` (randomizr 2.0.1.9000; estimatr 2.1.0). `operation` is `assign`, `analyze` or `diagnose`; the declaration and its options are in [RCT design, assignment and diagnosis](randomization.md#rct-design-assignment-and-diagnosis).

**Options.** Required: `experimental_design`, `operation`, `seed`, `treatment`. Optional: `weights`, `estimator`, `contrasts`, `ri`, `simulation`, `receipt`, `confidence_level`, `definitions`, `assignment_result`.

**Native arguments that change the result.** `ra_type` (Choice of random assignment mechanism; default NULL; `experimental_design.ra_type`); `prob` (Marginal treatment assignment probability where applicable; default NULL; `experimental_design.prob` for balanced designs; complete designs use `experimental_design.prob_each`); `blocks` (Blocking variable used to randomize within groups; default NULL; `experimental_design.blocks`); `clusters` (Cluster variable randomized jointly; default NULL; `experimental_design.clusters`); `weights` (Unit importance weights for robust regression or estimator; default NULL; top-level `weights` (strictly positive population weights)); `se_type` (Variance-estimator selection in design-based difference in means; default default; set by the runner from `estimator`: youngs for Horvitz–Thompson, default for difference in means, HC2 for lm_robust (CR2 with clusters)).

**Outputs.** `Z`: Assigned experimental arm from randomizr::conduct_ra; `estimate`: Design-based treatment-effect point estimate; `std.error`: Estimated standard error of treatment contrast.

**Checks before reporting.** In A4 record the assignment declaration and probabilities by unit and the population weights. In A5 estimate the declared assignment contrasts. In A4 select design-based inference and check the effective independence from sampling and assignment; for RI, use the declaration’s actual blocks, clusters, probabilities and allocation counts and the statistic and sharp null, with the declared assignment unit. Match analysis weights and assignment probabilities to their separate roles. Save RI probabilities or draws, `p_value` and sharp null separately from the average-effect interval. For pre-fielding diagnosis, evaluate simulated power and bias at the A1 decision threshold as a planning operation.

For outcome attrition, compare retention and its determinants across assignment arms and establish the observation assumptions for the target ITT. Similar retention rates permit different selection processes; use weighting, bounds or another identified observation model as warranted.

**Pitfalls.** Horvitz–Thompson variance calculations depend on the specified randomization declaration.

**Sources.** https://cran.r-project.org/web/packages/estimatr/refman/estimatr.html, https://cran.r-project.org/web/packages/randomizr/refman/randomizr.html.

## Shift-share designs

**Descriptive comparisons (A2).** Describe baseline exposures, their denominators and sums by unit, shifts and their sources, number of independent shock groups, exposure concentration, and treatment and outcome variation. In A3 reconsider a comparison dominated by a small number of shocks or unsupported exogeneity.

**Design (A4).** Define z_i = Σ_k s_ik g_k and choose between quasi-random shocks and exogenous baseline shares as the source of identification. For shock-based identification describe the hypothetical shock assignment, conditional exogeneity, exclusion and sufficiently many independent, nonconcentrated shocks. On this path shock exogeneity permits endogenous shares. For share-based identification explain why the influential shares are exogenous to the outcome changes conditional on controls. Separate a regression treating exposure as the treatment from a 2SLS regression treating exposure as an excluded instrument; determine whether the target is a constant coefficient or a weighted heterogeneous effect.

Motivate exposure by decomposing the treatment growth rate into beginning-of-period shares and local growth rates, replacing the latter with predictive common shifts, or construct exposure by apportioning national changes or mapping treatment assignments through network links (Borusyak et al. 2025, p. 185–186).
For shares that sum to one across observations, rewrite the allocation as equation (2) in exposure units per observation: for allocation a_ik = X_ik0/X_k0 and unit denominator X_i0 use s_ik = X_ik0/X_i0 and g_k = ΔX_k/X_k0, so z_i = sum_k a_ik ΔX_k/X_i0 = sum_k s_ik g_k (Borusyak et al. 2025, p. 185–186, 194–195).
When both exogeneity arguments are plausible, compare the potential bias and power of their instruments; on the share path consider average local shifts as g_k for a strong first stage, and on the shock path seek an exogenous shift predictive of treatment (Borusyak et al. 2025, p. 189, 202).

For the shock path, use observation-level confounders as controls and aggregate shock-level confounders q_k as Σ_k s_ik q_k with the same exposure shares as the instrument. Use q_k directly in the shock-level equivalent regression. For the shock path with varying share sums retain the original denominator and exposed categories and control for S_i = sum_k s_ik measured at the same date as the shares, interacting it with period indicators for within-period shift variation with different period means (Borusyak et al. 2025, p. 191, 195). Renormalizing those shares to one changes instrument and estimand. The current specialized methods below accept nonnegative shares summing to one and fixed supplied shocks, the present software domain. For exposures with varying share sums use a constructed IV with the controls of the adopted path, and on the shock path verify the equivalent shift-level regression. For dependent shocks, choose the shock-level dependence-aware inference in A4. For shocks estimated from the sample consider leave-out construction; the supplied fixed-shock route has `leave_one_out=False`.

For the share path choose sums of shares as controls when the intended comparison uses exposure composition at a given intensity; retain intensity variation when the total exposure itself supplies exogenous variation, and consider differencing the outcome equation to remove time-invariant confounders (Borusyak et al. 2025, p. 197, 200).

When constructing shocks from the study sample, derive the shock-exogeneity condition for the constructed measure. Use leave-unit-out or leave-cluster-out shocks, or externally measured shocks, when required to remove the unit's own contribution and preserve the adopted independent shock units.

**Estimation (A5).** Save the constructed IV, exposure weights, specified controls, sample and 2SLS estimates. The shock-level equivalent 2SLS uses exposure-weighted unit outcome and treatment residuals and shock-level controls appropriate to the same design. For complete shares, a common shift added to every g_k changes the intercept while preserving slopes in regressions with a constant. In the share path use centered shifts and record the normalization and signed Rotemberg contribution weights; these signed weights depend on normalization; a complier interpretation has its own conditions.



Methodological source: Borusyak, Hull and Jaravel (2025, PDF pp. 3–22).

### `shift_share`

**Use when.** A point-estimation rung for a shift-share design: 2SLS with Σ_k s_ik g_k built from fixed shares and supplied shocks. Its ordinary robust/clustered covariance treats locations as the independent units; the shift path needs exposure-robust inference in A5.

**Versus.** `shift_share_inference`: Adds an explicit identification basis and supported exposure-robust or location-level inference; `shift_share` is the first point-estimation rung. `iv_gmm`: Uses supplied excluded instruments and GMM moments.

**Estimand.** Linear IV coefficient using the constructed exposure-weighted instrument. In a heterogeneous-effect model, specify the actual weights and conditions for causal identification; a complier average of correlated component instruments has its own identification conditions.

**Identification.** Shock-based identification follows from quasi-random sector shocks. Share-based identification requires exogeneity of location-sector exposure shares.

**Run.** `method="shift_share"` → `linearmodels` `linearmodels.iv.IV2SLS.fit` (7.0). Implementation requires nonnegative shares summing to one in each row and one fixed shock per share column. Shares summing to less than one use the alternative construction described above. Clustering comes from `inference={"type":"cluster","cluster":"<column>"}` for location groups; otherwise use `{"type":"robust"}`.

**Options.** Required: `shares`, `shocks`. Optional: None.

**Native arguments that change the result.** `dependent` (Structural outcome vector; default none; the specification's `outcome`); `endog` (Endogenous treatment variable; default none; the specification's `endogenous`); `instruments` (Excluded instrument matrix; here generated from shares and shocks; default none; built by the runner from `shares` and `shocks`); `cov_type` (Covariance choice; default robust; fixed by the runner: clustered when the inference has a cluster, robust otherwise); `debiased` (Covariance degrees-of-freedom correction; default False; fixed by the runner at True).

**Outputs.** `params`: IV structural coefficient estimates; `std_errors`: IV coefficient standard errors; `first_stage`: First-stage statistics for instrument relevance.

**Checks before reporting.** In A6 record first-stage partial R² and statistic from `diagnostics` for the location-level specification. For shock identification use an exposure-robust first-stage F from the shock-level equivalent regression with its proper dependence structure; the location-level statistic describes location-level variation. Select `shift_share_inference` for its supported design and inference, or the verified equivalent shock-level route.

**Pitfalls.** Common sector shocks create cross-unit dependence that conventional location-level standard errors can miss.

**Sources.** https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/shift_share.py, https://doi.org/10.1093/restud/rdab030, https://doi.org/10.1257/aer.20181047, https://bashtage.github.io/linearmodels/iv/iv/linearmodels.iv.model.IV2SLS.html.

### `shift_share_inference`

**Use when.** In A5 run the inference matching the identification basis chosen at A4: `shocks` for many independent quasi-random shocks (AKM and AKM0), `shares` for exogenous baseline shares (location robust/clustered 2SLS with Rotemberg weights). Dependent shocks require a shock-level dependence-aware engine beyond the independent-shock option.

**Versus.** `shift_share`: Supports explicit shocks-based AKM inference and shares-based location robust/clustered 2SLS.

**Estimand.** 2SLS shift-share coefficient; AKM exposure-robust covariance and AKM0 confidence set on the shocks path. For heterogeneous effects, define the weighted component effect; for constant effects, define the common coefficient.

**Identification.** Shocks basis: shocks are exogenous given exposure and shock-level controls; use same-share aggregated shock controls in the location regression and corresponding q_k in the equivalent shock regression, with many independent, nonconcentrated shocks. Shares basis: baseline shares are exogenous to outcome changes conditional on controls. See A4 for shares summing to less than one and the sum-of-shares control.

**Run.** `method="shift_share_inference"` → `statspai.bartik.shift_share.bartik`, `statspai.bartik.adao_correction.ssaggregate`, `linearmodels.iv.IV2SLS.fit` (StatsPAI git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543; linearmodels 7.0). Requires `inference={"type":"official"}`, optionally with `confidence_level` or `alpha`. Requires one endogenous column, an empty input instrument list, and `definitions` with `baseline_period`, `share_population` and `identifying_variation`. The shocks basis also requires `definitions.shock_dependence="independent"`. Shocks basis saves the AKM estimate, the AKM0 set and its type (bounded, union, real line or empty) and the shock-level BHJ estimate; shares basis saves location-clustered (with `cluster`) or HC1 2SLS.

**Options.** Required: `definitions`, `identification_basis`, `shares`, `shocks`. Optional: `cluster`, `definitions`, `weights`.

**Native arguments that change the result.** `shares` (sector share matrix; top-level `shares`); `shocks` (fixed aligned shock vector; top-level `shocks`); `controls` (exogenous columns: same-share exposure-weighted shock confounders when specified; `regressors`); `cluster` (observation/location-level cluster for the share route or location-level diagnostics; top-level `cluster`); `weights` (location observation weights; top-level `weights`); `alpha` (test size from `inference.confidence_level` or `inference.alpha`); `leave_one_out` (fixed at False for supplied shocks). Dependent shocks need a confirmed shock-level engine with clustering, spatial or serial dependence as appropriate; `definitions.shock_dependence="independent"` specifies independently assigned shocks.

**Outputs.** `params`: Shift-share IV point estimate; `std_errors`: AKM-adjusted standard errors when shock-based inference selected; `akm0_ci_type`: Topology of null-imposed AKM0 confidence set; `shock_data`: Sector-level aggregated estimating data; `rotemberg_weights`: Rotemberg weight decomposition from Bartik implementation.

**Checks before reporting.** In A6 assess exposure and shock concentration (HHI, effective_shock_count = inverse sum of squared exposure weights, and independent shock-group count), or the high-contribution signed Rotemberg weights on the shares path. Choose balance comparisons that address the key confounding proxies at both location and shock level for shock identification, using the A4 controls, same exposures and appropriate inference; compare baseline characteristics and pre-period outcomes for influential shares and the overall IV on the shares path. Use shock-level exposure-robust first-stage F for shock identification. Preserve AKM0 confidence-set topology and infinite endpoints; use verified alternative shock-level inference when dependence precludes the independent-shock method. When the share combination changes the claim, compare high-contribution individual-share IVs or an alternative combination; when pooling all shares and K is small relative to the sample size use 2SLS or efficient GMM; with many weak share instruments consider JIVE, LIML, heteroskedasticity-robust Fuller or modified bias-corrected 2SLS through their verified implementations (Borusyak et al. 2025, p. 199). Where needed compare an overidentification test or a plot of reduced form versus first stage (or component IV versus F); disparate component effects under heterogeneity can explain a rejection even with valid instruments. Choose comparisons that bear on the adopted claim.

**Pitfalls.** Location-robust covariance can understate standard errors when sector shocks are shared across locations.

**Sources.** https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/adao_correction.py, https://doi.org/10.1093/restud/rdab030, https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/shift_share.py, https://doi.org/10.1093/qje/qjz025.

## Inference: clusters, space and multiple outcomes

**Design (A4).** Record assignment, sampling units, repeated observations and the dependence of the model scores. The appropriate clustering level follows these conditions; assignment to a cluster implies at least that unit when assignment produces dependence, and common shocks across such clusters support a coarser group. Independent observations, nested clusters, crossed clusters and distance or time dependence require distinct assumptions.

**Checks before reporting (A5).** For the adopted fitted sample, record N and G by viable clustering dimension, cluster sizes (minimum, maximum, mean, median and largest share), treated and control cluster counts G1 and G0, and concentration of information for the selected coefficient. For OLS, inspect partial leverage (cluster share of sum of squares of the residualized target regressor), leave-one-cluster-out (LOCO) coefficients and effective G = 1 / Σ_g L_g² for unweighted partial leverage L_g. Record any unidentified leave-out result; weights and fixed effects require the appropriate design matrix. Coefficient-specific Satterthwaite degrees of freedom can be much smaller than G−1.

For applicable one-way cluster linear OLS, CV1 with t(G−1) is the comparison; use CV3 (delete-one-cluster correction) with t(G−1) and one restricted wild cluster bootstrap (WCR) test and inverted interval for the adopted coefficient. CV3 uses the full-sample center; CV3J uses the average leave-out coefficient; record the native correction and degrees of freedom. Agreement on the decision in a well-supported design completes this step; for concentrated information, few clusters, or inconsistent conclusions, consider CR2 with coefficient-specific Satterthwaite degrees of freedom or a supported WCR variant. Use the appropriate official implementation: the `hdfe` runner accepts pyfixest `options.vcov={"CRV3":"<cluster>"}` with matching cluster, while `wild_cluster_bootstrap` and `club_sandwich` use compatible saved R linear models. For an R post-estimation method refit the same model (sample, fixed effects, weights, coefficient) using the compatible R model engine. Use these OLS methods for linear OLS, IV score-based AR for the supported IV setting, and model-specific score/bootstrap methods for nonlinear estimators. For crossed clusters, select the multiway covariance and the bootstrap resampling dimension; keep the count and correction for each dimension and intersections. See [inference](inference.md).

Few treated or few control clusters can defeat conventional cluster tests even when G is large: CV3 can overreject and WCR can markedly underreject. For known or plausible random assignment, use a mechanism-consistent cluster RI test of a sharp null. For observational comparisons adopt specialized inference for the corresponding model (e.g. Conley–Taber for few treated groups, synthetic control with a defensible counterfactual, or Ibragimov–Müller groupwise inference when a coefficient can be identified in each independent large cluster). When this changes the estimand or comparison, return to A3–A5. Report the resulting precision and design conditions.



Methodological sources: MacKinnon, Nielsen and Webb (2023, pp. 273–297, PDF pp. 2–26); Cameron and Miller (2015, PDF pp. 24–39).

### `wild_cluster_bootstrap`

**Use when.** In A5 apply null-imposed WCR to an adopted compatible saved linear model (`fixest_ols`, `ols_r`) with clustered dependence. Assess alongside CV3 in the applicable one-way OLS design. Few treated or control clusters can invalidate both approximations; examine the actual assignment and alternatives above.

**Versus.** `club_sandwich`: Bootstraps clustered coefficient tests; club_sandwich instead applies cluster-robust sandwich covariance with small-sample tests.

**Estimand.** Bootstrap distribution of a null-imposed regression coefficient restriction, with `p_value` and inverted confidence interval.

**Identification.** Specified clusters determine the dependence-preserving bootstrap resampling structure.

**Run.** `method="wild_cluster_bootstrap"` → `fwildclusterboot::boottest` (0.14.3). `data` is the saved result JSON of the fitted model. `seed` also seeds `dqrng`.

**Options.** Required: None. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `param` (coefficient or linear restriction; via options.args); `B` (bootstrap repetitions, required; via options.args); `clustid` (covariance cluster identifiers; default NULL); `type` (weight distribution; default rademacher); `impose_null` (restrict under null; default TRUE); `bootcluster` (bootstrap resampling dimension; declared default max, verify against the actual native version; covariance dimensions have their own setting). Check available WCR variants and enumeration support against the native function before selecting them.

**Outputs.** `p_val`: Wild-bootstrap `p_value` for the restriction; `conf_int`: Inverted wild-bootstrap confidence interval.

**Checks before reporting.** In A5 use `impose_null=TRUE`, ordinarily B=9999 (or larger for precision), with alpha(B+1) integer for a convenient test grid. Use the actual available sign patterns: Rademacher gives 2^G assignments or effectively 2^(G−1) for symmetric two-sided statistics. Consider Webb six-point weights (G < 10 is an illustrative guide) or finite-support enumeration when supported. Save B, seed, weight distribution, bootstrap level and variant, enumeration or draws, actual completed repetitions and exceptional or failed draws, restriction, alternative, size, `p_value` and inverted interval; inspect the draw distribution when extremes affect the result. For the resampling dimension, WCR variants and alternative critical values follow [cluster-robust inference](inference.md#cv1-cv3-wcr-and-cr2-a4a5) and [crossed clusters](inference.md#crossed-clusters-fixed-effects-and-other-models-a4a5).

**Pitfalls.** Few treated or control clusters and atypical treated-cluster sizes or leverage can cause CV3 to overreject and WCR to underreject. The number of distinct patterns limits precision even at large B. Use a design-consistent RI or another supported comparison when these approximations fail; the residual bootstrap here is for compatible linear models.

**Sources.** https://s3alfisc.github.io/fwildclusterboot/reference/boottest.fixest.html, https://doi.org/10.1016/j.jeconom.2022.04.001, https://doi.org/10.1177/1536867X19830877.

### `club_sandwich`

**Use when.** In A5 use bias-reduced CR2 variance with coefficient-specific Satterthwaite degrees of freedom for a compatible saved model. Add to CV3 and WCR for applicable OLS for inconsistent results or when leverage, few clusters or unequal information raises a reliability concern.

**Versus.** `wild_cluster_bootstrap`: CR2 uses a leverage-adjusted sandwich covariance with small-sample tests; WCR resamples under the null. CV3 instead uses delete-one-cluster variance correction; verify the available native implementation for that comparison.

**Estimand.** Regression coefficient tests using cluster-robust variance estimates and finite-sample reference distributions.

**Identification.** Cluster membership indexes within-cluster correlation for covariance estimation.

**Run.** `method="club_sandwich"` → `clubSandwich::coef_test` (0.7.0). `data` is the saved result JSON; `columns.cluster` binds the saved sample's cluster column; `args.vcov` names the estimator ("CR2").

**Options.** Required: None. Optional: `args`, `columns`, `definitions`, `seed`.

**Native arguments that change the result.** `vcov` (CR variance matrix or variance type used for tests; required argument; default none; via options.args); `test` (Choice of reference test and degrees-of-freedom approximation; default Satterthwaite; via options.args); `coefs` (Coefficient subset; default All; via options.args); `null_constants` (Hypothesized parameter values; default 0; via options.args); `alternative` (One- or two-sided coefficient test; default two-sided; via options.args).

**Outputs.** `beta`: Regression coefficient estimate; `SE`: Cluster-robust standard error; `df_Satt`: Satterthwaite approximate degrees of freedom; `p_Satt`: Satterthwaite-reference `p_value`.

**Checks before reporting.** In A5 save the estimate, SE, coefficient-specific Satterthwaite degrees of freedom and `p_value` from `coef_test`; construct the matching t interval when needed, using its returned coefficient, SE and degrees of freedom. Compare effective G and concentration for the coefficient with the CV3/WCR result; small degrees of freedom limit precision.

**Pitfalls.** The Satterthwaite degrees of freedom are coefficient-specific and can be much smaller than G−1. CR2 and CR3 are different variance estimators.

**Sources.** https://cran.r-project.org/web/packages/clubSandwich/refman/clubSandwich.html, https://doi.org/10.1080/07350015.2016.1247004.

### `spatial_conley`

**Use when.** Units are places (counties, grid cells, plants with coordinates) and shocks spread across neighbours, so error correlation follows geographic distance and can cross administrative boundaries.

**Versus.** `club_sandwich`: Uses a spatial-distance kernel. Cluster sandwich covariance uses discrete cluster membership.

**Estimand.** V = (X'X)^(-1) Omega (X'X)^(-1), where Omega weights residual cross-products by spatial proximity.

**Identification.** Covariance is accumulated over spatial dependence within the selected distance cutoff.

**Run.** `method="spatial_conley"` → `statspai.regression.ols.regress`, `statspai.inference.conley.conley` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543). Requires `inference={"type":"official"}`, optionally with `confidence_level` or `alpha`. Coordinates are in degrees and `dist_cutoff` in kilometres. A panel needs `time`, `panel_unit` and `lag_cutoff` together.

**Options.** Required: `dist_cutoff`, `distance`, `kernel`, `lat`, `lon`. Optional: `definitions`, `lag_cutoff`, `lag_cutoff_cross`, `panel_unit`, `time`, `time_kernel`.

**Native arguments that change the result.** `dist_cutoff` (Distance beyond which spatial covariance is zero, in kilometers; default none; top-level option); `kernel` (Spatial distance weighting function; default uniform; top-level option); `distance` (Great-circle or alternative distance calculation; default haversine; top-level option); `lag_cutoff` (Maximum temporal dependence lag for units with time information; default None; top-level option); `lag_cutoff_cross` (Cross-unit temporal covariance lag; default None; top-level option); `time_kernel` (Time-distance covariance kernel; default bartlett; top-level option).

**Outputs.** `params`: Estimated OLS regression coefficients; `std_errors`: Conley HAC coefficient standard errors; `pvalues`: Coefficient `p_value` entries under HAC inference; `cov_params`: Full estimated spatial-HAC covariance matrix; `diagnostics`: Spatial covariance calculation diagnostics.

**Checks before reporting.** In A5, Distance cutoff and kernel: Report the adopted distance cutoff and weighting kernel. Fix the headline cutoff from the spatial reach of the shock before results. Report standard errors over a grid of cutoffs around the headline value. In a panel, set a temporal cutoff; spatial covariance at a single time omits serial correlation.

**Pitfalls.** Supply a temporal cutoff to account for noncontemporaneous correlation.

**Sources.** https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/inference/conley.py.

### `romano_wolf`

**Use when.** Several outcomes test one hypothesis (a set of labour-market outcomes of one programme, components of a wellbeing index); family-wise error control that uses the correlation among outcomes, so less conservative than `holm`.

**Versus.** `holm`: Uses joint bootstrap dependence in stepdown adjustment; Holm uses ordered marginal `p_value` entries.

**Estimand.** Stepdown family-wise-error-adjusted `p_value` entries for a jointly resampled family of coefficient tests.

**Identification.** Bootstrap resampling reflects dependence among the tested statistics.

**Run.** `method="romano_wolf"` → `StatsPAI` `statspai.mht.romano_wolf.romano_wolf` (git:ddb3b45f2d3fc649ea794aa15f8989bb10f8e543). Requires `inference={"type":"official"}`, optionally with `confidence_level` or `alpha`. Numeric `regressors` are common controls; `family` must be declared with `status="prespecified"` for confirmatory claims.

**Options.** Required: `family`, `n_boot`, `outcomes`, `seed`, `treatment`. Optional: `cluster`, `definitions`.

**Native arguments that change the result.** `n_boot` (Number of joint bootstrap draws; default 1000; top-level `n_boot`); `cluster` (Optional resampling-cluster column; default None; top-level `cluster`); `seed` (Random seed for bootstrap draws; default None; top-level `seed`); `alpha` (Nominal family-wise test size; default 0.05; from `inference.confidence_level` or `inference.alpha`).

**Outputs.** `p_rw`: Romano–Wolf adjusted values; `p_value`: Unadjusted values; `p_holm`: Holm stepdown adjusted values; `coef`: Outcome-specific treatment coefficients; `se`: Outcome-specific coefficient standard errors.

**Checks before reporting.** In A5, Completed joint bootstrap draws: Check whether any draws were discarded for unidentified coefficients. The family and the primary outcome are named before results. `n_boot` of at least 1000 for the reported `p_value` entries. A warning about discarded bootstrap draws is reported with the count.

**Pitfalls.** Bootstrap draws producing unidentified coefficients are discarded.

**Sources.** https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/mht/romano_wolf.py.

### `holm`

**Use when.** Adjust the saved `p_value` entries of separate estimates (different samples or models) directly.

**Versus.** `romano_wolf`: Applies Holm correction to saved `p_value` entries. Romano–Wolf resamples the joint distribution of the `t_statistic` values.

**Estimand.** Holm stepdown family-wise-error-adjusted `p_value` entries and associated null-rejection indicators.

**Identification.** Each supplied marginal `p_value` is valid for its individual hypothesis.

**Run.** `method="holm"` → `statsmodels` `statsmodels.stats.multitest.multipletests` (0.14.6). Requires `inference={"type":"official"}`, optionally with `confidence_level` or `alpha`. `data` is a saved result JSON; `p_values` maps hypothesis names to JSON key paths.

**Options.** Required: `family`, `p_values`. Optional: `definitions`.

**Native arguments that change the result.** `alpha` (Family-wise test size; default 0.05; from `inference.confidence_level` or `inference.alpha`); `method` (Correction method; default hs; fixed by the runner at holm; the package default hs is Holm–Šidák); `is_sorted` (Input `p_value` entries already sorted ascending; default False; fixed by the runner at False).

**Outputs.** `reject`: Corrected multiple-test rejection decisions; `pvals_corrected`: Holm-adjusted `p_value` entries; `alphacBonf`: Bonferroni-corrected family `p_value` cutoff.

**Checks before reporting.** In A5, Family-wise rejection: Compare each Holm-adjusted `p_value` with alpha. The family is named before results and every test of it is in `p_values`.

**Pitfalls.** Correction applies to the supplied `p_value` family; supply the complete family required by the inferential design.

**Sources.** https://www.statsmodels.org/v0.14.6/generated/statsmodels.stats.multitest.multipletests.html, https://doi.org/10.1111/j.2517-6161.1979.tb01084.x.
