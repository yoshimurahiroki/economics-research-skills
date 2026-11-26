# Select the official implementation

Use at step D5 / E4 to associate the official package call with the adopted estimand and inference.

Contents:

- [Estimator, engine and algorithm selection](#estimator-engine-and-algorithm-selection)
- [Regression and causal implementation candidates](#regression-and-causal-implementation-candidates)
- [Market model implementation candidates](#market-model-implementation-candidates)
- [Dynamic and numerical implementation candidates](#dynamic-and-numerical-implementation-candidates)
- [Bayesian project implementations](#bayesian-project-implementations)
- [Marketing and customer implementations](#marketing-and-customer-implementations)
- [Forecast and inventory implementations](#forecast-and-inventory-implementations)
- [Operations and domain implementations](#operations-and-domain-implementations)

## Estimator, engine and algorithm selection

For the empirical examples, use the [official API index](empirical-sources.md#official-api-references) to associate joins, splines, prediction recipes, spatial geometry, covariance and contrasts with their package calls.

`research_design.py select` uses Python for general code, SQL in DuckDB for data wrangling, and R for analysis. A registered Julia or Python implementation takes precedence when it better serves the adopted estimand and inference. The execution plan gives the selected languages, data engine and native call for each operation.

1. Supply the adopted target, identification, outcome scale, sample, weights and inference from [estimand to method](../../econ-design/references/designs.md#choose-the-estimand-and-method). Use the tables below when the selector needs a required capability from the native engine.
2. Use the returned entry point, call and dependencies. Register the selected [runtime/API contract](../../../harness/research.md#capture-the-selected-python-r-or-julia-environment) to the runner.
3. Run the fit and [result handoff](implementation-calls.md#fit-results-and-execution-handoff). Save the producing call, package version, sample, effective options and requested native inference.

## Regression and causal implementation candidates

Use these branches to select the native call for a target.

| Required object | Native implementations | Choices that must match the actual call |
| --- | --- | --- |
| Linear projection, additive fixed effects, linear IV | R `fixest::feols`; Python `pyfixest.feols`; Julia `FixedEffectModels.reg` | Within variation, endogenous regressors and excluded instruments, absorbed effects, singleton/rank handling, weight type, covariance and small-sample convention. |
| Exponential conditional mean with nonnegative outcomes | R `fixest::fepois`; Python `pyfixest.fepois` | Exposure or offset, fixed effects, separation and omitted observations, convergence, supported weights and cluster covariance. The exponential conditional mean accommodates observed zeros. |
| A specified negative-binomial likelihood | R `MASS::glm.nb`; Python `statsmodels` negative binomial | NB1/NB2 or other adopted variance law, estimated dispersion versus a fixed GLM dispersion parameter, link, exposure and treatment of individual heterogeneity. Adding group indicators is an unconditional likelihood specification. |
| Binary panel slopes with unrestricted individual intercepts | Python [`statsmodels.discrete.conditional_models.ConditionalLogit`](https://www.statsmodels.org/stable/generated/statsmodels.discrete.conditional_models.ConditionalLogit.html) and its official `fit` | Binary outcome, individual `groups`, covariates omitting the intercept, within-individual identifying variation and dropped constant-outcome groups. The conditional likelihood removes intercepts; probability levels require additional information. Match the official covariance to the adopted independent units. Use an inference method that implements the adopted cluster structure. |
| Two-period ATT under conditional parallel trends | R `DRDID`: the corresponding panel or repeated-cross-section OR, IPW or DR function | Sampling structure, chosen score, covariates and constant, normalized sampling weights, overlap/trimming, nuisance estimation and valid influence-function or resampling inference. For IPW and DR, plot fitted propensity-score distributions by group and assess the concentration of control odds weights. State the trimming rule, removed population and resulting ATT target; use a justified bias correction when trimming extreme scores to retain the original ATT (Baker et al. 2026, §4.4). |
| Group-time ATT with staggered absorbing adoption | R `did::att_gt` and `aggte` | Cohort coding, comparison group, anticipation, panel versus repeated cross section, unbalanced-panel handling, covariate timing, weights, clusters and aggregation population. |
| Dose-specific ATT(d), marginal ACRT(d), or their event-time aggregation with fixed unit doses | R `contdid::cont_did` 0.1.2 and `ggcont_did` through the [continuous-DID contract](../../econ-design/references/causal-models/continuous-did.md#fixed-dose-continuous-did) | Fixed pretreatment and post-treatment dose, separate adoption cohort, balanced panel, level versus slope, standard versus strong parallel trends, dose versus event-study aggregation, spline/CCK conditions and official inference. |
| Effects of changing treatment paths or doses | R `DIDmultiplegtDYN::did_multiplegt_dyn` | Baseline treatment, switcher/control eligibility, observed paths and horizons, normalized versus non-normalized effects, restrictions for continuous treatment and cluster inference. |
| Departure from parallel trends in a saved event study | R `HonestDiD::createSensitivityResults_relativeMagnitudes` or `createSensitivityResults` | Universal reference, ordered pre/post coefficients, full covariance, adopted relative-magnitude or smoothness set and post-period contrast. |
| An adopted wild cluster bootstrap for a fitted linear model | R `fwildclusterboot::boottest` | Supported saved model class, null, clustering and bootstrap clustering, weight distribution, repetitions, null imposition and test-inverted interval. |
| Small-sample cluster inference for a supported fitted model | R `clubSandwich::coef_test` | CR adjustment, exact analysis-sample cluster vector, coefficient contrast and Satterthwaite or adopted reference calculation. |
| Local discontinuity or fuzzy-RD effect | R/Python `rdrobust` | Cutoff, sharp/fuzzy/kink design, bandwidth, polynomial order, kernel, bias correction, mass points and dependence. Extract the point estimate and interval belonging to the adopted inferential procedure. |
| Running-variable density at a cutoff; RD power or sample size | R `rddensity::rddensity`; `rdpower::rdpower`, `rdsampsi` or `rdmde` | Save the density diagnostic separately from the outcome effect. Power uses the adopted alternative effect, bandwidth, sample allocation, variance and RD inference procedure. |
| Linear IV or specified moment restrictions | R `ivreg` or `gmm`, or the matching FE-IV branch above | Instrument-to-regressor mapping, moment conditions, weighting matrix and dependence. Request a weak-instrument-robust procedure separately from conventional 2SLS output. |
| A treated trajectory or treated-block average | R `Synth` or `synthdid` | Donor eligibility, pre-treatment fit, treatment timing, target aggregation and suitable inference. The documented `synthdid` matrix interface requires a common treatment block. |
| An orthogonal-score treatment parameter or potential-outcome functional | Python `DoubleML` through the [native score contract](../../econ-design/references/causal-models/heterogeneity.md#official-doubleml-fits) | PLR, DID, IRM, PLIV, IIVM, SSM, QTE, PQ, CVaR or APO; slope, ATE/ATT/LATE, quantile, tail or treatment-level mean; selection, nuisance learners, nested splits, weights and native inference. |
| Marginal quantile effects and counterfactual distributions | R `qte::unc_qte`, `qdid` or `cic` through the [causal contract](../../econ-design/references/causal-models.md) | QTE versus QTT, selection or distributional-trend restrictions, ranks, target population, distribution-first aggregation and supported resampling. |
| Economic quantities from a saved fitted model | R `marginaleffects` predictions, slopes and comparisons and their average functions | Actual evaluation population, variable contrast, response scale, averaging weights, fitted covariance, reference distribution and saved-fit identity. |
| Network exposure contrasts under Bernoulli assignment | Official `statspai.network_exposure` through the [network contract](../../econ-design/references/causal-models/networks.md#network-exposure-contrasts) | Known assignment probability, directed adjacency, exposure mapping, all-exposure eligibility, HT/Hajek target and native PSD HAC inference. |
| Identified treatment-effect sets | Official `statspai.manski_bounds`, `lee_bounds` or `balke_pearl` through the [bounds contract](../../econ-design/references/causal-models/networks.md#identified-sets-and-their-sampling-regions) | Population support, treatment/selection/instrument restrictions, exact trimming, retained selection denominators and the native sampling-region target. |
| Conditional treatment, instrument, multi-arm or survival effects | R `grf::causal_forest`, `instrumental_forest`, `multi_arm_causal_forest`, `causal_survival_forest` through the [GRF contract](../../econ-design/references/causal-models/heterogeneity.md#grf-heterogeneous-treatment-effects) | Conditional effect versus population aggregate; IV exclusion/compliance population, reference arm, censoring/horizon, honesty, nuisance fits, weights, clusters and native pointwise inference. |
| Randomized allocation and its design-matched inference | `randomizr::declare_ra`/`conduct_ra`, `balanced_ra`, `estimatr`, `DeclareDesign` through the [RCT contract](../../econ-design/references/causal-models/randomization.md#rct-design-assignment-and-diagnosis) | Assignment units, exact marginal probabilities, pretreatment balancing variables, population contrast and complete-assignment randomization inference. |
| Orthogonalized forest effects with explicit nuisance learners | Python `econml.dml.CausalForestDML` | Treatment coding, independent folds, nuisance learners, honest forest, effect covariates and target-population aggregation; use the saved official effect and aggregate inference. |

## Market model implementation candidates

| Required object | Native implementations | Choices that must match the actual call |
| --- | --- | --- |
| Differentiated-product demand, supply and equilibrium counterfactuals | Python `pyblp.Problem.solve` and documented result methods | Market/product definitions, shares and outside option, demand/supply instruments, integration, GMM weighting, cost specification, ownership and counterfactual equilibrium. |
| BLP demand in an adopted R pipeline | `BLPestimatoR::BLP_data` and `estimateBLP` | Formula blocks, named random coefficients/demographics, integration draws, instruments, contraction and optimizer tolerances, GMM steps and the requested covariance. |
| Calibrated merger, vertical bargaining or auction outcomes | R `mergersim` or `antitrust` functions for the selected competition model | Calibrating moments, demand system, ownership, retail/wholesale action timing, bargaining weights or auction rules, cost recovery and post-change equilibrium. |
| Shape-constrained nonparametric demand | Julia `NPDemand.jl`'s problem construction and estimation | Inverse-demand representation, normalization, instruments, sieve basis, equality/inequality restrictions and constraint residuals. |

## Dynamic and numerical implementation candidates

| Required object | Native implementations | Choices that must match the actual call |
| --- | --- | --- |
| Infinite-horizon Rust replacement costs | `ruspy.estimation.criterion_function.get_criterion_function` and its NFXP/MPEC functions | State discretization, replacement timing, maintenance costs, shock scale, discount and observed transitions; returned `(func_dict, transition_results)`; MPEC `[EV, cost_parameters]`, negative partial likelihood minimization, derivatives and original `EV_new-EV` constraints. |
| Finite-horizon discrete choice or simulated moments | `respy` solution, likelihood and `get_moment_errors_func` | Terminal choices, state space, wages/payoffs, initial conditions, simulated histories, fixed draws, ordered moments and weighting matrix. Minimize SMM `value` for general `W`; the returned `root_contributions` gives a squared-residual representation for nonnegative diagonal `W`. |
| Discrete/continuous lifecycle policies | `pylcm`'s declared solver family or `dcegm`'s backward induction | GridSearch uses `Regime`; EGM/DCEGM/NBEGM use `ConsumptionSavingsRegime` and `LiquidMargin`; NEGM/NNBEGM add `NestedConsumptionSavingsRegime` and `OuterContinuousMargin`. Preserve grids, constraints, quadrature and interpolation. |
| Calibrated stochastic equilibrium with explicit transition and arbitrage equations | Official Dolo `yaml_import`, `find_steady_state`, `residuals` and `time_iteration` | Adopted YAML equations, state/control/shock timing, calibration, constraints, grids and interpolation; original steady-state residuals, decision rule, Euler residual and policy-update error. |
| A differentiable structural model | `econox` model/parameter/solver/method interfaces with JAX and Equinox | Parameter transforms, the actual differentiated objective, equilibrium residual, dtype, batching, compilation and device. |
| Dynamic entry/exit or equilibrium-constrained estimation | The [observed dynamic-model interfaces](../../econ-design/references/dynamic-models.md) and existing `equity_io.dynamic_game` | Continuous/discrete time, states/actions, information, transitions, normalizations, discounting, equilibrium selection, likelihood or moments and original solution residuals. |
| An adopted structural objective needing optimization | SciPy or `optimagic.minimize` with the supported selected algorithm | Bounds, equality/inequality constraints, derivative convention, objective scaling, termination and the original economic equations. |

## Bayesian project implementations

- The existing [`bayesian_model` runner](../../econ-design/references/causal-models/native.md#bayesian-project-model-execution) remains the primary PyMC/ArviZ route.
- Its `engine="pymc"` selects PyMC 6.4.0 with ArviZ 1.3.0 and native DataTree storage.
- `engine="causalpy"` retains the CausalPy 0.9.0, PyMC 5.28.5 and ArviZ 0.23.4 InferenceData interface.
- Keep those environments distinct.

- Select an adopted Stan, NumPyro or Turing model with `design="bayesian_model"` and the corresponding `options.engine` below.
- The selector outputs the native call, exact selected package versions, install conditions and the [existing project-script stage](implementation-calls.md#official-project-scripts).
- The model program owns its likelihood, priors, transformations, observation map and economic quantities.

| Engine | Selected official implementation | Native result and inference | Installation |
| --- | --- | --- | --- |
| `cmdstanpy` | CmdStanPy 1.3.2 [`CmdStanModel.sample`](https://mc-stan.org/cmdstanpy/api.html#cmdstanpy.CmdStanModel.sample), followed by `generate_quantities` for adopted new inputs | Chain CSV files, `CmdStanMCMC.summary()`, `diagnose()`, sampler statistics and generated quantities. Preserve chain identities and pointwise `log_lik` for the adopted predictive comparison. | CmdStan 2.40.0, its supported C++ toolchain and the adopted Stan sources/includes. |
| `cmdstanr` | cmdstanr 0.9.0 [`cmdstan_model`](https://mc-stan.org/cmdstanr/reference/cmdstan_model.html), fitted model `$sample(data, chains, iter_warmup, iter_sampling, seed)` | `$draws()`, `$summary()`, `$diagnostic_summary()`, `$sampler_diagnostics()` and native generated quantities. | Selected R project, CmdStan 2.40.0 and the supported toolchain. |
| `brms` | brms 2.23.0 [`brm`](https://paulbuerkner.com/brms/reference/brm.html) with adopted formula, family, priors and `backend="cmdstanr"` | Saved `brmsfit`, `posterior_epred`, `posterior_predict`, `pp_check` and `loo`; retain the original grouping and prediction population. | Its R imports, cmdstanr 0.9.0 and CmdStan 2.40.0. |
| `numpyro` | NumPyro 0.22.0 [`NUTS` and `MCMC.run`](https://num.pyro.ai/en/stable/mcmc.html), then [`Predictive`](https://num.pyro.ai/en/stable/utilities.html#predictive) | `get_samples(group_by_chain=True)`, `get_extra_fields(group_by_chain=True)` and `numpyro.diagnostics.summary`; request the sampler fields needed by the adopted diagnostics. | Selected compatible CPU/GPU JAX build; record actual JAX/jaxlib, precision, device and chain method. |
| `turing` | Turing.jl 0.49.0 [`sample`](https://turinglang.org/docs/core-functionality/) for an adopted `@model`, sampler and multiple-chain executor | Native FlexiChains `VNChain` draws/summaries, predictive/generated quantities and model-defined economic transformations. An adopted MCMCChains result explicitly loads its extension and selects `chain_type`. | Julia >=1.10.8 and adopted Project.toml/Manifest.toml; [versioned dependencies](https://github.com/TuringLang/Turing.jl/blob/v0.49.0/Project.toml) select FlexiChains 0.6. |
- All routes retain posterior predictive quantities, chain diagnostics and draw-level actions under the same adopted model.
- Select VI through the chosen package's native interface when adopted; retain its objective, approximation family and predictive comparison.
- Use the saved predictive distribution and adopted loss to compute expected profit/loss for feasible actions.
- Identification, exchangeability, exclusion, treatment timing and aggregation remain in the economic design and model contract.

The source versions are the official [CmdStanPy release](https://pypi.org/project/cmdstanpy/1.3.2/), [CmdStan release](https://github.com/stan-dev/cmdstan/releases/tag/v2.40.0), [cmdstanr release](https://github.com/stan-dev/cmdstanr/releases/tag/v0.9.0), [brms DESCRIPTION](https://github.com/cran/brms/blob/master/DESCRIPTION), [NumPyro release](https://pypi.org/project/numpyro/0.22.0/) and [Turing registry](https://github.com/JuliaRegistries/General/blob/master/T/Turing/Versions.toml). The selected interpreter's runtime/API binding establishes the actual installed call before research execution.

## Marketing and customer implementations

- Use `design="marketing_mmm"` with `implementation="pymc_marketing"` or `"meridian"`.
- `design="customer_lifetime_value"` selects PyMC-Marketing's repeat-purchase model; `design="customer_survival"` selects lifelines when contractual duration and predicted survival determine the customer value.
- The selector outputs the chosen package closure.

| Required model | Official call and adopted inputs | Saved quantities and decision |
| --- | --- | --- |
| Adstock/saturation and hierarchical media response | PyMC-Marketing 1.3.0 [`MMM.fit(X, y, draws=..., tune=..., chains=...)`](https://www.pymc-marketing.io/en/stable/api/generated/pymc_marketing.mmm.MMM.html): date, channels, controls, outcome, transformations, priors, calibration experiments and sampling settings. | Native posterior, `sample_posterior_predictive` and channel response draws; [`BudgetOptimizer.allocate_budget`](https://www.pymc-marketing.io/en/stable/api/generated/pymc_marketing.mmm.budget_optimizer.BudgetOptimizer.allocate_budget.html) with adopted bounds/objective. Save response units, margins and spend together when reporting incremental profit. |
| Geo/time MMM with ROI calibration | Meridian 2.2.0 [`Meridian.sample_posterior(n_chains, n_adapt, n_burnin, n_keep, seed)`](https://developers.google.com/meridian/reference/api/meridian/model/model/Meridian): native InputData, ModelSpec, geo/time KPI, media/spend, controls, population and revenue conversion. | Native inference data and Analyzer quantities; [`BudgetOptimizer.optimize`](https://developers.google.com/meridian/reference/api/meridian/analysis/optimizer/BudgetOptimizer) yields the adopted spend allocation and outcome/revenue comparison. Convert response draws to contribution profit using the adopted margins and costs. |
| Noncontractual transactions and customer contribution value | PyMC-Marketing [`BetaGeoModel.fit(data=...)`](https://www.pymc-marketing.io/en/stable/api/generated/pymc_marketing.clv.models.beta_geo.BetaGeoModel.html), `expected_purchases`; GammaGammaModel `fit(data=...)` and [`expected_customer_lifetime_value`](https://www.pymc-marketing.io/en/stable/api/generated/pymc_marketing.clv.models.gamma_gamma.GammaGammaModel.expected_customer_lifetime_value.html). Data retain customer ID, repeat frequency, recency, T and positive repeat monetary value. | Posterior transaction/spend quantities and discounted customer value. Match transaction/discount time units, separate revenue from contribution margin, then deduct adopted acquisition/retention cost. Retain BG/NBD and Gamma-Gamma's behavioral and spend-frequency conditions. |
| Contractual churn/duration and survival-weighted customer value | lifelines 0.30.3 [`CoxPHFitter.fit`](https://lifelines.readthedocs.io/en/latest/fitters/regression/CoxPHFitter.html), followed by `predict_survival_function(X, times=...)`: durations/events, entry, covariates, strata and declared covariance/cluster columns. | Native fit and survival curves on the declared customer population; discounted survival-weighted contribution and action costs. Preserve censoring/truncation and proportional-hazard conditions. Existing PHReg coefficient inference retains its existing route. |
- For PyMC-Marketing MCMC, supply `draws`, `tune`, `chains`, `cores` and `nuts_kwargs` directly to `fit` or through the model's `sampler_config`.
- In version 1.3.0, `sample_kwargs` configures variational draws; MCMC uses the direct sampler keywords.
- Inspect the actual chain/draw coordinates and sampler status from the native result.
- MMM posterior-predictive `y` is on the scaled likelihood response; use `mmm.data.to_original_scale(prediction["y"])` before saving quantities in the original outcome units or converting them into profit.

- Meridian 2.2.0 rounds monetary allocations to integers on its native grid.
- Confirm the returned total budget and channel bounds after rounding.
- A monetary-unit conversion must preserve both spend and revenue conversion, reproduce native responses in the original currency, and retain the saved fit and priors.

- PyMC-Marketing 1.3.0's [metadata](https://pypi.org/project/pymc-marketing/1.3.0/) requires PyMC >=6.3.1,<6.4.0; its selected profile uses PyMC 6.3.1 and ArviZ 1.3.0.
- Meridian 2.2.0's [metadata](https://pypi.org/project/google-meridian/2.2.0/) requires ArviZ<0.20, pandas<3, NumPy<2.4, JAX<1 and its TensorFlow/TFP closure. lifelines 0.30.3 also requires pandas<3.
- Restore these selected environments separately from incompatible primary families.
- Each project stage retains the actual transitive versions.
- Calibration experiments and confounding adjustment identify the response; posterior inference and budget optimization consume that identified response.

## Forecast and inventory implementations

`design="demand_forecast"` selects StatsForecast 2.1.1; `design="hierarchical_forecast"` selects HierarchicalForecast 1.5.3. The existing [project-script stage](implementation-calls.md#official-project-scripts) carries the adopted forecast table into the same saved-result dependencies used by inventory optimization.

- StatsForecast [`forecast(h, df, X_df, level, ...)`](https://nixtlaverse.nixtla.io/statsforecast/src/core/core.html#statsforecast.forecast) consumes canonical `unique_id`, `ds`, `y`, declared frequency, adopted model family and known future regressors.
- Select AutoARIMA/AutoETS for their adopted dynamics and CrostonOptimized/ADIDA/IMAPA for their intermittent-demand targets.
- Preserve each model's native point/interval support.
- [`cross_validation`](https://nixtlaverse.nixtla.io/statsforecast/src/core/core.html#statsforecast.cross_validation) records horizon, origins/windows, step size and refitting.
- Save origin/horizon and item/store keys beside actual forecast losses.

- HierarchicalForecast [`HierarchicalReconciliation.reconcile(Y_hat_df, tags, S_df, Y_df, level, intervals_method, ...)`](https://nixtlaverse.nixtla.io/hierarchicalforecast/src/core.html#hierarchicalreconciliation.reconcile) consumes labelled base forecasts, the exact summing matrix and hierarchy tags, with training residual inputs required by the selected BottomUp/MinTrace method.
- Retain native series ordering, covariance, level, normality/bootstrap/PERMBU choice, sample count and seed.
- Save coherent point forecasts and the selected native probabilistic output.

- Inventory consumers use lead-time demand in the adopted time/quantity units.
- Point forecasts, marginal intervals and joint predictive samples retain their distinct output definitions.
- A newsvendor quantity uses the adopted underage/overage critical fractile; capacity, service-level and multiple-product decisions use the saved demand scenarios and their probability weights in the chosen optimizer.
- Evaluate forecast and inventory loss over the same feasible actions, lead times, stockout-observation rule and rolling origins.
- StatsForecast's [release metadata](https://pypi.org/project/statsforecast/2.1.1/) requires pandas<3; the [reconciliation family](https://pypi.org/project/hierarchicalforecast/1.5.3/) can share that selected environment.

## Operations and domain implementations

`design="operations_optimization"` selects OR-Tools or Pyomo from `implementation="ortools"|"pyomo"`. Existing SciPy LP/MILP and optimization functions remain eligible for their supported adopted objects.

| Design / implementation | Official selected call | Inputs, result and installation |
| --- | --- | --- |
| `operations_optimization` / `ortools` | OR-Tools 9.15.6755 [`CpSolver.solve(CpModel)`](https://developers.google.com/optimization/cp/cp_solver) | Integer/Boolean staffing, capacity, scheduling or logical decisions and integer-scaled objective/constraints. Retain status, feasible allocation, `objective_value`, `best_objective_bound`, original units and adopted gap. Select its native routing/flow interface in the project when that is the adopted object. |
| `operations_optimization` / `pyomo` | Pyomo 6.10.1 [`Highs.solve(model)`](https://pyomo.readthedocs.io/en/stable/reference/topical/solvers/new-solver.html) | ConcreteModel, LP/MILP constraints, scenario weights and objective; install the chosen `highspy` solver. Retain termination, primal values, bounds/gap and original constraint residuals. An adopted nonlinear model records its matching native solver. |
| `financial_volatility` / `arch` | arch 8.0.0 [`arch_model(...).fit()` and result `.forecast()`](https://bashtage.github.io/arch/univariate/introduction.html) | Dated returns, scaling, mean/volatility/innovation law, fitting window and forecast/simulation settings. Save native convergence, covariance and forecast mean/variance/paths; derive the adopted loss-tail/capital quantity with its horizon and portfolio mapping. |
| `energy_system` / `pypsa` | PyPSA 1.4.0 [`Network.optimize`](https://docs.pypsa.org/latest/api/networks/optimize/) | Buses, network, generators, storage, loads, snapshot/investment weights, costs and emissions/capacity constraints. Save status, dispatch/investment, costs and supported dual prices. Its pandas>=3 closure uses the selected PyPSA environment and solver. |
| `network_allocation` / `networkx` | NetworkX 3.7 [`maximum_flow(G, s, t, capacity=...)`](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.flow.maximum_flow.html) | Canonical node/edge IDs, directed nonnegative capacities, source and sink. Save flow value/dictionary, capacity and conservation quantities; retain the economic objective defining the flow. |
| `agent_simulation` / `mesa` | Mesa 3.5.2 [`Model.run_model`](https://mesa.readthedocs.io/stable/mesa.html#mesa.model.Model), model-defined Agent/AgentSet activation and DataCollector | Existing project program with economic choices, information, transitions, interaction graph, calibration, seed, stopping rule and scenario. Save collected prices, quantities, profits and welfare under that adopted model. |
- The selector's `OFFICIAL_PROJECT_IMPLEMENTATIONS` specifies the exact optional versions and native APIs and supplies the chosen Python packages in `install_requirements`.
- Follow [Official project scripts](implementation-calls.md#official-project-scripts) to restore the selected environment and save the executed result.
