<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/causal-models/inference.md SECTION` (its number or title).

- Cluster-robust inference
  - Analysis sequence
  - Choose the inference unit (A4–A5)
  - Finite-population inference for a binary treatment (A4–A5)
  - Information in the fitted sample (A5)
  - CV1, CV3, WCR and CR2 (A4–A5)
  - Few treated or control clusters (A4–A5)
  - Crossed clusters, fixed effects and other models (A4–A5)
- Weak identification and assignment leniency
  - Weak-IV inference (A4–A5)
  - Estimated assignment leniency and many instruments (A4–A5)
- Shift-share, sensitivity and simultaneous inference
  - Inference extension contract
  - Shift-share inference
  - Sensitivity from saved OLS quantities
  - Declared families and spatial covariance
- Models defined by moment inequalities
  - Derive the moment functions
  - Statistics and critical values
  - Inversion and numerical computation
  - Misspecification and diagnostics
- Factorial experiments
<!-- END GENERATED CONTENTS -->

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

For event studies examine spatial correlation in event dates before adopting the covariance estimator; with nearby units sharing event dates or outcome shocks consider Conley covariance or Driscoll–Kraay covariance allowing arbitrary within-cluster correlation and across-unit correlation decaying in calendar time, recording the spatial and temporal distances and accounting for the resulting reduction in independent clusters (Miller 2023, p. 222).

Cluster fixed effects remove common conditional means; heterogeneous loadings on a common shock leave within-cluster dependence. Record the sampling or assignment mechanism and the level of random variation for the adopted coefficient. Compare nested score variances or use placebo regressors when the choice of level affects the claim; apply the tests below. Save the `p_value` of the nested-score comparison in the result record; the economic design evidence for the level choice stays in place. These statistics go to the exhibits and the saved result, while the text states estimates and magnitudes. When both nested levels are credible and support their reference approximations, the larger standard error gives the more conservative comparison. For a level with a small number of independent groups select a suitable finite-sample procedure. Choose the grouping on the design and score dependence.

For one coefficient, take the empirical difference between the coarse and fine score variances (equation 16), divide by its estimated standard deviation, and compare with N(0,1) or a wild cluster bootstrap distribution under the fine-clustering null against the one-sided alternative of greater coarse variance; test adjacent plausible levels successively from fine to coarse and record the first nonrejection as the test-based candidate (MacKinnon et al. 2023, p. 278–279, 294–295).
Use the Ibragimov–Müller level test when the same parameter can be estimated separately in every coarse cluster, and Cai's randomization test when both the number of coarse clusters and the number of fine clusters within each are small (MacKinnon et al. 2023, p. 278–279).

Add an artificial regressor to the original model, draw it anew in each experiment with dependence at the candidate assignment level (a balanced placebo treatment with roughly half the clusters treated, or a continuous regressor with within-cluster or serial correlation), and perform the coefficient test at nominal size alpha (MacKinnon et al. 2023, p. 280, 296).
Tabulate the rejection frequencies by clustering level and inferential procedure against the nominal size; use 10,000 experiments at 5 percent with 999 WCR draws per experiment as a calculation benchmark (MacKinnon et al. 2023, p. 296–297).

Sources: MacKinnon, Nielsen & Webb (2023), pp. 274–279, 297 (PDF 3–8, 26); Cameron & Miller (2015), pp. 4–8, 13–23 (PDF pages equal printed pages). MNW p. 274: “the scores for every cluster are uncorrelated with the scores for every other cluster.”

### Finite-population inference for a binary treatment (A4–A5)

- For the population average treatment effect with two fixed potential outcomes per individual, specify two stages of sampling and the distribution of assignment probabilities across clusters; obtain the cluster and within-cluster sampling probabilities q and p from the population counts and the sampling design (Abadie et al. 2023, pp. 8–11).
- With m population clusters of sizes n_g, check the least-squares approximation using bounded potential outcomes, increasing mq, a strictly positive lower bound on p min(n_g) and bounded max(n_g)/min(n_g); for cluster fixed effects check that mq/(pn/m) tends to zero and that the support of assignment probabilities lies in a closed subinterval of (0,1), along with the regularity conditions of the respective theorems (Abadie et al. 2023, pp. 11–12, 23–24).
- Characterize the distribution of cluster assignment probabilities A_g by its mean μ and variance σ²: random assignment has σ²=0, partially clustered assignment has 0<σ²<μ(1−μ), and clustered assignment has σ²=μ(1−μ) (Abadie et al. 2023, pp. 10–11).
- For independent unit sampling and assignment use the heteroskedasticity-robust variance for a small sampling fraction; for a large sampling fraction and heterogeneous treatment effects use the Neyman finite-population correction, estimating its terms with the design-based method of Abadie et al. (2020) (Abadie et al. 2023, pp. 31–34).
- Under clustered sampling use the conventional cluster variance for small q or a sufficiently sparse sample within clusters; the excess normalized variance is pq Σ_g n_g²(τ_g−τ)²/n (Abadie et al. 2023, pp. 14–17, 32).
- With partially clustered assignment, a substantial fraction of population clusters in the sample and enough treated and control observations per cluster to estimate cluster effects, use causal cluster variance (CCV) or the two-stage cluster bootstrap (TSCB) (Abadie et al. 2023, pp. 17–18, 32–33).
- For CCV with q=1, randomly split the sample, estimate the intercept and overall and cluster treatment effects in one part, then center the scores in the other part and subtract the split-induced second-moment term and add the within-cluster sampling correction of equation (13) in [ECON-14](../../../econ-knowledge/references/chapters/10-econometrics.md#econ-14). Substitute the overall treatment effect for a cluster with constant treatment in the relevant part and average variances across repeated splits (Abadie et al. 2023, pp. 18–20).
- For a sample of clusters, combine CCV(1) and the conventional cluster variance with weights q̂ and 1−q̂, where q̂ is the ratio of sampled to population clusters (Abadie et al. 2023, pp. 20–21).
- For TSCB, draw a nonreplacement sample of clusters from a pseudo-population at rate q, assign each selected cluster a treatment fraction drawn from the empirical distribution of fractions and resample the corresponding treated and control counts with replacement inside that cluster; refit the specified OLS or FE regression and take the standard deviation of the replicated coefficients (Abadie et al. 2023, pp. 21–22).
- For cluster fixed effects under partially clustered assignment, form the convex combination of the cluster and HC variances from the same within-cluster fit with weight λ̂=1−q̂ mean(b_g)²/mean(b_g²) on the cluster variance, b_g=W̄_g(1−W̄_g), as in equation (20), or use TSCB (Abadie et al. 2023, pp. 23–27, 33).
- Use the finite-population OLS decomposition in [ECON-14](../../../econ-knowledge/references/chapters/10-econometrics.md#econ-14) to judge the direction of the HC variance discrepancy and the magnitude of the nonnegative excess cluster variance (Abadie et al. 2023, pp. 12–17).
- Select CCV or TSCB with the precision of the cluster-specific treatment-effect estimates in view; TSCB performed well across the simulation designs, and the accuracy of the analytic correction depends on the number of observations within clusters (Abadie et al. 2023, pp. 17–18, 28–31).

CCV and TSCB require external implementations of the cited formulas and resampling scheme. Check their calculation against the sampling fractions and assignment model.

### Information in the fitted sample (A5)

- Record N, G, the minimum, maximum, mean and median cluster sizes N_g, and the largest cluster's fraction of N, using the actual fitted sample after missingness, singleton rules and weight restrictions. For cluster treatment record treated and control counts G_1 and G_0. When G is small or the size distribution is unusual, tabulate all cluster sizes or display a histogram, box plot or empirical distribution function (MacKinnon et al. 2023, p. 291, 297).
- For the adopted coefficient, examine cluster leverage, partial leverage and leave-one-cluster-out (LOCO) estimates when concentration affects inference. In unweighted OLS, residualize the target regressor on the remaining design columns. Let L_gj be the sum of squared residuals in cluster g divided by the full sum of squares. The partial leverages sum to one; effective G = 1 / sum(L_gj^2) is the MNW G*(0) measure. Equal partial leverage gives G; concentration reduces it. Compare each cluster leverage, the sum of its hat diagonals, with the mean K/G to detect unusually large or extreme clusters (MacKinnon et al. 2023, p. 279, 292).

For models with cluster fixed effects retain G*_j(0); for models omitting these effects also calculate the worst-case equicorrelation measure G*_j(1) = (sum_g v_g)^2 / sum_g v_g^2 with v_g = (sum_i x̃_gij)^2, where x̃ is the residualized target regressor (MacKinnon et al. 2023, p. 292).
For small G tabulate cluster-specific sizes, leverages, partial leverages and LOCO coefficients; for larger G plot the empirical distribution functions of sizes and both leverages rescaled to sum to unity, using a vertical line at 1/G as the benchmark for perfect balance (MacKinnon et al. 2023, p. 292, 295).
- Refit the remaining design after deleting each cluster, with its fixed effects and controls; retain cluster IDs and the reason for singular or unidentified fits. For weighted or absorbed-FE models select a diagnostic implementation matching their actual weighted design. For multiple clustering dimensions record these quantities by dimension and intersections where relevant.
- Select the finite-sample procedure from the number of independent groups, the treated and control counts and the coefficient-specific information. Report G for the number of groups, effective G for the concentration of information and LOCO for influence. Judge the number and heterogeneity of clusters jointly: the paper gives examples of good approximations with 20 clusters and poor ones with 200 or more, so assess designs with 42 or 50 clusters on the same criteria; fixed-G CV1 theory requires equal cluster sizes M and a central limit theorem for the within-cluster scores scaled by M^(-1/2), a condition ruling out ordinary random-effects and common-factor score processes (MacKinnon et al. 2023, p. 282–285).

- For finite-population inference record the population and sample cluster counts and sizes, p and q; determine q from the population records (Abadie et al. 2023, pp. 9–13, 21).
- Tabulate treated and control counts and treatment fractions by cluster, and examine the distribution of fractions and the number of clusters with both treatment states (Abadie et al. 2023, pp. 10–11, 17, 21).
- Estimate the cluster treatment effects in clusters with both treatment states and calculate the size-squared weighted dispersion of those effects about the overall effect to assess the excess cluster variance in equation (7) (Abadie et al. 2023, pp. 15–17).
- Compare HC, cluster, CCV and TSCB standard errors for the same OLS or FE coefficient; in simulations record the repeated-sampling standard deviation with the specified p, q and assignment distribution (Abadie et al. 2023, pp. 7–8, 27–31).

Sources: MNW pp. 279–280, 282–286, 291–294, 297 (PDF 8–9, 11–15, 20–23, 26); CM pp. 24–25, 30–32.

### CV1, CV3, WCR and CR2 (A4–A5)

For applicable one-way clustered linear OLS, use CV1 with t(G−1) as the comparison and CV3 with t(G−1) plus at least one null-imposed wild cluster restricted bootstrap (WCR) test and inverted confidence interval. Use the same adopted coefficient, sample, weights and design for the comparison. When many reasonably homogeneous clusters yield the same substantive conclusion, complete this step. For material discrepancies between CV3 and WCR, concentrated leverage, or even balanced designs with G ≤ 12, G_1 ≤ 6 or G_0 ≤ 6, examine additional WCR variants and the alternative critical values below (MacKinnon et al. 2023, p. 289–290, 297).

| Procedure | Calculation and saved result |
| --- | --- |
| CV1 | Ordinary OLS cluster sandwich multiplied by `G/(G−1) × (N−1)/(N−K)`; report the actual finite-sample correction, effective K accounting for absorbed/nested fixed effects, covariance, standard error and reference t(G−1) for the coefficient. |
| CV3 | MNW equation (18): `(G−1)/G × sum_g[(beta_(-g)−beta)(beta_(-g)−beta)']`, using the full-sample coefficient as center. CV3J centers at the mean of the leave-out estimates. Save the centering, correction, actual degrees of freedom and interval. |
| WCR | Use `impose_null=TRUE`; ordinarily use Rademacher cluster weights and B≥9999 for accurate p-values when computation permits. With G clusters there are 2^G sign patterns (2^(G−1) distinct patterns for a symmetric two-sided statistic). For coarse p-value grids, consider Webb six-point weights (CM's G<10 guide) or supported enumeration. |
| CR2 | Bias-reduced sandwich using scores X_g' M_gg^(-1/2) û_g, with M_gg = I − X_g (X'X)^(-1) X_g'; partial out cluster fixed effects using within-cluster deviations for the leverage adjustment (MacKinnon et al. 2023, p. 275–276). Save the coefficient, SE, coefficient-specific Satterthwaite df and `p_value`. Form the matching t interval with the returned df. The CV3 delete-cluster formula and CR2 leverage adjustment have their own procedures. |

For WCR retain requested B, actual draws or enumeration, weight distribution, bootstrap level, variant, seed, exceptional or failed draws, imposed null, test direction, confidence level, `p_value` and inverted interval. For the CV1/CV3 comparisons, t(G−1) is the one-way OLS reference; the native Conley reference below is t(N−K). The Satterthwaite reference varies by coefficient.

The four WCR variants combine restricted scores or transformed restricted scores with CV1 or CV3 studentization; consider the three newer variants when regressors are numerous or cluster sizes unequal (MacKinnon et al. 2023, p. 289).
For a symmetric bootstrap distribution of the studentized coefficient count draws with absolute values exceeding the observed absolute statistic; for biased estimators and asymmetric distributions use twice the smaller of the upper and lower tail fractions of the signed statistic (MacKinnon et al. 2023, p. 286).
Inspect the empirical distributions of bootstrapped coefficients and statistics: multiple modes in pairs resamples or a bimodal WCR distribution with very few treated clusters suggest poor finite-sample performance (MacKinnon et al. 2023, p. 287, 289).

For alternative critical values use CV2 or CV3 with Bell–McCaffrey coefficient-specific Satterthwaite degrees of freedom under spherical disturbances, or Imbens–Kolesár CV2 under an equicorrelated random-effects model with intra-cluster correlation estimated from residuals in models omitting cluster fixed effects (MacKinnon et al. 2023, p. 289–290).
Also consider Young's inflation of the CV1 standard error with estimated degrees of freedom and, for multiple restrictions, Pustejovsky–Tipton's Hotelling T² approximation with estimated degrees of freedom (MacKinnon et al. 2023, p. 290).

**Existing implementation.** The `hdfe` runner uses pyfixest 0.60.0 with `options.vcov={"CRV3":"<cluster>"}` or CRV1 and a matching `inference.cluster`; retain the native `ssc` settings and degrees of freedom, and compare the native correction and reference to the formulas above. A compatible saved R linear model (e.g. `fixest_ols` or `ols_r`) supplies the `wild_cluster_bootstrap` path to `fwildclusterboot::boottest` 0.14.3; use `club_sandwich` with a compatible saved R model (e.g. `ols_r` / lm) for `clubSandwich::coef_test` 0.7.0. Refit a Python model using the compatible R engine with identical fitted IDs, weights, fixed effects and coefficients before R post-estimation. The WCR route saves the `p_value` and native interval endpoints when returned; record the completed draws and other bootstrap diagnostics through the compatible direct native fit when the saved summary omits them. The CR2 route returns the coefficient-test table; construct the interval from that table. Consult the [method cards](rd-iv-experiments.md#inference-clusters-space-and-multiple-outcomes) for saved-model arguments. Match the native result to the stated CV3 convention and check actual support for WCR variants and enumeration. For coefficient-level leverage and LOCO use a compatible official diagnostic through its direct interface (e.g. summclust). The general runner provides the CV3 fit via hdfe.

Sources: MNW pp. 275–276, 279, 282–290, 297 (PDF 4–5, 8, 11–19, 26); CM pp. 8–11, 24–31. MNW p. 297: “employ the CV3 CRVE and at least one variant of the restricted wild cluster (WCR) bootstrap”. CM p. 28 describes Webb's six-point weights.

### Few treated or control clusters (A4–A5)

For cluster-level treatment, both G_1 and G_0 contribute to the approximation. Atypical groups, high partial leverage or very few treated/control clusters can produce poor inference even with CV3 and WCR. For example, with 20 policy regions, compare one treated region and 19 controls with 10 treated and 10 controls. The former comparison depends on one treated region's variation; adding controls leaves that dependence in place. The WCR `p_value` is saved with the draws and the design that fixes its precision. When very few treated clusters make WCR unreliable, try the ordinary restricted wild bootstrap WR as an additional comparison (MacKinnon et al. 2023, p. 287–289).

- With known or justified exchangeable assignment and a sharp null, use randomization inference (RI) at the assignment unit. Preserve the original strata, assignment probabilities or fixed treated counts; record the statistic, reassignments, attainable `p_value` grid and conditions for interval inversion. Average-effect and sharp-null tests have different target hypotheses. Observational policy changes with nonexchangeable timing require model-based or design-specific inference. Enumerate the feasible assignments when their number permits; for large sets draw, for example, 99,999 distinct reassignments, allowing repeated draws when the draw count is small relative to the assignment set (MacKinnon et al. 2023, p. 291).
- For few treated groups with many suitable controls, consider Conley–Taber-type inference under the relevant common shock distribution or heteroskedasticity conditions, or synthetic control when its comparison identifies the adopted effect.
- For very few independent large groups with a common coefficient identified within each group and asymptotically Gaussian group estimates, consider Ibragimov–Müller inference on the group estimates: calculate sqrt(G) × (mean(beta_g) − beta_0) / sd(beta_g) using the sample standard deviation and refer it to t(G−1), combining independent clusters where necessary to identify the same coefficient in each group (MacKinnon et al. 2023, p. 283).

For homogeneous clusters use coefficient-based RI-beta or studentized RI-t, even with one treated cluster; when treated clusters are systematically larger or smaller than average, prefer RI-t and assess the much greater number of clusters needed for accuracy (MacKinnon et al. 2023, p. 291).
For approximate randomization on cluster estimators combine clusters to obtain treated and untreated observations in each independent group; for heterogeneous clusters consider Hagemann's procedure when both treated and control counts are at least four, or Hu–Spamann RI-t when one cluster is exceptionally large (MacKinnon et al. 2023, p. 291).

Use the method whose conditions match the adopted comparison; consult the experiments and [DiD cards](did.md#inference) for native routes and their applicability. RI for a stratified experiment uses the declared assignment; descriptive treatment counts describe the groups.

Sources: MNW pp. 285–286, 288–291, 297 (PDF 14–15, 17–20, 26); CM pp. 31–32, 39. MNW p. 297: “cluster-robust inference can be quite unreliable (Section 4.3), even when it is based on CV3 or the WCR bootstrap.”

### Crossed clusters, fixed effects and other models (A4–A5)

- For two crossed dimensions A and B, scores of observations in distinct A groups and distinct B groups have zero covariance. Compute `V_A + V_B − V_A∩B` on the same fitted sample, regressors, weights and fixed effects. Save G_A, G_B and G_intersection, component covariances, actual finite-sample corrections, reference df, the original covariance and any treatment of negative eigenvalues. Clustering by intersection cells permits dependence within each cell; the two-way sum also accounts for observations sharing either dimension. A dimension with few independent groups governs the approximation. Positive-semidefinite projection addresses the covariance's numerical form. When the intersection term is asymptotically negligible under the adopted two-way asymptotics, use V_A + V_B as an alternative to eigenvalue correction for an indefinite matrix (MacKinnon et al. 2023, p. 281).
- In multiway WCR, the `bootcluster` resampling dimension and the covariance dimensions are separate choices; save both and, for one-way WCR with a two-way covariance, resample by the dimension with the smallest G (MacKinnon et al. 2023, p. 294). For nonlinear models consider the pairs cluster bootstrap: draw G whole clusters independently with replacement and probability 1/G each, keep their rows together and give copies new within-replicate IDs (MacKinnon et al. 2023, p. 287). Center each bootstrap studentized coefficient at the full-sample coefficient and use bootstrap-standard-deviation or percentile-t intervals (MacKinnon et al. 2023, p. 287). Use the null-imposed WCR for applicable small-cluster coefficient tests.
- Record the treatment of nested fixed effects in K and the FE absorption or singleton rule. Cluster FE allow heterogeneous shock loadings to remain. The ordinary one-way CV1 covariance has rank at most G−1; for the joint Wald `statistic` check that the restriction covariance has full rank before using its reference distribution. With r restrictions, fixed G > r, equal cluster sizes and a within-cluster score CLT, compare (G−r)W/[r(G−1)] with F(r,G−r); prefer supported WCR for finite-sample Wald inference (MacKinnon et al. 2023, p. 285).
- For IV or GMM use the instrument-score covariance and a weight matrix suited to the adopted moments; a valid clustered coefficient covariance and the weight matrix for a clustered efficient GMM/J test require their respective settings. For weak identification select the procedure below. For fixed-G GMM with approximately equal cluster sizes and the within-cluster CLT, use Hwang’s modified Student and Fisher statistics; for maximum likelihood use the inverse Hessian on both sides of the sum of outer products of cluster score sums (MacKinnon et al. 2023, p. 285–286).
- A4 specifies FGLS when the dependence model and economic question support its point estimate; A5 fits it. In A4 choose the robust covariance for that FGLS design and take it from the A5 fit, accounting for the quality of dependence estimation in short panels. For short nonlinear fixed-effect panels, A4 and A5 address incidental-parameter bias in the point estimator. For nonlinear models select the target (conditional or population-average effect), fitted GEE/GMM or other model score and dependence structure; use model-specific covariance or a supported score wild bootstrap. The saved linear-model WCR route serves linear regressions with additive errors.

Sources: MNW pp. 277, 280–282, 284–289, 292 (PDF 6, 9–11, 13–18, 21), eqs. (22)–(23); CM pp. 9–11, 19–23, 24–29, 32–38. MNW p. 281: “two-way clustering and clustering by the intersection of the two dimensions” have the covariance formulas in eqs. (22)–(23).

## Weak identification and assignment leniency

### Weak-IV inference (A4–A5)

- For a single observed, fixed IV and one endogenous regressor, use Anderson–Rubin (AR) inversion for the main interval at every observed first-stage strength. Use `iv_ar` for its homoskedastic independent-error model or `iv_ar_robust` for its supported dependence structures. Test the reduced form of Y−β0 D for each null value with the adopted dependence structure. Save the first-stage estimate and SE, reduced-form SE, IV coefficient and SE, consistent sample, controls and weights, and the definition of F. Keep the resulting bounded, disconnected, unbounded, real-line or empty confidence set as returned. Report the observed F and its definition; the AR procedure is fixed across F.
- For reevaluation of a published single-IV result with the first-stage F and 2SLS estimate/SE but missing microdata and the five statistics needed for AR, use the tF adjustment from its published critical values at the matching confidence level and dependence conditions as a limited-statistics reanalysis. The t+F+AR procedure and the tF and VtF critical-value adjustments retain power asymmetry; for a new single-IV study use AR for inference, replacing the conventional 2SLS Student reference procedure (Keane and Neal 2024, p. 199–201, 210). Conditional Wald is a separate literature comparison.
- For the single-IV reanalysis, calculate F=(π̂/s_π)², recover C=(s_δ²+β̂²s_π²−π̂²s_β²)/(2β̂), and set r̂=(C−β̂s_π²)/(|π̂|s_βs_π); obtain C directly from the fitted first stage and reduced form when β̂=0 (Lee and Porter 2026, pp. 197–202).
- Regard F and r̂ as random statistics and use the weak-IV reference distribution over the population strength E[F] and degree of endogeneity ρ (Lee and Porter 2026, pp. 197–200).
- For a bounded asymptotic 95% AR set compare its length with 2×1.96×s_β; calculate the ratio sqrt(1−1.96²(1−r̂²)/F)/(1−1.96²/F) as in [ECON-15](../../../econ-knowledge/references/chapters/10-econometrics.md#econ-15) (Lee and Porter 2026, pp. 203–205).
- For the 95% tF procedure use the tabulated multiplier throughout its domain; at F≥104.67 its value is 1.96, and each prespecified AR or tF procedure retains its own reference distribution (Lee and Porter 2026, pp. 205–209).
- To calculate Conditional Wald and VtF sets use the five statistics to evaluate the respective critical value for each candidate coefficient, invert numerically and refine the grid to establish endpoint accuracy (Lee and Porter 2026, pp. 206–208).
- Compare AR, tF, Conditional Wald and VtF at the same coverage level; the numerical comparisons show shorter CW and VtF intervals in many cases, particularly at small F. Use verified external implementations for CW and VtF (Lee and Porter 2026, pp. 207–208, 211).

- For overidentified one-endogenous-regressor designs, pair LIML with CLR under homoskedasticity, or CUE with Kleibergen’s generalized CLR under heteroskedasticity; use CUE for the point estimate and invert the conditional test for the confidence set (Keane and Neal 2024, p. 208–209). At each nonzero null β₀, replace Y by Y−β₀D and reestimate CUE to obtain the generalized CLR; refine the inversion grid where needed, allowing for the extra computation time (Keane and Neal 2024, p. 208). Verify the public implementation (e.g. Stata `weakiv`) for the estimation model, dependence structure, inversion grid and behavior beyond its endpoints; preserve the actual set topology. AR supplies a lower-efficiency comparison under the corresponding supported model and dependence. The current ERS `iv_ar`/`iv_ar_robust` methods are AR routes; use a compatible external implementation for CLR, LIML or CUE. Multiple endogenous regressors require joint or subvector tests appropriate to their target.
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

- The common `skills/econ-data/scripts/research_causal.py run` schema executes the methods below through official StatsPAI **1.43.1**, [revision ddb3b45f2d3fc649ea794aa15f8989bb10f8e543](https://github.com/brycewang-stanford/StatsPAI/tree/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543), and `statsmodels.stats.multitest.multipletests`.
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
- The native ERS contract accepts nonnegative shares that sum to one within each location and have the same order as the finite common shock vector. `Incomplete` shares are a valid alternative design: construct the IV with the original denominator and the [path-specific controls](rd-iv-experiments.md#shift-share-designs) (Borusyak et al. 2025, p. 191, 197, 200). For the shock path residualize outcome and treatment on the same location controls (with S_i), take exposure-weighted shock-level means, and use shock importance weights in the equivalent regression via a compatible official implementation. Verify the location-level and shock-level coefficients on the identical sample before adopting the new route. A fixed zero-shock category can represent missing exposure algebraically; count the real independent shifts for inference. Renormalizing each location to sum to one changes the instrument and the exposure-weighted comparison.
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
- For the overall instrument and shares with large Rotemberg weights, examine pre-period outcome changes, beginning-of-period characteristics and contemporaneous changes in placebo outcomes outside the causal reach of treatment, using the adopted controls (Borusyak et al. 2025, p. 198). Pre-trend balance is more likely when shares have changed drastically since the pre-period or similar shifts were absent then; where past treatment affects pre-period outcomes, control for lagged treatment and repeat the balance and causal regressions (Borusyak et al. 2025, p. 198, 201).
- For complete shares and an intercept, the shares are collinear and the individual Rotemberg weights depend on the shock normalization. The guide recommends demeaned shocks (g_k − mean(g)); in A6 record this normalization and verify the native Rotemberg weights against the corresponding centered-shock calculation before interpreting them. A common shift added to all shocks changes the instrument by a constant and preserves the coefficient in this design. The pinned StatsPAI _rotemberg_weights formula takes the supplied raw shocks g and computes g_k z_k'WMx / sum_l(g_l z_l'WMx); it uses those values directly. Thus the raw decomposition gives the centered weights when the supplied shocks have mean zero. For complete shares with an intercept, supply the demeaned common vector to the same Bartik calculation, save the vector and both decompositions, and compare the coefficients and centered weights. The source is the pinned [Bartik implementation](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/shift_share.py).

Research guide: Borusyak, Hull & Jaravel (2025), PDF 2, 11–15, 18–19, 22. On PDF 11 they require controlling for “the sum of shares”; PDF 12 n.6 defines group-level HHI for correlated shifts; PDF 13–14 gives the equivalent shock-level regression and exposure-robust inference; PDF 18 n.9 recommends weights corresponding “to the demeaned shifts.”

Sources: [`ssaggregate`, `shift_share_se` and diagnostic extraction](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/adao_correction.py), [AKM/AKM0 and BHJ equations](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/_akm.py), [Bartik and Rotemberg decomposition](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/bartik/shift_share.py).

### Sensitivity from saved OLS quantities

In A6 select the sensitivity parameter and calculation that address the confounding mechanism of the adopted estimate.

- The existing `skills/econ-data/scripts/research.py estimate` OLS result saves `diagnostics.ols_sensitivity`: the native coefficient, classical covariance-derived SE, residual degrees of freedom, R-squared, sample IDs, outcome variance and treatment residual variance.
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

## Models defined by moment inequalities

Use the following procedure at A4–A6 for restrictions of the form E[m(W,θ)] ≤ 0. Execute the selected statistic and critical-value calculation in the research's own estimation procedure.

For perfect collinearity in the linear conditional mean, compute A=E[X′X], b=E[X′Y] and the identified set A⁺b+ker A using the Moore–Penrose inverse; evaluate predictions or other linear functionals on this affine set (Kline and Tamer 2023, p. 131–132).

For an interval outcome [Y_L,Y_U] impose E[Y_L|X] ≤ Xβ ≤ E[Y_U|X] in the linear conditional mean model (Kline and Tamer 2023, p. 133).

### Derive the moment functions

- Begin with single feasible additions and deletions in a discrete choice problem; adding deviations involving several choices enlarges the number k of inequalities rapidly, calling for inference valid with k large relative to the sample size n (Canay et al. 2026, p. 5–6).
- Use demand and supply estimates to calculate the variable profit differential at the observed and alternative choices; Assumption 3.1 writes the estimated differential as the conditional expected differential given the decision maker's information plus U, with E[U|D, information]=0, where D denotes the observed choice. Assign any remaining choice-related error to the structural error (Canay et al. 2026, p. 5–7).
- Parameterize sunk costs known at the time of choice as an actor-specific mean θ_s plus a mean-zero structural error V_ij; use X_ij′θ_s when the question calls for systematic cost heterogeneity (Canay et al. 2026, p. 6–7).
- For instruments Z impose E[U|Z,D]=0 for each value of D and E[V_ij|Z]=0; the second restriction permits selection on V_ij (Canay et al. 2026, p. 7).
- Specify a known bound V≥0 on |E[V_ij|Z,D]|; support in [−V,V] suffices, and conditional independence of V_ij and D given Z gives V=0. Use V directly in the moment functions, with sensitivity to economically plausible values (Canay et al. 2026, p. 7–9, 19–20).
- With D=1 for an offered product and Δr̂ the estimated variable profit gain from the feasible deviation, construct the lower and upper cost restrictions as m_l=((Δr̂−θ)(1−D)−VD)h(Z) and m_u=((Δr̂+θ)D−V(1−D))h(Z), for each nonnegative h. Write the resulting unconditional moments as known functions of data and θ; represent equality restrictions by two opposing inequalities or use a statistic for equalities and inequalities (Canay et al. 2026, p. 3–4, 8–9).
- When the conditional expectation of structural error admits a parameterization, enrich the cost function or use a control function, bounding any remaining structural component; differencing across opposite decisions eliminates the error when its realizations coincide across that dimension and the cost parameters survive differencing. For a range of plausible bounds consider the misspecification-robust set below (Canay et al. 2026, p. 10).
- A parametric model of structural errors accommodates unbounded errors in binary choice models; combining exogeneity and payoff inequalities with a least favorable distribution of structural errors is another approach, with greater computational demands (Canay et al. 2026, p. 10).
- With error-free profit differentials, a known conditional distribution of structural errors and complete information, simulate the probability of each observed strategy profile being the unique equilibrium and the probability of it being among the equilibria. Bound its observed conditional frequency between the corresponding probabilities, imposing joint equilibrium feasibility for sharp bounds (Canay et al. 2026, p. 7, 10).
- In a static game use computable necessary conditions for equilibrium to construct candidate outcome regions before enumeration; retain the corresponding probability inequalities. Establish which class of latent sets is core-determining by checking that its inequalities imply the entire containment system, using a transport feasibility check when the supports are finite (Aradillas-López 2020, pp. 142–143, 162).
- In a two-stage offering and Nash–Bertrand pricing model, invert pricing first-order conditions for marginal costs; when demand and cost shocks are realized after offering, use residuals from offered products to model shocks of unoffered products, draw shocks and solve prices for both portfolios to obtain expected profit differences. Treat unmodeled differences as structural error (Canay et al. 2026, p. 18–19).
- Choose h from a constant, nonnegative shifter or subgroup indicator, examining the exogeneity of instruments and the bound V jointly; own or rival characteristics and demand or cost shifters must satisfy the conditional restrictions above. Averages over subsamples correspond to instrument choices (Canay et al. 2026, p. 20–22).
- Retain moments bearing on the parameters of interest, omitting identically zero moments such as lower cost bounds for always-offered products under h=1; impose the parameter-space restrictions of economic theory (Canay et al. 2026, p. 19–20).

- Treat an observed outcome interval S as a random closed set; constrain each candidate outcome distribution by P(Y∈K|X)≤P(S∩K≠∅|X) for every compact K, using random-set selection or transport feasibility (Kline and Tamer 2023, p. 136).
- For generalized IV derive S_θ(Y,Z)={e:f_θ(Y,Z,e)=0}; under independence require a single error distribution satisfying the selection inequalities conditional on Z, or under conditional mean zero require zero in the conditional Aumann expectation of S_θ (Kline and Tamer 2023, p. 137).
- In a binary response model Y=1{ε≤Xβ}, impose conditional median zero with a strictly increasing conditional CDF in a neighborhood of zero and normalize scale; on finite support retain the coefficients whose index signs agree with the signs of P(Y=1|X)−1/2 (Kline and Tamer 2023, p. 144).
- For partial identification across information structures, optimize the value distribution or welfare over joint distributions of types, signals and actions reproducing observed choices and satisfying the adopted obedience restrictions; finite supports permit linear programming for fixed payoff parameters, with feasibility examined over candidate entry-game parameters (Kline and Tamer 2023, p. 142).

### Statistics and critical values

- For coverage of points in Θ₀(P), require liminf_n inf_P inf_{θ∈Θ₀(P)} P{θ∈C_n} ≥ 1−α; for coverage of the whole identified set require liminf_n inf_P P{Θ₀(P)⊆C_n} ≥ 1−α (Canay et al. 2026, p. 3).
- For independent sampling units let m̄_l=n⁻¹Σ_i m_l(W_i,θ) and σ̂_l²=n⁻¹Σ_i(m_l−m̄_l)²; use the max statistic T_n(θ)=max_l √n m̄_l/σ̂_l, excluding the point θ from C_n when T_n(θ)>c_n(1−α,θ) (Canay et al. 2026, p. 11).
- The max statistic uses marginal variances and accommodates many inequalities; for a small number of inequalities consider quasi-likelihood ratio (QLR), adjusted QLR for nearly singular correlation matrices, empirical likelihood or modified method of moments according to power and computational cost (Canay et al. 2026, p. 11–12).
- The least favorable self-normalized reference takes all k moments as binding: q=Φ⁻¹(1−a/k), c_LF(1−a)=q/√(1−q²/n), with q²<n; use a=α for the initial region and a=β for moment selection (Canay et al. 2026, p. 11–12).
- Use the least favorable region for an initial view of its shape, location and size, then select moments for greater power; fixed tuning parameters with a second-step size adjustment account for selection errors. A drifting generalized moment selection procedure uses τ_n→∞ and τ_n/√n→0, commonly τ_n=√log n (Canay et al. 2026, p. 12–13).
- Choose 0<β<α/2, with β=α/50 as the benchmark; a larger β reduces the number of selected inequalities and increases the quantile through α−2β (Canay et al. 2026, p. 11, 13).
- For two-step self-normalized inference count k̂=Σ_l 1{√n m̄_l/σ̂_l>−2c_LF(1−β)}; for k̂≥1 replace k by k̂ and a by α−2β in c_LF, and for k̂=0 take c_TS=0. Compare the full T_n to this critical value (Canay et al. 2026, p. 11).
- With iid sampling, draw bootstrap samples and compute T_b*=max_l √n(m̄*_b,l−m̄_l)/σ̂_l; select L*={l:√n m̄_l/σ̂_l>−2 quantile_{1−β}(T_b*)}. Compare the full T_n to the conditional 1−α+2β quantile of the centered bootstrap maximum over L*, taking that maximum as zero for an empty L* (Canay et al. 2026, p. 14).
- The Cox–Shi procedure uses QLR with inversion of the correlation matrix and a chi-square critical value with degrees of freedom equal to the rank of the active inequalities (Canay et al. 2026, p. 13).
- Use self-normalization for fast closed-form critical values; consider bootstrap critical values when the computation is manageable, particularly with low-dimensional parameters or many added uninformative moments. Subsampling uses b<n, b→∞ and b/n→0, with sensitivity to b; multiplier bootstrap and hybrid procedures offer further choices (Canay et al. 2026, p. 11, 14–15, 20, 22).

- For the nonparametric bounds on equilibrium probabilities in ordered games, estimate the conditional lower and upper probabilities from the outcome and coexistence indicators in Equation 22. Use the Imbens–Manski or Stoye scalar interval procedure with the estimated endpoints, their sampling precision and the maintained regularity conditions for partially identified probabilities (Aradillas-López 2020, pp. 154–155).
- For a conditional containment restriction in an ordered-response game, write T(C,x,θ)=f_X(x)[Pr(R(Y,X;γ)⊆C|X=x)−Pr_θ(ε∈C|X=x)] and form m(θ)=Σ_C E[max{T(C,X,θ),0}]. Estimate T directly by kernel smoothing and form the empirical sum of positive parts with the one-sided threshold b_n→0; choose bandwidth and threshold under the regularity conditions for the density-weighted criterion (Aradillas-López 2020, pp. 158–159).
- With r point-identified coordinates α in an ordered game, use √n(α̂−α,m̂(θ)) and the inverse of its regularized covariance in the quadratic form of the Wald-type test. Under the stated regularity conditions its limit is χ²_r at strict interior points and χ²_{r+1} at points with binding inequalities; invert with the χ²_{r+1} quantile to obtain pointwise asymptotic coverage (Aradillas-López 2020, pp. 158–159).
- When population bound endpoints coincide, examine the sampling distribution of their difference and the possibility that the plug-in set is empty; choose set inference accounting for the discontinuity (Kline and Tamer 2023, p. 134).

### Inversion and numerical computation

- Form C_n={θ:T_n(θ)≤c_n(1−α,θ)}; calculate by grid search in low dimension (the number of grid points grows exponentially in dimension) and by constrained minimization and maximization of each target function for projections when tractable. Projection of a joint confidence set generally gives conservative coordinate coverage (Canay et al. 2026, p. 15–16, 23).
- For inference on a few coordinates profile out nuisance coordinates using subvector methods or calibrated projection with evaluate-approximate-maximize; partition moments into disjoint coordinate-specific groups whenever possible and invert separate tests for those groups (Canay et al. 2026, p. 16, 19, 23).
- Low-dimensional cost functions permit flexible structural-error assumptions and grid search; linear moment functions admit specialized linear-moment methods, simple missing-outcome models can admit closed forms, and for coverage of the identified set consider quasi-posterior simulation by MCMC or sequential Monte Carlo (Canay et al. 2026, p. 16–17).
- Start with a coarse grid and refine near its estimated boundaries; save expected profit differences once when they are independent of θ, and examine whether bounds at the grid endpoints contain information about the parameter (Canay et al. 2026, p. 19–20).
- When the statistic is well behaved and critical values are erratic or expensive to compute, use the fixed least favorable critical value or its approximation; when the statistic itself is poorly behaved, simplify the specification for grid search or consider quasi-posterior methods (Canay et al. 2026, p. 23–24).
- For a target involving estimates of auxiliary means μ, add μ to the parameter vector, append the two inequalities expressing each mean's defining equality, and project the joint set onto the target function (Canay et al. 2026, p. 24).
- For counterfactual Nash strategies with bounded structural errors, enumerate candidate strategies and bound the gain from each feasible deviation using the structural-error bounds; retain strategies whose relaxed deviation inequalities hold for some θ in C_n, as in Algorithm B.1. Bound the target over this outer class of strategies (Canay et al. 2026, p. 25).

- On finite regressor support, stack the rows x and −x with the estimated conditional interval endpoints to form a polyhedron; minimize and maximize the linear target by linear programming over the polyhedron with all constraints imposed (Kline and Tamer 2023, p. 135–136).
- Write the inequalities as E[m(W,θ)]≥0 and set Q(θ)=∥min(E[m(W,θ)],0)∥ with componentwise minima; estimate the zero set by a sample level set with a tolerance covering sampling error; establish uniform criterion convergence and separation away from the population zero set, choosing the tolerance to dominate the uniform error and tend to zero (Kline and Tamer 2023, p. 135).

### Misspecification and diagnostics

- Adding instruments retains the restrictions responsible for misspecification of a V=0 model; for misspecification compute the original region, the region based on T_RC(θ)=T_n(θ)−min_{θ∈Θ} T_n(θ), and SPUR1, which adjusts both the statistic and critical value for the data-dependent minimal enlargement of the restrictions yielding a nonempty identified set. Use SPUR1 for inference on the enlarged set with V=0 or V>0 and with empty or nonempty original regions; under correct specification its target coincides with the original set (Canay et al. 2026, p. 22–23).
- Record an empty confidence set as NA, keeping the minimizing statistic separately; check for spurious precision by comparing the original, re-centered and SPUR1 regions (Canay et al. 2026, p. 22–23).
- Save joint regions where feasible and marginal bounds, grid limits and elapsed computation times for the selected critical values, β choices, projections and partitioned inference (Canay et al. 2026, p. 19–22).
- For each indicator-weighted moment record the count of observations in its defining event or the smallest such count across moments, assessing the LLN and CLT for each event, especially joint events in Z and D (Canay et al. 2026, p. 21–22).
- Record k, the added instruments and the bounds by critical-value method; instruments supplying little information can increase critical values and widen intervals, calling for renewed examination of their usefulness and the joint restrictions on Z and V (Canay et al. 2026, p. 21–22).
- Plot T_n and the least favorable and two-step critical values as each coordinate varies with the others fixed; examine nonconvexity, local minima and variation with initial values, comparing numerical optimization with grid search when feasible (Canay et al. 2026, p. 15–16, 23–24).

## Factorial experiments

For a 2-by-2 experiment with a likely interaction value, use the Elliott–Müller–Watson nearly optimal test of a main effect: combine the bivariate normal approximation for the two coefficients with an approximate least favorable distribution, choosing the test to control size over the nuisance space and target power at the likely value (Muralidharan et al. 2020, PDF pp. 23–25).

Given an external bound |β12| ≤ C, construct the Armstrong–Kolesár–Kwon affine estimator and its worst-case bias; choose the penalty to minimize interval length using the folded-normal critical value at the bias-to-standard-error ratio (Muralidharan et al. 2020, PDF pp. 26–27, 62–63).

For a procedure that selects the short or long model from the estimated interaction, account for the selection in inference; a Bonferroni allocation over the candidate tests controls size, with limited gains in power in the experiment studied by Muralidharan et al. (2020, PDF pp. 63–64).

For an externally specified interaction range [l,u], regress Y−bT1T2 on the two treatment indicators and a constant at b=l,u, and use the Imbens–Manski–Stoye interval based on the two estimated endpoints and their sampling uncertainties (Muralidharan et al. 2020, PDF pp. 64–66).
