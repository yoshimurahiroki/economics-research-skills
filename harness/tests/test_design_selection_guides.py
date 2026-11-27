"""Design selection contracts and guide-based examples (H1–H5)."""
import copy
from fractions import Fraction
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills/econ-design/scripts"))
sys.path.insert(0, str(ROOT / "skills/econ-data/scripts"))
import research_design as design


def select(request):
    before = copy.deepcopy(request)
    result = design._select_method(request)
    if request != before:
        raise AssertionError("selection changed the supplied specification")
    return result["method_selection"]


def section(text, heading):
    _, body = text.split(f"## {heading}\n", 1)
    return re.split(r"^## ", body, maxsplit=1, flags=re.MULTILINE)[0]


class GuideSelection(unittest.TestCase):
    def did_request(self):
        return dict(
            question="Effect of a prescribing-policy rule that can be withdrawn and reintroduced",
            estimand="Effect by treatment duration",
            identification="Untreated outcome model and clean comparison cells",
            design="did", outcome_scale="level", data_structure="panel",
            treatment_pattern="reversals", dependence="independent",
            conditions={"estimator": "nonabsdid"},
            options={"entity": "unit", "time": "period", "treatment": "treated"},
            target={"kind": "event_time_att"},
        )

    def iv_request(self):
        # Synthetic example: an assigned
        # decision-maker changes receipt of a treatment. These are hypothetical
        # variables and assignment conditions, with no claim about actual data.
        return dict(
            question="Effect of prescription treatment on recorded outcomes",
            estimand="Linear instrumental-variable coefficient",
            identification="Assignment exclusion and relevance",
            design="iv", outcome_scale="level", data_structure="cross_section",
            treatment_pattern="binary", dependence="clustered",
            target={"kind": "structural_parameter"},
            conditions={"exclusion": True, "monotonicity": True},
            inference={"cluster": "assignment_group"},
            outcome="outcome", endogenous=["receipt"], instruments=["assignment"],
            regressors=["baseline_characteristic"],
        )

    def test_nonabsorbing_binary_panel_uses_estimator_specific_target(self):
        # A sequence 0,1,0,1 has two treated spells. The fect contrast
        # imputes untreated outcomes at treated cells, whereas DCDH
        # starts at the first switch and uses the baseline treatment path.
        for estimator in ("FE", "IFE", "MC"):
            with self.subTest(estimator=estimator):
                request = self.did_request()
                request["options"]["estimator"] = estimator
                result = select(request)
                self.assertEqual(result["selected_method"], "nonabs_did")
                self.assertEqual(result["official_implementation"]["options"]["estimator"], estimator)
                self.assertRegex(result["estimand"].lower(), r"att|average treatment effect")
                self.assertRegex(result["estimand"].lower(), r"duration|spell|consecutive")
                self.assertNotIn("baseline dose", result["estimand"])
        request = self.did_request()
        request["target"]["kind"] = "treatment_path_effect"
        request["options"]["estimator"] = "DCDH"
        result = select(request)
        self.assertEqual(result["selected_method"], "nonabs_did")
        self.assertIn("baseline dose", result["estimand"])

    def test_nonabsorbing_estimators_preserve_target_eligibility(self):
        request = self.did_request()
        request["options"]["estimator"] = "FE"
        request["target"]["kind"] = "dose_response"
        request["conditions"]["effect_normalization"] = "per_unit_dose"
        with self.assertRaises(ValueError):
            select(request)
        request["options"]["estimator"] = "DCDH"
        result = select(request)
        self.assertIn("per-unit dose", result["estimand"])
        self.assertTrue(result["official_implementation"]["options"]["args"]["normalized"])
        request = self.did_request()
        request["target"]["kind"] = "att"
        request["options"]["estimator"] = "FE"
        with self.assertRaisesRegex(ValueError, "aggregate"):
            select(request)
        request = self.did_request()
        request["target"]["kind"] = "treatment_path_effect"
        request["options"]["estimator"] = "MC"
        with self.assertRaises(ValueError):
            select(request)
        request = self.did_request()
        request["options"]["estimator"] = "IFE"
        request["treatment_pattern"] = "changing_dose"
        with self.assertRaises(ValueError):
            select(request)

    def test_factor_model_uses_its_identifying_restriction(self):
        request = self.did_request()
        request["options"]["estimator"] = "IFE"
        request["conditions"]["parallel_trends"] = False
        result = select(request)
        self.assertEqual(result["selected_method"], "nonabs_did")
        self.assertTrue(any("low-rank" in item for item in result["assumptions"]))
        request["conditions"]["no_interference"] = False
        with self.assertRaises(ValueError):
            select(request)

    def test_point_iv_selection_does_not_switch_with_strength(self):
        for weak in (False, True):
            with self.subTest(weak=weak):
                request = self.iv_request()
                request["conditions"]["weak_instruments"] = weak
                result = select(request)
                self.assertEqual(result["selected_method"], "iv_gmm")
                self.assertNotIn("confidence set", result["estimand"].lower())
                self.assertEqual(result["inference"]["recommended_method"], "iv_ar_robust")
                self.assertEqual(result["inference"]["recommended_stage"], "A6")
                self.assertFalse(result.get("executed", False))
        request = self.iv_request()
        request.update(dependence="independent", inference={})
        request["conditions"]["homoskedastic_normal_errors"] = True
        self.assertEqual(select(request)["inference"]["recommended_method"], "iv_ar")
        request["instruments"].append("second_assignment")
        result = select(request)
        self.assertEqual(result["selected_method"], "iv_gmm")
        self.assertNotIn("recommended_method", result["inference"])

    def test_explicit_ar_set_uses_disturbance_and_dependence(self):
        for weak in (False, True):
            request = self.iv_request()
            request["conditions"]["weak_instruments"] = weak
            request["target"]["kind"] = "confidence_set"
            request["inference"]["alpha"] = .1
            result = select(request)
            self.assertEqual(result["selected_method"], "iv_ar_robust")
            self.assertAlmostEqual(result["official_implementation"]["options"]["args"]["alpha"], .1)
            self.assertIn("confidence set", result["estimand"].lower())
            request["dependence"] = "independent"
            request["conditions"]["homoskedastic_normal_errors"] = True
            request["inference"] = {}
            self.assertEqual(select(request)["selected_method"], "iv_ar")
        request = self.iv_request()
        request["design"] = "weak_instrument_inference"
        request["target"]["kind"] = "confidence_set"
        self.assertEqual(select(request)["selected_method"], "iv_ar_robust")

    def test_ar_target_requires_one_endogenous_regressor(self):
        request = self.iv_request()
        request["target"]["kind"] = "confidence_set"
        request["endogenous"].append("other_treatment")
        request["instruments"].append("second_assignment")
        with self.assertRaisesRegex(ValueError, "one endogenous regressor"):
            select(request)

    def test_synthetic_control_preserves_trajectory_and_scalar(self):
        request = dict(
            question="How did one unit respond to adoption?",
            estimand="Treated-minus-synthetic outcome path",
            identification="Eligible donors and stable untreated gaps",
            design="synthetic_control", outcome_scale="level",
            data_structure="panel", treatment_pattern="absorbing_common",
            dependence="independent", target={"kind": "treated_trajectory"},
        )
        result = select(request)
        self.assertEqual(result["selected_method"], "synthetic_control")
        self.assertIn("raw time-specific gaps", result["estimand"])
        self.assertIn("untreated validation mean", result["estimand"])
        request["target"]["kind"] = "treated_block_att"
        request["conditions"] = {"common_treatment_block": False}
        with self.assertRaisesRegex(ValueError, "common treated block"):
            select(request)

    def test_orthogonal_iv_scores_select_distinct_estimands(self):
        request = self.iv_request()
        request.update(design="orthogonal_score", dependence="independent", inference={})
        request["target"]["kind"] = "late"
        request["conditions"]["score"] = "iivm"
        result = select(request)
        self.assertEqual(result["selected_method"], "dml_iivm")
        self.assertIn("complier", result["estimand"])
        request["conditions"]["score"] = "pliv"
        with self.assertRaises(ValueError):
            select(request)
        request["target"]["kind"] = "structural_parameter"
        result = select(request)
        self.assertEqual(result["selected_method"], "dml_pliv")
        self.assertIn("moment coefficient", result["estimand"])


