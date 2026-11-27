"""RD guide contracts (H3 P1–P10/T1–T13) and synthetic empirical comparisons."""

import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import permutation_test

ROOT = Path(__file__).resolve().parents[2]
CARD = ROOT / "skills/econ-design/references/causal-models/rd-iv-experiments.md"
sys.path.insert(0, str(ROOT / "skills/econ-data/scripts"))
import research_causal


def section(body, heading):
    """Read a Markdown heading and its descendants."""
    lines = body.splitlines()
    start = lines.index(heading)
    level = len(heading.split()[0])
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"^#{1,%d} " % level, lines[i])), len(lines))
    return "\n".join(lines[start + 1:end])


def side_difference(data, variable, assignment):
    means = data.groupby(assignment)[variable].mean()
    return float(means.loc[1] - means.loc[0])


def run_rd(frame, method, outcome="prescriptions", **options):
    """Use the existing runner and its documented specification fields."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory)
        data = path / "sample.csv"
        spec_path = path / "spec.json"
        frame.to_csv(data, index=False)
        spec = {
            "method": method, "data": str(data), "id": "id",
            "outcome": outcome, "regressors": ["score"],
            "endogenous": [], "instruments": [],
            "population": "Synthetic patients near the eligibility threshold",
            "period": "Study period", "unit": "prescriptions per 100 patients",
            "estimand": "Eligibility effect at the score threshold or in the window",
            "identification": "Adopted continuity or finite-window assignment model",
            "assignment": "Eligibility at score zero and above",
            "inference": {"type": "randomization" if method == "rdd_localrand" else "rdrobust"},
            "options": {"running": "score", "cutoff": 0, **options},
        }
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        return research_causal.run(spec, spec_path)


def prescribing_curve():
    """Synthetic prescribing outcome on a hypothetical score, with unequal curvature."""
    x = np.linspace(-2, 2, 401)
    assigned = x >= 0
    y = 12 - 3 * assigned + .4 * x + np.where(assigned, 1.8, -.7) * x**2
    y += .15 * np.sin(13 * x) + .1 * np.cos(31 * x)
    return pd.DataFrame({"id": np.arange(x.size), "score": x, "prescriptions": y})


class RDCardOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = CARD.read_text(encoding="utf-8")
        cls.which = section(cls.card, "## Which method")
        cls.rd = section(cls.card, "## Regression discontinuity")

    def method(self, name):
        return section(self.card, f"### `{name}`")

    def terms(self, body, *patterns):
        for pattern in patterns:
            with self.subTest(term=pattern):
                self.assertRegex(body.lower(), pattern)

    def test_t1_assignment_estimand_and_other_cutoff_changes(self):
        self.terms(self.which, r"rdd_sharp", r"rdd_fuzzy", r"rdd_localrand")
        self.terms(self.rd, r"assignment", r"recei|take.up|uptake", r"continuity|continuous",
                   r"other (?:treatments?|rules?|polic|institut|changes?)|simultaneous|same cutoff",
                   r"anticipat", r"delay|lag", r"direction|lower side|below")
        self.terms(self.method("rdd_sharp"), r"threshold|cutoff")
        self.terms(self.method("rdd_localrand"), r"window")
        self.terms(self.method("rdd_fuzzy"), r"complier", r"eligibility|assignment")

    def test_t2_descriptive_distribution_and_rdplot(self):
        self.terms(self.rd, r"a2", r"distinct|unique|mass points", r"count|observations",
                   r"receipt|take.up|uptake", r"predetermined")
        self.terms(self.method("rdrobust_r") + self.rd, r"rdplot", r"\bmv\b",
                   r"\bimse\b", r"\bes\b", r"\bqs\b", r"bin", r"bandwidth")
        # Bins used for descriptive plots are cut separately on either side.
        frame = pd.DataFrame({"score": [-3, -2, -1, -1, 0, 1, 2, 2],
                              "receipt": [0, 1, 0, 0, 1, 0, 1, 1]})
        frame["assigned"] = (frame.score >= 0).astype(int)
        self.assertEqual(frame.groupby("assigned").score.nunique().tolist(), [3, 3])
        self.assertEqual(frame.groupby("assigned").score.size().tolist(), [4, 4])
        self.assertEqual(side_difference(frame, "receipt", "assigned"), .5)
        bins = pd.cut(frame.score, [-3.1, -1.5, 0, 1.5, 2.1], right=False)
        counts = frame.groupby(bins, observed=True).assigned.nunique()
        self.assertTrue((counts == 1).all())

    def test_t3_window_assumption_and_selection(self):
        local = self.method("rdd_localrand")
        self.terms(self.which + local, r"randomiz", r"window", r"few|small|sparse")
        self.terms(local + self.rd, r"nested", r"predetermined|pre.treatment",
                   r"before.*outcome|without.*outcome|outcome.*blind",
                   r"minimum|at least", r"assignment mechanism|assignment model",
                   r"rdwinselect")
        self.assertNotRegex(self.which.lower(), r"few observations near the threshold or a discrete score\s*\|")

    def test_t4_localrand_runner_matches_fixed_arm_randomization(self):
        frame = pd.DataFrame({"id": list("abcdefgh"),
                              "score": [-2, -.7, -.4, -.2, .2, .4, .7, 2],
                              "prescriptions": [30, 11, 12, 10, 7, 8, 9, 1]})
        saved = run_rd(frame, "rdd_localrand", bandwidth=1, permutations=1000, seed=31)
        local = frame[frame.score.abs() <= 1]
        assigned = (local.score >= 0).astype(int)
        treated = local.loc[assigned == 1, "prescriptions"].to_numpy()
        control = local.loc[assigned == 0, "prescriptions"].to_numpy()
        official = permutation_test((treated, control), lambda x, y: np.mean(x) - np.mean(y),
                                    n_resamples=1000, alternative="two-sided",
                                    rng=np.random.default_rng(31))
        fit = sm.OLS(local.prescriptions,
                     sm.add_constant(assigned.rename("assignment"))).fit(cov_type="HC1")
        diagnostics = saved["diagnostics"]["randomization_test"]
        self.assertEqual(saved["sample"]["excluded_outside_window_ids"], ["a", "h"])
        self.assertAlmostEqual(saved["coefficients"]["assignment"], -3)
        self.assertAlmostEqual(diagnostics["p_value"], official.pvalue)
        self.assertEqual(diagnostics["actual_permutations"], 20)
        self.assertEqual((diagnostics["treated"], diagnostics["control"]), (3, 3))
        self.assertIn("complete randomization", diagnostics["assignment"])
        np.testing.assert_allclose(saved["inference"]["confidence_intervals"]["assignment"],
                                   fit.conf_int().loc["assignment"].to_numpy())
        # The average-difference HC1 interval is not a Fisher inversion.
        self.terms(self.method("rdd_localrand"), r"hc1", r"sharp null",
                   r"fisher", r"invert|inversion", r"constant[- ](?:treatment[- ])?effect",
                   r"complete randomization", r"rdrandinf")

    def test_t5_discrete_support_and_extrapolation(self):
        self.terms(self.rd, r"discrete", r"point identif|limit unidentified", r"extrapolat",
                   r"masspoints", r"nearest|closest", r"asymmetric|symmetric window",
                   r"aggregat|collaps")
        # Replicating observations at two support values leaves the gap unchanged.
        score = np.repeat([-1.0, 1.0], 10_000)
        self.assertEqual(np.unique(score).size, 2)
        self.assertEqual(np.min(np.abs(score)), 1)
        self.assertNotIn(0, score)

    def test_t6_conventional_point_estimate_and_rbc_inference(self):
        sharp = self.method("rdd_sharp")
        r_card = self.method("rdrobust_r")
        self.terms(sharp, r"conventional", r"robust", r"bias.correct",
                   r"\bmserd\b", r"n_h|effective (?:counts|observations)")
        self.terms(self.rd, r"a5", r"a6", r"\bcer\b|\bcerrd\b", r"h and b|bias.bandwidth",
                   r"conventional_estimate")
        self.terms(r_card + self.rd, r"\bcerrd\b", r"robust")
        # Official WLS fits reproduce different intercepts with different curvature on each side.
        frame = prescribing_curve()
        local = frame[frame.score.abs() < 1].copy()
        weights = 1 - local.score.abs()
        intercepts = {}
        for side, subset in local.groupby(local.score >= 0):
            x = subset.score
            linear = sm.WLS(subset.prescriptions, sm.add_constant(x),
                            weights=weights.loc[subset.index]).fit()
            quadratic_x = sm.add_constant(pd.DataFrame({"score": x, "square": x**2}))
            quadratic = sm.WLS(subset.prescriptions, quadratic_x,
                               weights=weights.loc[subset.index]).fit()
            intercepts[side] = (linear.params["const"], quadratic.params["const"])
        conventional = intercepts[True][0] - intercepts[False][0]
        bias_adjusted = intercepts[True][1] - intercepts[False][1]
        self.assertGreater(abs(conventional - bias_adjusted), .05)
        self.assertAlmostEqual(bias_adjusted, -3, delta=.3)
        # The curvature example does not supply the robust-bias-corrected variance.

    @unittest.skipUnless(importlib.util.find_spec("rdrobust"),
                         "Python rdrobust is not installed in the test environment")
    def test_t6_official_rdrobust_runner_row_mapping(self):
        from rdrobust import rdrobust

        frame = prescribing_curve()
        saved = run_rd(frame, "rdd_sharp", bandwidth="mserd")
        official = rdrobust(frame.prescriptions.to_numpy(), frame.score.to_numpy(),
                            c=0, p=1, q=2, kernel="tri", bwselect="mserd", vce="nn", all=True)
        term = "treatment_effect"
        self.assertAlmostEqual(saved["diagnostics"]["conventional_estimate"],
                               float(official.coef.loc["Conventional"].iloc[0]))
        self.assertAlmostEqual(saved["coefficients"][term],
                               float(official.coef.loc["Robust"].iloc[0]))
        self.assertAlmostEqual(saved["standard_errors"][term],
                               float(official.se.loc["Robust"].iloc[0]))
        self.assertAlmostEqual(saved["inference"]["p_values"][term],
                               float(official.pv.loc["Robust"].iloc[0]))
        np.testing.assert_allclose(saved["inference"]["confidence_intervals"][term],
                                   official.ci.loc["Robust"].to_numpy())
        self.assertEqual(saved["diagnostics"]["effective_counts"], list(official.N_h))
        self.assertAlmostEqual(saved["diagnostics"]["bandwidths"]["left"],
                               float(official.bws.loc["h", "left"]))
        self.assertAlmostEqual(saved["diagnostics"]["bias_bandwidths"]["right"],
                               float(official.bws.loc["b", "right"]))

    def test_t7_covariate_adjustment_and_dependence(self):
        self.terms(self.rd, r"predetermined|pre.treatment", r"additive",
                   r"common|same coefficient", r"unadjusted|without covariates",
                   r"independent|dependen", r"cluster", r"shock|sampling|assignment")
        self.terms(self.method("rdrobust_r") + self.rd, r"covs", r"cluster")

    def test_t8_fuzzy_first_stage_and_distinct_effects(self):
        fuzzy = self.method("rdd_fuzzy")
        self.terms(fuzzy + self.rd, r"\bitt\b", r"first.stage", r"monotonic",
                   r"exclusion", r"(?:same|common) (?:estimation )?(?:bandwidth|sample)",
                   r"a3.{0,10}a5|a3[–—-]a5|a3.*a4.*a5")
        sample = pd.DataFrame({"assigned": np.repeat([0, 1], 100),
                               "prescriptions": np.repeat([12., 9.], 100)})
        sample["strong_receipt"] = [1] * 20 + [0] * 80 + [1] * 80 + [0] * 20
        sample["weak_receipt"] = [1] * 48 + [0] * 52 + [1] * 50 + [0] * 50
        itt = side_difference(sample, "prescriptions", "assigned")
        strong = side_difference(sample, "strong_receipt", "assigned")
        weak = side_difference(sample, "weak_receipt", "assigned")
        self.assertEqual(itt, -3.0)
        self.assertAlmostEqual(itt / strong, -5.0)
        self.assertAlmostEqual(itt / weak, -150.0)
        # In both settings eligibility ITT remains the same; a near-zero first stage
        # gives a very different ratio. A direct assignment effect also invalidates
        # interpreting the ratio as an effect of receiving treatment.
        self.terms(fuzzy + self.rd, r"weak", r"\bitt\b", r"direct effect|exclusion")

    def test_t9_placebos_use_assignment_not_receipt(self):
        # A pre-treatment characteristic shifts take-up inside each arm.
        frame = pd.DataFrame({"assigned": [0, 0, 0, 0, 1, 1, 1, 1],
                              "receipt": [0, 0, 0, 1, 0, 1, 1, 1],
                              "pre_prescriptions": [1, 2, 3, 4, 1, 2, 3, 4]})
        self.assertEqual(side_difference(frame, "pre_prescriptions", "assigned"), 0)
        self.assertNotEqual(side_difference(frame, "pre_prescriptions", "receipt"), 0)
        self.terms(self.method("rdd_fuzzy") + self.rd, r"placebo", r"assignment",
                   r"receipt|received|actual treatment", r"weak.identif|weak.instrument",
                   r"anderson.rubin|\bar\b")

    def test_t10_formal_diagnostics_follow_main_specification(self):
        for pattern in (r"always run before", r"before any rd estimate",
                        r"a rejection at 5% sends", r"a jump at c is a failed check",
                        r"stay inside the headline interval"):
            self.assertNotRegex((self.which + self.rd).lower(), pattern)
        first_stage_labels = [self.rd.lower().index(f"(a{stage})") for stage in (2, 4, 5, 6)]
        self.assertEqual(first_stage_labels, sorted(first_stage_labels))
        self.terms(self.rd, r"a2", r"a4", r"a5", r"a6", r"density", r"covariate")
        self.terms(self.method("rddensity"), r"a6", r"precision|uncertainty|counts")

    def test_t11_minimum_falsification_and_sensitivity(self):
        self.terms(self.rd, r"donut", r"extrapolat", r"placebo", r"smaller window|smaller.*windows",
                   r"bernoulli", r"binomial|count test", r"bandwidth", r"a6")
        # The apparent effect is large, but the mechanism may explain only a
        # discontinuity at the true cutoff; the placebo window must remain on one side.
        true_cutoff, placebo, h = 0, -2, .5
        self.assertLess(placebo + h, true_cutoff)
        self.assertFalse(placebo - h <= true_cutoff <= placebo + h)
        self.terms(self.method("rddensity") + self.rd, r"non.rejection|nonrejection|failure to reject",
                   r"sorting|manipulat", r"precision|uncertainty|magnitude")

    def test_t12_multiple_cutoffs_and_geography(self):
        self.terms(self.rd, r"multiple cutoff|cutoff.specific", r"pool",
                   r"boundary", r"distance", r"sorting|location|locat",
                   r"extrapolat")
        # Different cutoff populations retain distinct effects; centered pooling is
        # a new target, not necessarily the arithmetic mean of cutoff-specific effects.
        frame = pd.DataFrame({"cutoff": [10] * 4 + [30] * 8,
                              "score": [9, 9, 11, 11] + [29] * 4 + [31] * 4,
                              "prescriptions": [10, 10, 8, 8] + [15] * 4 + [9] * 4})
        frame["centered"] = frame.score - frame.cutoff
        frame["assigned"] = (frame.centered >= 0).astype(int)
        effects = [side_difference(group, "prescriptions", "assigned")
                   for _, group in frame.groupby("cutoff")]
        pooled = side_difference(frame, "prescriptions", "assigned")
        self.assertEqual(effects, [-2., -6.])
        self.assertAlmostEqual(pooled, -14 / 3)
        self.assertNotEqual(pooled, np.mean(effects))

    def test_t13_design_power_and_diagnostic_power(self):
        power = self.method("rdpower")
        self.terms(power, r"\btau\b", r"decision|alternative", r"power",
                   r"design|planning|before collecting")
        self.terms(power + self.rd, r"density", r"window", r"a6")


if __name__ == "__main__":
    unittest.main()
