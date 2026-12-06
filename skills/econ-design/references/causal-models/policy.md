<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/causal-models/policy.md SECTION` (its number or title).

- Multi-arm policy learning and evaluation
  - Independent holdout population value
  - Exact batch budget and capacity
  - Saved policy result and official comparison
- Combining randomized controlled trials with structural modeling
  - Choosing the estimation and holdout samples (A4, E4)
  - Ex ante evaluation by matching (A4–A5, E4–E5)
  - Parametric models of work and wage offers (A4–A5, E4–E5)
  - Model fit and forecasting (A5–A6, E5–E6)
  - Equilibrium effects of program intensity (A4–A5, E4–E5)
<!-- END GENERATED CONTENTS -->

## Multi-arm policy learning and evaluation

Use to learn and evaluate a treatment-assignment rule: policy value on an independent holdout, budgets and capacities.

- Select `design="policy_learning"` and `target.kind="policy_value"`; the same target with `design="auto"` and randomized or selection-on-observables assignment reaches this owner.
- A policy value is the expected potential outcome under the declared action rule on its evaluation population.
- The mean of a fitted CATE surface retains its separate effect target.
- The holdout value compares rules under the adopted outcome environment. For a change in program scale, solve the induced supply, prices, congestion and spillovers when they change potential outcomes; add real implementation costs in the welfare calculation.
- The original `options={"treatment":"d","propensity":"p","partition":"split","seed":512}` fits binary `econml.policy.DRPolicyTree` on the training partition and uses the independent evaluation partition for the IPW gain over assigning everyone to control, with HC1 inference.

- The extension requires `options.treatment`, `partition`, `seed` and `policy`.
- Optional `options.weights` names positive pretreatment target-population weights.
- Use `inference={"type":"policy","confidence_level":0.95}` and add `cluster` for one independent cluster partition.
- Selection records the adopted weights, confidence level and cluster column.
- All declared input columns are complete and finite.
- The data owner constructs the adopted sample before learning.
- `regressors` names pretreatment covariates for both nuisance models and tree splits.

```json
{
  "arms": ["control", "offer1", "offer2"],
  "baseline": "control",
  "value_method": "aipw",
  "propensity": {"source": "known", "columns": ["p0", "p1", "p2"]},
  "evaluation_target": "population",
  "n_folds": 3,
  "learners": {"ml_g": {"type": "random_forest_regressor", "params": {"n_estimators": 100, "min_samples_leaf": 5}}},
  "tree": {"max_depth": 2, "min_samples_leaf": 10, "honest": false},
  "objective": "net_benefit",
  "costs": {"amounts": [0, 1, 1.8], "unit": "currency units", "benefit_per_outcome": 2}
}
```
- Required policy fields are `arms`, `baseline`, `value_method`, `propensity` and `evaluation_target`.
- Arms are ordered, distinct string labels, and every arm occurs in training.
- Treatment labels are loaded as strings.
- Known propensity columns follow arm order, lie strictly in `(0,1)` and sum to one for every row.
- `propensity={"source":"estimated"}` instead fits a declared `ml_m` probability classifier.
- The shared DoubleML learner constructor accepts its existing learner names and native `params`; policy `ml_g` is a regressor.
- Defaults are a 100-tree random forest with minimum leaf size 5 and, for estimated propensities, logistic regression with `max_iter=1000`.
- Use the supplied probabilities as given and fail on invalid values.

- Each training scoring fold receives predictions from its other training folds.
- Stratified folds keep the entire declared cluster together.
- Every nuisance fitting fold contains all arms.
- Held-out nuisance predictions come from models fitted to all training rows.
- Training and evaluation IDs, and cluster labels when supplied, are disjoint.
- Reserve evaluation treatments and outcomes for policy evaluation. Fit nuisances, tune the tree and choose actions using training information.
- Saved fold IDs and prediction matrices record this separation.

- Arm rewards are `Gamma_ia = mu_a(X_i) + 1{A_i=a}(Y_i-mu_a(X_i))/p_a(X_i)`.
- Official `econml.policy.PolicyTree` fits the cross-fitted reward matrix with the training target weights.
- `objective="outcome"` maximizes outcome rewards.
- `objective="net_benefit"` uses `benefit_per_outcome * Gamma_ia - cost_a`; the multiplier has cost units per outcome unit.
- Costs are fixed nonnegative amounts per action, in arm order.
- Omitted costs are zero, with multiplier one in outcome units.
- Native greedy welfare splits learn the tree; depth and minimum leaf size specify its complexity.
- `min_samples_split`, `min_balancedness_tol` and `honest` are also supported.
- Selected honesty uses the native row split within training; independent evaluation supplies value inference.

### Independent holdout population value

- `evaluation_target="population"` evaluates a training-fixed tree on an independently sampled population.
- `value_method="aipw"` uses the arm score above; `"ipw"` sets the evaluation outcome-model term to zero and requires known probabilities.
- Policy value averages `Gamma_i,pi(X_i)`, baseline value averages `Gamma_i,baseline`, and gain averages their paired difference.
- Any declared arm can be the baseline.
- Each constant-arm policy value is also retained.
- Consistency, no interference, conditional exchangeability and overlap identify these values.
- Known randomization probabilities supply the assignment model.
- Estimated-propensity AIPW requires one consistent nuisance model for value consistency and the adopted nuisance product-rate conditions for inference.
- Estimated-propensity IPW would add first-order training-estimation variation; this holdout-score covariance route therefore selects AIPW for estimated probabilities.

- Weights normalize by their evaluation sum: `V_hat=sum_i w_i score_i / sum_i w_i`.
- For independent unweighted observations, actual `statspai.policy_learning.ope.doubly_robust` or `ips` computes value, SE and normal-reference endpoints using supplied training-fitted nuisance arrays and uncapped weights.
- Paired gains and weighted/clustered means use native `statsmodels.WLS` with an intercept.
- HC1 multiplies centered weighted-score cross-products by `n/(n-1)`.
- Cluster covariance first sums contributions within each cluster, multiplies by `G/(G-1)`, and uses a Student t reference with `G-1` degrees of freedom.
- Cluster-based reference distributions require enough effective independent assignment or sampling clusters with dispersed score contributions. Record the treated and comparison cluster counts when applicable and use a reference procedure justified by the actual assignment and dependence structure.
- The joint covariance retains the policy/baseline dependence.
- Weights describe represented people; counts retain observed persons.

### Exact batch budget and capacity

- `constraints` accepts total `budget`, `max_treated` or `max_treated_fraction`, and an `arm_capacities` integer array in arm order.
- A fraction means `floor(fraction * evaluation_rows)`.
- Treatment capacity counts deviations from the baseline action.
- Budget sums arm costs over evaluation persons; physical counts and spending use person-level totals.
- Set `evaluation_target="fixed_batch"` and known propensity fields `mechanism="independent_multinomial"`, `assignment_unit="individual"` or `"cluster"`.
- Cluster assignment requires one realized arm and the same probability vector within each declared cluster.
- Complete randomization with fixed arm counts has a different dependence law and is rejected by this contract.

- Official `scipy.optimize.milp` chooses one action per person to maximize the weighted predicted tree reward, subject to the budget, capacity and integer constraints.
- Its inputs contain predictions, weights, costs and resource limits.
- Evaluation outcomes and realized treatment are absent.
- Results retain the objective, optimality gap, original constraint residuals, tree actions and final allocated actions.
- This is a batch allocation using the tree's reward predictions; the batch optimizer assigns actions under the allocation constraints.

- The target is the weighted potential-outcome mean for this fixed evaluation cohort, conditional on covariates, training fit and allocated actions.
- Its normal reference is asymptotic over independent assignment units under a negligible-largest-contribution condition.
- Let `u_g` sum normalized target weights times the observed IPW residual correction for each value contrast within assignment unit `g`.
- The implemented covariance bound is `sum_g u_g u_g'`, from uncentered scores with multiplier one.
- Conditional assignment variance is `sum_g {E[u_g u_g']-E[u_g]E[u_g]'}`; the omitted matrices are positive semidefinite.
- This is an implemented conservative second-moment derivation.
- The OPE package centers its population scores, while this bound uses uncentered scores.
- Normal critical values give pointwise intervals.
- Costs and assignment rates are fixed conditional quantities with zero assignment variance.
- Gains and net benefits use the same joint correction vectors.
- The raw corrections and covariance target are saved.

