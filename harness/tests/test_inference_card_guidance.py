"""Check A6 inference guidance and the guides' algebra on research examples."""

from pathlib import Path
import itertools
import re
import unittest

import numpy as np
import statsmodels.api as sm
from scipy.stats import t

CARD = (Path(__file__).resolve().parents[2] /
        "skills/econ-design/references/causal-models/inference.md")


def section(card, heading):
    """Extract the requested heading and its descendant paragraphs."""
    match = re.search(r"^" + re.escape(heading) + "$", card, flags=re.M)
    if match is None:
        raise AssertionError(f"Missing heading: {heading}")
    depth = len(heading.split()[0])
    return re.split(r"^#{1,%d} " % depth, card[match.end():],
                    maxsplit=1, flags=re.M)[0]


def residualize(vector, design):
    return vector - design @ np.linalg.lstsq(design, vector, rcond=None)[0]


def effective_count(weight):
    normalized = np.asarray(weight, dtype=float) / np.sum(weight)
    return 1 / (normalized @ normalized)


def covariance_meat(scores, group):
    """Sum outer products of the scores at a specified grouping."""
    grouped_scores = {}
    for score, key in zip(scores, group):
        grouped_scores[key] = grouped_scores.get(key, 0) + score
    return sum(np.outer(value, value) for value in grouped_scores.values())


