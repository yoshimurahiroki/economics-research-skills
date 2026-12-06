# Executable market models

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/market-models.md SECTION` (its number or title).

- Differentiated demand and supply
- Auction models
- Search, bargaining and platforms
- Cost, entry, switching and vertical-contract identification
- Matching
- Provider reimbursement
- Estimated and fixed parameters
- Estimating auction value distributions
<!-- END GENERATED CONTENTS -->

Use for market models run by `skills/econ-data/scripts/research_markets.py`: demand, conduct, entry and the baseline and scenario specification of a counterfactual.

Contents:

- [Differentiated demand and supply](#differentiated-demand-and-supply)
- [Auction models](#auction-models)
- [Search, bargaining and platforms](#search-bargaining-and-platforms)
- [Matching](#matching)
- [Provider reimbursement](#provider-reimbursement)
- [Estimated and fixed parameters](#estimated-and-fixed-parameters)
- [Estimating auction value distributions](#estimating-auction-value-distributions)
- The market runner accepts JSON containing `model`, a complete `baseline`, a `scenario` in the model's specified form (or null when the selected engine owns its counterfactual), `unit`, and `sources`.
- Sources identify the input with a description, path, or URL.
- Objects raise an error on unregistered fields.
- Run `python skills/econ-data/scripts/research_markets.py run SPEC.json --output RESULT.json`.
- The caller provides an existing output parent.
- Outputs contain model, engine, adopted inputs, options, finite named statistics with units, scenario results, and the specification hash.
- Existing research DAG commands can invoke this CLI with an argument array.

## Differentiated demand and supply

### A1–A4. Target, descriptive comparisons and model selection

- A1: Define the outcome of interest (choice probabilities, substitution, price responses, or a policy counterfactual), the population and the hypotheses about consumers and firms.
- A2: Compare prices, characteristics, product counts, ownership, inside and outside shares, and the variation in proposed demand and cost shifters across markets. Define potential market size and each market's choice set with its outside option. Treat unavailable products, zero recorded purchases among available products and endogenous product availability as three cases.
- A3: Revise the hypotheses about substitution and firm behavior using these comparisons.
- A4: Choose the demand model from the substitution pattern and the moments that identify its parameters.

- For zero recorded purchases or endogenous product availability, specify bounds on share measurement or a likelihood or moments that model sampling or selection. The share-inversion runner requires strictly positive inside and outside shares, so determine which choice sets and which estimator fit the observation process before preparing its sample.
- A4: Choose a demand system over products when the number of goods is small, expenditure shares are measured, and the economic restrictions on total expenditure, price responses and substitution are appropriate. With many products or predictions for new products, a characteristics-space specification pools information across alternatives through measured attributes. A single discrete choice per occasion supports choice-probability models; simultaneous purchases, complementarity, continuous quantities and zero-purchase corners require a choice over bundles or quantities with the corresponding expenditure and feasibility constraints.

| Model | Substitution and identifying variation |
| --- | --- |
| Logit | Proportional substitution with independent taste shocks; observe prices, market shares and valid instruments for endogenous characteristics. |
| Nested logit | Within-category substitution; identify the within-nest correlation with variation in the composition and size of nests. |
| Random-coefficients logit (RC) | Substitution varies with consumer tastes for product attributes; identify the taste dispersion and demographic interactions from the corresponding variation in choice and product composition. |
| Random-coefficients nested logit (RCNL) | Both within-category substitution and taste heterogeneity matter; identify the nesting parameter and taste dispersion with the corresponding distinct moments. |

- For homogeneous logit, the odds ratio between j and k is `s_j/s_k = exp(delta_j-delta_k)`, independent of the remaining alternatives; removing j diverts its demand to each remaining alternative in proportion to that alternative's original share. When the diversion or price response determines the claim, compare that restriction with the observed pattern of substitution between similar alternatives. Nested logit permits correlated shocks within a group and retains conditional independence of irrelevant alternatives (IIA) within that group. With independent shocks given an individual's random coefficients, individual odds retain IIA but aggregate odds generally vary with the choice set through the integration over heterogeneous tastes.
- Identify mean tastes from changes in price and other characteristics, and dispersion and covariance from changes in the composition and proximity of alternatives, or from appropriate moments relating individual attributes and choices. Specify the distribution, scale normalization, sign and covariance restrictions before estimation. Estimate covariance parameters where their own moments identify them.
- An independent extreme-value match shock adds expected utility as the number of alternatives grows, even for identical observed attributes: the log sum increases with the number of copies. Report preferences for measured attributes and the utility of new independent matches as two terms when product availability determines welfare.
- Use demand alone when the target is identified by demand moments. Add supply when firm conduct and the marginal-cost function have economic support and the supply moments inform the target. An unsupported supply restriction changes the demand estimate through the common parameters.
- Utility for consumer i and product j in market t is `delta_jt + mu_ijt + epsilon_ijt`. Outside utility is epsilon_0 and `delta = X1 beta + xi`.
- Heterogeneity is `mu = X2 (Sigma nu + Pi d)` with integration nodes `nu`, individual demographic characteristics `d` and integration weights.
- Independent extreme-value errors give conditional logit probabilities; integrating them gives shares.
- Nested logit adds within-group correlation rho.
- Invert shares market by market. For logit, `delta_jt = log(S_jt) - log(S_0t)`. For simple nested logit, `delta_jt = log(S_jt) - log(S_0t) - rho * log(S_j|ht)`, where `S_j|ht` is product j's observed share within nest h.
- For nonnested RC logit, iterate `delta <- delta + log(s_observed) - log(s_model)`. For RCNL, use `delta <- delta + (1 - rho) * (log(s_observed) - log(s_model))` (within-nest rho when nests have distinct correlations). Both maps target equality of observed and simulated shares.
- Excluded instruments Z satisfy `E[Z'xi]=0`; for endogenous characteristics, use distinct excluded instruments with variation that shifts those characteristics and is independent of xi.
- Supply instruments satisfy the analogous cost-error restriction.
- GMM minimizes `g(theta)' W g(theta)`, with the separate demand and supply moments stacked when supply is specified. In the nested fixed-point algorithm (NFXP), each nonlinear trial uses share inversion and linear IV-GMM to concentrate out eligible linear coefficients. With supply, retain the endogenous price coefficient in the nonlinear search because it determines markups and recovered marginal costs.
- Use two-step GMM (`solve.method="2s"`) as a candidate: an initial fit supplies a consistent weighting matrix and the second fit uses it. Record the weighting type and justification for one-step GMM when adopted. Estimation weighting (`W_type`, `W`) determines the point estimate; A4–A5 address the covariance of the adopted estimate.
- State the fixed effects required by the economic model and the variation left for identification. The runner accepts formulation strings; high-dimensional absorption uses direct `pyblp.Formulation(..., absorb=...)` in the official route.
- Identification of each endogenous characteristic, heterogeneity parameter, demographic interaction and nesting correlation requires independent moment variation. Specify the demand and cost shifters, exclusion restrictions, relevance and local rank for the moment map.
- Candidate instruments are local and quadratic differentiation instruments (the numbers of nearby products and squared distances in exogenous characteristic space, separated by own firm and rival firms), expected price from a first stage using exogenous variables when relevant, and counts of products in the same nest. Justify the exogeneity of the product characteristics, placement and shifters. The direct `pyblp.build_differentiation_instruments` route or data preparation creates explicit instrument columns; the JSON runner consumes those columns.
- Consider feasible approximate optimal instruments as an estimation candidate when the exclusion restrictions and the model behind the conditional expectations have economic support. With supply, expected prices can come from solving the adopted pricing model; with demand alone, use a first-stage prediction of expected prices from exogenous variables.

- When individual choice histories and alternative characteristics are observed and individual choice sets are latent, specify preferences and the process assigning consumers to sets; for aggregate shares admit latent availability and default-specific consideration (Crawford et al. 2021, pp. 4–7, 18–19).
- Condition the utility-shock distribution on observed characteristics and the assignment to sets, with assignment depending on characteristics and expected shocks. Integrate over sets for joint estimation and counterfactual reassignment; use sufficient sets formed from choice histories for estimation of preferences by conditioning (Crawford et al. 2021, pp. 5–7, 10, 17–18). See the [structural execution procedure](../../econ-data/references/implementation-structural.md#structural-model-execution) for sufficient-set likelihoods.
- Specify the support of the assignment distribution, assigning zero probability outside the feasible support; with independent consideration use product-specific logistic inclusion probabilities on the feasible support. Identify assignment and preferences using auxiliary observations, exclusions or the asymmetric demand responses under the restrictions of the consideration model (Crawford et al. 2021, pp. 10–11).
- With linear utility and exchangeable shocks yielding the probability rank ordering, form the intersection of the occasion-specific sufficient sets; use pairwise maximum score on this common set of two or more alternatives, normalizing coefficient scale (Crawford et al. 2021, pp. 16–18).
- For aggregate default-specific consideration with active fraction `rho`, specify inside shares `P_j=rho*s_j` and default share `P_0=1-rho+rho*s_0`. With a common active fraction within a market, identify utility slopes from inside-good log share ratios and exogenous attribute differences (Crawford et al. 2021, pp. 18–19).

### A4. Numerical specification

- Configure share inversion through `solve.iteration` with `squarem` as the main candidate. For a difficult inversion, consider `lm`; use direct `pyblp.Iteration("lm", method_options, compute_jacobian=True)` when adopting its analytic Jacobian. The guide uses an infinity-norm tolerance of `1e-14` to `1e-12` for inversion; select the tolerance and limits for the model and record the actual options.
- Specify economically grounded bounds on price coefficients, taste dispersion, nesting correlations and other nonlinear coefficients. Consider analytic-gradient `l-bfgs-b` with tight stopping tolerances and several starting values. Use the official stable log-sum-exp evaluation and define which solution properties qualify a candidate for adoption.
- For a few continuous random coefficients, consider a high-order Gauss-Hermite product rule (`integration.method="product"`). For higher dimensions, consider sparse grids (`grid`) or scrambled Halton draws (`halton`); set the quadrature order or draw count and, for stochastic construction, the seed. Keep the resulting nodes and weights fixed across evaluations, candidate fits using the same rule and counterfactuals. Some numerical quadrature weights are negative; observed population weights in `agent_data` represent nonnegative masses.
- Choose whether marginal costs vary with quantity. With a quantity term in the cost function, give the units and functional forms of marginal cost and total variable cost, and identify the endogenous quantity using additional instrumental variation under the exclusion restriction. Specify whether the pricing first-order conditions account for quantity dependence and how costs respond to counterfactual quantities.

### A4. Economic quantities and runner specification

- For single-product prices, own and cross derivatives form D, with `D_jk = ds_j/dp_k`.
- The elasticity is `D_jk p_k / s_j`; diversion from j to k is `-D_kj / D_jj`.
- With constant marginal costs, multi-product firm f chooses prices to maximize `sum_{j in f} (p_j-c_j)s_j`; the ownership-adjusted derivative matrix gives the first-order markup vector and marginal cost. For quantity-dependent marginal costs derived from total costs, define profit using revenue less those total costs.
- With price-setting firms, recover the markup `m_j` implied by estimated demand and the pricing first-order conditions, and estimate the price equation `p_j = c(x_j,w_j;gamma) + lambda*m_j + omega_j` by IV using instruments for the markup. The maintained pricing model implies `lambda=1` (Pakes 2021, p. 401).
- With price-affine quasilinear utility `v_ij - alpha_i p_j`, each agent's `alpha_i > 0` is common across products.
- Divide each agent's expected log sum by that agent's alpha, then integrate.
- Multiply shares, per-consumer profit and consumer surplus by market population when reporting aggregate amounts.
- Producer surplus before real fixed production costs equals profit plus those costs.
- Social surplus equals consumer surplus plus that producer surplus plus government revenue minus real fixed production costs; equivalently, it equals consumer surplus plus profit plus government revenue.
- An ownership change changes the first-order conditions.
- Changes to marginal costs, product attributes, utility, product availability or policy alter the equilibrium and welfare; retain product market size and common currency units in the input interpretation.

- With latent individual choice sets, add the alternative j to the observed inner set and the known outer set, evaluate fitted logit probabilities on both, and average the lower and upper probabilities over the target population for guaranteed availability of j (Crawford et al. 2021, pp. 22–23).
- Multiply one minus the two probability endpoints by the absolute price coefficient times own price for the own-price elasticity magnitude; multiply the other guaranteed available product's probability endpoints by the absolute price coefficient times its price for the cross-price elasticity. For a common positive marginal utility of money divide the inner and outer expected log sums by that coefficient to bound consumer surplus (Crawford et al. 2021, pp. 22–23).

- `model: blp` requires baseline fields `products`, `linear`, `nonlinear`, `supply`, `integration`, `solve`, `counterfactual`, `optimal_instruments`, and `add_exogenous`; optional fields are `agent_formulation`, `agent_data`, `market_sizes` and `report_agent_surplus`.
- Product records require market_ids, product_ids, firm_ids, positive prices and shares, positive outside share in each market, and demand_instruments fields for the excluded instruments.
- Ownership is binary and is determined by firm_ids in both the baseline and counterfactual.
- The runner refuses ownership and numbered ownership columns in products or entry_products before estimation; these PyBLP fields take precedence over firm_ids.
- Use the direct PyBLP ownership-matrix interface for an adopted partial-ownership model.
- Add nesting_ids for nesting and supply_instruments fields for endogenous supply.
- Set `add_exogenous` to false when a characteristic is endogenous, and provide all exogenous regressors, the intercept and excluded instruments explicitly in the demand_instruments columns; their projected design must identify the parameters.
- Formulation strings are PyBLP formulas.
- `nonlinear`, `supply`, `integration`, and `counterfactual` accept null when absent; integration has method, size and options.
- `solve` uses PyBLP Problem.solve arguments; optimization and iteration each have method and options.
- The runner uses `Problem`, `Formulation`, `Integration`, `Optimization`, `Iteration` and `ProblemResults` methods for estimated coefficients, shares, costs, elasticities, diversion, markups, consumer surplus, and optional approximate optimal instruments.
- A counterfactual contains `keep_product_ids`, `firm_ids`, `costs` and `utility_shifts`, with one value per retained observation in original order.
- `Simulation.replace_endogenous` solves new multiproduct Bertrand prices; the runner checks convergence, profit gradients, and profit Hessians.
- Its profits are per potential consumer, and market-level conversion is determined by the supplied population.
- Retention implements product exit and ownership changes.
- Optional `entry_products` provides new product records in existing markets and `entry_xi` supplies one structural utility shock per entrant; arrays for costs, firms and shifts cover retained observations followed by entrants.
- Specify the entrant characteristics, utility shock and cost from the adopted identification and simulation design.
- For a new choice set, compare entrant attributes with their observed joint support. State the source of entrant unobserved attributes and costs separately. Predictions outside the observed support depend on the adopted taste distribution, utility function and cost restrictions; measured characteristics leave those predictions unidentified.
- Specify availability and the resulting market population consistently.
- For entry, exit and policy comparisons, add the adopted real fixed and entry costs, external benefits or damages, and policy implementation costs to the same welfare accounting; record each cost at its adopted value, zero where so adopted.

- For observed individual heterogeneity, supply the native `agent_formulation` and an `agent_data` record array with `market_ids`, `weights`, `nodes0` through `nodes{K2-1}`, and the demographic variables used by the formula.
- Optional `agent_ids` preserves observed identifiers.
- Each demographic variable is one scalar column per individual; the market's products form their common choice set.
- Set `integration=null`: the declared nodes and population weights reach the [official `Problem` constructor](https://pyblp.readthedocs.io/en/stable/_api/pyblp.Problem.html) unchanged.
- Supply every nonlinear-characteristic node column, even for columns fixed to zero in sigma.
- Weights are finite, nonnegative and sum to one within each market, with absolute tolerance `1e-10`.
- `solve.pi` and its native bounds use nonlinear product characteristics in rows and formulated demographic columns in columns.
- The official GMM response supplies each interaction's estimate, standard error, fixed/estimated status and labels; use its standard error from the A5 fit.
- `agent_population` saves the effective market and agent IDs, nodes, weights, demographic labels and evaluated demographic matrix in native row order.
- Attribute definitions, units, source population and their relation to identifying market variation belong in the adopted specification and sources.
- The `agent_data` weights integrate the population distribution of attributes and tastes. Observations given a purchase, recorded second choices and the joint distribution of attributes and selected alternatives can instead identify taste heterogeneity via micro moments; their sampling probabilities and denominators determine those moments. Use the direct PyBLP `MicroDataset`, `MicroPart` and `MicroMoment` calls in the [structural execution reference](../../econ-data/references/implementation-structural.md#blp-estimation-and-equilibrium-counterfactuals) for this estimator. Passing attributes through `agent_data` supplies integration nodes and weights to the GMM criterion; the micro moments above carry the identification.

### A5. Candidate estimation and counterfactuals

- When the changed market admits several rest points, estimate an adjustment or learning rule from the sequence of prices and choices and simulate the market from its initial conditions. Use the simulated adjustment paths and their terminal outcomes to obtain the distribution of counterfactual prices, quantities and profits (Pakes 2021, pp. 402, 413–414).

- Execute the adopted candidates with the same sample, moments, weight matrix, objective scaling and integration nodes across starting values for a given GMM step. Save the weight matrix, objective, projected gradient, reduced Hessian eigenvalues, share inversion convergence, log-share residuals, effective numerical settings and failed attempts. The saved `native_fit` contains the official result and its Hessian and weighting information; JSON summaries give `objective`, `gradient_norm` and `share_max_abs_error`. Calculate the log-share residual using saved fitted and observed shares. The runner raises on numerical errors or failed convergence and on a share error above `1e-8`.
- Adopt the candidate with the lowest objective among comparable valid solutions: a small projected gradient, a positive semidefinite reduced Hessian within tolerance, and converged share inversion. Repair numerical errors such as near-singular linear systems and retry the calculation before admission. Save each failure with its actual error. Local rank and numerical convergence qualify the fit; A6 addresses statistical weakness of the identifying variation.
- For the optimal-instrument candidate, start with a valid initial `ProblemResults`, call `result.compute_optimal_instruments(method="approximate")`, construct the updated problem with `opt.to_problem()`, and call `solve` on that problem with the adopted settings. Retain the initial and updated fits, moments, instruments and objective scaling. The flag `optimal_instruments=true` in the JSON runner computes and saves the instrument matrices; re-estimation uses the direct official route. Use the prediction of expected prices specified in A4 for the specification with demand moments alone.
- Save the effective integration nodes and weights with each fit. Repair integration errors that prevent a valid solution. Save the adopted estimates and economic quantities for the main tables and figures; proceed to A6 with that fitted result.

- Set counterfactual `costs` to `null` for an ownership or exit scenario that holds each retained incumbent's fitted marginal cost constant.
- The runner selects those costs from the same `ProblemResults.compute_costs()` result in the retained product order, then solves the new equilibrium once through `Simulation.replace_endogenous`.
- Explicit arrays specify an adopted change in marginal costs.
- For quantity-dependent marginal costs, use the direct official quantity-updating price solver or simulation (`constant_costs=False`, with the corresponding supply formulation and cost function) under the pricing conditions specified in A4. Save costs evaluated at the new quantity and verify its price-setting conditions. The current JSON `costs` array supplies fixed marginal costs for the scenario.
- An entry scenario supplies costs for every retained product and entrant.
- Saved `cost_source` identifies the selected cost assumption, and the returned prices, shares, profits and welfare all use that scenario's equilibrium.
- These operations follow the [official simulation interface](https://pyblp.readthedocs.io/en/stable/_api/pyblp.Simulation.replace_endogenous.html).

- Each completed BLP run saves its native `ProblemResults` in `native_fit` inside the same atomic JSON result.
- The binding retains the PyBLP version, serialized-object hash and the data, model, integration and estimation specification hash.
- This uses the native format of [`ProblemResults.to_pickle`](https://pyblp.readthedocs.io/en/stable/_api/pyblp.ProblemResults.to_pickle.html).
- To evaluate another intervention, run `python skills/econ-data/scripts/research_markets.py counterfactual RESULT.json SCENARIO.json --output NEW_RESULT.json`, where `SCENARIO.json` contains the counterfactual object above.
- Consume the project's own generated fit in the same PyBLP version.
- The command preserves the fitted parameters, original product order, integration nodes, weights, observed identifiers and demographic design, then solves the changed equilibrium through the existing simulation owner.
- It saves prices, shares, profits, welfare and common displays with `execution.estimation: reused` and the producing fit's path and hashes.
- The new result references the original fit; further interventions consume that original `RESULT.json`.
- Both input files remain preserved.

- Before calculating surplus, `blp` evaluates `dX1/dp beta + dX2/dp (Sigma nu + Pi d)` at every agent in each baseline and counterfactual market.
- The combined derivative must be independent of prices, finite, strictly negative, and common across that agent's products.
- The symbolic price-affinity check combines estimated coefficients before substituting the product attributes of incumbents and entrants; zero contributions and exact cancellations therefore retain their actual meaning.
- Product equality uses relative tolerance `1e-10` and absolute tolerance zero.
- A violation raises `ValueError` before surplus is computed.
- Product-specific money utility or nonlinear price utility requires an adopted compensating-variation calculation through econ-design.
- Each scenario computes surplus once for the reported surplus and welfare total.

- The counterfactual reuses the fitted `problem.agents` market and agent IDs, integration nodes, weights and evaluated demographics.
- It selects the rows of remaining markets in their original order and preserves every node column, even for columns whose fitted sigma is zero.
- The [official `Simulation` constructor](https://pyblp.readthedocs.io/en/stable/_api/pyblp.Simulation.html) receives those arrays, the fitted `pi` and a formula listing the evaluated demographic columns in their original order.
- Thus a market exit preserves categorical indicators and their fitted coefficients.
- `counterfactual.agent_population_rows` maps its agents to the baseline's saved population.
- The linear formulation runs on product data.

- An optional `market_sizes` object maps every baseline market's string ID to its positive potential-consumer count.
- The runner multiplies each market's saved per-consumer surplus by that count, retains the market totals, and sums them into `aggregate_welfare`.
- A market whose inside products all exit keeps its population count and individual rows, with zero consumer surplus at the normalized outside option.
- Named statistics save the total consumer, producer and social surplus in each scenario and their changes.
- The `welfare_totals` display carries the population weights and monetary unit into the common gallery and Writing context.

- Set `report_agent_surplus:true` to retain the official `compute_consumer_surpluses(keep_all=True)` values.
- `agent_welfare` and the `consumer_types` display pair each value with its market, within-market agent index, supplied agent ID, integration weight, evaluated demographic coordinates and taste deviation `Sigma nu + Pi d`.
- The original demographic labels and baseline row order accompany both scenarios.
- The same nodes and attributes identify each type before and after the intervention; aggregate their surplus with the saved weights.
- Group membership and its population denominator follow the adopted attribute definitions and weighting map.

### A6. Minimal robustness and interpretation of the adopted fit

- Compare the IV estimate of the coefficient on the demand-implied markup with one; measure the fraction of price variation accounted for by the pricing equation across products and the contribution of markup variation to within-product price changes over time (Pakes 2021, pp. 401–402).

- Read the covariance of the adopted GMM moments from the A5 fit, which uses the independent sampling or shock units and allows for the specified dependence (for example, common market shocks). `solve.se_type` sets official inference; `W_type` and `W` set the estimation weights. Report the coefficient standard errors and intervals for the economic quantities at issue. For clustering, supply the corresponding `clustering_ids`. When a weight update changes the point estimate, return to A4–A5 and retain the adopted specification and result history.
- When the supply restriction determines the substantive conclusion, compare demand moments alone with the joint specification. For a GMM objective-difference test, use valid nested moment sets on the same sample, compatible efficient weighting and common objective scaling, and the degrees of freedom of the restrictions tested. State which demand or supply exclusion and common-parameter restrictions the objective difference evaluates (eq. (32), p. 1130).
- When weak identification of a price coefficient or a taste parameter affects the conclusion, profile the GMM objective by fixing the parameter on an economically relevant grid and optimizing over the remaining parameters; relate the resulting fit and elasticities or policy quantities to the hypothesis. Use a weak-identification-robust inference procedure valid for the adopted target. The guide's objective profiles describe parametric identification; select a confidence-set procedure from its own methodological basis.
- When the conclusion is sensitive to integration error, fix the adopted parameter values, recover mean utilities with a high-precision integration rule, then compare simulated share errors under the candidate integration rules at those mean utilities. Compare the corresponding elasticity or policy quantity at the same coefficient values. When multiple valid local solutions, alternative numerical precision or equilibrium selection affect the conclusion, compare the relevant alternatives here. Changes to the hypothesis or main estimate lead back to A3–A5.
- When the estimated taste distribution determines a welfare ranking, compare the distributions that agree with the identifying variation and economically justified restrictions. When the contribution of independent match shocks determines the gain from additional choices, compare a specification in which characteristics govern the utility of those choices with one that draws a shock for every new choice. Evaluate the claim with the alternative's fitted values.

- Inspect the availability and utility of alternatives in the specified sets and verify that assignment masses outside the feasible support are zero; alternative-specific constants and taste dispersion leave the availability restriction unchanged (Crawford et al. 2021, pp. 8–11).
- Compare set sizes and the distribution of estimated preferences under complete sets, purchase histories and shorter windows using the same population and attributes (Crawford et al. 2021, pp. 25–29).

Sources: [Conlon and Gortmaker (2020)](https://doi.org/10.1111/1756-2171.12352), RAND Journal of Economics, printed pp. 1108–1161 (PDF page 1 corresponds to p. 1108). The following passages identify the guidance above:

- Model selection (pp. 1114–1116): “the most important set of characteristics governing substitution is categorical” (p. 1115); choose the supply side from information about conduct and marginal costs (p. 1114).
- Inversion (p. 1116, eq. (15)): “the contraction must be dampened”. The simple nested-logit formula is on p. 1112, n. 10.
- GMM and fixed effects (pp. 1113–1117, 1133, 1151–1152): “Once to obtain a consistent estimate for W and a second time to obtain the efficient GMM estimator.” (p. 1114); “the within transform can be used to absorb a single-dimensional fixed effect.” (p. 1117).
- Inversion algorithms and numerical evaluation (pp. 1118–1122, 1132–1136): “we find the SQUAREM to be the fastest and most reliable accelerated fixed point approach” (p. 1120); “a protected version of the log-sum-exp function” (p. 1121).
- Optimization (pp. 1120–1121, 1143–1145): “placing box constraints on parameters, using gradient-based optimization routines, and setting tight optimization tolerances” (p. 1143).
- Integration (pp. 1122–1125, 1137–1138, 1154–1155): “use product rules to a relatively high degree of polynomial accuracy” (p. 1125); compare integration error in Figure 1 (p. 1138).
- Instruments and inference (pp. 1126–1132, 1138–1143): “Both the supply and demand moments are informative for the θ2 parameters.” (p. 1128); “The differentiation IV come in two flavors: Local and Quadratic.” (p. 1132); “Updating results with optimal instruments in PyBLP requires only the last two lines of code in Figure 6.” (p. 1129). “weak identification” arises when “the objective function becomes flat with respect to the parameters” (p. 1142, n. 93).
- Quantity-dependent costs (pp. 1152–1153, Appendix A.3): “log q_jt is endogenous in that it depends on (ξ_t, ω_t)” (p. 1152, notation rendered inline).

See the [structural execution reference](../../econ-data/references/implementation-structural.md#blp-estimation-and-equilibrium-counterfactuals) for the existing official PyBLP call sequence. The market requirements pin PyBLP 1.3.0. The guide supplies methodological recommendations; the research design records the adopted choices and numerical options. The runner retains its versioned input and output contract.

- `model: equity` delegates its baseline directly to `equity.fit`; the `scenario` is null and the adopted equity counterfactual belongs in that specification.
- The same owner supports estimated demand, PyBLP simulations, and `model: cournot`.
- For the latter, inverse demand is `P=a-bQ`, firm cost is `c_i q_i + d_i q_i^2/2`, and a firm's best response is `clip((a-c_i-b Q_-i)/(2b+d_i), 0, capacity_i)`.
- Supply-side instruments identify inverse demand when observed quantity is endogenous.
- In a homogeneous market with inverse demand `P=a-bQ` and marginal cost `MC=c_0+c_1 Q`, a conduct index theta in `P-MC=theta bQ` yields supply condition `P=c_0+(c_1+theta b)Q`. At a constant demand slope b, observations on price and quantity identify the combined slope of c_1 and theta and nothing finer. Demand rotations that leave costs unchanged, independent cost measurements or restrictions on firm-level behavior and costs can separate them. Counterfactual predictions require the firms' choice rules under the new conditions, in addition to the conduct index fitted on observed equilibria.
- The shared equity solver estimates inverse demand by 2SLS or accepts supplied coefficients and checks every capacity-constrained best response.
- Under linear demand the consumer surplus is `b Q^2/2`; profit equals revenue less variable cost, and their sum gives welfare at zero external production cost.

## Auction models

### A2–A4. Observation and information structure

- Record the timing of entry and information, potential and actual bidders, auction characteristics, bid histories and amounts, allocation, reserve and payment rule, with auctions that end unsold. Treat single-unit auctions, quantity bids and joint allocation of goods as three cases. The quantity choice follows from the residual supply curve, clearing price and payment rule; derive the residual supply distribution and bid optimality for a specialist estimator.
- Identification of a valuation distribution from bids depends on the bidders' information. With fixed n and symmetric monotone strategies, correlated private value and common or interdependent value models can generate the same bid distribution. The value identified at the marginal winning condition is an expected value given the bidder's signal and that the highest opposing signal equals its own. It equals the bidder's value under private values, but generally departs from it under interdependent values. Variation in exogenous bidder counts with the same signal and value distribution, and observations of realized values after the sale, can tell the information structures apart under their restrictions. For example, under the restrictions of the symmetric affiliated-signals comparison, the marginal winning conditional value falls with n in a pure common-value model while private values remain unchanged at the same signal. Select endpoint trimming and a one-sided order-restriction test in A6 when that comparison determines the claim.
- Let H and h denote the conditional CDF and density of the highest rival bid given the bidder's own bid. With symmetric risk-neutral bidders, strictly increasing strategies and an interior first-price optimum, the implied marginal winning value is `b + H(b|b)/h(b|b)`. The general correlated-value estimator uses this conditional distribution and density for the rival bids. Identifying the primitive valuation function requires the maintained information and value restrictions.
- Condition on observed auction characteristics and participation when appropriate. When bidders observe a common auction shock omitted from the data, conditional independence given recorded characteristics fails. Asymmetry, endogenous entry or reserve-price selection can change the bid distribution; identify valuation and participation jointly or choose a specification whose observations and constraints identify the intended parameter. In a model of costly entry, the entry condition compares expected surplus with the entry cost, reflecting when bidders learn their values.
- In an ascending auction with discrete increments or jump bidding, use the restrictions that bidders bid at most their willingness to pay and that an opponent's winning price exceeds what the loser could and would bid. The highest bid of each bidder gives a lower bound on its value; the winning price plus the admissible increment gives an upper bound for a losing bidder under the second restriction. Derive bounds on the value CDF from the distributions of these bounds (a winner's upper bound can be infinite).
- When current winning or losing changes subsequent holdings, information or competition, model the relevant history as a state. Maximize expected current profit plus continuation value, with the difference between continuation values following a win and a loss in the bid first-order condition. In procurement with an amount-independent win/loss continuation difference at the current state, the current markup is calculated relative to effective cost (current cost less the discounted continuation-value gain from winning). Invert bids with the adopted transition law and continuation values in addition to the static markup. Use a specialist dynamic implementation.

### A5. Executable auction calculation

- The private-value `auction` calculation has n risk-neutral symmetric bidders with independent uniform values on [0,1], observed n and format, a public reserve r, simultaneous sealed bids, independent tie breaking and zero value for the unallocated good.
- In a second-price auction each active bidder bids value.
- In a first-price auction a type v >= r bids `v - (v^n-r^n)/(n v^(n-1))`; the participating types satisfy v ≥ r.
- Uniform zero-reserve bid recovery is `v=n b/(n-1)` in the first-price case and `v=b` in the second.
- This is structural inversion using the adopted bid distribution, whose support and bidder count are identifying inputs.
- Expected revenue integrates the equilibrium payment over the largest order statistic; bidder surplus is expected realized value less revenue.
- The runner optimizes reserve over [0,1] and calculates sale probability, revenue, expected total and bidder surplus.
- `baseline` and `scenario` each require `n`, `format` (first or second), `information` (private or common), `reserve`, and `bids`; recovery observations use zero reserve.

- The common-value model has independent uniform signals X_1,...,X_n, common realized value `V=sum X_i/n`, and each bidder's information before bidding is its own signal.
- At own x and highest rival signal t, `E[V|x,max rival=t]=x/n+t/2`; the highest rival signal conveys the information gained from winning.
- With zero reserve the second-price equilibrium bid is `(n+2)x/(2n)` and the first-price bid is `(n-1)(n+2)x/(2n^2)`.
- The runner reports the equilibrium bid at x=0.6.
- This common-value calculation uses a specified signal distribution. Estimation from common-value observations or nonzero reserves requires its own identifying distribution.

## Search, bargaining and platforms

- A2: Record the feasible choice set, available information before search, the inspected set and its observed ordering, price and attributes revealed during search, and the final choice or outside option.
- A4: Choose sequential search when each inspection reveals information used in the next stopping or continuation decision. Choose simultaneous search when the consumer commits to a set of inspections before observing the offers: a set S maximizes `E[max(outside, values in S)] - cost(S)` under that information. Use the resulting ranking, stopping and final choice rules to construct likelihoods or moments from the recorded histories, integrating over unrecorded inspections or offers under the chosen observation model.
- With price dispersion alone, recovering search costs requires a supply-side pricing equilibrium and the price distribution generated by the mixture of search counts. Recover the cost quantiles from the marginal expected benefit of extra inspections and the implied count distribution under the adopted information structure. Distinct cost and supply specifications can produce the same price distribution.
- Search has n independent uniform [0,1] offers, search cost c per inspection, a known outside option and free recall.
- The consumer inspects sequentially until the best observed value reaches `z=1-sqrt(2c)` or the offer set is exhausted.
- This satisfies `E[(X-z)+]=c`.
- For outside below z, expected inspections are `sum_{k=0}^{n-1} z^k`; the integrated distribution of the final maximum gives expected gross and net surplus.
- The registered Uniform search model uses 0≤c≤1/2 and an outside value in [0,1]. A consumer whose outside value is at least the reservation value chooses it directly, skipping inspection.
- `offers`, `search_cost`, `outside_option` are the required inputs.
- The scenario changes the search environment and recomputes the rule and value.
- This runner evaluates a supplied search cost. For estimation from observed histories or market equilibrium, select an estimator that implements the adopted information and search rules and invoke it through the [existing structural analysis entry](../../econ-data/references/implementation-structural.md#structural-model-execution). Save the estimated cost distribution, observation model and implied search and purchase outcomes together.

- In bargaining, the buyer values trade v, the seller bears cost c and a per-transaction tax t, outside payoffs are d_b and d_s, and buyer bargaining weight is w.
- A deal occurs when `S=v-c-t-d_b-d_s>0`.
- Maximizing `(u_b-d_b)^w (u_s-d_s)^(1-w)` gives buyer gain wS and seller gain (1-w)S. Price is v minus buyer payoff.
- The output reports tax revenue, markup and allocation.
- Required fields are `buyer_value`, `seller_cost`, `buyer_outside`, `seller_outside`, `buyer_weight`, `tax`.

- For the two-sided platform, side participation q solves inverse demands `p_A=a_A+g_A q_B-q_A` and `p_B=a_B+g_B q_A-q_B`.
- The profit-maximizing monopolist chooses both participation levels with unit costs c_A,c_B.
- Its FOCs are `2q_A-(g_A+g_B)q_B=a_A-c_A` and the symmetric equation for B. Nonnegative cross effects, sum below two and positive participation give an interior unique maximum.
- Each side's consumer surplus is q²/2; social welfare is the sum of both consumer surpluses and platform profit.
- Required arrays `intercepts`, `cross_effects`, `costs` each have two entries.
- Policy or externality changes enter the scenario arrays.

## Cost, entry, switching and vertical-contract identification

These models are shared by firm research and equity valuation. Equity-specific conversions to cash flow stay in [equity-models.md](../../econ-data/references/equity-models.md), and bracketed source numbers keep its numbering.

### Production-based costs and markups

Separate production technology from demand. For physical output of plant or business \(i,t\), write

\[
\log Q_{it}=f(k_{it},l_{it},m_{it};\beta)+\omega_{it}+\epsilon_{it}
\]

where \(\omega\) is productivity known to the firm when choosing inputs and \(\epsilon\) is the output or measurement shock learned later.
- Inputs respond to \(\omega\), so ordinary OLS conflates technological coefficients with input choices.
- Log revenue adds log selling price to log physical output and reflects demand, quality and market power.
- Estimate physical technology from quantity data or a model separating prices.
- [2]

With panel output and input data, construct the control function at the input decision date.

1. Verify whether investment or intermediate input policy \(d_{it}=d_t(\omega_{it},K_{it},X_{it})\) is monotone in scalar productivity at fixed values of the other variables. Treat inversion separately at zero investment or binding capacity. Condition on firm-level input prices, demand or quality when they enter the policy.
2. Estimate the conditional output mean flexibly given the proxy, capital and all inputs entering f, with additional state variables required by the proxy policy. Under the control-function inversion and a zero conditional mean of transitory output error, this mean equals f(inputs;β)+ω. Recover technological elasticities in the second stage.
3. For each candidate \(\beta\), form \(\widehat\omega_{it}(\beta)=\widehat\phi_{it}-f(\cdot;\beta)\) and estimate \(\omega_{it}=g(\omega_{i,t-1})+\xi_{it}\). When exit depends on state or productivity, condition on survival probability as well.
4. Select \(Z_{it}\) using decision timing, such as capital set before the current innovation and suitably lagged variable inputs. Solve \(E[Z_{it}\xi_{it}(\beta)]=0\) by GMM. Align capital accumulation \(K_t=(1-\delta)K_{t-1}+I_{t-1}\) with order timing.
5. Use multiple starting values, search for other solutions or examine local rank when requested or to correct an observed local error.
- Compare production estimates from the balanced panel, all observations on operating plants and the model accounting for input choice and exit. Compare the capital and labor coefficients and inspect survival by capital stock and productivity (Pakes 2021, pp. 408–409).
- Compute plant productivity `a_i` using the estimated production coefficients, and decompose the industry's output-share-weighted productivity as `sum(s_i*a_i) = mean(a_i) + sum(s_i*(a_i-mean(a_i)))`, where the shares sum to one. Compare the plant mean and reallocation term over time (Pakes 2021, pp. 409–410).

Under price taking in the variable-input market, zero adjustment costs and interior cost minimization for variable input \(V\), calculate the markup from output elasticity \(\theta^V\) and input expenditure share in revenue \(\alpha^V=P^VV/(PQ)\).

\[
\mu=\frac{P}{MC}=\frac{\theta^V}{\alpha^V}
\]


- The formula divides output elasticity by that variable input's expenditure share.
- Add price or adjustment wedges to the input first-order condition when labor or inputs have adjustment costs, quantity discounts, buyer power or rationing.
- For multiproduct firms, identify input allocation, common costs and output prices by product.
- Use product-specific observations or defensible allocations for product input shares.
- For a multiproduct firm, collect quantities and prices for each product and specify the production possibility frontier `T(q,x,omega)<=0`. Estimate the technology using the demand system `q(p)`, the frontier and the Kuhn–Tucker conditions for maximizing `sum(p_j*q_j(p))-sum(w_i*x_i)` with the frontier and input constraints (Pakes 2021, pp. 410–411).


### Restrictions from observed entry

For identical firms sharing variable profit \(V(N,x)\) and fixed cost \(F\) in a market where variable profit falls with the number of firms, observed entry \(N\) implies

\[
V(N,x)\ge F>V(N+1,x)
\]


- For fixed-cost distribution \(\Phi(F\mid x)\), the probability of this entry count is \(\Phi(V(N,x)\mid x)-\Phi(V(N+1,x)\mid x)\). Maximize the log likelihood over independent markets.
- Account for the upper bound from the pool of entrants and the lower bound of zero entry.
- This specification uses independent market profits. Add shared costs or interactions when chains enter several regions together.



### Switching as state-dependent demand

The customer state records the last supplier \(b\), remaining contract term, product ownership and usage, and customer characteristics. Write dynamic choice value as

\[
v_{hj}(s)=x_j'\beta_h-\alpha_hp_j
 -\kappa_h1\{j\ne b\}
 +\beta_cE[J_h(s')\mid s,j]
\]

Use choice probabilities that respond to prices and contract terms to estimate renewal, cancellation and switching. Represent switching costs with administrative time, lost compatibility and termination fees. Record the firm's receipts and consumers' time costs separately.

- Observe contracts, quotes, usage, renewals, destinations and customer characteristics by customer and period. Use expirations, fee changes, portability or contract rules.
- To separate persistent brand tastes from switching costs, use variation that gives them distinct predictions, alongside past purchases and retention.
- Condition the likelihood on customer heterogeneity, initial suppliers and presample contracts.
- Solve the model and maximize renewal, cancellation and switching likelihood. Check switching destinations and responses to price changes.
- [5]

Account for acquisition and retention costs in firm payoffs and transitions. Model introductory discounts and renewal prices and how rivals attract customers. The customer-base transition is

\[
B_{i,t+1}=\sum_j B_{jt}P(j\to i\mid p_t,s_t)+N_{it}
\]

Solve these transitions jointly across competitors. Deduct acquisition, service, capacity and working-capital costs from monetary gross profit each period. Higher switching costs can raise incumbent-customer profit and change acquisition competition and expectations of future prices. Retention affects value through period profits and required investment.

- Where segment-specific prices are feasible, optimize prices and profits within the limits imposed by eligibility, resale or arbitrage, contracts and regulation.
- Estimate purchase rates related to customer characteristics and identify segment-specific price sensitivity from price variation.
- Specify further identifying conditions for group coefficients when group price experiments or exogenous price variation are unavailable.
- [1,5]

### Profit allocation through bargaining

Let \(C_{ud}\) be the contract between upstream firm \(u\) and downstream firm \(d\), and \(C_{-ud}\) the other contracts. Define the gains relative to bargaining breakdown as

\[
\Delta\pi_d=\pi_d(C_{ud},C_{-ud})-\pi_d(0,C_{-ud}),\qquad
\Delta\pi_u=\pi_u(C_{ud},C_{-ud})-\pi_u(0,C_{-ud})
\]

and solve the log Nash objective over contracts with strictly positive gains for both sides and 0<b_ud<1. When every feasible agreement leaves a side with gain ≤0, use the disagreement payoffs.

\[
\max_{C_{ud}}\;
b_{ud}\log\Delta\pi_d+(1-b_{ud})\log\Delta\pi_u
\]


- Nash-in-Nash satisfies these conditions for all contracts simultaneously.
- Specify downstream retail pricing in each case holding other contracts fixed.
- Specify which other bilateral contracts can be renegotiated after breakdown under the observed contracting institution. When renegotiation occurs, solve the remaining bargaining conditions jointly with downstream pricing at the disagreement outcome and use the resulting profits in the Nash objective (Pakes 2021, pp. 404–406).
- When retail prices adjust after bargaining, solve the downstream equilibrium both with agreement and with breakdown.
- Calculate disagreement payoffs from alternative supply, customer loss, inventories and termination costs.
- [5]

- Provide counterparties, unit prices, fixed fees and rebates, volume, purchase minima, terms, wholesale and retail costs and options after interruption.
- Estimate demand by contract and market. Solve operating and pricing equilibria inside and every contract's bargaining first-order conditions outside with SciPy `root` or constrained optimization.
- For joint estimation of bargaining weight \(b\) and marginal costs, specify which cost observations, partner-specific outside options or demand and cost shifters identify each coefficient.
- Infer bargaining strength using observed margins and the cost, option or shifter evidence needed for identification.


### Two-sided participation and network equilibrium

For users A, providers B and platform \(k\), solve

\[
q_A=D_A(p_A,q_B,x_A),\qquad
q_B=D_B(p_B,q_A,x_B)
\]

simultaneously.
- Use discrete choice with an outside option for the single-homing side. Model adoption and use on each platform for the multihoming side.
- For agents who can join concurrently, use participation rates on each service that allows multihoming.
- Define transaction volume \(T(q_A,q_B)\) separately from usage frequency, matching rates, capacity and conversion.

\[
R_k=p_{Ak}q_{Ak}+p_{Bk}q_{Bk}+\tau_kT_k,\qquad
\pi_k=R_k-C_k(q_A,q_B,T)-F_k.
\]

- Match fee bases to participation, use or completed transactions as contracted.
- Use observed transaction counts or derive them from the member matching model.
- Observe participation, fees, listed products, completed transactions, subsidies, single-homing and multihoming, and outside options for both sides.
- Fees and participation on the other side are endogenous.
- Use side-specific cost, policy and population shifters to separate price sensitivity from cross-side network effects.
- Account for firm-wide popularity or quality shocks affecting both sides.
- [5]

At each candidate price, solve \(q-D(p,q)=0\). The interior participation response is

\[
\frac{dq}{dp}=(I-D_q)^{-1}D_p
\]

Use that response to solve firms' price first-order conditions with revenue and cost on both sides.

This response applies on a differentiable interior equilibrium branch with nonsingular I−D_q. Use a declared equilibrium selection rule linking the baseline and changed environment when computing a policy response.
- Search negative fees when subsidies can make them feasible.
- Use constrained best responses at participation boundaries, capacity limits or minimum fees.
- Check Jacobians and roots when requested or to correct an observed local error. Retain profits and values under each participation equilibrium when there are several.
- Simple fixed-point iteration examines local stability. Check existence and uniqueness for the economic equilibrium.


## Matching

- The matching market consists of equal-size sets with strict complete preferences and one-to-one assignments.
- The official `matching.games.StableMarriage.create_from_dictionaries` constructs the supplied strict preference game, and `solve(optimal="suitor")` selects its proposer-optimal stable assignment.
- The returned object passes the package's `check_validity` and `check_stability` before welfare is calculated.
- The welfare criterion sums the supplied cardinal partner values on an adopted common interpersonal scale with declared weights. Stability characterizes the matching through ordinal preferences; the reported value sum uses the separate adopted welfare criterion.
- Specify arrays `proposers`, `receivers` and maps `proposer_preferences`, `receiver_preferences`, `proposer_values`, `receiver_values`.
- A changed institution or preference profile is represented by a full scenario.
- Outcomes retain each match, total cardinal welfare, proposals and the number of blocking pairs.
- Proposal counts equal one plus each proposer's original rank of its final partner, summed over proposers.
- Install `matching==1.4.3` from the selected market requirements; the existing JSON inputs and result fields retain their meanings.
- The [official implementation](https://github.com/daffidwilde/matching/blob/main/src/matching/games/stable_marriage.py) supplies the solver and stability checks.

### Centralized school allocation

- Estimate preferences from submitted rankings under the actual assignment mechanism, using a model of strategic reports and beliefs about admission probabilities where the mechanism induces them. Apply the allocation rule to the new school capacities and preferences and predict outcomes with an estimated education production function of assignments, facilities and teachers (Pakes 2021, pp. 406–407).

## Provider reimbursement

- Estimate the response of treatment, cost and quality to patient cost sharing and provider reimbursement (fee for service, risk-adjusted capitation and episode-based bundled payments). Solve for the payment rules and allocation minimizing resource costs with the stipulated minimum level of health care as a constraint, using the estimated choices of patients and providers (Pakes 2021, pp. 403–404).

## Estimated and fixed parameters

- Saved parameter tables identify `estimated` and `fixed` coefficients from the official `ProblemResults` parameter bounds.
- Equal lower and upper bounds identify a fixed parameter, as in zero restrictions in random-coefficient matrices.
- Concentrated linear coefficients remain estimated.
- Each row retains the official value, standard error and economic unit; table rendering reuses that saved status.

## Estimating auction value distributions

### A4–A5. Estimator selection

- For independent symmetric private values with known bidder count n, zero reserve and strict monotone strategies, identify the bid CDF G from all bids or from the observed order statistic. When the highest bid alone is available, its CDF is `G(b)^n`, so take the n-th root of the observed CDF. Use the corresponding order-statistic likelihood for a parametric specification, or expectation moments of highest bids (LOV) under an adopted family. In an uncensored second-price auction, individual bids reveal values and the second-highest bid has CDF `n G(b)^(n-1) - (n-1) G(b)^n`; its monotone inverse recovers G from transaction prices in the interior. When a reserve generates non-sales or payments equal to the reserve, add the corresponding probabilities and conditional recorded-payment density. Evaluate participation selection separately from the order statistic.
- For symmetric risk-neutral independent private values and an interior optimum in a first-price sale, `v=b+G(b)/((n-1)g(b))`. In first-price procurement with the lowest bid winning, `c=b-(1-G(b))/((n-1)g(b))`. Here g is the bid density given the adopted auction covariates and participation variables. Estimate G and g, then calculate pseudo-values or pseudo-costs and estimate their distribution (GPV). Select the bandwidth, boundary correction or trimming, and support with positive density; retain the chosen conditioning variables, bidder counts, density, recovered values and fitted distribution. The Uniform model's linear inverse is a special case of this formula.
- When information is correlated, bidders are asymmetric, participation is endogenous, or bids are schedules for multiple units, use the information, participation or residual-supply restrictions above to select the corresponding specialist model. Invoke the adopted implementation through the [existing structural analysis entry](../../econ-data/references/implementation-structural.md#structural-model-execution). Its saved estimates, identified support, observation history and constraints supply the counterfactual.

### A5. Executable Uniform endpoint estimation and policy

- `model: auction_fit` accepts complete records from zero-reserve, independent-private-value auctions with n symmetric risk-neutral bidders and values drawn independently from `Uniform(0,U)`, with U as the estimated upper endpoint.
- The baseline contains `n`, `format` (`first` or `second`), `records`, and `counterfactual_reserve`.
- Each record has a unique string `auction_id`, a list of exactly n objects with `bidder_id` and `amount`, a `winner_id`, and a `payment`.
- The winner is the unique highest bidder.
- Payment equals the highest bid under first price and the second-highest bid under second price.
- The runner validates these relations before estimation.

- For first price, the equilibrium bid is `(n-1)v/n`, so each observed bid yields `v=nb/(n-1)`; second-price bidding gives `v=b`.
- The likelihood of the recovered independent values under Uniform(0,U) is `U^(-N)` for U at least the largest value, so the maximum-likelihood estimate is their sample maximum.
- `scipy.stats.uniform.fit` fixes the location at zero and estimates U; the output also reports the unbiased order-statistic correction `(N+1)U_hat/N`, all recovered bidder values, recorded payments and their mean.
- The Uniform endpoint is a nonregular maximum-likelihood parameter. For N independent recovered values, P(U_hat≤u)=(u/U)^N on [0,U]. A one-sided 1−α confidence interval for U is [U_hat,U_hat/α^(1/N)]; use this order-statistic distribution for endpoint uncertainty.
- Using U_hat, the runner evaluates expected revenue and welfare at the supplied reserve and calculates the optimal reserve and its revenue.
- The same complete-record input contract supports second-price auctions.
- For a policy comparison, the scenario contains `counterfactual_reserve` and optionally `format`. It can repeat the baseline's `n` and `records` unchanged. Both scenarios evaluate the same estimated U_hat and bidder count; a changed auction format changes the payment rule but preserves the fitted valuation data. The output retains `fit_format`, `counterfactual_format`, and `execution.scenario_estimation: reused`.
- For a descriptive comparison of two samples, set `scenario.mode: descriptive_comparison` and supply the full second sample (`n`, `format`, `records`, `counterfactual_reserve`). This returns the two separately estimated distributions and their policy calculations with `execution.scenario_estimation: executed` and `execution.comparison: descriptive_comparison`. Different observed records in a policy scenario raise an error. Differences in the two descriptive fits are differences between estimated populations.
