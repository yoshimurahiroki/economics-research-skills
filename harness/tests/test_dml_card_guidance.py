"""Regression checks for J5's method selection, official bindings and six stages.

The numerical examples use constructed research data, not paper estimates.
"""
from math import exp, log, sqrt
from pathlib import Path
import re
from statistics import median
import unittest


ROOT = Path(__file__).resolve().parents[2]
REFERENCES = ROOT / "skills/econ-design/references"
ML = (REFERENCES / "causal-models/ml-heterogeneity.md").read_text(encoding="utf-8")
HET = (REFERENCES / "causal-models/heterogeneity.md").read_text(encoding="utf-8")
MARKET = (REFERENCES / "market-models.md").read_text(encoding="utf-8")


def section(body, heading):
    lines = body.splitlines()
    start = lines.index(heading)
    level = len(heading.split()[0])
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"^#{1,%d} " % level, lines[i])), len(lines))
    return "\n".join(lines[start + 1:end])


def card(method):
    return section(ML, f"### `{method}`")


class DoubleMLGuidance(unittest.TestCase):
    def assert_fragments(self, body, *fragments):
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, body)

    def test_target_score_learner_and_six_stage_order(self):
        sequence = section(ML, "## DoubleML analysis sequence")
        self.assertEqual(re.findall(r"^\d\. \*\*A([1-6])\.\*\*", sequence, re.M), list("123456"))
        a4 = sequence.split("4. **A4.**", 1)[1].split("5. **A5.**", 1)[0]
        a5 = sequence.split("5. **A5.**", 1)[1].split("6. **A6.**", 1)[0]
        a6 = sequence.split("6. **A6.**", 1)[1]
        self.assert_fragments(sequence, "nonlinearities and interactions among a few covariates", "credible parametric specification", "p. 6:", "p. 4:")
        order = [a4.index(fragment) for fragment in ("target and identifying conditions", "orthogonal score", "nuisance learners")]
        self.assertEqual(order, sorted(order))
        self.assert_fragments(a4, "first-order regularization bias", "own-observation overfitting bias", "nonsingular Jacobian", "o_p(n^−1/4)", "product-rate conditions")
        self.assert_fragments(a5, "effective learner settings", "fold and cluster IDs", "repeat-specific estimates and standard errors", "place the exhibits")
        self.assert_fragments(a6, "After placing the main exhibits", "minimum robustness", "weak-identification procedure", "Revisit A3–A5")
        self.assertNotIn("minimum robustness", a4 + a5)

    def test_plr_irm_and_aipw_target(self):
        self.assert_fragments(card("dml_plr"), "E[Dζ]=E[ζ|X]=0", "E[Var(D|X)]>0", "E[ζ|D,X]=0", "weighted by Var(D|X)", "average structural derivative", "`partialling out`", "`IV-type`", "`treatment`")
        self.assert_fragments(card("dml_irm"), "`ATE`: θ₀ = E[g₀(1,X) − g₀(0,X)]", "`ATTE`: θ₀ = E[g₀(1,X) − g₀(0,X)|D=1]", "Conditional exchangeability", "ε ≤ P(D=1|X) ≤ 1−ε", "treated population")
        self.assert_fragments(HET, "the IPW score is not Neyman orthogonal", "PLR residualizing Y alone", "outcome regression alone", "E[g_1(X)−g_0(X)+D(Y−g_1(X))/e(X)−(1−D)(Y−g_0(X))/(1−e(X))−θ]=0", "own native weighting", "E[(D−m(X)){Y−l(X)−θ(D−m(X))}]=0")
        # Constructed prescription study: two pre-treatment patient groups,
        # equal population sizes, different take-up rates and effect sizes.
        # A2 compares these cell counts and means before selecting A4's target.
        sizes = (100, 100)
        propensities = (0.2, 0.6)
        effects = (2.0, 8.0)
        treated = [n * e for n, e in zip(sizes, propensities)]
        ate = sum(n * tau for n, tau in zip(sizes, effects)) / sum(sizes)
        att = sum(n * tau for n, tau in zip(treated, effects)) / sum(treated)
        variance_weights = [n * e * (1 - e) for n, e in zip(sizes, propensities)]
        plr = sum(w * tau for w, tau in zip(variance_weights, effects)) / sum(variance_weights)
        self.assertAlmostEqual(ate, 5.0)
        self.assertAlmostEqual(att, 6.5)
        self.assertAlmostEqual(plr, 5.6)
        # With the correct propensity, arbitrary candidate outcome means give
        # the same population AIPW expectation, even when the mean fit is wrong.
        scores = []
        for e, tau in zip(propensities, effects):
            true_g0, true_g1 = 10, 10 + tau
            g0, g1 = 9, 13
            scores.append(e * (g1 - g0 + (true_g1 - g1) / e)
                          + (1 - e) * (g1 - g0 - (true_g0 - g0) / (1 - e)))
        self.assertAlmostEqual(sum(scores) / 2, ate)

    def test_iv_target_identification_and_weak_inference(self):
        self.assert_fragments(card("dml_iivm"), "compliers", "Conditional instrument independence", "exclusion", "monotonicity D(1)≥D(0)", "nonzero average first stage", "`robust_confset()`", "direct DoubleML route", "`normalize_ipw=true` is refused on DoubleML 0.11.4", "A6")
        self.assert_fragments(card("dml_pliv"), "binary, continuous or multivalued excluded instrument", "E[Zζ]=E[ζ|X]=0", "E[Cov(Z,D|X)] has full column rank", "E[ζ|Z,X]=0", "E[Var(E[D|Z,X]|X)]>0", "separate fitting specification", "conventional native intervals", "weak-IV-robust inference")
        self.assert_fragments(HET, "`LATE`", "nonzero first stage", "`ml_g`: E[Y given Z,X]", "`ml_r`: E[D given X]", "full column rank", "IIVM and SSM reject `normalize_ipw=true`")
        # Two equally weighted assignment cells: standardize both first stage
        # and reduced form to the cell population for the complier contrast.
        first_stage = (0.2, 0.6)
        reduced_form = (0.4, 3.6)
        self.assertAlmostEqual(sum(reduced_form) / sum(first_stage), 5.0)

    def test_two_period_and_staggered_did_scope(self):
        did = card("dml_did")
        self.assert_fragments(did, "Two periods of the same units", "No anticipation", "Parallel trends conditional on pre-treatment covariates", "One row per unit", "`outcome_pre`", "never-treated or not-yet-treated", "last period unaffected by treatment or anticipation", "orthogonal AIPW score", "group-time weights", "single ATT", '`est_method="dr"`', "research-specific procedure", "common unit-level folds in A4", "joint group-time score covariance", "[DiD](did.md#staggered_did)")
        self.assert_fragments(HET, "two periods of the same units", "ml-heterogeneity.md#dml_did", "`observational`", "`experimental`")
        choice = section(ML, "## Which method")
        self.assert_fragments(choice, "Average structural derivatives for continuous D", "fixed-effect partially linear slopes", "separately specified research fitting route")
        # Descriptive comparisons for a two-period DiD of prescribing days.
        treated_before, treated_after = 20, 17
        control_before, control_after = 18, 17
        self.assertEqual((treated_after - treated_before) - (control_after - control_before), -2)

    def test_cross_fit_and_learning_contract(self):
        sequence = section(ML, "## DoubleML analysis sequence")
        self.assert_fragments(sequence, "prediction target, loss", "linear or logistic benchmarks", "regularized regression", "tree-based candidates", "learned feature transformation", "held-out fold", "Fixed constructor `params`", "inner training-fold procedure", "Neural networks and XGBoost require a direct research-specific fitting route", "retain all periods of a fixed-T panel unit", "all observations of a cluster together", "5 or 10 folds", "multiple cross-fitting repetitions", "`n_folds=5`", "`n_rep=1`", "`n_folds` at least 2")
        self.assert_fragments(HET, "Cross-validation comparison (CVC)", "stacking combines predictions using nonnegative weights summing to one", "one declared learner per nuisance", "adaptive tuning require a supported research-specific fitting procedure", "independently of the sign or p value", "`diagnostics.all_coef`, `diagnostics.all_se`", "`train_ids`/`test_ids`", "`train_clusters`/`test_clusters`")
        # With panel rows and a cluster assignment, all of a cluster's units
        # and all periods land together in held-out folds.
        rows = [(cluster, i, t) for cluster in ("a", "b", "c") for i in (1, 2) for t in (0, 1)]
        folds = [[row for row in rows if row[0] == cluster] for cluster in ("a", "b", "c")]
        self.assertEqual(sum(map(len, folds)), len(rows))
        for fold in folds:
            training = set(rows) - set(fold)
            self.assertTrue({r[0] for r in fold}.isdisjoint({r[0] for r in training}))
            self.assertEqual({r[2] for r in fold}, {0, 1})

    def test_a6_selective_diagnostics_and_repeat_aggregation(self):
        sequence = section(ML, "## DoubleML analysis sequence")
        a6 = sequence.split("6. **A6.**", 1)[1]
        self.assert_fragments(a6, "Clipping changes probabilities", "trimming restricts the sample", "affected observations, population and target", "when the adopted result's interpretation depends on those choices", "Predictive loss measures nuisance prediction performance", "multiplier `bootstrap` also requires independent observations", "nonignorable selection require independent rows")
        fits = section(HET, "## Official DoubleML fits")
        self.assert_fragments(fits, "### A5. Fit, save and adopt estimates", "### A6. Inference and minimum robustness", "se_native = (median(θ_s + 1.96 se_s) − θ_med)/1.96", "se_guide = sqrt(median(se_s² + (θ_s − θ_med)²))", "separately labelled from the native 0.11.4 aggregate", "Eq. 19", "cluster score covariance")
        self.assertNotIn("trimming to [0.1, 0.9] is run", ML)
        self.assertNotIn("at least two learner types", ML)
        methods = re.findall(r"^### `(dml_[a-z]+)`", ML, re.M)
        self.assertEqual(len(methods), 10)
        for method in methods:
            with self.subTest(method=method):
                self.assertIn("A6", card(method).split("**Checks before reporting.**")[1].split("\n\n")[0])
                self.assertIn("#doubleml-analysis-sequence", card(method))
        # Eq. (23) uses squared split deviations, while the 0.11.4 code
        # aggregates 1.96 upper bounds. Their results differ for these splits.
        coefs, ses = (1., 2., 4.), (.4, .2, .3)
        point = median(coefs)
        guide = sqrt(median([se**2 + (coef - point)**2 for coef, se in zip(coefs, ses)]))
        native = (median([coef + 1.96 * se for coef, se in zip(coefs, ses)]) - point) / 1.96
        self.assertEqual(point, 2.)
        self.assertAlmostEqual(guide, sqrt(1.16))
        self.assertAlmostEqual(native, .2)
        self.assertNotAlmostEqual(guide, native)


