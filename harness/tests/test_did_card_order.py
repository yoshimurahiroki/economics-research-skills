"""Regression checks for the DiD workflow and its generic examples."""
from pathlib import Path
import csv
import json
from statistics import NormalDist, mean
import sys
import tempfile
import re
import unittest


CARD = (
    Path(__file__).resolve().parents[2]
    / "skills/econ-design/references/causal-models/did.md"
)


def section(text, heading):
    start = text.index(f"{heading}\n")
    body = text[start + len(heading) + 1:]
    return re.split(r"^## ", body, maxsplit=1, flags=re.MULTILINE)[0]


class DidCardOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = CARD.read_text(encoding="utf-8")
        cls.sequence = section(cls.card, "## Analysis sequence")
        cls.response = section(cls.card, "## Response to pre-treatment trends")
        cls.staggered = section(cls.card, "## Staggered adoption")
        cls.inference = section(cls.card, "## Inference")
        cls.sensitivity = section(cls.card, "## Sensitivity to parallel trends")

    def method(self, name):
        body = self.card.split(f"### `{name}`\n", 1)[1]
        return re.split(r"^#{2,3} ", body, maxsplit=1, flags=re.MULTILINE)[0]

    def assert_fragments(self, text, *fragments):
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def assert_order(self, text, *fragments):
        positions = [text.index(fragment) for fragment in fragments]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(len(set(positions)), len(positions))

    def test_six_stages_from_question_to_placed_results_and_inference(self):
        self.assert_order(
            self.sequence,
            "1. Develop the research question, hypotheses and storyline",
            "2. Compare group means, time series and conditional descriptive statistics",
            "3. Reconsider the question, hypotheses and storyline",
            "4. Choose the candidate specifications",
            "5. Run the candidate analyses",
            "6. After placing the main results in the exhibits",
        )
        self.assertIn("retain the results in the work record", self.sequence)
        self.assertIn("the minimum [sensitivity analysis]", self.sequence)

    def test_covariates_before_residual_trend_sensitivity(self):
        # A predetermined policy status or baseline predictor
        # can explain part of a group trend; some adjusted gaps still slope.
        self.assert_order(
            self.response,
            "1. **Conditional parallel trends.**",
            "Fix their values before treatment and the anticipation window",
            "Compare unconditional and conditional pre-treatment group trends",
            "assess overlap",
            "2. **Rambachan–Roth sensitivity analysis.**",
            "When differential pre-treatment trends remain after conditioning",
            "smoothness (SD) and relative magnitudes (RM)",
            "3. **Unit-specific linear trends.**",
            "alongside the SD case M=0",
        )
        self.assertIn("predetermined policy status or baseline characteristic", self.response)
        self.assertIn("When the adjusted group gap continues to slope before treatment", self.response)

    def test_baker_original_sentences_and_page_locators(self):
        self.assertIn(
            "§5.1.2, p. 531](https://doi.org/10.1257/jel.20251650): "
            "“When pre-trends suggest that Assumption PT-ES fails",
            self.response,
        )
        self.assertIn("Section 5.1.4.”", self.response)
        self.assertIn(
            "§5.1.4, p. 533: “Figure 4 shows weighted event study estimates",
            self.response,
        )
        self.assertIn(
            "§5.1.2, p. 530](https://doi.org/10.1257/jel.20251650): "
            "“Rambachan and Roth (2023) develop inference methods",
            self.response,
        )
        self.assertIn(
            "§5.1.2, p. 531](https://doi.org/10.1257/jel.20251650): "
            "“We note, however, that the practice of using unit-specific linear trends "
            "deviates from the standard DiD procedures: It relies on alternative "
            "identification assumptions involving an explicit parametric model "
            "for unit-specific trends.”",
            self.response,
        )

    def test_reference_year_sample_weights_and_types_warning(self):
        # Defining the sample, weights and types using the reference year
        # can mechanically produce a trough at that reference period.
        warning = self.sequence.split("**Reference-period selection warning.**", 1)[1]
        self.assertIn("sample, weights or unit types", warning)
        self.assertIn("V-shaped pattern with a trough at the reference period", warning)
        for fragment in (
            "selecting units by their 2021 outcome",
            "weighting by 2021 outcome-related counts",
            "classifying unit types by 2021 outcomes",
            "earlier information or pre-treatment averages",
        ):
            self.assertIn(fragment, warning)

    def test_inference_and_sensitivity_follow_estimation_cards(self):
        self.assert_order(
            self.card,
            "## Staggered adoption",
            "## Synthetic control",
            "## Inference",
            "## Sensitivity to parallel trends",
            "### `honest_did`",
        )
        self.assertIn('Set `base_period="universal"`', self.staggered)
        self.assertNotIn("pre-treatment test p-value from att_gt", self.staggered)
        self.assertNotIn("For joint inference on the event-study curve", self.staggered)
        self.assertIn("after the selection and placement of the main specifications and exhibits", self.inference)
        self.assertIn("pre-treatment test p-value from att_gt", self.inference)
        self.assertIn("For joint inference on the event-study curve", self.inference)

    def test_honest_did_both_restrictions_use_adopted_event_study(self):
        for fragment in (
            '`HonestDiD::createSensitivityResults` for `restriction="smoothness"`',
            '`HonestDiD::createSensitivityResults_relativeMagnitudes` for `restriction="relative_magnitudes"`',
            "saved event-study coefficients with their full joint covariance",
            '`base_period="universal"`',
            "`Mvec` (SD bounds; via options.args; evaluate M=0 and positive bounds)",
            "`Mbarvec`",
            "At M=0 the gap is linear over time",
            "largest absolute pre-treatment period-to-period change",
            "Present linear trend extrapolation alongside SD M=0",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.sensitivity)


    def test_comparisons_and_support_before_estimation(self):
        self.assert_fragments(self.sequence, "treatment history", "direct and spillover effects",
                              "treatment-status plot", "anticipation window",
                              "contaminated controls", "excluded coordinates and reasons")
        stages = re.split(r"(?m)^\d\. ", self.sequence)[1:7]
        self.assertIn("treatment-status plot", stages[1])
        self.assertIn("clean comparison support", stages[3])
        self.assertIn("identified cells", stages[4])
        self.assertIn("return to stages 3–5", stages[5])
        # At period 4 all regions have adopted; the last cohort is a
        # comparison before its adoption (period 4), not after it.
        adoption = [2, 3, 4]
        self.assertEqual([g for g in adoption if g > 3], [4])
        self.assertEqual([g for g in adoption if g > 4], [])
        self.assert_fragments(self.method("staggered_did"),
                              "each unidentified (g,t) coordinate", "actual aggregation weights",
                              "eligible comparison group is empty")
        self.assert_fragments(self.method("sunab"), "last-to-be-treated",
                              "only while it is unaffected", "options.sunab", "max(time)+1")
        self.assert_fragments(self.method("did_imputation"), "weak serial correlation",
                              "strong serial correlation", "PT-GT-ALL")
        extension = (CARD.parent / "extensions.md").read_text()
        self.assert_fragments(extension, "including any anticipation window",
                              "unsupported horizons", "balanced consecutive-integer panel")

    def test_treatment_paths_have_different_estimands(self):
        which = section(self.card, "## Which method")
        self.assert_fragments(which, "Staggered, absorbing, binary",
                              "Fixed continuous dose per unit", "Reversal or changing dose",
                              "General binary panel, including reversals")
        fixed = (CARD.parent / "continuous-did.md").read_text()
        self.assert_fragments(fixed, "(2, 2, 2)", "(0, 2, 1)", "separate adoption cohort",
                              "ATT(d)", "ACRT(d)", "strong parallel trends")
        self.assert_fragments(self.method("did_multiplegt_dyn"), "binary absorbing adoption",
                              "keeping the baseline dose", "no-carryover", "accumulated dose changes")
        self.assert_fragments(self.method("nonabs_did"), "treated cells of units that change",
                              "Exclude always-treated units", "consecutive treatment duration",
                              "first-switch path and normalized dose targets to DCDH")
        # A region returns to its initial treatment, but past treatment
        # still changes its outcome; the two path effects differ.
        baseline, observed, current_only = 10, 13, 10
        self.assertEqual(observed - baseline, 3)
        self.assertEqual(current_only - baseline, 0)

    def test_covariate_support_and_other_designs(self):
        panel = self.method("drdid_panel")
        self.assert_fragments(panel, "positive treated probability", "treated support",
                              "two-sided strong overlap condition", "zero support",
                              "original ATT as unidentified", "regression to the mean",
                              "baseline cancels", "conditional mean independence")
        # A covariate type entirely among treated units has no comparison
        # support even if the overall control population is large.
        treated_covariates, control_covariates = {"A", "B"}, {"A"}
        self.assertEqual(treated_covariates - control_covariates, {"B"})
        self.assert_fragments(self.inference, "fixed number of matches", "Ordinary bootstrap",
                              "inference that accounts for matching")
        which = section(self.card, "## Which method")
        self.assert_fragments(which, "random or quasi-random", "sequential unconfoundedness",
                              "difference in stratum effects", "DiDs of 4 and 1")
        self.assertEqual(4 - 1, 3)

    def test_stage_six_power_bounds_and_clusters(self):
        self.assert_fragments(self.inference, "power against an economically relevant pretrend departure",
                              "margin set in stage 4", "does not guarantee a valid post-treatment ATT interval",
                              "many independently treated and untreated clusters",
                              "few treated or control clusters", "unequal size",
                              "independent assignment level", "independent sampling level",
                              "Conley–Taber", "Ferman–Pinto", "Donald–Lang",
                              "sharp null (every individual effect zero)", "zero average ATT")
        normal = NormalDist()
        critical = normal.inv_cdf(.975)
        def power(effect, se):
            return 1 - normal.cdf(critical - effect / se) + normal.cdf(-critical - effect / se)
        self.assertGreater(power(.4, .1), power(.4, .4))
        # Same zero point estimate, different precision for a 0.25 margin.
        self.assertLess(normal.inv_cdf(.95) * .1, .25)
        self.assertGreater(normal.inv_cdf(.95) * .4, .25)
        self.assert_fragments(self.sensitivity, "bracket the untreated trend", "[2, 4]",
                              "identification interval", "stage 6")
        self.assertEqual((5 - max(1, 3), 5 - min(1, 3)), (2, 4))
        self.assertEqual(mean([-1, 1]), 0)
        self.assertTrue(any(effect != 0 for effect in [-1, 1]))

    def test_counterfactual_models_and_native_contract(self):
        which = section(self.card, "## Which method")
        gsynth = self.method("generalized_synth")
        self.assert_fragments(which, "common absorbing adoption date", "never-treated donors", "five")
        self.assert_fragments(gsynth, "common absorbing", "never-treated donors",
                              "balanced consecutive integer", "CV=FALSE", "parametric bootstrap")
        self.assert_fragments(self.method("synthdid"), "one absorbing adoption date",
                              "five common unaffected pre-periods")
        nonabs = self.method("nonabs_did")
        self.assert_fragments(nonabs, "strict exogeneity", "full treatment, covariate and latent-factor histories",
                              "feedback", "no carryover", "untreated support",
                              "learn Y(0)", "Start with FEct", "largest r singular values",
                              "nuclear-norm penalty", "Rank zero", "three consecutive untreated cells",
                              "stage 5", "dedicated extraction beyond the current curve output", "fit$tidy",
                              "left/right censoring", "actual horizon membership",
                              "mean effect at each duration")
        # Two treated cells for A and one for B: unit and cell weighting
        # have different effects. A 2x2 additive untreated model recovers DiD.
        self.assertEqual(mean([2, 2, 8]), 4)
        self.assertEqual(mean([mean([2, 2]), 8]), 5)
        treated_pre, treated_post, control_pre, control_post = 3, 9, 2, 5
        predicted = treated_pre + control_post - control_pre
        self.assertEqual(treated_post - predicted, (9 - 3) - (5 - 2))

    def test_holdout_and_carryover_diagnostics_only_in_stage_six(self):
        self.assert_fragments(self.inference, "Counterfactual-model diagnostics (stage 6)",
                              "Hold out S unaffected periods immediately before treatment onset",
                              "remaining untreated cells", "leave-one-period-out",
                              "two one-sided tests (TOST)", "90% confidence interval",
                              "hold out S periods immediately after treatment ends",
                              "Absorbing designs have no post-exit comparison", "retain the old results")
        self.assertNotIn("leave-one-period-out", self.method("nonabs_did"))
        # Treated spell in periods 3–4; eligible untreated cells held
        # out for a pre-onset or post-exit diagnostic leave distinct masks.
        untreated = {0, 1, 2, 5, 6}
        pre_mask, exit_mask = {1, 2}, {5}
        self.assertEqual(untreated - pre_mask, {0, 5, 6})
        self.assertEqual(untreated - exit_mask, {0, 1, 2, 6})
        self.assertEqual(untreated - {1}, {0, 2, 5, 6})
        intervals = [(-.1, .2), (-.3, .1)]
        self.assertEqual(max(abs(x) for interval in intervals for x in interval), .3)
        self.assertFalse(all(-.25 < a and b < .25 for a, b in intervals))

    def test_scm_adoption_and_inference_distinct(self):
        scm = self.method("synthetic_control")
        classic = self.method("scm_diagnostics")
        self.assert_fragments(scm, "sufficient unaffected pre-intervention information",
                              "unit-specific noise", "exclude other interventions",
                              "spillover-exposed units", "first potentially affected period",
                              "common outcome scale", "Prespecify unaffected outcome",
                              "fixed V=1", "mean(g(t) in post) − mean(g(t) in validation)",
                              "unaffected data meet the prespecified fit and support criteria", "interpolation bias",
                              "individual classic SCMs with explicit target weights", "augmented SCM")
        self.assert_fragments(classic, "spec.regressors", "fixed to classic",
                              "few unaffected pre-periods",
                              "stage 6")
        self.assert_fragments(self.inference, "post/pre RMSPE", "zero-denominator rule",
                              "including ties", "minimum p is 1/(J+1)",
                              "different estimator", "conditional on fixed training weights",
                              "false intervention dates", "leave-one-out", "changing predictors",
                              "return to stages 3–5")
        # Exact balance of the synthetic predictor from distant donors
        # does not mean either individual donor resembles the treated unit.
        self.assertEqual(mean([0, 10]), 5)
        self.assertEqual(abs(5 - 0), abs(5 - 10))
        # Five feasible assignments: even the largest statistic yields .2.
        statistics = [5, 4, 3, 2, 1]
        self.assertEqual(sum(x >= statistics[0] for x in statistics) / len(statistics), .2)

    def test_dml_group_time_target_and_unavailable_runner(self):
        self.assert_fragments(self.method("drdid_panel"), "DML DiD card")
        self.assert_fragments(self.method("staggered_did"),
                              "one comparison per (g,t)", "eligible never-treated or not-yet-treated",
                              "last unaffected baseline", "orthogonal AIPW ATT score",
                              "two-period same-unit panel", "separate research-specific implementation",
                              'est_method="dr"')
        self.assert_fragments(self.inference, "common unit-level folds",
                              "joint covariance of the scores", "adopted aggregation weights")

    def test_native_scm_heldout_scalar_and_fixed_weights(self):
        # Deterministic panel with three four-period windows. A fixed
        # synthetic combination matches the training trajectory exactly.
        import numpy as np
        sys.path.insert(0, str(CARD.parents[3] / "econ-data/scripts"))
        import research_causal as causal
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "panel.csv"
            spec = {"data": str(path), "id": "id", "outcome": "y",
                    "regressors": ["time"], "endogenous": [], "instruments": [],
                    "population": "three regions", "period": "1–12", "unit": "outcome units",
                    "estimand": "validation-adjusted mean gap",
                    "identification": "stable counterfactual gap bias",
                    "assignment": "regional intervention",
                    "inference": {"type": "synthetic_holdout"}, "method": "synthetic_control",
                    "options": {"entity": "region", "time": "time", "treated": "T",
                                "training_end": 4, "pre_end": 8}}
            spec_path = Path(directory) / "spec.json"
            spec_path.write_text(json.dumps(spec), encoding="utf-8")

            def fit(extra_post):
                rows = []
                for t in range(1, 13):
                    a, b = t + 2, 2 * t + 3
                    gap = 0 if t <= 4 else 1 + .1 * (t % 2) if t <= 8 else 3 + .2 * (t % 2) + extra_post
                    for unit, y in (("A", a), ("B", b), ("T", .25 * a + .75 * b + gap)):
                        rows.append({"id": f"{unit}-{t}", "region": unit, "time": t, "y": y})
                with path.open("w") as f:
                    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                    writer.writeheader()
                    writer.writerows(rows)
                return causal.run(spec, spec_path), rows
            result, rows = fit(0)
            changed, _ = fit(2)
            weights = result["diagnostics"]["donor_weights"]
            self.assertAlmostEqual(sum(weights.values()), 1)
            self.assertGreaterEqual(min(weights.values()), -1e-7)
            np.testing.assert_allclose(list(weights.values()),
                                       list(changed["diagnostics"]["donor_weights"].values()))
            by_cell = {(r["region"], r["time"]): r["y"] for r in rows}
            gaps = [by_cell["T", t] - sum(w * by_cell[u, t] for u, w in weights.items())
                    for t in range(1, 13)]
            np.testing.assert_allclose([r["estimate"] for r in result["displays"]["scm_gap"]["rows"]], gaps)
            self.assertAlmostEqual(result["coefficients"]["post"], mean(gaps[8:]) - mean(gaps[4:8]))
            self.assertAlmostEqual(changed["coefficients"]["post"] - result["coefficients"]["post"], 2)
            validation_rmspe = np.sqrt(np.mean(np.square(gaps[4:8])))
            self.assertAlmostEqual(result["diagnostics"]["validation_rmspe"], validation_rmspe)
            # A predeclared fit threshold of 0.5 outcome units fails in
            # both runs, irrespective of a larger observed post-period gap.
            self.assertGreater(validation_rmspe, .5)
            self.assertAlmostEqual(changed["diagnostics"]["validation_rmspe"], validation_rmspe)


if __name__ == "__main__":
    unittest.main()
