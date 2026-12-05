import contextlib
import io
import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import project_registry as pr  # noqa: E402

SCRIPT = """import sys, pathlib
src, out, scale = sys.argv[1], sys.argv[2], float(sys.argv[3])
vals = [float(x) for x in pathlib.Path(src).read_text().split()]
pathlib.Path(out).write_text(str(sum(vals) * scale))
"""


def run(root, *argv):
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = pr.main(["--root", str(root), *argv])
    return rc, buf.getvalue(), err.getvalue()


class RegistryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "data").mkdir()
        (self.root / "data" / "x.txt").write_text("1 2 3")
        self.src = self.root / "scratch_total.py"
        self.src.write_text(SCRIPT)
        self.spec = {
            "id": "total", "kind": "describe", "description": "Scaled total of a column",
            "argv": [sys.executable, "{entry}", "{root}/data/x.txt", "{out:total}", "{param:scale}"],
            "params": {"scale": {"default": "1", "help": "multiplier"}},
            "inputs": ["data/x.txt"], "outputs": {"total": "out/total-{param:scale}.txt"},
        }

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, spec, *extra):
        path = self.root / "spec.json"
        path.write_text(json.dumps(spec))
        return run(self.root, "add", str(path), "--copy", str(self.src), *extra)

    def test_registered_method_is_listed_in_one_line_and_called_with_params(self):
        self.assertEqual(self.add(self.spec)[0], 0)
        self.assertTrue((self.root / "registry" / "code" / "total.py").is_file())
        rc, out, _ = run(self.root, "list")
        self.assertEqual(out.strip().split("\t")[:2], ["total", "describe"])
        rc, _, _ = run(self.root, "call", "total", "scale=2")
        self.assertEqual(rc, 0)
        self.assertEqual((self.root / "out" / "total-2.txt").read_text(), "12.0")
        runs = pr.load_tsv(self.root / "registry" / "runs.tsv")
        self.assertEqual((runs[0]["method"], runs[0]["rc"]), ("total", "0"))
        self.assertIn("total", json.loads(runs[0]["outputs"]))

    def test_estimate_without_package_and_reason_is_refused(self):
        spec = dict(self.spec, kind="estimate")
        rc, _, err = self.add(spec)
        self.assertEqual(rc, 2)
        self.assertIn("package", err)
        self.assertIn("reason", err)
        self.assertFalse((self.root / "registry" / "methods.json").exists())

    def test_changed_entry_is_reported_by_check(self):
        self.add(self.spec)
        self.assertEqual(run(self.root, "check")[0], 0)
        (self.root / "registry" / "code" / "total.py").write_text(SCRIPT + "# edit\n")
        rc, out, _ = run(self.root, "check")
        self.assertEqual(rc, 1)
        self.assertIn("entry changed", out)

    def test_undeclared_placeholder_and_unknown_param_are_refused(self):
        spec = dict(self.spec, argv=self.spec["argv"] + ["{param:missing}"])
        self.assertEqual(self.add(spec)[0], 2)
        self.add(self.spec)
        rc, _, err = run(self.root, "call", "total", "nope=1")
        self.assertEqual(rc, 2)
        self.assertIn("unknown params", err)

    def test_missing_declared_output_fails_the_call(self):
        spec = dict(self.spec, outputs={"total": "out/total-{param:scale}.txt", "extra": "out/extra.txt"})
        self.add(spec)
        self.assertEqual(run(self.root, "call", "total")[0], 1)

    def test_stage_prints_a_pipeline_stage_with_runner_placeholders(self):
        self.add(self.spec)
        rc, out, _ = run(self.root, "stage", "total", "scale=3")
        stage = json.loads(out)
        self.assertIn("registry/code/total.py", stage["inputs"])
        self.assertIn("{root}/registry/code/total.py", stage["argv"])
        self.assertIn("{out:total}", stage["argv"])
        self.assertEqual(stage["outputs"], {"total": "total-3.txt"})

    def test_data_and_variables_link_to_registered_producers(self):
        self.add(self.spec)
        reg = self.root / "registry"
        (reg / "data.tsv").write_text("\t".join(pr.DATA_COLUMNS) + "\n"
                                      "panel\tdata/x.txt\tunit-year\ttotal\t\tsynthetic panel\n")
        (reg / "variables.tsv").write_text("\t".join(pr.VARIABLE_COLUMNS) + "\n"
                                           "y\tpanel\tx.txt:col1\tall\tcount\t2020\tsum\tnone\ttotal\n"
                                           "z\tother\tx.txt:col2\tall\t\t2020\tsum\tnone\tghost\n")
        problems = pr.check(self.root)
        self.assertTrue(any("variable z: unit is empty" in p for p in problems))
        self.assertTrue(any("table other" in p for p in problems))
        self.assertTrue(any("producer ghost" in p for p in problems))
        self.assertFalse(any("variable y" in p for p in problems))

    def test_scan_groups_similar_copies_by_name(self):
        for i, extra in enumerate(["", "# a\n", "# b\n"]):
            d = self.root / f"S{i}"
            d.mkdir()
            (d / "prepare.py").write_text(SCRIPT + extra)
        (self.root / "S0" / "other.py").write_text("print(1)\n")
        for lib in ("Rlib/pkg", "S1/Rlib/pkg"):
            (self.root / lib).mkdir(parents=True)
            (self.root / lib / "utils.R").write_text("f <- 1\n")
        groups = pr.scan(self.root)
        self.assertEqual([(g["name"], g["copies"]) for g in groups], [("prepare.py", 3)])


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.guides = self.root / "guides.json"
        self.guides.write_text(json.dumps({"guides": []}))
        self.env = unittest.mock.patch.dict("os.environ", {"ERS_METHOD_GUIDES": str(self.guides)})
        self.env.start()
        self.addCleanup(self.env.stop)
        (self.root / "registry").mkdir()
        (self.root / "results").mkdir()
        (self.root / "results" / "describe.json").write_text("{}")
        self.spec = {"method": "staggered_did", "outcome": "y", "regressors": [],
                     "options": {"entity": "unit", "time": "year", "cohort": "g", "weightsname": "pop",
                                 "control_group": "nevertreated", "base_period": "universal", "anticipation": 0,
                                 "aggregation": {"type": "dynamic"}}}
        (self.root / "spec.json").write_text(json.dumps(self.spec))
        self.analysis = {
            "id": "M1", "role": "main", "status": "adopted", "claim": "effect of the reform on y",
            "claim_kind": "causal", "variation": "2004-2006 staggered adoption of the reform by unit; never-treated units stay",
            "estimand": "ATT(g,t) aggregated by event time", "population": "all units", "unit": "unit-year",
            "weights": "pop", "columns": {"outcome": "y", "entity": "unit", "time": "year", "weights": "pop"},
            "implementation": {"runner": "research_causal.py", "method": "staggered_did"},
            "basis": ["Callaway and Sant'Anna (2021) p. 205"], "descriptives": ["results/describe.json"],
            "spec": "spec.json", "result": "result.json",
            "design": {"control_group": "nevertreated", "base_period": "universal", "anticipation": 0,
                       "regressors": [], "aggregation": {"type": "dynamic"}}}
        self.result(self.spec_sha())

    def tearDown(self):
        self.tmp.cleanup()

    def spec_sha(self):
        return pr._sha(self.root / "spec.json")

    def result(self, sha, method="staggered_did", weights="pop"):
        (self.root / "result.json").write_text(json.dumps({
            "method": method, "provenance": {"spec_sha256": sha},
            "options": {"entity": "unit", "time": "year", "weightsname": weights}}))

    def write(self, *analyses, approved=None):
        contract = {"analyses": list(analyses)}
        if approved:
            contract["approved"] = approved
        pr.save_contract(self.root, contract)
        return pr.contract_problems(self.root)

    def test_main_analysis_names_its_claim_kind_and_causal_variation(self):
        bare = {k: v for k, v in self.analysis.items() if k not in ("claim_kind", "variation")}
        self.assertTrue(any("claim_kind is one of" in p for p in self.write(bare)))
        self.assertTrue(any("variation names the assignment rule" in p
                            for p in self.write({**bare, "claim_kind": "causal"})))
        self.assertEqual(self.write({**bare, "claim_kind": "descriptive"}), [])

    def test_matching_contract_passes_and_is_approved(self):
        self.assertEqual(self.write(self.analysis), [])
        rc, out, _ = run(self.root, "approve", "--note", "lineup as discussed")
        self.assertEqual(rc, 0)
        self.assertEqual(pr.load_contract(self.root)["approved"]["ids"], ["M1"])
        self.assertIn("approved", run(self.root, "analyses")[1])

    def test_substitute_estimator_and_changed_weights_are_named(self):
        self.result(self.spec_sha(), method="twfe", weights=None)
        problems = "\n".join(self.write(self.analysis))
        self.assertIn("result was produced by twfe", problems)
        self.assertIn("weights none differ", problems)

    def test_weights_bound_through_runner_columns_count(self):
        (self.root / "result.json").write_text(json.dumps({
            "method": "staggered_did", "provenance": {"spec_sha256": self.spec_sha()},
            "options": {"entity": "unit", "time": "year", "columns": {"weights": "pop"}}}))
        self.assertNotIn("weights", "\n".join(self.write(self.analysis)))

    def test_result_from_another_spec_version_is_named(self):
        self.result("0" * 64)
        self.assertIn("another version", "\n".join(self.write(self.analysis)))

    def test_estimate_without_descriptives_or_basis_is_named(self):
        bare = dict(self.analysis, descriptives=[], basis=[])
        problems = "\n".join(self.write(bare))
        self.assertIn("describe before estimating", problems)
        self.assertIn("basis lists", problems)

    def test_approved_analysis_cannot_vanish_or_be_dropped_by_the_agent(self):
        approved = {"version": 1, "ids": ["M1", "R1"]}
        problems = "\n".join(self.write(self.analysis, approved=approved))
        self.assertIn("analysis R1: in the user-approved lineup v1 but removed", problems)
        dropped = dict(self.analysis, id="R1", role="robustness", status="dropped", reason="slow")
        problems = "\n".join(self.write(self.analysis, dropped, approved=approved))
        self.assertIn("dropped_by must be user", problems)
        dropped["dropped_by"] = "user"
        self.assertEqual(self.write(self.analysis, dropped, approved=approved), [])

    def test_did_design_is_fixed_and_matched_to_the_spec(self):
        problems = "\n".join(self.write(dict(self.analysis, design={"control_group": "notyettreated"})))
        self.assertIn("design control_group is 'nevertreated' in the spec", problems)
        self.assertIn("design fixes base_period, anticipation, regressors, aggregation", problems)

    def test_fixed_title_is_kept_in_the_manuscript_and_after_approval(self):
        (self.root / "paper.tex").write_text("\\title{Prices and Choices}")
        contract = {"analyses": [self.analysis], "fixed": {"title": "Prices and Choices", "question": "q",
                                                          "manuscripts": ["paper.tex"]}}
        pr.save_contract(self.root, contract)
        self.assertEqual(run(self.root, "approve", "--note", "title as given")[0], 0)
        self.assertEqual(pr.contract_problems(self.root), [])
        contract = pr.load_contract(self.root)
        contract["fixed"]["title"] = "Prices and Other Choices"
        pr.save_contract(self.root, contract)
        problems = "\n".join(pr.contract_problems(self.root))
        self.assertIn("lacks the user's title", problems)
        self.assertIn("changed after the user's approval", problems)

    def test_method_guide_steps_are_recorded_for_the_analysis_method(self):
        self.guides.write_text(json.dumps({"guides": [
            {"id": "guide-did", "family": "did", "citation": {"authors": "A", "year": 2026},
             "steps": [{"id": "S1", "decision": "Comparison group", "criterion": "c", "page": "p. 1"},
                       {"id": "S2", "decision": "Optional", "page": "p. 2", "required": False},
                       {"id": "S3", "decision": "Estimator", "page": "p. 5"},
                       {"id": "S4", "decision": "Read before choosing", "page": "p. 6"}],
             "diagnostics": [{"id": "D1", "what": "Pre-period estimates", "criterion": "c", "page": "p. 3"}],
             "inference": [], "ers": {"triggers": ["staggered_did"], "runner_methods": ["staggered_did", "ols_r"],
                                      "option_keys": {"S1": "options.control_group", "S2": "options.xformla",
                                                      "S3": "options.est_method", "S4": "options.sunab"}}},
            {"id": "guide-cluster", "family": "cluster_inference", "steps": [{"id": "S1", "decision": "Level", "page": "p. 4"}],
             "ers": {"option_keys": {"S1": "options.clustervars"}}}]}))
        problems = "\n".join(self.write(self.analysis))
        self.assertIn("set options.est_method in the spec", problems)
        self.assertIn("guide-did S3 (p. 5)", problems)
        self.assertNotIn("guide-did S1", problems)  # the spec sets control_group
        self.assertNotIn("S2", problems)
        self.assertNotIn("S4", problems)
        self.assertNotIn("D1", problems)
        self.assertNotIn("guide-cluster", problems)
        steps = {"guide-did": {"S3": {"decision": "runner default dr"}}}
        self.assertEqual(self.write(dict(self.analysis, guide_steps=steps)), [])
        missing = {"guide-did": {"S3": {"decision": "dr"}, "D1": {"decision": "saved", "evidence": "results/none.json"}}}
        self.assertIn("guide-did D1: evidence results/none.json is missing", "\n".join(self.write(dict(self.analysis, guide_steps=missing))))
        clustered = dict(self.analysis, guide_steps=steps, columns=dict(self.analysis["columns"], cluster="state"))
        self.assertIn("guide-cluster S1 (p. 4)", "\n".join(self.write(clustered)))
        other = dict(self.analysis, id="S1", role="support", implementation={"runner": "r", "method": "ols_r"})
        self.assertIn("analysis S1: name in guides", "\n".join(self.write(dict(self.analysis, guide_steps=steps), other)))
        uncovered = dict(other, implementation={"runner": "r", "method": "cost_benefit"})
        self.assertNotIn("analysis S1: name in guides", "\n".join(self.write(dict(self.analysis, guide_steps=steps), uncovered)))
        rc, out, _ = run(self.root, "guide", "staggered_did")
        self.assertEqual(rc, 0)
        self.assertIn("S1\tComparison group", out)

    def test_robustness_waits_for_the_main_specification(self):
        main = dict(self.analysis, status="planned")
        rob = dict(self.analysis, id="R1", role="robustness")
        self.assertIn("settle the main specification first", "\n".join(self.write(main, rob)))

    def test_approve_refuses_a_broken_contract(self):
        self.write(dict(self.analysis, weights=""))
        rc, _, err = run(self.root, "approve", "--note", "x")
        self.assertEqual(rc, 2)
        self.assertIn("fix the contract", err)


if __name__ == "__main__":
    unittest.main()
