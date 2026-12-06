## Official R calls in the same runner

Use to run official R estimators (fixest, did, didimputation, did2s, HonestDiD, rdrobust, Synth and others) through the same runner; each row names the function and its options.

- These methods use the same `run SPEC.json --output RESULT.json` command and common scientific specification fields above.
- Set `inference={"type":"official"}`.
- Put the selected function's named options in `options.args`.
- Specify an analysis-table column as the function argument in `options.columns`, for example `{"i.weights":"sampling_weight"}` or `{"cluster":"state"}`.
- A list of column names binds a matrix.
- An argument appears in exactly one of `args` and `columns`.
- `options.seed` sets the R seed.
- The shared reader supplies the canonical CSV, Parquet or Arrow IPC path directly to R. For Parquet or Arrow inputs and post-estimation evaluation tables in those formats, the selector declares the Python entry point's numeric packages and `pyarrow`, plus the R companion's selected estimator, inference dependencies, `jsonlite` and `arrow`.
- `dependency_sources` retains both Python and R requirements files, and each runtime retains its corresponding file and package pins.
- The runner checks the installed function's `formals`, stops on unsupported names, invokes the official function and saves its returned numerical objects and native fit in the result JSON.
- The native fit retains the analysis data needed by official post-estimation.
- Files stay in the current project result lifecycle.
- Display metadata contains sample counts, model definitions and aggregation weights; observation-ID arrays stay in the result sample and diagnostics.