### Saved policy result and official comparison

- `adopted.policy` and `display.metadata.policy` preserve arms, baseline, nuisance models, training/evaluation roles, tree, objective, costs and constraints.
- `adopted.weights` defines the target and normalization.
- Main rows contain values, baseline, gain, costs, net benefits, net gain, constant-arm values and weighted assignment rates, each with its own unit, SE and interval.
- `displays.policy_assignments` contains IDs, chosen and tree-recommended actions, leaf IDs, weights, costs and training-model predictions of outcomes, effects against baseline, benefits and net benefits.
- `displays.policy_groups` contains native tree predictions by leaf and arm, and their baseline effect contrast.
- These predictions retain their model role alongside the held-out value estimates.
- Diagnostics save split/leaf arrays, folds, DR rewards, nuisance means, propensities, evaluation scores/corrections, action counts and total spending.
- The existing gallery reuses these saved displays.

- The official implementations divide these calculations differently.
- `policytree::policy_tree` exhaustively searches shallow multi-arm trees from an arm reward matrix; `double_robust_scores` builds rewards from binary/multi-arm GRF means and propensities.
- GRF supplies honest forest effects, nuisance predictions, sampling weights and clusters.
- EconML's DRPolicyTree constructs cross-fitted arm rewards and fits its policy-tree final model; its direct PolicyTree API accepts the externally constructed known/estimated-propensity rewards and cost adjustments used here.
- DoubleML's IRM policy entry fits binary weighted classification from its ATE score.
- StatsPAI targeting ranks binary CATE predictions under a count/fraction limit; its expected gain is a sum of predictions.
- StatsPAI OPE evaluates declared actions with observed rewards and supplied nuisance arrays.

