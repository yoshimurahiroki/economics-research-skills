<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/dynamic-models/games.md SECTION` (its number or title).

- Continuous-time entry and exit
- Discrete-time entry game and policy deviations
- Sequential estimation under game equilibrium
- Capacity and product choice game
<!-- END GENERATED CONTENTS -->

## Continuous-time entry and exit

- Two firms observe both activity indicators.
- Independent Poisson opportunities arrive at rate `λ` for each firm.
- At an opportunity the firm chooses whether to toggle activity, paying `K_e` on entry or `K_x` on exit.
- Active firm `i` earns flow `π_i(s)=s_i(A-Bs_j)`.
- The discount rate is `ρ>0`; choice shocks are independent unit-scale type-I extreme value and normalized to mean zero for the inclusive calculation.

With `T_i s` toggling firm `i`, let `d_i(s)=V_i(T_i s)-V_i(s)-K_i(s)` and `p_i(s)=1/(1+exp[-d_i(s)])`. Values solve the coupled equilibrium equations

`ρV_i(s)=π_i(s)+λ log(1+exp[d_i(s)])+λ p_j(s)[V_i(T_j s)-V_i(s)]`.

- The first term after flow is the firm's optimal response at its own opportunity; the last is the rival's transition at its opportunity.
- The solver starts at zero values, records that selection rule, and checks the original coupled Bellman equations.
- Distinct roots can exist for different primitives and starts.
- A specification that selects another equilibrium requires its own documented selection procedure.

- The endogenous generator has off-diagonal `Q(s,T_i s)=λ p_i(s)` and diagonal `-Σ_i λp_i(s)`.
- For `ν=max_s[-Q(s,s)]`, the sparse matrix `P=I+Q/ν` is stochastic, and the one-unit transition is `exp(Q)=exp(-ν) Σ_{k≥0} ν^k P^k/k!`.
- The execution calls official [`scipy.linalg.expm(Q)`](https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.linalg.expm.html) directly and reports generator row sums, probability row sums and nonnegativity.
- `transition_probability_residual` and its named statistic `ct_transition_probability_residual` replace the former comparison between two implementations of the same matrix exponential.
- When opportunity data are supplied, a nested likelihood re-solves the coupled equilibrium while estimating entry cost, with the discount rate, arrival rate, flow parameters and exit cost fixed.
- The output reports the likelihood score, local choice information and response rank.
- The scenario solves the fitted game again after changing entry cost; its change in summed initial-state values is a private-value comparison, with the firms' normalized taste shocks valued as private payoffs.

These routines implement the stated models. The general finite-state game NFXP and MPEC interface is owned by `skills/econ-data/scripts/equity.py dynamic` and `equity_io.py`.

## Discrete-time entry game and policy deviations

- Two firms observe last period's activity `s=(s₁,s₂)` and independently choose current activity `a=(a₁,a₂)` simultaneously after receiving independent mean-zero unit-scale private type-I extreme-value shocks.
- Next period's state is `a`.
- Firm `i` earns `a_i(A-Ba_j)-K a_i(1-s_i)`.
- Discounting and shock normalization are fixed. The solver's zero-logit starting point defines a numerical equilibrium selection. To interpret the result as a prediction for the observed economy, specify how the data and intervention select an equilibrium.
- For each candidate policy, policy evaluation solves `V_i = (I-βP)^-1(r_i+H_i)` where `P` is the induced joint-action transition and `H_i` is the firm's binary entropy.
- A root solver equates each firm's policy to the logit of its two expected action values, integrating over the rival's contemporaneous policy.
- The saved policy residual evaluates this original best-response condition.

- The runner estimates state-specific choice probabilities from the supplied panel and forms alternative policies by adding each listed constant to one firm's log odds at every state while holding its rival's estimated policy fixed.
- A common unobserved market type and independent private shocks to choices are two different sources of variation. Identify type-specific policies and transitions using within-market repeated observations and variation between markets, with restrictions on the mixture and its initial distribution. The implemented game runs with a single market type; use a specialized estimator when such heterogeneity is required.
- The other payoff parameters, discount and transition are fixed at their declared values.
- The implementation evaluates equilibrium and alternative discounted values by the exact finite-state Markov equation.
- For every firm, initial state and deviation, optimality implies `V_i(p)-V_i(p_i',p_j) ≥ 0`; the estimation criterion sums squared negative parts of these gains.
- They are affine in entry cost.
- The saved `sample_inequality_set` is their exact intersection with the declared cost bounds, and the displayed representative cost is its midpoint when the intersection is nonempty.
- When it is empty the representative minimizes the criterion.
- The finite-deviation BBL-style estimator evaluates two binary policies, four states and a finite collection of shifts using exact Markov values. For continuous actions, specify the conditional action distribution, private information, transitions and economically admissible deviations; use a specialized forward-simulation implementation of policy values and deviation gains. Optimality over the implemented deviations is weaker than optimality over every feasible policy.
- The sample inequality set and its representative describe the observed sample. At the final inference stage, select a confidence procedure according to the desired coverage: pointwise coverage of each true parameter or simultaneous coverage of the entire identified set. Coverage of either kind comes from the chosen confidence procedure, while the sample set and its midpoint describe the observed sample.
- The result retains the input identity, estimated probabilities, deviations and gains.
- Specify `options.estimation_method="bbl"` (or `"moment_inequalities"`) for the finite-deviation estimator, or select one of the sequential estimators below. The default is EPL. To compare methods explicitly, supply the other names in `comparison_methods`; for example, EPL with `["npl","slc","bbl"]` executes the former four-method comparison.
- The primary estimate determines the entry cost for both baseline and changed equilibria. With BBL, the scenario evaluates the sample set's midpoint or the minimum-violation representative when the sample set is empty; `counterfactual_parameter` records this status and the two costs. For a nonempty sample inequality set this representative effect comes from its midpoint. For an empty set the effect evaluates the minimum-violation parameter recorded in the result. For a set-wide policy claim, solve the adopted equilibria over the identified set and report the resulting range.
- The runner saves the primary method and actual comparison methods in `fullresults` and `computation`. Estimates from BBL and sequential methods retain separate `bbl` and `sequential` fields when those methods run.
- Initial-state weights and horizon determine the private-value comparison. Set `options.initial_state_distribution` in state order, giving weights that sum to one. The default puts mass one on the empty state. `initial_state_comparison` preserves weights, horizon and baseline and changed summed private values.

## Sequential estimation under game equilibrium

- For the discrete entry game, write `x` for the eight policy log odds and `Ψ(x,K)` for the vector of logit best-response indices after evaluating the continuation values under `x`.
- Equilibrium is `G(x,K)=x-Ψ(x,K)=0`.
- The data criterion is the negative sum of the two firms' conditional binary log likelihoods, evaluated on observed states and actions.
- Entry cost is estimated while the discount factor, profit, competition and transition are fixed.
- The initial iterate uses the empirical state-specific choice probabilities.
- Pool observations across markets and dates when they share one stationary equilibrium policy, or specify an identified mixture of equilibria. A pool of distinct equilibrium policies generally falls outside the equilibrium policy set. Use states visited with sufficient frequency for the first-stage choice probabilities. The implemented sequential estimators use the common empirical policy and require positive counts of both actions at every firm-state.
- Every selected method uses the same bounded scalar likelihood optimization and saves its iteration trace.

- Sequential pseudo-likelihood (NPL) holds the current policy fixed while maximizing the likelihood at `Ψ(x_k,K)`; it then sets `x_{k+1}=Ψ(x_k,K_{k+1})`.
- EPL instead uses the Newton-corrected mapping `N(x_k,K)=x_k-G_x(x_k,K)^-1G(x_k,K)` in the likelihood and updates `x_{k+1}=N(x_k,K_{k+1})`.
- SLC evaluates `G_x` and `G_K` at `(x_k,K_k)`, solves `G_x z=-G` and `G_x y=-G_K`, and maximizes the likelihood on the affine linearized equilibrium `x_k+z+y(K-K_k)`; that affine prediction supplies `x_{k+1}`.
- The routines use the existing numerical adapter to official `scipy.differentiate.jacobian` for the central-difference policy Jacobian, record the condition number of `G_x`, and require convergence of both cost changes and the original equilibrium equation.
- The saved pseudo-score checks the NPL fixed-point first-order condition.
- The constrained score uses `dx/dK=-G_x^-1G_K` and checks the original equilibrium-constrained likelihood for EPL and SLC.
- Each sequential method selects the local fixed point reached from the empirical initial policies and recorded cost starting point. The result also saves the spectral radius of the derivative of the policy response with entry cost fixed. Radius below one is a local stability condition for the fixed-cost policy iteration; the joint parameter-policy iteration and the identification of the equilibrium from data each need their own conditions.
- For locally unstable NPL responses or distinct roots from different starts, choose an equilibrium-constrained likelihood or a Newton/linearized estimator (EPL/SLC) when its Jacobian is nonsingular and its identifying conditions hold. Check the resulting equilibrium residual and constrained likelihood score. A converged NPL pseudo-likelihood fixed point can depart from a constrained likelihood optimum. Match numerical equilibrium selection to the specified data-generating and counterfactual selection.

## Capacity and product choice game

- Two firms observe last period's pair of actions and simultaneously choose one of four alternatives: inactive, product A with capacity one, product A with capacity two, or product B with capacity one.
- The chosen pair becomes the next state.
- Firm `i`'s payoff is `q_i[m(product_i)-B q_j h(product_i,product_j)]-K max(q_i-q_i,previous,0)-C 1{active before and after and product changes}`, where `h` is 1 for the same product and 0.3 for different products.
- Demand margins, competition, investment and switching costs are supplied in the specification.
- Independent mean-zero unit-scale private extreme-value shocks produce multinomial logit policies.

- For the 16 joint states, the policy-weighted transition and flow plus own entropy determine each firm's value by a 16-by-16 linear solve.
- For each firm, state and own action, the response integrates current payoff and continuation value over the rival's action.
- Equilibrium equates the three log odds relative to inactivity to these action-value differences; the root starts at zero log odds.
- The output records all 32 firm-state policies, transition matrix, values, the original policy and Bellman residuals and the selection start.
- Observed joint state/action panels identify investment cost through a nested likelihood with the other primitives fixed.
- The solver records local choice information, response rank, likelihood score and original equilibrium residuals.
- The scenario solves the game again at the fitted cost and after its specified change. Name the initial distribution of the 16 joint states and the horizon for the policy comparison. The runner's stationary values are infinite-horizon; `options.initial_state_distribution` supplies the probability vector in state order, with the empty market as the default. It records weighted total private values in `initial_state_comparison` and retains the original empty-market values. Each initial state gives its own value change, covering the empty market and existing capacity and products.
