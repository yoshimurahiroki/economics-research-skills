## Cluster-robust inference

### Analysis sequence

- A4 records the sampling design, assignment mechanism, repeated observations, shock dependence, model, target coefficient and candidate clustering dimensions and levels.
- A5 saves the adopted estimates, displays, fitted sample IDs, regressors, weights and fixed effects. The estimator's native covariance remains part of the fitted result.
- A4 chooses the inference option of the package call and A5 runs it. A6 selects the robustness and sensitivity analysis for the adopted displays. Use the smallest set of checks that bears on the economic claim. Return to A3–A5 when the inference or a diagnostic changes the identifying comparison or claim; save both specifications.

### Choose the inference unit (A4–A5)

For OLS, each cluster contributes a score `s_g = X_g' u_g`; the covariance reflects the joint variation of the regressors and disturbances. Choose the grouping so that scores in different clusters have zero covariance. The size and concentration of cluster scores determine the quality of the approximation. For IV use instrument-by-structural-residual scores; for other estimators use their own scores.

| Research design | Inference unit and covariance |
| --- | --- |
| Independent observations, such as an independently drawn cross-section | Observation-level heteroskedasticity-robust (HC) covariance |
| Policy assignment at a group level or repeated observations of the same independently sampled unit | One-way clustering at the assignment or sampling unit; when shared shocks induce dependence across those units, select the independent higher-level group |
| Nested units, such as individuals within establishments within regions | Compare the plausible levels; use the level at which cross-cluster score covariance is negligible. Nested units give one dimension |
| Repeated observations with both unit dependence and common time shocks | Two-way covariance with unit and time dimensions |
| Dependence that decays with distance or lag | Spatial Conley or an appropriate HAC covariance with the documented distance/lag definition |
| Known assignment or complex survey sampling | Design-based inference using the actual assignment probabilities or sampling units, strata, and weights |

Cluster fixed effects remove common conditional means; heterogeneous loadings on a common shock leave within-cluster dependence. Record the sampling or assignment mechanism and the level of random variation for the adopted coefficient. Compare nested score variances or use placebo regressors with the relevant assignment/dependence structure when the choice of level affects the claim. Save the `p_value` of the nested-score comparison in the result record; the economic design evidence for the level choice stays in place. These statistics go to the exhibits and the saved result, while the text states estimates and magnitudes. When both nested levels are credible and support their reference approximations, the larger standard error gives the more conservative comparison. For a level with a small number of independent groups select a suitable finite-sample procedure. Choose the grouping on the design and score dependence.

Sources: MacKinnon, Nielsen & Webb (2023), pp. 274–279, 297 (PDF 3–8, 26); Cameron & Miller (2015), pp. 4–8, 13–23 (PDF pages equal printed pages). MNW p. 274: “the scores for every cluster are uncorrelated with the scores for every other cluster.”

### Information in the fitted sample (A5)

- Record N, G, the minimum, maximum, mean and median cluster sizes N_g, and the largest cluster's fraction of N, using the actual fitted sample after missingness, singleton rules and weight restrictions. For cluster treatment record treated and control counts G_1 and G_0.
- For the adopted coefficient, examine cluster leverage, partial leverage and leave-one-cluster-out (LOCO) estimates when concentration affects inference. In unweighted OLS, residualize the target regressor on the remaining design columns. Let L_gj be the sum of squared residuals in cluster g divided by the full sum of squares. The partial leverages sum to one; effective G = 1 / sum(L_gj^2) is the MNW G*(0) measure. Equal partial leverage gives G; concentration reduces it.
- Refit the remaining design after deleting each cluster, with its fixed effects and controls; retain cluster IDs and the reason for singular or unidentified fits. For weighted or absorbed-FE models select a diagnostic implementation matching their actual weighted design. For multiple clustering dimensions record these quantities by dimension and intersections where relevant.
- Select the finite-sample procedure from the number of independent groups, the treated and control counts and the coefficient-specific information. Report G for the number of groups, effective G for the concentration of information and LOCO for influence.