| Method | Official function and scientific input | Additional options |
| --- | --- | --- |
| `ols_r` | `stats::lm`; additive level model | `fixed_effects` adds the adopted factor indicators. Native `lm` arguments go in `args`. |
| `fixest_ols` / `fixest_ppml` | `fixest::feols` / `fixest::fepois`; level or exponential conditional mean | `fixed_effects`; native `vcov`, `weights`, `offset`, `ssc`, separation and convergence arguments. One-sided formula strings are accepted for covariance, weights and offsets; an `ssc` object contains the named `fixest::ssc` arguments. |
| `negative_binomial_r` | `MASS::glm.nb`; NB2 likelihood with estimated dispersion | Optional `fixed_effects` adds unconditional group intercepts. Native likelihood and fitting arguments go in `args`. Save theta and its official SE with coefficient inference. |
| Sample selection and bunching at a kink | [Heckman selection](outcomes.md#heckman-sample-selection), [bunching](outcomes.md#bunching-at-a-kink) | Selection and outcome samples, and kink inputs and binned outputs |
| `sunab` | `fixest::feols` with its `sunab` formula term; cohort-interacted event study | Required `entity`, `time`, `cohort`. `sunab` contains native interaction/reference/binning arguments; `aggregation` is `period`, `cohort` or `att`; optional `confidence_level`. `never_treated` (default 0) is recoded to a cohort after the last observed period for the official function. Unit/time effects are supplied by default. Save aggregate intervals from `confint.fixest` and the original cohort covariance separately. |
| `did2s` | `did2s::did2s`; two-stage DID with corrected variance | Required `treatment`, one-sided `first_stage` and `second_stage` formulas, and `cluster_var`. Native weighting/bootstrap/solver options go in `args`. `event_variable` and `reference_event_time` identify event rows and their base. Save the official corrected fit covariance and intervals. |
| `did_imputation` | `didimputation::did_imputation`; untreated-outcome imputation | Required `entity`, `time`, `cohort`. Native `first_stage`, `horizon`, `pretrends`, `wname`, `wtr`, `cluster_var` go in `args`. Regressors form the default first-stage adjustment. Official output supplies estimates, SEs and 95% endpoints. Pretrend rows are separately labeled diagnostics. |
| `fixes_event_study` | `fixes::event_study`; the explicitly selected estimator | Required `entity`, `time`, `cohort`, `estimator`. Native `baseline`, windows, comparison group, anticipation, covariance, confidence level and multiplier-bootstrap options go in `args`. Save `es_vcov` when returned and keep pointwise and simultaneous displays separate. |
| `nonabs_did` | `nonabsdid::nabs_event_study`; one selected history/counterfactual method | Required `entity`, `time`, `treatment`, `estimator` (`DCDH`, `PanelMatch`, `IFE`, `FE`, `MC`). Native fixed horizons, clustering and engine options go in `args`. Save the native fit and its tidy effect/interval rows. DCDH confidence levels are matched to its native `ci_level`; event-time translation is recorded. |
| `synthdid` | `synthdid::panel.matrices`, `synthdid_estimate`, `vcov.synthdid_estimate` | Required `entity`, `time`, `treatment`, `variance` containing the chosen `method` and `replications`. The balanced panel must have a common treated block. Save official unit/time weights, target-block ATT, variance and effect curve. This interface reports variance. Derive any requested p values or intervals through their inference procedure. |
| `drdid_panel` | `DRDID::drdid_panel`; two-period panel ATT | Required `entity`, `time`, `pre`, `post`, `treatment`. Treatment identifies the treated group in both periods. Covariates and bound sampling weights use the pre period; an intercept is supplied. `boot`, `boot.type`, `nboot`, `trim.level` serve as native arguments. |
| `drdid_rc` | `DRDID::drdid_rc`; stationary repeated-cross-section ATT | Required `time`, `pre`, `post`, `treatment`. Covariates and sampling weights use each observation's period. The same official bootstrap and trimming arguments apply. |
| `did_multiplegt_dyn` | `DIDmultiplegtDYN::did_multiplegt_dyn`; effects of the adopted treatment histories | Required `entity`, `time`, `treatment`; regressors supply `controls`. Native arguments are `effects`, `placebo`, `normalized`, `normalized_weights`, `same_switchers`, `same_switchers_pl`, `only_never_switchers`, `continuous`, `cluster`, `weight`, `design`, `by_path` and `bootstrap`. The returned effect, placebo, sample and path objects are saved. |
| Fixed-dose DID | [Continuous-DID contract](continuous-did.md#fixed-dose-continuous-did) | Comparison group, dose and event-time outputs, and official figures |
| `honest_did` | `HonestDiD::createSensitivityResults_relativeMagnitudes` / `createSensitivityResults` | `data` is a saved result JSON. Required ordered `pre_terms`, `post_terms`, `restriction="relative_magnitudes"` or `"smoothness"`, `target` (`{"event_times": [...], "weights": [...]}` over post event times) and `aggregation_population` (`"event_time_specific"` or `{"cohorts": [...]}`). The runner derives `l_vec` from `target`; an explicit `args.l_vec` must equal it. Native `Mbarvec`/`Mvec`, `alpha` and restriction arguments serve as native arguments. Saved universal-reference coefficients and their full joint covariance supply the input. |
| `wild_cluster_bootstrap` | `fwildclusterboot::boottest` | `data` is a saved native linear-model result JSON. `param`, `B`, `clustid`, null, weight distribution, null imposition, bootstrap type and test-inversion options go in `args`. A named `ssc` object constructs `boot_ssc`. |
| `club_sandwich` | `clubSandwich::coef_test` | `data` is a saved supported model result JSON. `args` names `vcov`, `test`, `coefs` and null values; `columns.cluster` binds the saved sample's cluster column. Retain the returned coefficient-specific degrees of freedom and test results. |
| `rdrobust_r` | `rdrobust::rdrobust` | Required `running`; native cutoff, bandwidth, polynomial, kernel, mass-point, bias correction, fuzzy and cluster arguments. The saved coefficient, SE and interval are the official `Robust` row. Explicit `plot={}` additionally calls `rdrobust::rdplot` during analysis and saves its bins and separate left/right polynomial coordinates in `displays.rdd`. |
| `rddensity` | `rddensity::rddensity` | Required `running`; native cutoff, bandwidth, polynomial and mass-point arguments. Save the official density test separately from the treatment effect. |
| `rdpower` | `rdpower::rdpower` | Required `running` and `args.tau`, the adopted alternative effect. Native sample, bandwidth, variance and inference arguments serve as native arguments. |
| Marginal quantile effects and distributional DiD | [Distributional-effect contract](contrasts.md#marginal-quantile-and-counterfactual-distribution-effects) | Targets, weights, aggregation and interval families |
| Saved-fit slopes, predictions and contrasts | [Saved-fit contract](contrasts.md#saved-fit-marginal-effects-predictions-and-contrasts) | Evaluation sample and IDs, options and covariance |
| Generalized random forests | [GRF contract](heterogeneity.md#grf-heterogeneous-treatment-effects) | Conditional and average effects for treatment, IV, multi-arm and survival forests |
| `iv_ar_robust` | `ivDiag::AR_test` and `ivDiag::ivDiag`; one endogenous treatment and the adopted excluded instruments | `endogenous` contains one column; `instruments` contains the excluded instrument columns; `regressors` supplies exogenous controls. `fixed_effects` supplies factor columns. Native `args.cl` and `args.weights` take column names; `columns` stays empty. `args.CI` is true, `args.alpha` selects the AR confidence level, and `args.prec` controls official output rounding (runner default 12). Save the AR set plus same-sample first-stage, reduced-form and 2SLS tables. |
Official interfaces: [DRDID panel](https://psantanna.com/DRDID/reference/drdid_panel.html), [DRDID repeated cross section](https://psantanna.com/DRDID/reference/drdid_rc.html), [fixest GLM/PPML](https://lrberge.github.io/fixest/reference/feglm.html), [DIDmultiplegtDYN](https://github.com/Credible-Answers/did_multiplegt_dyn), [HonestDiD](https://github.com/asheshrambachan/HonestDiD), [wild cluster bootstrap](https://s3alfisc.github.io/fwildclusterboot/reference/boottest.fixest.html), [clubSandwich](https://jepusto.github.io/clubSandwich/reference/coef_test.html), [RD packages](https://rdpackages.github.io/), [GRF](https://grf-labs.github.io/grf/reference/causal_forest.html).

- The runner accepts `options.definitions` for the adopted observation/inference unit, comparison eligibility, treatment history, weighting and aggregation definitions.
- Saved metadata combines these definitions with actual functions, argument bindings, package versions, reference periods and interval families.
- Package output determines fitted counts and identities.
- For an API reporting aggregate counts in lieu of fitted row identities, save input IDs with `included_ids_available=false` and retain their input role.
- Cross-horizon covariance is saved from the selected official interface.

- For `iv_ar_robust`, `inference.confidence_sets` and `diagnostics.anderson_rubin` preserve the official connected components.
- An unbounded endpoint is null with its corresponding display flag; `set_type` records bounded, disconnected, unbounded, real-line or empty output.
- The main `display.kind="iv_confidence_set"` uses those endpoints.
- `displays.iv_first_stage`, `iv_reduced_form` and `iv_2sls` hold the official stage estimates, standard errors and 95% intervals.
- All stages reference `sample.included_ids`, the same complete-case sample over outcome, treatment, instruments, controls, fixed effects, clusters and weights.
- Omitted IDs, cluster columns/counts, actual arguments and package versions accompany the results.
- `definitions.first_stage_unit` and `definitions.reduced_form_unit` supply the desired stage units; the defaults express the outcome or treatment column per instrument unit.
- The native serialized result retains both the AR result and the official stage object.
- The stage function uses its own fixed 1.96 Wald multiplier and 95% Wald coverage; the requested AR alpha governs the main confidence set.

- `diagnostics.first_stage_tests` preserves the official names `F.standard`, `F.robust`, `F.cluster` and `F.effective` with their returned values.
- Match the test to the adopted disturbance and clustering model when interpreting instrument strength; the Anderson–Rubin set retains its own test inversion.
- In fixest 0.14.2, `sunab` is evaluated inside the `feols` formula namespace.
- The runner obtains that helper's documented arguments with `getFromNamespace` and executes the official formula, preserving the package's export boundary.

- For `rdrobust_r`, omit `options.plot` to execute the original estimation path.
- A supplied object accepts native `rdplot` options `p`, `nbins`, `binselect`, `scale`, `kernel`, `h`, `covs_eval`, `covs_drop`, `ginv.tol`, `support`, `masspoints` and `ci`; omitted values use the official plotting defaults.
- Outcome, running variable, cutoff and supplied weight/covariate/subset inputs are inherited from the fitted specification, and `hide=TRUE` suppresses rendering during analysis.
- `displays.rdd` stores official `vars_bins` means, bin boundaries, counts, SEs and returned pointwise CI endpoints; its `component="line"` rows store official `vars_poly` coordinates.
- Both polynomial sides retain their cutoff endpoint with an explicit `side`, assigned from the official left-grid/right-grid output order.
- Metadata records the plotting function, package version, native options, cutoff, plotting and estimation bandwidths, bin counts and interval target.
- Bin intervals refer to binned means; polynomial intervals have availability `false`.
- The original `rdrobust` estimate and native fit remain the estimation result.
- The gallery consumes these saved coordinates.
- Implementation source: [`rdplot` 4.1.1](https://github.com/rdpackages/rdrobust/blob/0e990b829bc123334b5227f1ae7d820faff14726/R/rdrobust/R/rdplot.R).

- The RDD sample records the official post-preprocessing side counts `N` and effective local counts `N_h`.
- The official object reports aggregate counts. Set `included_ids_available=false` and keep the supplied rows in `sample.input_ids`.
- `diagnostics.bandwidth_input_ids` identifies input scores within the returned estimation bandwidths. Determine fitted-row membership after auxiliary-variable and subset processing.
- The estimator's count and each plot's own count accompany their saved quantities.

- For `fixes_event_study`, `never_treated` (default 0) is mapped to the package's required `NA` cohort code and recorded in `effective_options.cohort_coding`.
- Use the inspected fixes SA fit for unweighted specifications with treatment and fixed effects. Its CS fit supplies unadjusted unit-level comparisons.
- The runner refuses those unsupported nuisance/weight/cluster combinations; the corresponding `sunab` formula term in `fixest::feols` or `did::att_gt` contract supplies them.
- The BJS, TWM and FLEX bindings use unweighted fits and refuse `weights` in `args` or `columns` for those estimators.
- DID rows use `role="pre_diagnostic"`, `"reference"`, `"anticipation"` or `"att"`, retaining the actual base period and interval family in metadata.

Versioned implementation sources: [Sun–Abraham and aggregation, fixest 0.14.2](https://github.com/lrberge/fixest/blob/cf9461331033e6f7276ad39d8203751690e619d4/R/did.R), [two-stage DID, did2s 1.3.0](https://github.com/kylebutts/did2s/blob/3adaf985980d4b46205de2e1856f93ba075baefe/R/did2s.R), [imputation and pretrend output, didimputation 0.6.0](https://github.com/kylebutts/didimputation/blob/5645e6b14bfb3fe3faa88a1c14a2339bbb03fbc3/R/did_imputation.R), [fixes 1.0.0 event aggregation and output](https://github.com/yo5uke/fixes/blob/0a1e1cbba31bd344b7599273f973f9c850247c92/R/event_study.R), [nonabsdid 0.4.1.9000 explicit engine dispatch](https://github.com/takuma1102/nonabsdid/blob/92af671e0c99d6cc5bbe1eff4c0b813dac473707/R/nabs_event_study.R), [nonabsdid DCDH time mapping](https://github.com/takuma1102/nonabsdid/blob/92af671e0c99d6cc5bbe1eff4c0b813dac473707/R/tidy_dcdh.R), [SDID target and weights](https://github.com/synth-inference/synthdid/blob/70c1ce3eac58e28c30b67435ca377bb48baa9b8a/R/synthdid.R).