class InferenceCardGuidance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = CARD.read_text(encoding="utf-8")
        cls.cluster = section(cls.card, "## Cluster-robust inference")
        cls.weak = section(cls.card, "## Weak identification and assignment leniency")
        cls.shift = section(cls.card, "### Shift-share inference")

    def terms(self, body, *fragments):
        # Match method names, conditions and formulas; leave prose editable.
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment.casefold(), body.casefold())

    def test_analysis_sequence_and_existing_routes(self):
        seq = section(self.card, "### Analysis sequence")
        a4, a5, a6 = (seq.index(f"- A{i}") for i in (4, 5, 6))
        self.assertLess(a4, a5)
        self.assertLess(a5, a6)
        self.terms(seq[a4:a5], "sampling design", "candidate clustering")
        self.terms(seq[a5:a6], "adopted estimates", "fitted sample IDs")
        self.terms(seq[a6:], "smallest set", "A3–A5", "save both")
        # A6 adds guidance; retain all existing extension method IDs.
        ext = section(self.card, "### Inference extension contract")
        for method in ("shift_share_inference", "sensitivity_oster",
                       "sensitivity_cinelli", "sensitivity_evalue", "romano_wolf",
                       "specification_curve", "holm", "spatial_conley"):
            self.assertIn(f"`{method}`", ext)
        for heading in ("### Sensitivity from saved OLS quantities",
                        "### Declared families and spatial covariance"):
            self.terms(section(self.card, heading), "In A6")

    def test_research_design_determines_inference_unit(self):
        # Independent cross-section, prescribing groups, regional policy and
        # repeated outcome data, nested facilities, and distance dependence.
        units = section(self.card, "### Choose the inference unit (A6)")
        cases = [
            ("Independent observations", "Observation-level heteroskedasticity-robust"),
            ("Policy assignment", "independent higher-level group"),
            ("Nested units", "Nested units give one dimension"),
            ("Repeated observations", "Two-way covariance"),
            ("Dependence that decays", "Spatial Conley"),
            ("Known assignment", "assignment probabilities"),
        ]
        rows = [line for line in units.splitlines() if line.startswith("|")]
        for condition, method in cases:
            with self.subTest(condition=condition):
                self.assertEqual(sum(condition in row and method in row
                                     for row in rows), 1)
        self.terms(units, "s_g = X_g' u_g", "zero covariance",
                   "heterogeneous loadings", "strata, and weights",
                   "nested score variances", "placebo regressors",
                   "number of independent groups")

    def test_descriptive_cluster_information_and_effective_count(self):
        # Equally sized practice groups; the target regressor varies within
        # all four groups or within just one. Sample sizes alone miss this.
        group = np.repeat(np.arange(4), 4)
        x_balanced = np.tile([-1., 1., -1., 1.], 4)
        x_concentrated = x_balanced * np.repeat([3., 1., 1., 1.], 4)
        intercept = np.ones((len(group), 1))
        leverage = lambda x: np.bincount(
            group, weights=residualize(x, intercept)**2)
        np.testing.assert_array_equal(np.bincount(group), [4, 4, 4, 4])
        self.assertAlmostEqual(effective_count(leverage(x_balanced)), 4.)
        self.assertAlmostEqual(effective_count(leverage(x_concentrated)), 12/7)
        body = section(self.card, "### Information in the fitted sample (A6)")
        self.terms(body, "actual fitted sample", "minimum, maximum, mean and median",
                   "largest cluster", "G_1 and G_0", "partial leverage",
                   "1 / sum(L_gj^2)", "LOCO", "singular or unidentified",
                   "fixed effects", "weighted design")

    def test_cv1_and_cv3_reference_formulas(self):
        # A synthetic prescribing-outcome regression with heterogeneous
        # practice slopes. Verify the CV1 formula with the native OLS fit.
        groups = np.repeat(np.arange(6), 4)
        treatment = np.tile([0., 1., 0., 1.], 6)
        x = np.column_stack((np.ones(len(groups)), treatment))
        y = 2 + groups / 3 + treatment * (1 + groups / 2) + np.tile([0., 0., .3, -.1], 6)
        fit = sm.OLS(y, x).fit()
        n, k = x.shape
        g = len(np.unique(groups))
        bread = np.linalg.inv(x.T @ x)
        scores = x * fit.resid[:, None]
        cv1 = g/(g-1) * (n-1)/(n-k) * bread @ covariance_meat(scores, groups) @ bread
        native = fit.get_robustcov_results(cov_type="cluster", groups=groups,
                                          use_correction=True, use_t=True)
        np.testing.assert_allclose(cv1, native.cov_params(), atol=1e-12)
        self.assertEqual(native.df_resid_inference, g-1)
        leave_out = np.stack([sm.OLS(y[groups != j], x[groups != j]).fit().params
                              for j in range(g)])
        diff = leave_out - fit.params
        cv3 = (g-1)/g * diff.T @ diff
        # Equal within-group treatment support makes the slope estimate
        # the mean of the group slopes; its jackknife variance has a closed form.
        group_slopes = np.array([np.mean(y[(groups == j) & (treatment == 1)]) -
                                 np.mean(y[(groups == j) & (treatment == 0)])
                                 for j in range(g)])
        self.assertAlmostEqual(cv3[1, 1], group_slopes.var(ddof=1)/g)
        self.assertGreater(t.ppf(.975, g-1), t.ppf(.975, n-k))
        body = section(self.card, "### CV1, CV3, WCR and CR2 (A6)")
        self.terms(body, "CV1 with t(G−1)", "CV3 with t(G−1)",
                   "G/(G−1) × (N−1)/(N−K)", "(G−1)/G",
                   "full-sample coefficient", "CV3J", "effective K",
                   "same adopted coefficient, sample, weights and design",
                   "options.vcov", "inference.cluster", "ssc",
                   "pyfixest", "fixest_ols", "ols_r", "summclust")

    def test_wcr_and_cr2_guidance(self):
        body = section(self.card, "### CV1, CV3, WCR and CR2 (A6)")
        self.terms(body, "null-imposed", "impose_null=TRUE", "Rademacher",
                   "B≥9999", "2^G", "2^(G−1)", "Webb six-point",
                   "G<10", "actual draws or enumeration", "bootstrap level",
                   "variant", "seed", "exceptional or failed draws",
                   "imposed null", "test direction", "confidence level",
                   "inverted interval", "Satterthwaite", "matching t interval",
                   "materially different conclusions", "coef_test", "boottest",
                   "identical fitted IDs", "Conley reference below is t(N−K)")
        # Six clusters offer at most 32 distinct two-sided sign patterns.
        patterns = list(itertools.product((-1, 1), repeat=6))
        self.assertEqual(len(patterns), 64)
        self.assertEqual(len({min(p, tuple(-x for x in p)) for p in patterns}), 32)

    def test_few_treated_and_assignment_inference(self):
        body = section(self.card, "### Few treated or control clusters (A6)")
        self.terms(body, "G_1 and G_0", "one treated region and 19 controls",
                   "10 treated and 10 controls", "even with CV3 and WCR",
                   "known or justified exchangeable assignment", "sharp null",
                   "assignment unit", "strata", "assignment probabilities",
                   "attainable p-value grid", "interval inversion",
                   "nonexchangeable timing", "Conley–Taber",
                   "Ibragimov–Müller", "common coefficient")
        # Two strata with two regions each and exactly one treated per
        # stratum. The assignment set has four members, not the six of
        # unrestricted two-of-four assignment.
        restricted = {(a, b) for a in (0, 1) for b in (2, 3)}
        unrestricted = set(itertools.combinations(range(4), 2))
        self.assertEqual(len(restricted), 4)
        self.assertEqual(len(unrestricted), 6)
        self.assertTrue(restricted < unrestricted)

    def test_two_way_covariance_and_model_specific_routes(self):
        # DiD region-time score contributions with unit and time dependence.
        a = [0, 0, 1, 1, 2, 2]
        b = [0, 1, 0, 1, 0, 1]
        scores = np.array([[2.], [1.], [0.], [-1.], [-2.], [0.]])
        va = covariance_meat(scores, a)
        vb = covariance_meat(scores, b)
        vab = covariance_meat(scores, list(zip(a, b)))
        self.assertEqual(float((va + vb - vab).item()), 4.)
        self.assertEqual(float(vab.item()), 10.)
        # Pairs bootstrap can select the same region twice; distinct copy
        # identifiers retain whole time series and the sampled group count.
        draw = [2, 0, 2]
        sample = [(copy, time) for copy, region in enumerate(draw)
                  for r, time in zip(a, b) if r == region]
        self.assertEqual(sample, list(itertools.product(range(3), range(2))))
        body = section(self.card, "### Crossed clusters, fixed effects and other models (A6)")
        self.terms(body, "V_A + V_B − V_A∩B", "distinct A groups and distinct B groups",
                   "G_A, G_B and G_intersection", "negative eigenvalues",
                   "dimension with few independent groups", "bootcluster", "new within-replicate IDs",
                   "nested fixed effects", "rank at most G−1",
                   "instrument-score", "GMM/J test", "A4 specifies FGLS",
                   "A5 fits it", "In A6", "GEE/GMM", "score wild bootstrap",
                   "linear regressions with additive errors")

    def test_estimated_instrument_and_weak_iv_inference(self):
        single = section(self.card, "### Weak-IV inference (A6)")
        self.terms(single, "at every observed first-stage strength",
                   "Y−β0 D", "iv_ar_robust", "first-stage estimate and SE",
                   "reduced-form SE", "disconnected", "real-line", "empty",
                   "published single-IV result", "missing microdata", "five statistics",
                   "tF", "published critical values", "Conditional Wald",
                   "VtF", "LIML", "CUE", "Kleibergen",
                   "inversion grid", "beyond its endpoints", "AR inversion under",
                   "number/concentration of independent clusters separately",
                   "null-recentered", "coefficient/t-statistic bootstrap")
        leniency = section(self.card, "### Estimated assignment leniency and many instruments (A6)")
        self.terms(leniency, "estimation error", "UJIVE",
                   "heterogeneity-robust plug-in", "many-instrument",
                   "leave-out rule", "Mikusheva–Sun", "jackknife null-residual",
                   "Yap", "single-fixed-IV asymptotics", "observed-IV design",
                   "independent assignment count")

    def test_incomplete_shares_equivalent_regression(self):
        # Regional exposure to three outside changes. The original population
        # shares sum to S_i<1 for some regions. Preserve S_i as a control.
        shares = np.array([[.20, .15, .10], [.10, .30, .20], [.25, .30, .10],
                           [.10, .10, .55], [.30, .25, .10], [.10, .45, .25]])
        shifts = np.array([1., 3., 5.])
        sum_shares = shares.sum(axis=1)
        x = np.column_stack((np.ones(len(shares)), sum_shares))
        instrument = shares @ shifts
        d = instrument + np.array([.1, -.1, .2, .3, -.2, .1])
        y = 2. * d + np.array([.2, -.3, .1, -.3, .2, -.1])
        d_res, y_res = residualize(d, x), residualize(y, x)
        iv = instrument @ y_res / (instrument @ d_res)
        weights = shares.sum(axis=0)
        y_bar = shares.T @ y_res / weights
        d_bar = shares.T @ d_res / weights
        shock_iv = (weights * shifts) @ y_bar / ((weights * shifts) @ d_bar)
        self.assertAlmostEqual(iv, shock_iv)
        self.assertAlmostEqual(iv, (instrument + 10*sum_shares) @ y_res /
                               ((instrument + 10*sum_shares) @ d_res))
        # Renormalization changes the comparison while retaining controls.
        renormalized_iv = (instrument / sum_shares) @ y_res / ((instrument / sum_shares) @ d_res)
        self.assertGreater(abs(iv - renormalized_iv), 1e-3)
        self.terms(self.shift, "sum to one", "Incomplete shares",
                   "original denominator", "control for S_i", "period interactions",
                   "equivalent shock-level regression", "exposure-weighted",
                   "shock importance weights", "identical sample", "fixed zero-shock",
                   "real independent shifts", "Renormalizing",
                   "estimated on the analysis sample", "own-observation", "leave-out",
                   "leave_one_out=False", "fixed common shock vector")

    def test_shift_group_concentration_and_rotemberg_normalization(self):
        # Four equally exposed shifts; the first three share one source
        # of random variation, the fourth is independently assigned.
        self.assertAlmostEqual(effective_count([.25]*4), 4.)
        self.assertAlmostEqual(effective_count([.75, .25]), 1.6)
        shares = np.array([[.7, .2, .1], [.1, .3, .6], [.2, .5, .3],
                           [.5, .15, .35], [.3, .3, .4]])
        shocks = np.array([1., 3., 7.])
        intercept = np.ones((len(shares), 1))
        treatment = shares @ shocks + np.array([.2, -.1, .1, .3, -.2])
        y = 2*treatment + np.array([.1, .4, -.1, .2, -.3])
        d_res = residualize(treatment, intercept)
        y_res = residualize(y, intercept)

        def iv_and_weights(g):
            instrument = shares @ g
            weights = g * (shares.T @ d_res) / (instrument @ d_res)
            return instrument @ y_res / (instrument @ d_res), weights

        beta, weights = iv_and_weights(shocks)
        beta2, shifted_weights = iv_and_weights(shocks + 5)
        self.assertAlmostEqual(beta, beta2)
        self.assertFalse(np.allclose(weights, shifted_weights))
        _, centered = iv_and_weights(shocks - shocks.mean())
        _, centered2 = iv_and_weights(shocks + 5 - (shocks + 5).mean())
        np.testing.assert_allclose(centered, centered2)
        self.assertAlmostEqual(centered.sum(), 1)
        self.terms(self.shift, "options.cluster", "location cluster",
                   "independent group count", "w_g = sum_{k in g} w_k",
                   "effective group count = 1 / sum(w_g^2)",
                   "shock-level clustered, spatial or HAC",
                   'definitions.shock_dependence="independent"',
                   "exposure-robust first-stage F", "AKM", "BHJ", "AKM0",
                   "signed weight", "demeaned shocks", "demeaned common vector",
                   "verify the native Rotemberg weights", "supplied raw shocks", "_rotemberg_weights", "complete shares",
                   "common-coefficient moment restrictions")

    def test_source_pages(self):
        # All eight original guides must be identifiable from the card.
        self.terms(self.card, "MacKinnon, Nielsen & Webb (2023)",
                   "Cameron & Miller (2015)", "Chyn, Frandsen & Leslie (2025)",
                   "Goldsmith-Pinkham, Hull & Kolesár (2026)",
                   "Borusyak, Hull & Jaravel (2025)", "Lee & Porter (2026)",
                   "Andrews, Stock & Sun (2019)", "Keane & Neal (2024)",
                   "PDF 12 n.6", "PDF 18 n.9", "PDF 13–16", "PDF 15–17")


if __name__ == "__main__":
    unittest.main(verbosity=2)
