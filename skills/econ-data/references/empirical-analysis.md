# Build empirical results and figures from variable specifications

The synthetic regional job placement data contain 95 observations from eight districts in 2024. Each row represents a district and calendar month. Record the adopted specification in the variable dictionary and identify comparison points and sample IDs. Follow the [six stages](workflow.md#six-stages-of-data-analysis): describe the observed sample in A2; choose the estimand, sample and comparison in A4; estimate candidates and adopt exhibits in A5. Take the covariance and intervals from each package fit under the inference option chosen in A4. In A6 select the diagnostics that change the interpretation of the adopted comparisons. The worked profile combines computations from these stages in one run; use the operation for the current research stage. The run below also uses the received P10a regional monthly panel.

```sh
pixi run --locked python harness/research.py --root . --profile empirical-analysis skills/econ-data/templates/research-project.json
```

`empirical-compute` publishes `employment.csv`, `estimation.json` and `result.json`. `empirical-coordinates` builds Gallery coordinates from saved result rows. `empirical-figures` renders PDF, SVG and PNG from those coordinates and display settings. Change colors, legends and dimensions in display settings. Change bin boundaries, definitions, model formulas and evaluation points in the calculation step. [Run profile](../templates/research-project.json) [Calculation code](../templates/empirical_analysis.py) [Plot specifications](../templates/empirical-analysis-display.json)

## BK-13 Proxies and indices

Measure service capacity with available slots and accessibility with negated wait time. Use slots for supply and both columns when evaluating supply and access separately. For an equal-weight index, standardize each column by its mean and population standard deviation over the first eight months, then average on rows where both components are observed. Record the measure's direction, units, standardization period, source columns, formula, evaluation conditions and rationale in the dictionary.

The first principal component gives the direction of greatest variance in the reference sample. Save training row IDs, center, loadings and singular values. Orient the component so its slot loading is positive. Apply the same center, scale and loadings in evaluation. The capacity example uses equal weights. When one loading dominates and the goal is to improve service, examine the individual components. For estimates of the total policy effect, adjust using pretreatment slots.

## BK-14 Variable roles and common samples

Describe wages using wages and observed groups. For a comparison at fixed capacity, estimate the slope of training hours. Choose adjustments for policy evaluation from confounding paths and measurement timing. Service hours realized after training are a mediator. Build prediction candidates from columns available before the forecast origin, select settings within training and compare loss in evaluation. Save selections under `role`, `causal_role`, `timing`, `measurement` and `rationale`.

The baseline wage formula uses training hours and group. The adjusted formula adds slots. The baseline has 95 rows and the common sample with observed slots has 92. The baseline change from 95 to 92 rows measures composition. The change from the baseline to the adjusted formula on those 92 rows measures the effect of conditioning. Compare curvature on the same sample. Use a high VIF to inspect how columns were constructed and where they have support. Assess the economic reason to control for slots from differences in supply.

## BK-15 and MSU-S14 Logs, standardization and base-period indices

Use original yen for absolute wage differences and logs for proportional differences. With reference x equal to 5, comparison x equal to 10 and coefficient 0.20, calculate four finite contrasts.

| Outcome and regressor scales | Finite contrast |
| --- | --- |
| Level and level | `β(x1−x0)` yen |
| Log and level | Proportional difference `expm1(β(x1−x0))` |
| Level and log | `β log(x1/x0)` yen |
| Log and log | Proportional difference `expm1(β log(x1/x0))` |

A binary regressor's log coefficient of 0.20 gives a geometric-mean difference of +22.14%. Exponentiating gives the conditional median when the median log residual is zero at each X. For arithmetic means, multiply at each comparison point by `E[exp(error) | X]`. With equally likely residuals of ±0.1 at one point and ±0.3 at the other, the arithmetic-mean ratio is `exp(0.20) cosh(0.3)/cosh(0.1)`.

Fix the reference mean, SD and population for standardization. To compare growth across districts, index each district's January 2024 real wage to 100. Verify reference key uniqueness and the valid domain of the base value. A unit multiplier changes the intercept under the plain log and also changes curvature under `log1p`. Compare forecasts on a common yen scale when loss is defined in levels.

## BK-16 Zero, negative and boundary values

Record zero hours for nonparticipants, missing outcomes when follow-up ends, rounding to minutes as recording precision and detection limits as interval observations. For districts with zero revenue, use a level mean or separately estimate the operating rate and revenue when open. Match the detection-limit model to the observation process and cutoff. For signed net transfers, use yen differences or continuous piecewise linear models.

Construct a zero-hours indicator and `log(x/5)` for positive hours. Set the transform to 0 for observed zeros and to missing when hours are missing. The zero indicator compares zero with five hours. For net benefits `b`, the derivative of `asinh(b/5)` is `1/sqrt(25+b^2)`. Rescale 5 as well when converting yen to thousands of yen. The inverse `5 sinh(m)` transforms a prediction point. Average the inverse over the distribution at each X to predict the level mean.

## BK-17 Ratios and scale

Use visit counts for service load and visits divided by positive exposure time for intensity. The sample's `00-00` has zero exposure and zero visits, so its visit rate is missing. For a rate across branches, sum counts and exposure on jointly valid rows before dividing. Assess sensitivity to small denominators through both count and exposure. When two variables use the same denominator, also examine how their numerators relate to one another and to exposure. For scale effects, provide separate count and scale columns.

Divide household income by household size for per-person income and by the square root of household size for equivalized income with economies of scale. Use the price base for comparisons over time, exchange rates for currency at the transaction date and PPP conversion factors for cross-country purchasing power. Convert this example from a price index of 125 to the 2020 base of 100.

## BK-18 Quadratics

Compare curvature in training hours and wages with a formula containing the linear and squared terms. Use `I(x^2)` in R and `I(x ** 2)` in Patsy. Center at five hours to make the linear coefficient the slope at five. The original formula's slope is `β1+2β2 x` and its finite change is `β1 Δ + β2(2xΔ+Δ²)`. Use the same covariance for the slope at five and the change from five to six. Assess the turning point `−β1/(2β2)` within the group's range and against nearby counts. For weak curvature, report the curve and interval.

## BK-19 and MSU-S17 Piecewise linear models and splines

Use `max(0,x−5)` when a rule changes the price slope at five hours. The slope is `β` up to five and `β+γ` afterward. Use a cutoff indicator for a jump and piecewise constants for bin means. Interpret policy effects using the institutional contrast and identification at the cutoff. The example has observations on both sides of five hours and compares a continuous hinge with a cubic spline. Use simple forms at sparse endpoints.

Choose candidate quantile knots within training for prediction. Pass knots, degree and boundaries to `splines::bs` or Patsy's `bs`. Reuse the fitted basis for prediction. The example uses degree 3, an interior knot of 5, and boundaries 0 and 9. The saved result records the basis, adopted sample, group ranges, and curves and intervals on a common grid.

## BK-20, OT-17, MSU-S09 Categories and conditional expressions

Compare the training group with the policy comparison group as reference. Represent K categories by K−1 columns plus an intercept. Switching the reference changes the intercept and contrast coding and preserves predictions for the same rows. Use numbered district codes as nominal values. Numeric scores impose equally spaced categories. Pool levels that share institutions and measurement. Choose the encoding for unseen categories during training.

The original Y code means observed placement, N means observed zero placement, and U means an unobserved outcome. Use training-hour bins `[0,5)` and `[5,10)`. Keep the reference-period flag independent of event recoding. Save source definitions, code mappings, group counts, interval membership, display order and design columns.

## BK-21 and OT-18 Interactions

Compare groups at the same training hours. Group 0 has slope `β` and group 1 has slope `β+γ`. At x hours the group difference is `δ+γx`. In an interaction of continuous variables, the slope in x at z is `βx+γz`. Formula syntax `x*g` expands main effects and product, while `x:g` gives the product. Use R's `interaction()` for labels of combined categories. Align basis and main-effect terms across groups when interacting with nonlinear bases.

Save prediction curves, group differences and mean intervals over the observed 0–9 hour overlap. Show bin counts and group distributions in sparse ranges. For two binary variables on a probability scale, substitute the four treatment combinations into the same target distribution, average each and compute `m11−m10−m01+m00`. For a representative person, fix covariates at that person's values.

## BK-22 Measurement and influence

In A2 trace large wages and extreme x to original row IDs. In A6 inspect residuals and Cook's distances when influence bears on the adopted result. Verify the source for the largest Cook's distance and retain all rows in the adopted formula. A sensitivity specification measures the change in the result after removing that row. Save a correction and its evidence after confirming a recording error.

Classical regressor measurement error in simple regression attenuates the slope toward zero. With group-dependent reporting errors or multiple regressors, assess the direction from covariation between errors, true values and other regressors. Update the training-hours definition when original remeasurement records arrive.

Additive outcome measurement error uncorrelated with the regressors preserves the population regression slope and adds residual variation. Group- or treatment-dependent reporting errors can change that slope.

## BK-08 and MSU-S10 Value definitions, ranges and centers

Check Y, N and U placement counts and denominators. Compare full-range wage plots with JPY 5 and JPY 20 bin widths. Use quantiles and a zoomed axis for the center while retaining the sample. Show exact frequencies for integer bunching in hours. Count zero income and compare positive incomes on original and log scales. Real income uses 2020 yen. Visit rates are visits per hour. When a 0–1 measure exceeds 1, examine source rows for mixing with percentages, denominator timing and multiple counting in the numerator.

## BK-09 and OT-19 Descriptive tables

Use 95 district-months for the full descriptive table, 92 for the adjusted regression sample and the first eight months for the pretreatment table. Count valid rows per variable. Save placement events and denominators, and wage means, SDs, medians, quantiles and ranges. Align group column order and units and round at publication. Notes give the population, period, weights, missingness rule and estimation specification.

Save both equal district-month means and means weighting each district's time-series mean equally. With missing months, a short district series still counts once under the second measure. Report entities, periods, dates per entity, SD of within-entity deviations and SD of district means. Frequency weights are multiplicities. N counts valid source rows and the weight sum counts expanded observations. [Descriptive specification](research-data.md#saved-descriptive-results)

## MSU-S11, BK-10, OT-20 Denominators and composition

Divide placements by observed outcomes in the group. Use the placement column as the denominator for the group's share of placed people. Save cell counts, total frequency weights, row, column and overall denominators and shares. Record an eligible observed zero cell as zero and an unobserved outcome as missing. Save within-group rates, group shares and rates weighted by pretreatment shares to examine changes in composition. Harmonize occupation categories before comparing groups across classification vintages.

Pearson correlation measures the linear relationship between wages and hours on their original scales. Spearman measures the monotone relationship in ranks. Keep pair-specific row IDs and counts and recompute on common rows across all columns. Use deviations from district means for within-district variation. Adjust seasonality and common trends to assess short-run changes. Use district groups with cell support in stratified comparisons, and use scatter plots and smooths to inspect U-shaped relationships.

## BK-11 and MSU-S15 Scatter plots, bins and local regression

Plot individual observations on the original scale first. Use transparent points for 95 observations, jitter for display at rounded ties and hexbins for 5,000 points. Save seeds and row IDs for plotting samples and use the full sample for calculation and estimation. Aggregate as required for publication and follow access conditions for individual records.

Assign equal values to the same quantile bin. Save bounds, observed x minimum and maximum, count, weight sum and weighted means of x and y for each bin. Use bin means in exploration and `binsreg` with adopted clustering and other settings for inference. Use a degree-one local fit with a three-hour tricube bandwidth and save local N at each x. Set method, degree and span for exploratory `geom_smooth`. Compare gaps among linear, log, quadratic, hinge and spline fits against observation density. Select prediction forms in training data.

## MSU-S16 Within-group relationships and residualization

Bin training hours residualized on district, month and capacity using quartile cutpoints. From the common sample, save each bin's weighted residual means for hours and wages, district-month count, sum of frequency weights and district count. In A5 take the intervals from the package's district-cluster covariance while holding the residualization formula fixed.

Subtract district-weighted means from hours and wages for a within-district relationship. Label axes in the units of the fixed-effect-adjusted quantities. For an unbalanced district-month panel with two-way fixed effects and capacity, project x and y with the same weights, intercept, sample and regressors. Weighted regression of the residuals recovers the original fixed-effects slope. Show interactions with group-specific prediction curves.

## MSU-S12, OT-21, BK-12, MSU-S18, OT-22 Chart types and output

### Exhibit dictionary for exploration

The [dashboard exhibit table](dashboard.md#select-exhibits) maps this dictionary and P6 plot types to saved slices.

State the comparison in one sentence. Save observation and aggregation units with each exhibit row, define Y and its original units, and record numerators and denominators for rates. Give the observation period, sample and entity counts, weights and sources. Align currency, price basis, season and institutions across groups. Record bin closure and centers, smoothing bandwidth and display range. Use the title to state the observation supported by saved values.

| ID | Question | Exhibit and values to save |
| --- | --- | --- |
| G01 | Level, modes and tails of one variable | Plot bins by count or density. Show full and focal ranges and save width, closure and denominator. |
| G02 | Position and ranks in a distribution | Plot Y by cumulative share for an ECDF, or probability by the Y quantile. Save interpolation rules. |
| G03 | How extremes contribute to the mean | Plot upper or lower shares by cumulative contribution. Keep row IDs, component sums and total. |
| G04 | Group locations, shapes and overlap | Use common histogram bins or density bandwidths and step ECDFs. Show common axes and group counts. For box plots show quartiles, 1.5 IQR whiskers and extreme points. Use shared-axis small multiples for many groups. |
| G05 | Group ranks | Show group means, medians, quantiles and N in sorted dot plots and tables. Connect each group's points across two periods. |
| G06 | Group gaps by quantile | Plot the quantile difference between A and B by probability using common probabilities and interpolation. |
| G07 | Relationship between continuous variables | Plot X against Y with transparent points and the finite pair count. Use hexagonal counts in dense areas. |
| G08 | Conditional mean across X | Plot bin centers or mean X against mean or median Y. Show bounds, counts and weight sums. |
| G09 | Group slopes and common support | Plot group conditional means or quantiles on common bins and axes. Show overlap and N. |
| G10 | Category combinations | Show counts, row and column shares and marginal totals. Use zero-based bars, horizontal bars for long labels and defined order for ordinal categories. |
| G11 | Concentration of particular combinations | Color cells by the difference, ratio or standardized gap from independence. Show observed and marginal counts. |
| G12 | Timing of a change | Plot calendar time against the requested total, mean, median or rate. Add counts, frequency, season and policy dates. Break lines at missing months. |
| G13 | Groups driving a change | Use shared-axis group series and group-by-time heatmaps with N and composition shares. |
| G14 | Full and common-entity time series | Plot levels for all and common entities by date. Save common periods, entity IDs and counts by date. |
| G15 | Entry, continuation and exit | Show counts, means and totals by status and period. Match entry and exit definitions to coverage rules. |
| G16 | Timing around an event | Plot group outcomes and N by relative period. Map announcement, enforcement and first exposure to calendar dates. |
| G17 | Seasonality and cycles | Plot levels and distributions by month, quarter, weekday or hour. Compare the same month across years. |
| G18 | Components of total change | Show levels at both dates and signed contributions by component. Reconcile their sum with the total change. |
| G19 | Contribution of changing composition | Compare observed means with means fixing base composition. Show base period, groups and weights. |
| G20 | Components of a composite index | Show component scores and contributions by group and period. Save weights, formula, scale and N. |
| G21 | Spatial distribution | Map levels, counts or rates. Align boundary vintages, CRS, region keys and denominators. |
| G22 | Regional characteristics and outcomes | Plot regional covariates against rates or means. Scale markers by region size and show observation counts. |
| G23 | Price and quantity comovement | Show prices, quantities and supply for the same dates and markets. Use common price and quantity units and comparable quality. |
| G24 | Policy cutoffs and rounding | Plot counts, rates or conditional means by distance to a cutoff. Use equal-width bins on both sides. |
| G25 | Age and birth cohort | Plot birth cohort trajectories by age with survey year and cell N. |
| G26 | Rate and share denominators | Show numerator, denominator and rate side by side by group and period. Compare using jointly valid pairs. |
| G27 | Substitutes and complements | Show quantity, share or use probability by good or action, with overall and individual quantities. |
| G28 | Participation and intensity | Show participation rates and conditional means and distributions by group and period. Match observed zeros and missing states to units. |
| G29 | Ranking by denominator | Show total, per-person and per-case values by entity or region. Select the scale for the question. |
| G30 | Deviations from a reference | Show differences or ratios by date, group or combination. Record the reference group, independence benchmark or theoretical benchmark. |

Use counts and population shares by group and period for sample composition, and summary statistics and relevant totals for levels. For group descriptions, use counts and differences to select G05 or G06. For comparable prices, use medians and quantiles with counts by quality, geography and date. Record original keys, values, units, attributes and the adopted treatment of extreme values. Use project-board hypothesis rows to choose follow-up research.

Identify where differences appear and their magnitude, then trace entities, timing, composition and denominators. Assign an F-ID from saved rows at the plotted locations and choose the next comparison on which the predictions diverge.

For unequal bins, count density is count divided by width and probability density divides further by total count. For upper income tails, show the full range and a log-scale positive-income panel with density units on each vertical axis. Use sequential colors for ordered quantities, diverging colors for quantities centered at zero, and fixed categorical colors and line styles for study groups. Direct labels at series endpoints reduce legend lookup. Move the legend or split panels when it covers points in projection. Save period and sample in notes and coordinates and identify units, weights and result ID. Use P6 output dimensions and formats. [Display policies and examples](../../econ-writing/references/models/figure-tables/figure-table-examples.md)

## BK-23 and OT-25 Use diagnostics to select a transformation

In A4 specify the conditional mean, sample, weights and fixed effects; in A5 record the formula, actual N, x support and candidate estimates. When curvature bears on the adopted claim, A6 inspects residuals against fitted values and x and by group and date. Evidence of curvature sends the work back to A3–A5 to compare the quadratic and hinge specifications, keeping the previous results. In A4 choose HC for group-dependent variance with independent observations and dependence-aware covariance for persistent time-series residuals; A5 takes them from the package. For high collinearity, inspect variable definitions, reference categories, absorbed columns and within-group variation at the producing step.

In-sample R² with an intercept describes the fitted outcome scale and sample. Compare log and level forecasts on a common target scale using out-of-sample loss. Compare wage slopes with real yen, means, SD and a five-hour change. For binary models check convergence, within-group outcome variation, boundary probabilities and estimation IDs. Conditional fixed-effects logit targets districts with both placement and nonplacement. For separation, check coding and overlap and select an estimator or regularization suited to the target.

## OT-24 and BK-25 Outcome scales and probabilities

Use OLS for conditional mean wages and either LPM percentage-point differences or logit prediction differences for placement probabilities. Count LPM predictions outside 0–1. Report odds and probability contrasts on their respective scales. For visit counts, use log exposure hours as a Poisson offset and fit offices with positive exposure. Set both scenarios to ten hours for comparisons. Interpret fixed-effect coefficients from within-entity changes. In A4 choose the binary estimand: a population-average probability or a conditional effect at a given district effect. Select population-averaged GLM/GEE, conditional logit or mixed-effects logit according to that estimand and study period. For short panels, dummy-variable logit suffers from incidental-parameter bias; conditional fixed-effects logit identifies slopes from units with outcome variation, and probability effects require information about the district effects. In A5 take the package covariance, which uses the actual likelihood, GEE or GMM scores and the adopted dependence structure. A cluster sandwich addresses score dependence; the estimator’s consistency still requires the adopted conditional mean or likelihood and its identification conditions. Use score-based bootstrap for nonlinear models with an appropriate implementation (Cameron and Miller 2015, pp. 36–38).

Define placement over a common one-month window and mark outcomes missing when follow-up ends before the window closes. Train in the first eight months and compute calibration and Brier loss on observed outcomes in the next four. Save mean probability, incidence and N in common probability bins, and compare with the diagonal. Select probability models using calibration and the loss from errors in the target use.

## BK-24, OT-23, OT-26 Inference units and intervals

Record the assignment, sampling, common shocks and repeated observations in A4, then save the actual estimation IDs, formula, weights and fixed effects in A5. Use these records to choose the inference option in A4 and run it in A5 ([empirical procedure E6](empirical.md#step-e6-diagnostics); [estimator mapping](implementation-engines.md)).

| Dependence in the adopted design | A4 covariance and inference unit |
| --- | --- |
| Independent observations with heterogeneous variance | HC at the observation level |
| Independent districts with serial dependence within districts | One-way district clustering; district-by-month cells with one row each give HC-type covariance and discard cross-month score dependence |
| Shared month shocks and residual dependence within districts | Crossed district and month clustering |
| Districts nested within independently assigned regions, with regional score dependence | Cluster by region; the district and region pair reduces algebraically to the regional covariance |
| Serial dependence in one series | HAC at the appropriate lag or distance |

An absorbed district fixed effect removes its time-invariant mean. Varying common factors and serial residual dependence still determine clustered inference. For one-way OLS, use the cluster score sum and a CV1 comparison with the conventional correction `G/(G−1) × (N−1)/(N−K)`. Save N, G, the effective parameter count K, model and software correction rule. For nested fixed effects, use the package's within/absorbed degrees-of-freedom correction for the district dummies. Within and explicit dummy-variable fits yield identical slope covariance with the same correction. A correction reduces finite-sample bias; use t(G−1) for conventional one-way intervals and tests and choose the small-cluster method from E6 for the adopted main coefficient (Cameron and Miller 2015, pp. 7–9, 13–15, 29).

In the worked two-way covariance construction, hold fixed the 92 complete rows of the fitted wage model `wage ~ x * program + x * prior`, its six columns, weights and fixed effects. Compute `V_district + V_month − V_district×month` using the official two-way cluster covariance call; use the same fit in each component. Save each cluster count, size distribution, finite-sample adjustment and reference degrees of freedom. Record the raw covariance and eigenvalues separately from the covariance after setting negative eigenvalues to zero. The profile stores the projected matrix and normal-reference intervals as a covariance construction example; inference for a substantive claim requires an A4 choice supported by the design. Eight districts and twelve months give a small dimension of eight clusters. A nonnegative projection solves the numerical covariance problem; each dimension still requires its own asymptotic or small-sample justification. One-way small-cluster procedures address one independent clustering dimension. For crossed dependence, choose a supported multiway procedure with the same design, recording the dimension used to draw bootstrap weights separately from the covariance dimensions (Cameron and Miller 2015, pp. 19–21, 32; MacKinnon, Nielsen and Webb 2023, pp. 280–282, 288–289).

For each cluster dimension and intersection on the adopted sample, compute N, G, minimum, maximum, mean and median cluster sizes, the largest cluster's share of N, and treatment and comparison cluster counts when treatment is constant within clusters. For unweighted OLS, calculate the cluster leverage from the sum of diagonal hat values. For a coefficient j, regress its design column on the other columns and fixed effects, and let r_j be the residual. The partial leverage of cluster g is `L_gj = sum_{i in g} r_ij² / sum_i r_ij²`; its sum over clusters is one. The coefficient-specific effective count is `G*_j(0) = 1 / sum_g L_gj²`. For weighted or absorbed models use the residualization and score definitions of the actual model. Here are the size and partial-leverage diagnostics for the training-hours-by-program slope on the same fitted sample:

| Cluster dimension | G | Minimum | Maximum | Mean | Median | Largest share | G* |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| District | 8 | 10 | 12 | 11.50 | 12 | 13.04% | 7.97 |
| Month | 12 | 6 | 8 | 7.67 | 8 | 8.70% | 11.21 |
| District × month | 92 | 1 | 1 | 1.00 | 1 | 1.09% | 52.83 |

Four districts receive training and four serve as comparison districts. The intersection has 92 clusters of equal size and an effective count of 52.83 for the adopted coefficient. The coefficient identifies its slope from variation concentrated within a subset of the 92 cells. Report coefficient-specific diagnostics that bear on the adopted claim, and reconsider inference when the effective count indicates substantial concentration or cluster omission changes the result.

Refit the adopted model omitting each cluster, using that subset's design and reabsorbing fixed effects. Save the omitted cluster ID, coefficient (or missing-value reason) and changes from the full fit. The same leave-one-cluster-out coefficients enter CV3: `(G−1)/G × sum_g (β_(g)−β)(β_(g)−β)'`. When the sole treated district is omitted, the treatment slope has zero residual variation; record loss of identification and preserve the original estimand and fit. Select inference for the substantive claim according to the remaining variation and the applicable small-sample conditions. (MacKinnon, Nielsen and Webb 2023, pp. 279–280, 292, 295–297.)

For joint restrictions, form `R V R'` from the adopted covariance and the actual restrictions. Save the number of restrictions h, numerical rank, reference distribution and the `joint_test` record with its `statistic` and `p_value`. A standard joint Wald `statistic` requires rank h; one-way OLS CV1 has rank at most min(K,G−1). For a rank-deficient joint restriction, record the failed rank condition and choose identified restrictions or a supported joint `wild_cluster_bootstrap` or finite-sample procedure. A conventional one-way joint restriction uses F(h,G−1) when its reference approximation is justified. For the two-way example, the joint restriction on the training-hours-by-program and training-hours-by-prior coefficients has h=2; check rank on the projected covariance before using the saved `joint_test` (Cameron and Miller 2015, pp. 10–11, 15; MacKinnon, Nielsen and Webb 2023, p. 285). These statistics go to the exhibits and the saved result, while the text states estimates and magnitudes.

Use a Welch comparison with district means as independent observations across groups. For pre-post comparisons, difference the two periods within district. Select quantile, rank or distribution-function contrasts according to the estimand. Compute standard errors for repeated categorical outcomes by clustering on entities or using the sampling design. Specify parameters, direction and the smallest economically relevant difference before testing. Use Holm for familywise error and an appropriate procedure for false discovery rate.

For an adopted sampling-based comparison of fitted specifications, pairs cluster resampling draws whole districts with replacement within treatment and comparison strata. Each occurrence retains the district's full sequence and receives its own bootstrap cluster ID for refitting with fixed effects or clustered covariance. Recompute the common estimation sample within the draw. The worked example saves 99 draws of the adjusted-minus-baseline slope using the same draw for both models; its percentile interval illustrates sampling variation of that contrast. Save the draw memberships, number of independent units, failed or rank-deficient replications, seed, direction and distribution. For a single series, resample contiguous time blocks. For primary linear regression coefficient tests, prefer the null-restricted wild cluster bootstrap (WCR), which holds the design fixed. Few treated or comparison clusters, uneven cluster leverage and resamples with depleted identifying variation call for the inference choices of E4 under the E6 rules; select a method with matching assignment or sampling conditions (MacKinnon, Nielsen and Webb 2023, pp. 287–289; Cameron and Miller 2015, pp. 11–12, 15, 26–29).

## OT-27 and OT-28 Average prediction contrasts and specification contrasts

Hold x and baseline status fixed in each evaluation row, switch training and comparison groups and average with the same frequency weights. Re-evaluate interactions, quadratics and categories on each prediction row. For a continuous x, average the derivative of the prediction function. A single continuous logit term gives `p(1−p)β`. Use the full linear predictor derivative with squares or interactions. Use the finite contrast for a policy change from five to six hours, and state the population for comparisons at representative values or across all evaluation rows.

In A5 save average gradients and the corresponding fitted covariance when the estimator returns them. In A5 take the delta-method variance (`g' V g` under the adopted covariance) from the package's average-prediction routines, or select design-appropriate resampling for intervals on average quantities. In R, `avg_predictions`, `avg_comparisons` and `avg_slopes` correspond to levels, finite contrasts and slopes. Match Python predictions to the original design matrix, link, offset, exposure and weights.

In A5 take same-model contrasts `Rβ−r` from the package's linear-hypothesis routine under the adopted covariance and check the rank of `R V R'` for the joint restrictions. For overlapping samples across models, calculate coefficient differences using joint estimation or common resamples. After adding capacity, save the coefficient difference and interval on common rows and the sample for each fit. In A6 select the join rule, scale, extreme-value treatment, period, comparison group, functional form or dependence unit whose sensitivity bears on the adopted claim. Show sizes, signs, intervals, N and comparison populations in one table.

## BK-26 Timing and dynamics

Save event counts and exposure for monthly regional rates. Mark region 03 missing when exposure is zero and record the absent original March row for region 01 in the calendar spine. Plot a zero rate when observed exposure is positive and the count is zero.

The March 2024 source row for region 01 is missing. April's previous-month event count, difference and growth rate are therefore missing. Track row presence in the spine. Match stocks to month-end and flows to monthly totals. Save original levels, changes and growth rates. Compare trends, seasons and policy changes on the calendar axis. Levels describe market size and differences describe monthly changes. Adjust seasonality and trends for short-run relationships between series with shared upward trends.

A distributed lag estimates revenue responses to current and previous-month activity. Save the sum of the two coefficients and its interval using HAC covariance. Select lags from the economic response horizon. HAC handles dependent errors, while lagged revenue defines a dynamic specification.

In levels regressions, classify each trend as deterministic or stochastic. Use differences or a cointegrating relationship as the economic model requires; HAC estimates covariance under the applicable moment and dependence assumptions.

## BK-32 Forecasts at the release date

Use initial month-end sales and revisions issued two months later to construct the latest vintage available at each forecast origin. Use known calendars for future holidays, and treat future activity indices as separate forecasts or scenarios. Evaluate against revised sales. Train with the vintages released by each origin.

Compare the latest observation and the same month last year with trend specifications, seasonal AR and horizon-specific direct regressions. Use 24-month rolling and full-history expanding windows. Iterated AR uses one-step predictions as inputs for later steps. Direct regressions align training pairs for each horizon h. Compare window lengths within training when structural change is observed. Publish forecast origin and horizon, target month and information date. Save evaluation values and prediction intervals, and record RMSE and its difference from the same-month-last-year forecast over the same months.