class BLPCardGuidance(unittest.TestCase):
    def setUp(self):
        self.blp = section(MARKET, "## Differentiated demand and supply")

    def assert_fragments(self, body, *fragments):
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, body)

    def test_model_selection_and_equation(self):
        a1a4 = section(MARKET, "### A1–A4. Target, descriptive comparisons and model selection")
        self.assert_fragments(a1a4, "A1:", "A2:", "A3:", "A4:", "outside shares", "| Logit |", "| Nested logit |", "Random-coefficients logit (RC)", "Random-coefficients nested logit (RCNL)", "Use demand alone", "firm conduct and the marginal-cost function", "delta_jt = log(S_jt) - log(S_0t)", "delta_jt = log(S_jt) - log(S_0t) - rho * log(S_j|ht)", "delta <- delta + log(s_observed) - log(s_model)", "delta <- delta + (1 - rho) * (log(s_observed) - log(s_model))")
        # Three products in two nests with a positive outside share. Recover
        # mean utilities from the market shares and reconstruct all shares.
        shares, nests, outside, rho = (.2, .1, .25), (0, 0, 1), .45, .4
        totals = {h: sum(s for s, g in zip(shares, nests) if g == h) for h in set(nests)}
        delta = [log(s / outside) - rho * log(s / totals[h]) for s, h in zip(shares, nests)]
        exponentials = [exp(d / (1 - rho)) for d in delta]
        inclusive = {h: sum(e for e, g in zip(exponentials, nests) if g == h) for h in totals}
        denom = 1 + sum(v ** (1 - rho) for v in inclusive.values())
        fitted = [e / inclusive[h] * inclusive[h] ** (1 - rho) / denom for e, h in zip(exponentials, nests)]
        for observed, predicted in zip(shares, fitted):
            self.assertAlmostEqual(observed, predicted)
        self.assertAlmostEqual(1 / denom, outside)
        diff = log(.2) - log(.18)
        self.assertAlmostEqual((1 - rho) * diff, .6 * diff)
        self.assertNotAlmostEqual(diff, (1 - rho) * diff)

    def test_numerical_gmm_and_official_api(self):
        a4 = section(MARKET, "### A4. Numerical specification")
        a5 = section(MARKET, "### A5. Candidate estimation and counterfactuals")
        self.assert_fragments(self.blp, 'solve.method="2s"', "concentrate out eligible linear coefficients", "retain the endogenous price coefficient", "pyblp.Formulation(..., absorb=...)", "local and quadratic differentiation instruments", "expected price from a first stage", "pyblp.build_differentiation_instruments", "positive outside share", "demand_instruments fields for the excluded instruments")
        self.assert_fragments(a4, "squarem", "lm", "1e-14", "1e-12", "l-bfgs-b", "several starting values", "log-sum-exp", 'integration.method="product"', "sparse grids", "scrambled Halton", "seed", "Some numerical quadrature weights are negative", "additional instrumental variation")
        self.assert_fragments(a5, "projected gradient", "positive semidefinite reduced Hessian", "converged share inversion", "Save each failure", "share_max_abs_error", 'result.compute_optimal_instruments(method="approximate")', "opt.to_problem()", "initial and updated fits", "optimal_instruments=true", "computes and saves the instrument matrices", "re-estimation uses the direct official route", "constant_costs=False", "fixed marginal costs", "native_fit")
        self.assertIn("Weights are finite, nonnegative and sum to one", self.blp)

    def test_inference_follows_adopted_fit(self):
        stages = [self.blp.index(heading) for heading in ("### A1–A4.", "### A4. Numerical specification", "### A5. Candidate estimation and counterfactuals", "### A6. Inference and interpretation of the adopted fit")]
        self.assertEqual(stages, sorted(stages))
        a6 = section(MARKET, "### A6. Inference and interpretation of the adopted fit")
        self.assert_fragments(a6, "independent sampling or shock units", "`solve.se_type`", "`W_type` and `W`", "`clustering_ids`", "compatible efficient weighting", "appropriate degrees of freedom", "profile the GMM objective", "weak-identification-robust inference", "fix the adopted parameter values", "high-precision integration rule", "same coefficient values", "lead back to A3–A5")
        self.assert_fragments(a6, "Conlon and Gortmaker (2020)", "p. 1116, eq. (15)", "the contraction must be dampened", "p. 1142, n. 93", "PyBLP 1.3.0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