Sources: MNW pp. 279–280, 282–286, 291–294, 297 (PDF 8–9, 11–15, 20–23, 26); CM pp. 24–25, 30–32.

### CV1, CV3, WCR and CR2 (A4–A5)

For applicable one-way clustered linear OLS, use CV1 with t(G−1) as the comparison and CV3 with t(G−1) plus at least one null-imposed wild cluster restricted bootstrap (WCR) test and inverted confidence interval. Use the same adopted coefficient, sample, weights and design for the comparison. When many reasonably homogeneous clusters yield the same substantive conclusion, complete this step. For concentrated leverage, few groups or materially different conclusions, select CR2 with coefficient-specific Satterthwaite degrees of freedom or a supported WCR variant.

| Procedure | Calculation and saved result |
| --- | --- |
| CV1 | Ordinary OLS cluster sandwich multiplied by `G/(G−1) × (N−1)/(N−K)`; report the actual finite-sample correction, effective K accounting for absorbed/nested fixed effects, covariance, standard error and reference t(G−1) for the coefficient. |
| CV3 | MNW equation (18): `(G−1)/G × sum_g[(beta_(-g)−beta)(beta_(-g)−beta)']`, using the full-sample coefficient as center. CV3J centers at the mean of the leave-out estimates. Save the centering, correction, actual degrees of freedom and interval. |
| WCR | Use `impose_null=TRUE`; ordinarily use Rademacher cluster weights and B≥9999 for accurate p-values when computation permits. With G clusters there are 2^G sign patterns (2^(G−1) distinct patterns for a symmetric two-sided statistic). For coarse p-value grids, consider Webb six-point weights (CM's G<10 guide) or supported enumeration. |
| CR2 | Bias-reduced sandwich; save the coefficient, SE, coefficient-specific Satterthwaite df and p-value. Form the matching t interval with the returned df. The CV3 delete-cluster formula and CR2 leverage adjustment have their own procedures. |

For WCR retain requested B, actual draws or enumeration, weight distribution, bootstrap level, variant, seed, exceptional or failed draws, imposed null, test direction, confidence level, `p_value` and inverted interval. For the CV1/CV3 comparisons, t(G−1) is the one-way OLS reference; the native Conley reference below is t(N−K). The Satterthwaite reference varies by coefficient.

**Existing implementation.** The `hdfe` runner uses pyfixest 0.60.0 with `options.vcov={"CRV3":"<cluster>"}` or CRV1 and a matching `inference.cluster`; retain the native `ssc` settings and degrees of freedom, and compare the native correction and reference to the formulas above. A compatible saved R linear model (e.g. `fixest_ols` or `ols_r`) supplies the `wild_cluster_bootstrap` path to `fwildclusterboot::boottest` 0.14.3; use `club_sandwich` with a compatible saved R model (e.g. `ols_r` / lm) for `clubSandwich::coef_test` 0.7.0. Refit a Python model using the compatible R engine with identical fitted IDs, weights, fixed effects and coefficients before R post-estimation. The WCR route saves the `p_value` and native interval endpoints when returned; record the completed draws and other bootstrap diagnostics through the compatible direct native fit when the saved summary omits them. The CR2 route returns the coefficient-test table; construct the interval from that table. Consult the [method cards](rd-iv-experiments.md#inference-clusters-space-and-multiple-outcomes) for saved-model arguments. Match the native result to the stated CV3 convention and check actual support for WCR variants and enumeration. For coefficient-level leverage and LOCO use a compatible official diagnostic through its direct interface (e.g. summclust). The general runner provides the CV3 fit via hdfe.

Sources: MNW pp. 275–276, 279, 282–290, 297 (PDF 4–5, 8, 11–19, 26); CM pp. 8–11, 24–31. MNW p. 297: “employ the CV3 CRVE and at least one variant of the restricted wild cluster (WCR) bootstrap”. CM p. 28 describes Webb's six-point weights.

### Few treated or control clusters (A4–A5)

For cluster-level treatment, both G_1 and G_0 contribute to the approximation. Atypical groups, high partial leverage or very few treated/control clusters can produce poor inference even with CV3 and WCR. For example, with 20 policy regions, compare one treated region and 19 controls with 10 treated and 10 controls. The former comparison depends on one treated region's variation; adding controls leaves that dependence in place. The WCR `p_value` is saved with the draws and the design that fixes its precision.

- With known or justified exchangeable assignment and a sharp null, use randomization inference (RI) at the assignment unit. Preserve the original strata, assignment probabilities or fixed treated counts; record the statistic, reassignments, attainable `p_value` grid and conditions for interval inversion. Average-effect and sharp-null tests have different target hypotheses. Observational policy changes with nonexchangeable timing require model-based or design-specific inference.
- For few treated groups with many suitable controls, consider Conley–Taber-type inference under the relevant common shock distribution or heteroskedasticity conditions, or synthetic control when its comparison identifies the adopted effect.
- For very few independent large groups with a common coefficient identified within each group and asymptotically Gaussian group estimates, consider Ibragimov–Müller inference on the group estimates.

Use the method whose conditions match the adopted comparison; consult the experiments and [DiD cards](did.md#inference) for native routes and their applicability. RI for a stratified experiment uses the declared assignment; descriptive treatment counts describe the groups.

Sources: MNW pp. 285–286, 288–291, 297 (PDF 14–15, 17–20, 26); CM pp. 31–32, 39. MNW p. 297: “cluster-robust inference can be quite unreliable (Section 4.3), even when it is based on CV3 or the WCR bootstrap.”

### Crossed clusters, fixed effects and other models (A4–A5)

- For two crossed dimensions A and B, scores of observations in distinct A groups and distinct B groups have zero covariance. Compute `V_A + V_B − V_A∩B` on the same fitted sample, regressors, weights and fixed effects. Save G_A, G_B and G_intersection, component covariances, actual finite-sample corrections, reference df, the original covariance and any treatment of negative eigenvalues. Clustering by intersection cells permits dependence within each cell; the two-way sum also accounts for observations sharing either dimension. A dimension with few independent groups governs the approximation. Positive-semidefinite projection addresses the covariance's numerical form.
- In multiway WCR, the `bootcluster` resampling dimension and the covariance dimensions are separate choices; save both and consider their respective G and dependence. For pairs cluster bootstrap use the sampling design: sample whole clusters with replacement, keep their rows together and give repeated copies new within-replicate IDs. Use the null-imposed WCR for applicable small-cluster coefficient tests.
- Record the treatment of nested fixed effects in K and the FE absorption or singleton rule. Cluster FE allow heterogeneous shock loadings to remain. The ordinary one-way CV1 covariance has rank at most G−1; for the joint Wald `statistic` check that the restriction covariance has full rank before using its reference distribution.
- For IV or GMM use the instrument-score covariance and a weight matrix suited to the adopted moments; a valid clustered coefficient covariance and the weight matrix for a clustered efficient GMM/J test require their respective settings. For weak identification select the procedure below.
- A4 specifies FGLS when the dependence model and economic question support its point estimate; A5 fits it. In A4 choose the robust covariance for that FGLS design and take it from the A5 fit, accounting for the quality of dependence estimation in short panels. For short nonlinear fixed-effect panels, A4 and A5 address incidental-parameter bias in the point estimator. For nonlinear models select the target (conditional or population-average effect), fitted GEE/GMM or other model score and dependence structure; use model-specific covariance or a supported score wild bootstrap. The saved linear-model WCR route serves linear regressions with additive errors.

Sources: MNW pp. 277, 280–282, 284–289, 292 (PDF 6, 9–11, 13–18, 21), eqs. (22)–(23); CM pp. 9–11, 19–23, 24–29, 32–38. MNW p. 281: “two-way clustering and clustering by the intersection of the two dimensions” have the covariance formulas in eqs. (22)–(23).

## Weak identification and assignment leniency

### Weak-IV inference (A4–A5)

- For a single observed, fixed IV and one endogenous regressor, use Anderson–Rubin (AR) inversion for the main interval at every observed first-stage strength. Use `iv_ar` for its homoskedastic independent-error model or `iv_ar_robust` for its supported dependence structures. Test the reduced form of Y−β0 D for each null value with the adopted dependence structure. Save the first-stage estimate and SE, reduced-form SE, IV coefficient and SE, consistent sample, controls and weights, and the definition of F. Keep the resulting bounded, disconnected, unbounded, real-line or empty confidence set as returned. Report the observed F and its definition; the AR procedure is fixed across F.
- For reevaluation of a published single-IV result with the first-stage F and 2SLS estimate/SE but missing microdata and the five statistics needed for AR, use the tF adjustment from its published critical values at the matching confidence level and dependence conditions. With the full five statistics AR remains the default; Conditional Wald (CW) and VtF are numerically implemented literature candidates with potential length gains. The optimal interval among these procedures remains a research question. These are direct literature/package routes; the existing ERS AR method IDs implement AR.
- For overidentified one-endogenous-regressor designs, A4–A5 choose the estimator from the model: LIML under homoskedasticity or CUE under heteroskedasticity are literature candidates; A4–A5 pair these with CLR or Kleibergen's generalized CLR for GMM, respectively. Verify the public implementation (e.g. Stata `weakiv`) for the estimation model, dependence structure, inversion grid and behavior beyond its endpoints; preserve the actual set topology. The heteroskedastic case has competing tests. AR inversion under the corresponding supported model/dependence is the alternative; an empty overidentified set supplies evidence on common-coefficient moment restrictions. The current ERS `iv_ar`/`iv_ar_robust` methods are AR routes; use a compatible direct implementation for CLR, LIML or CUE. Multiple endogenous regressors require joint or subvector tests appropriate to their target.
- Evaluate weak identification and the number/concentration of independent clusters separately. Coefficient/t-statistic bootstrap and CR2 address other sampling approximations; weak-identification-robust statistics provide confidence sets when the first stage is weak. Even AR's normal, chi-square or F approximation requires its sampling conditions; few influential observations or clusters can undermine it. Select a supported null-recentered, weak-identification-robust bootstrap of the AR or score statistic when its assumptions match the design. Retain its actual null, covariance and confidence set.

Sources: Lee & Porter (2026), PDF 13–16 (pp. 205–208); Andrews, Stock & Sun (2019), PDF 7, 23–24 (pp. 733, 749–750); Keane & Neal (2024), PDF 17, 24–25 (pp. 201, 208–209). Andrews et al. p. 750: “appropriately constructed bootstrap procedures based on identification-robust statistics may remain valid.”

### Estimated assignment leniency and many instruments (A4–A5)

For effects identified by assignment to decision makers, A4 chooses the assignment strata, the leave-out unit (independent assignment or cluster), treatment estimand and compatible estimator, and A5 fits it. The estimated leniency score uses other observations' treatment decisions and has estimation error. A4 chooses inference that accounts for construction of the instrument, many instrument/FE dimensions, heterogeneous effects and dependence across assignment units.

- For UJIVE or a compatible cluster leave-out design with heterogeneous treatment effects, adopt the corresponding heterogeneity-robust plug-in variance that accounts for many-instrument sampling variation; match the estimator, controls, leave-out rule and actual independent units. The ordinary observed-IV SE treats the instrument as fixed for the calculation.
- Assess weak identification using a jackknife-IV diagnostic designed for that statistic, such as the Mikusheva–Sun first-stage test for many instruments. For a weak-IV-robust confidence set select an appropriate jackknife null-residual test (e.g. Yap's heterogeneity-robust test using the residual from Y−β0 D) under its own sampling conditions. A single-IV VtF or AR procedure requires justified single-fixed-IV asymptotics. Use the native `iv_ar_robust` for its supported observed-IV design and the appropriate published dedicated implementation for estimated leniency/many IV; use the jackknife variance and test formulas through their dedicated implementations.
- Record the first-stage strength diagnostic and its definition, fitted IDs, controls, estimation-error variance, and the independent assignment count. Select the assignment validity and specification checks that determine the adopted claim.

Sources: Chyn, Frandsen & Leslie (2025), PDF 13–14; Goldsmith-Pinkham, Hull & Kolesár (2026), PDF 15–17, 21–23. Chyn et al. PDF 14 describe a “first-stage test statistic specifically for jackknife instrumental variables estimators”; Goldsmith-Pinkham et al. PDF 16 explain the plug-in heterogeneity-robust UJIVE formula's many-instrument term.

## Shift-share, sensitivity and simultaneous inference

In A4–A5 use the following methods for adopted shift-share estimates, sensitivity analysis from saved OLS quantities, multiple-testing families and spatial covariance. Choose the methods corresponding to the claims and dependence structure.

### Inference extension contract

- The common `research_causal.py run` schema executes the methods below through official StatsPAI **1.43.1**, [revision ddb3b45f2d3fc649ea794aa15f8989bb10f8e543](https://github.com/brycewang-stanford/StatsPAI/tree/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543), and `statsmodels.stats.multitest.multipletests`.
- Use `inference={"type":"official","confidence_level":0.95}`; `alpha` supplies the equivalent test size.
- The existing table reader accepts CSV, Parquet and Arrow IPC with explicit columns and string IDs.
- Saved-result inputs accept JSON and gzip JSON.
- Each result retains its input hash, named official functions/signatures/source hashes, actual package versions, effective options, sample information and reusable display rows.

| Method | Required options and bindings | Saved quantity |
| --- | --- | --- |
| `shift_share_inference` | `shares`, matching ordered `shocks`, `identification_basis="shocks"` or `"shares"`, baseline definitions; one `endogenous` treatment, empty `instruments`, numeric exogenous `regressors`; optional location `weights` and `cluster` | The adopted shock/location inference, Rotemberg weights, exposure concentration, and AKM/AKM0/BHJ when shock exogeneity is selected |
| `sensitivity_oster` | `r_max`, `delta`; data mode adds `treatment`; saved mode adds `input="saved_result"` and the bindings below | Exact proportional-selection adjusted coefficient, delta for a zero coefficient, identified interval and reusable calculation moments |
| `sensitivity_cinelli` | Data mode: `treatment`, numeric `regressors`, optional `benchmark`, `kd`, `ky`; saved mode: `input="saved_result"`, `term` | Partial R-squared, robustness value for the estimate and the adopted test cutoff, and native benchmark rows when data are supplied |
| `sensitivity_evalue` | Saved coefficient result in `data`; `term`, `measure`, `coefficient_scale="identity"` or `"log"`; optional native `rare`, `sd`, `delta`, `true` | E-values for the estimate and its saved interval, with the native effect-scale conversion |
| `romano_wolf` | `treatment`, `outcomes`, `n_boot`, `seed`, `family`; numeric `regressors` are common controls; optional `cluster` | Native Romano-Wolf adjusted p-values, raw p-values, Holm/Bonferroni/BH output and each outcome's actual fitted IDs |
| `specification_curve` | `treatment`, `controls` as a list of control sets, explicit `se_types`, `family`; `regressors` equals the union of control sets; optional `fe`, `subsets`, `cluster` | Every declared specification's estimate, SE, raw p-value, Holm p-value and Bonferroni simultaneous interval |
| `holm` | Saved result in `data`; `p_values` maps hypothesis names to JSON key paths; `family` | Holm adjusted p-values and rejection decisions from the saved fit |
| `spatial_conley` | `lat`, `lon`, positive `dist_cutoff`, `kernel`, `distance`; numeric `regressors`; optional panel settings below | Native OLS coefficients, complete Conley covariance and Student t intervals |
- All methods except `shift_share_inference` use empty `endogenous` and `instruments`.
- `options.definitions` carries adopted economic definitions.
- Multiple-outcome units can be supplied through `definitions.outcome_units={"outcome_column":"unit"}`; otherwise each outcome uses `spec.unit`.

### Shift-share inference

- `shift_share_inference` preserves the existing `shift_share` method and requires an explicit `identification_basis`.
- `definitions.baseline_period`, `share_population` and `identifying_variation` state the adopted exposure timing, represented population and source of exogeneity.
- The native ERS contract accepts nonnegative shares that sum to one within each location and have the same order as the finite common shock vector. `Incomplete` shares are a valid alternative design: retain the original denominator, control for S_i = sum_k s_ik (and its period interactions where needed), and use the corresponding constructed-IV and equivalent shock-level regression via a compatible official implementation. Residualize outcome and treatment on the same location controls (with S_i), take exposure-weighted shock-level means, and use shock importance weights. Verify the location-level and shock-level coefficients on the identical sample before adopting the new route. A fixed zero-shock category can represent missing exposure algebraically; count the real independent shifts for inference. Renormalizing each location to sum to one changes the instrument and the exposure-weighted comparison.
- A4 records whether shifts are externally supplied or estimated on the analysis sample. The latter require an assessment of mechanical own-observation exposure and a leave-out construction at the unit generating the own-observation link when needed, with inference appropriate to that construction. `statspai.bartik(leave_one_out=False)` executes the official IV and Rotemberg decomposition for the supplied fixed common shock vector. Use a compatible direct implementation for location-specific leave-out shifts.

- With `identification_basis="shocks"`, `statspai.ssaggregate` supplies AKM exposure-robust inference and BHJ shock aggregation.
- Set `definitions.shock_dependence="independent"` for the supplied shock units and adopt the many-shock asymptotic conditions with their recorded exposure concentration.
- Nonnegative analytic location weights follow the native weighted estimator; `options.cluster` is a location cluster, contributing a separately named diagnostic covariance on the shock route and the location clustered covariance on the shares route.
- Select the independence/dependence structure at the shock assignment unit. For shocks that are independent across known groups, aggregate normalized exposure weights within each group (w_g = sum_{k in g} w_k) and record the independent group count, group weights and effective group count = 1 / sum(w_g^2). With crossed, spatial or serial shock dependence, use the equivalent shock-level regression with the appropriate shock-level clustered, spatial or HAC covariance through a compatible official engine. The current shock route requires `definitions.shock_dependence="independent"` for mutually independent supplied shifts; its location `cluster` field addresses a different unit.
- In A6 select exposure-robust first-stage F from an appropriate shock-level regression, and shock-level balance or pre-treatment outcome and control sensitivity when the adopted identification claim depends on them. The saved BHJ HC0 SE and location diagnostics have their own reference conditions.
- With `identification_basis="shares"`, the main result uses Bartik's location HC1 covariance and Student t reference.
- A declared location cluster selects the existing official `linearmodels.iv.IV2SLS(...).fit(cov_type="clustered",debiased=True)` on the same constructed instrument, complete-case sample and positive analytic weights.
- The result records `shock_inference_selected=false` for that exposure-side contract.
- Both routes save actual shock counts, normalized exposure weights, `1/sum(s_n^2)` and each location's share HHI.

- For the shock route, the main display uses the native AKM estimate, SE and normal interval.
- `inference.akm0_confidence_set` preserves `bounded`, `union`, `real_line` or `empty` from the official null-imposed quadratic inversion.
- A union is `(-infinity, upper]` together with `[lower, infinity)`; null endpoints carry explicit unbounded flags.
- `displays.akm0` consumes those components.
- `diagnostics.shock_data` contains every shock's normalized exposure weight, residualized outcome/treatment means and shock value.
- `displays.bhj` retains the official shock-level coefficient and HC0 SE.
- In both routes, `displays.rotemberg_weights` and the complete diagnostic table retain every industry's signed weight. For share-exogeneity, use these to identify influential shares and their economic identifying variation; compare alternative share-specific IV estimates when they bear on the claim. Share-specific IVs can identify different effects with heterogeneous treatment responses, so the overidentification statistic reflects common-coefficient moment restrictions.
- For the influential shares under share exogeneity, examine the association with predetermined confounders and pretreatment outcomes and justify the share-specific exclusion restriction using the economic assignment mechanism.
- For complete shares and an intercept, the shares are collinear and the individual Rotemberg weights depend on the shock normalization. The guide recommends demeaned shocks (g_k − mean(g)); in A6 record this normalization and verify the native Rotemberg weights against the corresponding centered-shock calculation before interpreting them. A common shift added to all shocks changes the instrument by a constant and preserves the coefficient in this design. The pinned StatsPAI _rotemberg_weights formula takes the supplied raw shocks g and computes g_k z_k'WMx / sum_l(g_l z_l'WMx); it uses those values directly. Thus the raw decomposition gives the centered weights when the supplied shocks have mean zero. For complete shares with an intercept, supply the demeaned common vector to the same Bartik calculation, save the vector and both decompositions, and compare the coefficients and centered weights. The source is the pinned [Bartik implementation](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/shift_share.py).

Research guide: Borusyak, Hull & Jaravel (2025), PDF 2, 11–15, 18–19, 22. On PDF 11 they require controlling for “the sum of shares”; PDF 12 n.6 defines group-level HHI for correlated shifts; PDF 13–14 gives the equivalent shock-level regression and exposure-robust inference; PDF 18 n.9 recommends weights corresponding “to the demeaned shifts.”

Sources: [`ssaggregate`, `shift_share_se` and diagnostic extraction](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/adao_correction.py), [AKM/AKM0 and BHJ equations](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/_akm.py), [Bartik and Rotemberg decomposition](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/shift_share.py).

### Sensitivity from saved OLS quantities

In A6 select the sensitivity parameter and calculation that address the confounding mechanism of the adopted estimate.

- The existing `research.py estimate` OLS result saves `diagnostics.ols_sensitivity`: the native coefficient, classical covariance-derived SE, residual degrees of freedom, R-squared, sample IDs, outcome variance and treatment residual variance.
- The result's adopted HC1 or clustered covariance remains attached to its original estimates.
- These additional classical OLS quantities supply the linear omitted-variable-bias calculation.

- For saved Oster analysis, `data` names the long-model result and `options.baseline_result` names the short-model result.
- Supply `term`, `r_max` and `delta`.
- Both models must use an intercept, the same outcome, source hash and ordered sample, and nested exogenous columns.
- The official summary call receives both saved coefficients/R-squared values, outcome variance, the short-model residual treatment variance and the long-model residual treatment variance.
- This matches native `oster_bounds(...,moments={sigma_yy,sigma_xx,t_x})` using the saved moments.
- A prior Oster result can instead supply its `diagnostics.oster_inputs`; another saved result can use `options.summary` to record seven JSON paths named `beta_short`, `r2_short`, `beta_long`, `r2_long`, `sigma_yy`, `sigma_xx`, `t_x`.
- Numerical `r_max` is at most one and exceeds the long-model R-squared.
- Data mode calls native `oster_bounds(data,y,treat,controls,...)`; `absorb` and `absorb_controls` list existing fixed-effect columns.
- Saved bounds retain the declared proportional-selection parameter and the native exact root convention.

- For saved Cinelli-Hazlett analysis, `term` selects the saved coefficient.
- The default SE and df paths consume `diagnostics.ols_sensitivity.classical_standard_errors[term]` and `residual_df`.
- Explicit `se_key` and `df_key` record other saved JSON paths with `covariance="classical_ols"`.
- Residual df is an integer above one; `q` defaults to one.
- The pinned native `_robustness_value(t_statistic,dof,q=...,alpha=...)` returns the two robustness values; partial R-squared is `t^2/(t^2+dof)`.
- The source hash identifies this versioned helper.
- Data mode uses official `sensemakr` and preserves every benchmark row and adjusted estimate/SE/interval.

- E-value analysis retrieves the named saved coefficient and interval.
- `coefficient_scale="log"` exponentiates log RR/OR/HR coefficients and their endpoints before the native call.
- An identity-scale ratio requires its saved interval.
- OLS standardization uses explicit `sd` or the saved OLS outcome variance.
- The saved interval's level must match the requested level.
- Native `rare`, `delta` and `true` retain their scale and contrast definitions; report each E-value with its source coefficient and fitted sample.

Sources: [Oster data and summary interface](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/diagnostics/sensitivity.py), [exact Oster moments and roots](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/diagnostics/_oster.py), [Cinelli-Hazlett data and saved-statistic functions](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/diagnostics/sensemakr.py), [E-value measures and transformations](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/diagnostics/evalue.py).

### Declared families and spatial covariance

In A4–A5 select the declared family and covariance for the adopted comparisons.

- Romano-Wolf, specification curves and Holm require `family={"name":"...","status":"prespecified"}`.
- Status also accepts `exploratory` and `post_selection`.
- It is carried unchanged into inference and display metadata.
- The calculations adjust the declared finite family; `selection_adjusted=false` records adjustment scoped to the declared family.

- Romano-Wolf uses the native joint row or cluster bootstrap and studentized, recentered `t_statistic` values.
- Each outcome retains its own complete-case sample.
- `outcomes` contains the common schema's `outcome` and at least one other distinct column.
- Every requested draw must identify the treatment contrasts; a native discarded-draw response stops this execution.

- The specification family is the Cartesian product of `controls`, `fe`, `se_types` and `subsets`.
- `se_types` explicitly lists `nonrobust`, `hc1` or `cluster`; a cluster column requires that family member.
- `subsets` maps labels to complete zero/one inclusion columns, with null selecting the full input.
- Outcomes stay on their declared scale.
- For M members, the official `spec_curve` receives `alpha/M` once and computes Bonferroni simultaneous endpoints.
- `multipletests(method="holm")` adjusts the stored `p_raw` values.
- Every declared member must be estimable.
- Saved per-specification records identify eligible IDs and native fitted counts; absorbed-FE members expose `included_ids_available=false` because the native curve response supplies aggregate counts after singleton removal.
- Ordinary members save their fitted IDs.
- All specification rows, choices and native diagnostics are retained.

- Conley coordinates are in degrees; `dist_cutoff` is kilometres.
- Spatial `kernel` is `uniform` or `bartlett`, and `distance` is `haversine` or `planar`.
- A panel additionally records `time`, `panel_unit` and `lag_cutoff` together, with optional `time_kernel` and `lag_cutoff_cross`.
- The native default cross-unit lag bandwidth is zero; within-unit temporal dependence uses its separately declared bandwidth.
- The official `regress` fit and `conley` call share one recorded complete-case sample.
- The full covariance and native `t(n-k)` interval are saved.
- The existing `iv_ar_robust` continues to supply `F.effective` and AR confidence sets, while the existing saved-model `wild_cluster_bootstrap` and `club_sandwich` paths retain their separate bootstrap/CR2 contracts.

Sources: [Romano-Wolf](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/mht/romano_wolf.py), [specification curve](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/robustness/spec_curve.py), [Holm official interface](https://www.statsmodels.org/v0.14.6/generated/statsmodels.stats.multitest.multipletests.html), [Conley covariance and inference](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/inference/conley.py).