class GuideExamples(unittest.TestCase):
    def test_assignment_stratum_weights(self):
        # Equal-sized strata, different compliance rates, assignment
        # variances and effects. Three estimands use different weights.
        p = [Fraction(1, 2)] * 2
        pi = [Fraction(1, 2), Fraction(1, 4)]
        v = [Fraction(1, 4), Fraction(3, 16)]
        tau = [2, 8]
        weights = [
            [a*b for a, b in zip(p, pi)],
            [a*b*c for a, b, c in zip(p, pi, v)],
            [a*b*b*c for a, b, c in zip(p, pi, v)],
        ]
        means = [sum(w*y for w, y in zip(ws, tau))/sum(ws) for ws in weights]
        self.assertEqual(means, [Fraction(4), Fraction(40, 11), Fraction(56, 19)])
        pi[1] = -pi[1]
        self.assertLess(p[1]*pi[1]*v[1], 0)
        self.assertGreater(p[1]*pi[1]**2*v[1], 0)

    def test_descriptive_treated_cells_and_triple_difference(self):
        # Treated cells and units carry different population weights.
        histories = [[0, 1, 0, 1], [0, 0, 0, 1]]
        effects = [[2, 4], [9]]
        cells = [effect for unit in effects for effect in unit]
        self.assertEqual([sum(row) for row in histories], [2, 1])
        self.assertEqual(Fraction(sum(cells), len(cells)), 5)
        self.assertEqual(sum(Fraction(sum(row), len(row)) for row in effects)/2, 6)
        # Layer-specific DiD effects of 4 and 1 identify a contrast of 3.
        self.assertEqual((8-2)-(3-1) - ((5-2)-(3-1)), 3)

    def test_rd_descriptive_bins_have_no_crossing(self):
        # Split observations by the assignment cutoff before grouping.
        score = [-3, -1, 0, 1, 2]
        y = [1, 3, 7, 8, 9]
        bins = [[value for x, value in zip(score, y) if x < 0],
                [value for x, value in zip(score, y) if x >= 0]]
        self.assertEqual([(len(b), sum(b)/len(b)) for b in bins], [(2, 2), (3, 8)])