Sources: policytree 1.2.5 [tree search](https://github.com/grf-labs/policytree/blob/b543f0fa35dcb4cbe97e28d102b20523e2fcedaf/r-package/policytree/R/policy_tree.R), [multi-arm scores](https://github.com/grf-labs/policytree/blob/b543f0fa35dcb4cbe97e28d102b20523e2fcedaf/r-package/policytree/R/multi_arm_causal_forest-scores.R) and [binary scores](https://github.com/grf-labs/policytree/blob/b543f0fa35dcb4cbe97e28d102b20523e2fcedaf/r-package/policytree/R/causal_forest-scores.R); GRF 2.6.1 [causal forest](https://github.com/grf-labs/grf/blob/5bee99b51471f76cb2d63acbc8a9b0ffec408ba0/r-package/grf/R/causal_forest.R) and [multi-arm forest](https://github.com/grf-labs/grf/blob/5bee99b51471f76cb2d63acbc8a9b0ffec408ba0/r-package/grf/R/multi_arm_causal_forest.R); EconML 0.17.0 [DRPolicyTree](https://github.com/py-why/EconML/blob/f0fc2e7d39d20e1a9d9201233fb7945e88cab0cc/econml/policy/_drlearner.py) and [PolicyTree](https://github.com/py-why/EconML/blob/f0fc2e7d39d20e1a9d9201233fb7945e88cab0cc/econml/policy/_forest/_tree.py); StatsPAI 1.43.1 [targeting](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/policy_learning/targeting.py) and [OPE](https://github.com/brycewang-stanford/StatsPAI/blob/ddb3b45f2d3fc649ea794aa15f8989bb10f8e543/src/statspai/policy_learning/ope.py); DoubleML 0.11.4 [IRM score and policy entry](https://github.com/DoubleML/doubleml-for-py/blob/96e32c9517812a8b8875dd74956704d7998f6510/doubleml/irm/irm.py) and [binary policy classification](https://github.com/DoubleML/doubleml-for-py/blob/96e32c9517812a8b8875dd74956704d7998f6510/doubleml/utils/policytree.py).

## Combining randomized controlled trials with structural modeling

### Choosing the estimation and holdout samples (A4, E4)

Have a model in mind when deciding whether to use the treatment group or the control group as a holdout sample: determine which parameters can be identified with the data from each group alone. Use both groups when the treatment variation is needed to identify the parameters or when the gains in precision warrant using all the data; parameters governing a direct effect of participation on utility require observations from the treatment group when the treatment changes participation opportunities (Todd and Wolpin 2023, p. 45–46, 53–54).

When the members of the treatment group who are eligible for a program sometimes choose to forgo participation, use their choices to identify the utility cost (stigma) of participation, accounting for errors in classifying eligibility. Hold out the control group for validation when the treatment group identifies the model; use the same stigma parameter in evaluating alternative designs of the program (Todd and Wolpin 2023, p. 53–54).

Where the wage offer function requires a shifter of preferences that leaves wages unchanged, random assignment to a program affecting preferences or the payoff to work provides that variation using both groups. Where the program affects wages through general equilibrium, specify the wage response and obtain identification from other restrictions or variation (Todd and Wolpin 2023, p. 54).

Base estimation on both experimental groups when the researcher is willing to commit to an initial model specification with a fixed initial specification or little data mining. When using a holdout sample, conduct all model development and specification search on the estimation sample before examining the fit to the withheld group (Todd and Wolpin 2023, p. 54, 81).

Choose the size of the holdout sample taking account of the loss of information for estimation and the incentive to modify specifications to obtain particular results; in the numerical example with two equally sized arms and identification from one arm, holding out one entire group (50 percent) minimized the policy maker's expected loss (Todd and Wolpin 2023, p. 55).

For a program with several components, specify how each component enters the decision problem and use the model to assess changes in the components of the program. Where the program alters the parameters of the utility or other behavioral equations directly, use both treatment and control observations to identify the changes in parameters (Todd and Wolpin 2023, p. 60, 68–70).

### Ex ante evaluation by matching (A4–A5, E4–E5)

For nonexperimental comparisons of program participants and nonparticipants, use data from the same sources, individuals residing in the same local labor markets, and a rich set of variables relevant to the participation decision (Todd and Wolpin 2023, p. 47–48).

For the ex ante evaluation of a hypothetical program, use a matching estimator when the program's budget constraint can be written in the form of the existing budget constraint, wage offers are observed, preferences are invariant, and the unobserved preference shifter is statistically independent of observables. Where the program changes the form of the budget constraint, as with benefit reduction rates applying to earnings or endogenous fertility that changes the benefit entitlement, specify a parametric model of the decision problem (Todd and Wolpin 2023, p. 48–52).

For a work decision with income y, wage offer w and household characteristics n, a benefit b(y,n) payable out of work shifts the baseline budget parameters to y+b(y,n) and w−b(y,n); match on these parameters and on the characteristics that directly affect preferences in the absence of the program. Average the matched conditional employment probabilities at the transformed covariates less the observed employment indicators over observations with both original and transformed covariates in the support; record the size of that sample and assess whether there are enough observations for credible matching (Todd and Wolpin 2023, p. 49–50).

### Parametric models of work and wage offers (A4–A5, E4–E5)

When the data on wage offers consist of accepted wages, specify the wage offer function and the joint distribution of the wage and preference shocks. Form the likelihood from the joint probability or density of working and the accepted wage for workers and the probability of the nonwork choice for the remainder; obtain the latter probability from the joint shock distribution; the distributional assumption matters for ex ante prediction (Todd and Wolpin 2023, p. 50–51).

In the normal model with correlated wage and preference shocks, use the accepted wage observations and the work choices to identify the wage function and the scaled utility parameters and their shock covariance under the specified normalizations. A variable that enters utility alone permits wage identification beyond the normality assumption, and at least one variable that enters the wage offer function alone is required to identify the scale of the utility difference governing work (Todd and Wolpin 2023, p. 51).

In an intertemporal model in which current choices alter future opportunities, specify whether the policy change is anticipated or unanticipated in constructing the discounted expected lifetime utility and the sequence of decisions (Todd and Wolpin 2023, p. 52).

### Model fit and forecasting (A5–A6, E5–E6)

Simulate choices and outcomes with the estimated parameters and the estimated distribution of unobservables, and compare the simulated and actual observations in the estimation sample; assess policy forecasts using the response to an altered decision problem in data withheld from estimation (Todd and Wolpin 2023, p. 54–55, 66).

Keep a table of model-predicted and actual choices, outcomes and program impacts for the reserved experimental group. Random assignment gives the groups the same population distribution of unobservables, so discrepancies between the predicted and experimental effects indicate a problem in the model of behavior under the changed conditions; accurate forecasts support its use in evaluating alternative program designs (Todd and Wolpin 2023, p. 45–46).

When the model specification was chosen through iterative data mining, account for the specification search in assessing sampling uncertainty in parameter estimates. For a within-sample Pearson χ² goodness-of-fit statistic, adjust the degrees of freedom for estimation of parameters and account for the bias toward model acceptance induced by data-based specification search (Todd and Wolpin 2023, p. 53–55).

For model selection with an initial specification or set of candidate models fixed in advance, use the Bayesian marginal likelihood or the classical Akaike or Bayesian information criterion, which penalize the complexity of the model (Todd and Wolpin 2023, p. 53).

Report the parameter estimates together with statistics computed from the data to help the reader assess the effects of changing the modeling assumptions; measure transparency by the relative reduction in the decision maker's expected loss from using those statistics relative to using the full data, over a range of alternative assumptions. For counterfactual predictions outside the range of variation in the estimation data, supplement these statistics with holdout predictions (Todd and Wolpin 2023, p. 55–56).

Compare parameter estimates before and after the introduction of the program to assess the proposed invariance of structural parameters; large changes point to misspecification of the invariant model (Todd and Wolpin 2023, p. 62).

Following validation against the experimental program impacts, reestimate or recalibrate the model on the combined treatment and control group data and save the changes in parameter estimates and model fit relative to the initial estimates (Todd and Wolpin 2023, p. 64–65).

For forecasts across regions, assess the similarity of distributions of unobservable factors governing choices and account for differences in local labor markets that influence the response to the program. Compare forecasts of experimental impacts by region, outcome and choice margin, both within the region used for estimation and across regions (Todd and Wolpin 2023, p. 64–67).

With nonexperimental data spanning a reform, estimate on the prereform data and forecast behavior under the new policy; where treatment varies substantially across regions, withhold the region with a substantially different treatment level to assess forecasts outside the range of the estimation data (Todd and Wolpin 2023, p. 66–67).

When estimating the model from nonexperimental moments, reserve experimental moments for validation; in an experiment with several treatment groups, use those groups needed to identify the parameters and reserve an alternative treatment group when feasible. Tabulate simulated and observed choices and treatment effects for the withheld arm or reserved experimental moments (Todd and Wolpin 2023, p. 70–71).

### Equilibrium effects of program intensity (A4–A5, E4–E5)

In a labor market program with displacement of untreated job seekers, the randomized mean difference equals the sum of the gains to the treated and the absolute amount of the losses to the untreated. To evaluate alternative treatment intensities, estimate an equilibrium search model by indirect inference, using experimental and nonexperimental auxiliary moments to identify the extent of congestion in job search and the response of vacancy supply (Todd and Wolpin 2023, p. 80).
