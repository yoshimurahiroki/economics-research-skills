"""Design selection contracts and guide-based examples (H1–H5)."""
import copy
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
