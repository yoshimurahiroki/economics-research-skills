# Structural estimation and equilibrium execution

Use when executing structural estimation: demand and supply systems, dynamic estimators, equilibrium solution and counterfactual re-solution.

Contents:

- [Shape-constrained demand in Julia](#shape-constrained-demand-in-julia)
- [Structural model execution](#structural-model-execution)
- [Dolo stochastic equilibrium execution](#dolo-stochastic-equilibrium-execution)
- [Dynamic policy and value outputs](#dynamic-policy-and-value-outputs)
- [BLP estimation and equilibrium counterfactuals](#blp-estimation-and-equilibrium-counterfactuals)
- [Finite-state dynamic game estimation](#finite-state-dynamic-game-estimation)
- [CCP and simulation estimators](#ccp-and-simulation-estimators)

## Shape-constrained demand in Julia

- For shape-constrained demand, supply a model-specific Julia builder through the existing external-script `argv` stage and Julia runtime.
- The builder supplies the adopted market/product layout, instruments, normalization, index variables, exchangeability, fixed effects and constraints to [NPDemand.jl 0.1.0 `define_problem`](https://github.com/jamesbrandecon/NPDemand.jl/blob/bdb124a6e29d87363ebb6eb5c2d19e613081d879/src/define_problem.jl).
- Its required `approximation_details` contains `:order`, `:max_interaction` and `:sieve_type` (`"polynomial"` or `"bernstein"`).
- The current [`estimate!`](https://github.com/jamesbrandecon/NPDemand.jl/blob/bdb124a6e29d87363ebb6eb5c2d19e613081d879/src/estimate.jl) keywords are `verbose`, `linear_solver`, `quasi_bayes`, `sampler`, `n_samples`, `burn_in`, `skip`, `n_attempts`, `penalty`, `step` and `custom_prior`; select the Ipopt/OSQP linear-constraint path or quasi-Bayes path from the adopted restrictions.
- Quasi-Bayes runs use the posterior-target and sampler reporting in [CCP and simulation estimators](#ccp-and-simulation-estimators).
- Register the builder, model specification, package revision and Julia environment as that stage's dependencies, and save its fitted quantities and required post-estimation state through the same result lifecycle.
- [`price_elasticities!`](https://github.com/jamesbrandecon/NPDemand.jl/blob/bdb124a6e29d87363ebb6eb5c2d19e613081d879/src/price_elasticity.jl) populates market-indexed elasticities and Jacobians for the fitted problem.

## Structural model execution

- Execute structural work against the adopted [model and identification specification](../../econ-design/references/designs.md#structural-estimation-and-counterfactuals).
- Use the existing `equity.py fit` and `dynamic` entry points when their demand, quantity-competition or finite-state game implements the requested research model; use their computed market outcomes directly for a research task.
- Invoke another selected specialist engine through the [existing analysis stage](../../../harness/research.md#capture-the-selected-python-r-or-julia-environment) with its model, sample, runtime, program, dependencies and declared result files.
- A4 derives the likelihood from the observation map. For a differentiable bijection y = g(e;θ), the continuous density is f_Y(y;θ) = f_E(g⁻¹(y;θ);θ)|det D_y g⁻¹(y;θ)|. For a finite set of regular inverse branches sum their density contributions. For a regular differentiable map reducing dimension, integrate the transformed joint latent density over the remaining coordinates with the relevant change-of-variables Jacobian, summing the contributions of its regular charts; for example Y=E1+E2 has density f_Y(y)=∫f_E1,E2(e,y−e)de. Discrete outcomes use the probability mass of the corresponding region. Censoring places the tail probability at the recording boundary. A5 implements that mapping and checks support and normalization.
- For control-function production estimation, A4 sets y_t = x_t′β + ω_t + ε_t and ω_t = E[ω_t|I_{t−1}] + ξ_t under the adopted state law. Determine which inputs or lags are orthogonal to ξ_t from decision timing, and which input proxies permit a monotone inversion given observed states. At A5, recover a first-stage composite from the output equation and proxy. When the proxy and input demand share the same state dependence, defer their coefficients to the second stage. Recover candidate productivity from the composite less input contributions, and identify coefficients with E[z_t ξ_t(β)] = 0 for the valid predetermined inputs or other instruments. When survival at t depends on the productivity innovation, model Pr(survive_t|I_{t−1}) and replace the productivity prediction by the appropriate conditional expectation given survival (for example, a function of past productivity and predicted survival, with a single-state threshold restriction). Carry first- and second-stage sample membership, exit history, survival equation, latent productivity, parameters and moment residuals into one saved result. Use the adopted specialist implementation for the proxy, innovation and selection equations; the market and dynamic runners cover other estimators.
- Keep one equation-to-code mapping, source and package revision, parameter ordering, normalization and scenario definition with the fitted result.

## Dolo stochastic equilibrium execution

- Use the existing analysis stage to run Dolo and save the result in the same lifecycle. Retain the adopted YAML and package revision as inputs.
- At [revision `33f873eef42d9644b5a0705a63fb3a34de5c2825`](https://github.com/EconForge/dolo.py/commit/33f873eef42d9644b5a0705a63fb3a34de5c2825), [`yaml_import(path, check=True)`](https://github.com/EconForge/dolo.py/blob/33f873eef42d9644b5a0705a63fb3a34de5c2825/src/dolo/compiler/model_import.py) returns the native `Model`.
- [`find_steady_state(model, m=...)`](https://github.com/EconForge/dolo.py/blob/33f873eef42d9644b5a0705a63fb3a34de5c2825/src/dolo/algos/steady_state.py) solves for states and controls at the specified exogenous state and returns a `CalibrationDict`.
- Evaluate `residuals(model, calibration)` and save the original transition residual `g-s` and arbitrage residual `f` with the returned calibration.

- Call [`time_iteration(model, details=True, ...)`](https://github.com/EconForge/dolo.py/blob/33f873eef42d9644b5a0705a63fb3a34de5c2825/src/dolo/algos/time_iteration.py) with the adopted process discretization, interpolation, constraints and starting decision rule.
- Save `dr`, `iterations`, `converged`, `error_res` and `error_step` from `TimeIterationResult` with the effective engine and numerical options.
- `tol_eps` controls the Euler-residual criterion and `tol_eta` controls the policy-update criterion; the source sets `converged` when either criterion holds.
- The routine measures `error_res` before the final outer iteration's policy update.
- Evaluate [`dolo.numeric.residuals.F(dmodel, controls, result.dr, ...)`](https://github.com/EconForge/dolo.py/blob/33f873eef42d9644b5a0705a63fb3a34de5c2825/src/dolo/numeric/residuals.py) with controls from the returned decision rule and the same `DiscretizedModel`, grid, integration and interpolation.
- Save the original Euler residuals at interior points and evaluate the declared boundary/complementarity conditions at binding points.
- Apply the adopted error criteria to those saved quantities.

## Dynamic policy and value outputs

| Native result | Extraction into the existing result owner |
| --- | --- |
| HARK consumption-saving solution | [`ConsumerSolution`](https://github.com/econ-ark/HARK/blob/4c285e863cd1a60eb2a9c4ab335c7f86ea5aa767/HARK/ConsumptionSaving/ConsIndShockModel.py) supplies `cFunc`, `vFunc` and derivatives on normalized market resources. Save the evaluated policy or value with its state grid, age, permanent-income normalization and scenario. A requested value-function result activates the solver's value-function calculation; simulation histories retain the actual population and period mapping. |
| QuantEcon discrete dynamic program | [`DiscreteDP.solve` and `DPSolveResult`](https://github.com/QuantEcon/QuantEcon.py/blob/d30c9000a96d7ae1d434bdecb4aa63d285a18599/quantecon/markov/ddp.py) solve the discounted stationary problem and produce the value `v`, policy indices `sigma` and controlled chain `mc`. For a finite horizon, `backward_induction(ddp, T, v_term)` returns time-indexed values `vs` and policies `sigmas` under the supplied terminal value. Decode policy indices through the adopted action coordinates and save both mappings, state labels, rewards, discounting and horizon. |

## BLP estimation and equilibrium counterfactuals

- For BLP GMM, retain the exact market/product order, inside/outside shares, ownership and excluded instruments.
- Configure integration nodes and weights, starting values, parameter bounds, weighting updates and covariance through the installed `Problem.solve` interface.
- Integration agents and weights define the quadrature for predicted shares. Add micro moments through the documented `MicroDataset`, `MicroPart` and `MicroMoment` contracts with the actual sampling weights, choice-based inclusion probabilities and target definitions, such as second choices or joint distributions of attributes and choices.
- A4 chooses the share-matching algorithm: NFXP solves δ from s(δ,θ) = s_obs inside each evaluation of the GMM objective; MPEC minimizes the same moment objective over (δ,θ) under the same share equations as constraints. The former exploits fast inversion, the latter can reduce repeated inversion costs when a suitable constrained optimizer handles the large sparse system. At A5 use the installed PyBLP share-inversion path; a chosen MPEC requires its own specialist implementation through the existing analysis stage. Compare the original share and moment residuals under the adopted tolerances.
- Evaluate share inversion, the GMM objective/score and the pricing conditions; carry the fitted substitution derivatives into elasticities, diversion, costs and each scenario's equilibrium.
- For a nonconvex objective, state whether an optimum is local or global. A pricing equilibrium requires each firm's price vector to maximize its profit given rival prices under the adopted feasible set; the first-order equations characterize interior candidates.
- Keep numerical integration draws fixed across objective evaluations and same-draw scenario comparisons.
- At A5 account separately for market sampling and within-market choices used to measure shares or micro moments, and finite numerical integration. Small inside shares or a large choice set can magnify share sampling errors and numerical errors in the inversion. Match each covariance or resampling component to its source: resampling markets alone generally omits finite choice-sample and quadrature error. Retain the fixed draws at A5; vary integration precision when needed for the conclusion. Re-estimate and re-solve within each adopted resampling replication, using the relevant independent sampling unit.
- Under the adopted regular overidentified GMM model at A6, when the joint moment restrictions affect the claim, save J = N ḡ(θ̂)′ W ḡ(θ̂) using a consistent efficient inverse covariance weight and the normalization for the independent observations. With independent moment rank r and identified free-parameter rank k, test the joint restrictions against χ² with r−k degrees of freedom (r>k and the regularity and weighting conditions hold). Rejection concerns the full restriction system as a set.

| Native result | Extraction into the existing result owner |
| --- | --- |
| PyBLP equilibrium and welfare methods | [`EconomyResults`](https://github.com/jeffgortmaker/pyblp/blob/16536807004b16c24fb40b931531b45b33884e00/pyblp/results/economy_results.py) outputs scenario prices, shares, population-normalized profits and consumer surplus through separate methods. Save the same scenario's inputs and outputs together, with market size and the adopted monetary conversion. The counterfactual procedure below supplies the complete call sequence. |
- For a counterfactual, check which supplied inputs each result method changes and which defaults reuse baseline values.
- In `PyBLP`, `compute_approximate_prices` fixes baseline shares and price derivatives; `compute_prices` solves equilibrium prices.
- Under adopted constant marginal costs, recover baseline `costs = result.compute_costs()`, obtain `prices = result.compute_prices(firm_ids=new_firms, costs=costs)`, then `shares = result.compute_shares(prices=prices)` and `profits = result.compute_profits(prices=prices, shares=shares, costs=costs)`.
- `compute_profits` retains the old shares by default. Supply counterfactual shares alongside the new prices.
- Multiply population-normalized profits by the corresponding market size and charge the specified fixed and transaction costs in the action comparison.
- A model with quantity-dependent costs or changed choice sets uses the corresponding simulation and updated cost calculation.
- Define which preferences, technologies, information and constraints remain invariant under the intervention and which change by its mechanism. Carry the invariant primitives unchanged into the policy equilibrium.
- Reuse the valid demand fit for a new intervention under the same demand specification and data.

## Finite-state dynamic game estimation

- The existing finite-state logit game accepts `estimation_method: "nfxp"` (default) or `"mpec"`.
- NFXP maximizes the action likelihood after solving the policy equilibrium at each payoff parameter.
- MPEC jointly chooses free payoff parameters and policy log odds subject to those same best-response equations; value functions are concentrated through `(I - beta P_policy) V = expected_flow + shock_scale * entropy`.
- Fixed parameter values, the supplied action-profile transition kernels and the adopted equilibrium reached from `initial_policy_logits` remain part of the model.
- Save optimizer termination, policy and Bellman residuals, the local observed-state choice-response rank and the re-solved likelihood.
- Use `counterfactual.profiles` to change the adopted payoffs, feasible profiles or transition law and solve all firms again at the estimated parameters.
- Keep a Rust replacement model's reset rule and data transition estimator in its matching engine, and a continuous-time game's generator in its continuous-time engine.

## CCP and simulation estimators

- At A4, choose first-stage frequency CCPs for discretely observed states with adequately populated action cells. Sparse cells, continuous or high-dimensional states require a supported smoother, basis or parametric choice model and its own identification and approximation conditions. The observed replacement runner implements the frequency estimator; use the adopted specialist engine for other first-stage models. Save the state support, action counts, fitted probabilities, transition estimates and any approximation basis with the first stage. Match the adopted policy and transition support to the states and deviations consumed by the estimator.
- Pool observations of different markets or periods to estimate a common policy once their maintained equilibrium policy is shared or an identified mixture specifies the type and regime. Repeated visits to the same states permit estimating conditional behavior; diverging equilibrium selections at a common state can invalidate the pooled policy. At A5 use the effective support of each fitted policy. A time-varying latent state requires a sequence likelihood integrating its initial distribution and successive transition and observation probabilities; use a specialist filtering implementation. With particle filtering save the normalized weights, effective particle count 1/Σwᵢ², resampling rule, likelihood and numerical precision under the adopted particle budget.
- Preserve the moment-vector order and weighting matrix, conditional shock draws, initial-state distribution and simulation horizon.
- Compute observed and counterfactual histories with their own policies.
- At A4–A5 select a simulation rule from the integral and objective. Fixed draws make objectives reproducible; applying a nonlinear objective to an unbiased simulated quantity generally creates finite-simulation bias (E[log p̂] ≠ log E[p̂]). Increase the draw count or use a correction justified for the adopted estimator. For importance integration choose a proposal q covering the target density f and use weights f/q; report the chosen proposal, weights and integration accuracy. For multivariate truncated normal probabilities, choose a sequential conditional simulation (GHK) implementation where direct draws are inefficient.
- For inference about posterior quantities, A4 defines the likelihood, prior and target posterior (or quasi-posterior) from the identified economic objects. A5 runs the adopted specialist sampler through the existing analysis stage and retains draws, target density, algorithm, initial values, warm-up, seeds, and appropriate convergence and effective sample size information. A5 reports the posterior interval or decision probability relevant to the claim.
- At A5 evaluate first-stage estimation and simulation contributions to sampling variation through the adopted covariance or resampling procedure; retain the relevant seeds, draws and parameter-to-moment map. Repeating the second stage alone conditions on the first stage; a bootstrap for the full estimator repeats both stages with the adopted dependence units. For simulated moments based on unbiased frequency simulators with independent simulation per observation, fixed draws per unit can yield consistent estimates with simulation variance in the asymptotic covariance. A simulated likelihood's logarithm can introduce bias at finite draws; under the usual smoothness and bias-order conditions the draw count per observation must increase faster than √N to neglect this bias at root-N scale. Choose an inference procedure compatible with common draws or bias-corrected simulators when adopted instead.
- Research prose consumes the requested numerical estimates and economic comparisons under WRITING.
