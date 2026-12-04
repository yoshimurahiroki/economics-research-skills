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