class DesignGuideText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guide = (ROOT / "skills/econ-design/references/designs.md").read_text()

    def test_design_and_inference_stages(self):
        # A6 comes after the descriptive comparison, choice of design,
        # and placement of main results; the sequence appears in the guide.
        intro = self.guide.split("## Select the needed section", 1)[0]
        positions = [intro.index(stage) for stage in ("A1", "A2", "A3", "A4", "A5", "A6")]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("A6 select inference", intro)
        self.assertNotIn("strength diagnostics serve explicit diagnostic requests", self.guide)
        self.assertNotIn("Density and covariate diagnostics are available for explicit requests", self.guide)
        self.assertNotIn("Placebo and sensitivity exercises serve explicit requests", self.guide)

    def test_guides_and_section_specific_choices(self):
        sections = {
            "Difference-in-differences and event studies": (r"interferen", r"lagged outcome|baseline outcome", r"triple difference|DDD"),
            "Instrumental variables and assignment leniency": (r"Anderson.Rubin", r"average monotonicity", r"complier", r"first.stage"),
            "Shift-share designs": (r"share sum|sum of shares|incomplete shares require the sum", r"shock|shift", r"exclusion"),
            "Regression discontinuity": (r"cutoff", r"boundar", r"bins"),
            "Synthetic controls and panel counterfactuals": (r"donor", r"placebo", r"predictor", r"cross.validation|validation"),
            "Orthogonal scores and heterogeneous effects": (r"iivm", r"pliv", r"nuisance"),
            "Structural estimation and counterfactuals": (r"supply", r"demand", r"cost"),
        }
        for name, patterns in sections.items():
            body = section(self.guide, name)
            for pattern in patterns:
                with self.subTest(section=name, pattern=pattern):
                    self.assertRegex(body.lower(), pattern.lower())


if __name__ == "__main__":
    unittest.main()
