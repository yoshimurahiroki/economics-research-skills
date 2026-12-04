"""Design selection contracts and guide-based examples (H1–H5)."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import sys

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

    def test_synthetic_control_requires_a_panel(self):
        request = dict(
            question="Effect of a regional infrastructure program on GDP",
            estimand="Treated-minus-synthetic GDP path",
            identification="Stable untreated gaps and comparable donor regions",
            design="synthetic_control", outcome_scale="level",
            data_structure="cross_section", treatment_pattern="absorbing_common",
            dependence="independent", target={"kind": "treated_trajectory"},
        )
        with self.assertRaisesRegex(ValueError, "unit-period panel"):
            select(request)
        request["data_structure"] = "panel"
        result = select(request)
        self.assertEqual(result["selected_method"], "synthetic_control")
        self.assertEqual(result["official_implementation"]["execution_specification"]["command"][2], "run")

    def test_finite_state_price_interval_reaches_the_numerical_solver(self):
        request = dict(
            question="State claim pricing", estimand="No-arbitrage claim-price interval",
            identification="Positive state prices satisfy linear pricing equalities",
            design="structural", outcome_scale="level", data_structure="finite_states",
            treatment_pattern="none", dependence="none",
            model_contract_id="MC-state-price-bounds", structural_model="state_price_bounds",
            target={"kind": "price_bounds"},
            conditions={"free_trading": True, "all_states_possible": True},
            numerical={"solution_method": "linear_program", "operation": "solve"},
            adopted_specification={"model": "state_price_bounds", "unit": "currency", "inputs": {
                "payoffs": [[1, 0], [1, 1], [1, 2]], "prices": [1, 1], "claim": [0, 1, 0]}},
        )
        execution = select(request)["official_implementation"]["execution_specification"]
        self.assertEqual(execution["status"], "specified")
        self.assertEqual(execution["schema_owner"]["entry_point"], "skills/econ-data/scripts/research_numerics.py run")

    def test_municipal_did_selection_hands_over_the_runner_options(self):
        request = dict(
            question="Dynamic effects of municipal childcare subsidies", estimand="ATT by event time",
            identification="No anticipation and parallel untreated trends between treated and never treated",
            design="did", outcome_scale="level", data_structure="panel",
            treatment_pattern="absorbing_staggered", dependence="clustered",
            target={"kind": "event_time_att"},
            conditions={"parallel_trends": True, "parallel_trends_assumption": "PT-GT-NEV"},
            options={"entity": "municipality", "time": "year", "cohort": "first_subsidy_year"},
            outcome="employment_rate", inference={"framework": "sampling", "clusters": ["state"]},
        )
        result = select(request)
        self.assertEqual(result["selected_method"], "staggered_did")
        options = result["official_implementation"]["execution_specification"]["specification"]["options"]
        self.assertEqual(options["control_group"], "nevertreated")
        self.assertEqual(options["clustervars"], ["state"])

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


class ProposalNextOperation(unittest.TestCase):
    def test_propose_returns_candidates_and_the_first_feasible_operation(self):
        body = "Synthetic exercise: subsidy adoption, employment rate and four town-year observations."
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "source.txt").write_text(body)
            (root / "panel.csv").write_text("town,year,treated,employment\nA,2024,0,50\nA,2025,1,55\nB,2024,0,51\nB,2025,0,52\n")
            ref = lambda name: {"path": name, "sha256": hashlib.sha256((root / name).read_bytes()).hexdigest()}
            span = {"source_id": "s", "start": 0, "end": len(body), "quote": body}
            base = {"mechanism": "subsidy changes work incentives", "estimand": "employment contrast",
                    "identifying_variation": "adoption comparison", "measurement": "employment count",
                    "population": "two towns"}
            dataset = {**ref("panel.csv"), "unit": "town-year", "population": base["population"],
                       "period": {"start": 2024, "end": 2025}, "documentation": [span],
                       "grain": ["town", "year"], "definition_versions": {"employment": "v1"}}
            requirements = {"unit": "town-year", "population": base["population"], "period": dataset["period"],
                            "year_field": "year", "required_fields": ["treated", "employment"], "variation": {"treated": 2}}
            def candidate(name, fields):
                return {"id": name, "base": "p1", "changes": {"measurement": name}, "evidence": [span],
                        "dataset": "panel", "requirements": {**requirements, "required_fields": fields},
                        "next_operation": {"argv": ["run-" + name], "cwd": "."}}
            result = design.propose({
                "design_sources": {"s": ref("source.txt")},
                "design_propositions": [{"id": "p1", "dimensions": {k: {"claim": v, "evidence": span} for k, v in base.items()}}],
                "datasets": {"panel": dataset}, "permitted_dimensions": ["measurement"],
                "priority_order": ["rate", "hours"],
                "transformations": [candidate("rate", ["treated", "employment"]), candidate("hours", ["treated", "workhours"])]},
                root)
        self.assertEqual([row["id"] for row in result["candidates"]], ["rate", "hours"])
        self.assertEqual(result["proposed_candidate"], "rate")
        self.assertEqual(result["proposed_operation"]["argv"], ["run-rate"])
        self.assertIsNone(result["next_operation"])
        self.assertTrue(result["adoption_required"])


class FitPeriodAndSample(unittest.TestCase):
    def data(self):
        rows = [{"unit": "a", "year": "2020", "x": "0"}, {"unit": "a", "year": "2021", "x": "1"}]
        return {"id": "d", "sha256": "0", "unit": "u", "population": "p", "period": {"start": 2020, "end": 2021},
                "grain": ["unit", "year"], "fields": ["unit", "year", "x"], "rows": rows, "missing_tokens": ["", "NA"]}

    def request(self, **extra):
        return {"unit": "u", "population": "p", "period": {"start": 2020, "end": 2020}, "year_field": "year", **extra}

    def test_numeric_sample_condition_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be strings"):
            design.fit(self.data(), self.request(sample={"year": [2020]}), {})

    def test_string_sample_condition_selects_the_row(self):
        result = design.fit(self.data(), self.request(sample={"year": ["2020"]}), {})
        self.assertEqual(result["rows"], 1)
        self.assertTrue(result["feasible"])

    def test_rows_outside_the_requested_period_are_excluded_from_every_check(self):
        result = design.fit(self.data(), self.request(variation={"x": 2}), {})
        self.assertEqual((result["rows"], result["input_rows"]), (1, 2))
        self.assertEqual(result["coverage"]["observed_years"], [2020])
        self.assertEqual(result["period_filter"], {"field": "year", "start": 2020, "end": 2020, "excluded_rows": 1})
        self.assertEqual(result["variation"]["x"]["distinct_values"], ["0"])
        self.assertIn("variation:x", result["reasons"])
        self.assertEqual(result["missing_counts"]["x"], 0)


class SelectKeepsAdoptedDecision(unittest.TestCase):
    def test_output_equal_to_decision_file_or_its_source_is_refused(self):
        script = ROOT / "skills/econ-design/scripts/research_design.py"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ref = lambda name: {"path": name, "sha256": hashlib.sha256((root / name).read_bytes()).hexdigest()}
            (root / "source.txt").write_text("source text")
            (root / "decision.json").write_text(json.dumps(
                {"formulation": {"status": "adopted"}, "sources": {"s": ref("source.txt")}}))
            request = GuideSelection("did_request").did_request()
            request["target"]["kind"] = "treatment_path_effect"
            request["options"]["estimator"] = "DCDH"
            request["research_decisions"] = {"formulation": ref("decision.json")}
            (root / "request.json").write_text(json.dumps(request))
            for target in ("decision.json", "source.txt"):
                before = {name: (root / name).read_bytes() for name in ("decision.json", "source.txt")}
                done = subprocess.run([sys.executable, "-I", str(script), "select", str(root / "request.json"),
                                       "--root", str(root), "--output", str(root / target)],
                                      capture_output=True, text=True, timeout=300)
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("Output must differ", done.stderr)
                self.assertEqual(before, {name: (root / name).read_bytes() for name in before})
            done = subprocess.run([sys.executable, "-I", str(script), "select", str(root / "request.json"),
                                   "--root", str(root), "--output", str(root / "out.json")],
                                  capture_output=True, text=True, timeout=300)
            self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
