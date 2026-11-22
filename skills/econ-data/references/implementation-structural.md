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
- Register the builder, model specification, package revision and Julia environment as that stage's dependencies, and save its fitted quantities and required post-estimation state through the same result lifecycle.
- [`price_elasticities!`](https://github.com/jamesbrandecon/NPDemand.jl/blob/bdb124a6e29d87363ebb6eb5c2d19e613081d879/src/price_elasticity.jl) populates market-indexed elasticities and Jacobians for the fitted problem.

## Structural model execution

- Execute structural work against the adopted [model and identification specification](../../econ-design/references/designs.md#structural-estimation-and-counterfactuals).
- Use the existing `equity.py fit` and `dynamic` entry points when their demand, quantity-competition or finite-state game implements the requested research model; use their computed market outcomes directly for a research task.
- Invoke another selected specialist engine from the project's existing analysis entry point when its model is required.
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
- Add micro moments through the documented `MicroDataset`, `MicroPart` and `MicroMoment` contracts with the actual sampling weights and target definitions.
- Evaluate share inversion, the GMM objective/score and the pricing conditions; carry the fitted substitution derivatives into elasticities, diversion, costs and each scenario's equilibrium.
- Keep numerical integration draws fixed across objective evaluations and same-draw scenario comparisons.
- Re-estimate and re-solve within each requested resampling replication using that replication's independent sampling unit.

| Native result | Extraction into the existing result owner |
| --- | --- |
| PyBLP equilibrium and welfare methods | [`EconomyResults`](https://github.com/jeffgortmaker/pyblp/blob/16536807004b16c24fb40b931531b45b33884e00/pyblp/results/economy_results.py) outputs scenario prices, shares, population-normalized profits and consumer surplus through separate methods. Save the same scenario's inputs and outputs together, with market size and the adopted monetary conversion. The counterfactual procedure below supplies the complete call sequence. |
- For a counterfactual, check which supplied inputs each result method changes and which defaults reuse baseline values.
- In `PyBLP`, `compute_approximate_prices` fixes baseline shares and price derivatives; `compute_prices` solves equilibrium prices.
- Under adopted constant marginal costs, recover baseline `costs = result.compute_costs()`, obtain `prices = result.compute_prices(firm_ids=new_firms, costs=costs)`, then `shares = result.compute_shares(prices=prices)` and `profits = result.compute_profits(prices=prices, shares=shares, costs=costs)`.
- `compute_profits` retains the old shares by default. Supply counterfactual shares alongside the new prices.
- Multiply population-normalized profits by the corresponding market size and charge the specified fixed and transaction costs in the action comparison.
- A model with quantity-dependent costs or changed choice sets uses the corresponding simulation and updated cost calculation.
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

- For CCP, two-step dynamic games and simulation estimators, match the fitted policy/transition support to every state and deviation consumed by the estimator.
- Preserve the moment-vector order and weighting matrix, conditional shock draws, initial-state distribution and simulation horizon.
- Compute observed and counterfactual histories with their own policies.
- Evaluate first-stage estimation and simulation contributions through the adopted resampling or covariance procedure; retain the relevant seeds, draws and parameter-to-moment map.
- Research prose consumes the requested numerical estimates and economic comparisons under WRITING.
