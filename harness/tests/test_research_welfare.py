"""Discounted incidence and fiscal accounts on a three-year ledger."""
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "skills/econ-data/scripts/research_welfare.py"
sys.path.insert(0, str(ROOT / "harness"))
import project_registry as pr


class WelfareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        # WTP and fiscal cost include both sides of each tax or transfer.
        # Fiscal entries repeat resource outlays and transfer receipts/payments
        # for the budget account; social incidence counts each once.
        self.rows = [
            ("A", "household", 2020, "benefit", 0),
            ("A", "government", 2020, "resource_cost", 100),
            ("A", "government", 2020, "fiscal", 100),
            ("A", "household", 2021, "benefit", 22),
            ("A", "household", 2021, "transfer", -11),
            ("A", "government", 2021, "transfer", 11),
            ("A", "government", 2021, "fiscal", -11),
            ("A", "household", 2022, "benefit", 121),
            ("A", "household", 2022, "externality", 12.1),
            ("A", "government", 2022, "resource_cost", 0),
            ("B", "household", 2020, "benefit", 85),
            ("B", "government", 2020, "resource_cost", 50),
            ("B", "government", 2020, "fiscal", 50),
            ("B", "household", 2021, "benefit", 11),
            ("B", "household", 2021, "transfer", 11),
            ("B", "government", 2021, "transfer", -11),
            ("B", "government", 2021, "fiscal", 11),
            ("B", "household", 2022, "externality", -12.1),
            ("B", "government", 2022, "resource_cost", 0),
        ]
        self.spec = {
            "method": "cost_benefit",
            "data": "ledger.csv",
            "output": "result.json",
            "columns": {
                "alternative": "plan", "actor": "party", "period": "year",
                "category": "account", "value": "amount", "unit": "currency",
                "source": "reference",
            },
            "options": {
                "base_year": 2020, "price_base_year": 2020,
                "discount_rates": [{"rate": 0.1, "source": "Test appraisal", "page": 1}],
                "fiscal_actors": ["government"],
            },
        }

    def execute(self, *, success=True):
        with (self.root / "ledger.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(self.spec["columns"].values())
            writer.writerows((*row, "2020 USD", f"test entry {i}")
                             for i, row in enumerate(self.rows, 1))
        (self.root / "spec.json").write_text(json.dumps(self.spec), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(RUNNER), "run", "spec.json"],
                              cwd=self.root, capture_output=True, text=True)
        if success:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            return json.loads((self.root / "result.json").read_text(encoding="utf-8"))
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse((self.root / "result.json").exists())
        return proc.stdout + proc.stderr

    @staticmethod
    def alternatives(result, rate_index=0):
        return {a["alternative"]: a for a in result["results"][rate_index]["alternatives"]}

    def test_discounted_incidence_mvpf_and_ranks(self):
        plans = self.alternatives(self.execute())
        a, b = plans["A"], plans["B"]
        # At 10%, $11 in 2021 and $12.1 in 2022 each have PV $10.
        for key, expected in {
            "benefit": 120, "resource_cost": 100, "transfer": 0,
            "externality": 10, "fiscal": 90,
        }.items():
            self.assertAlmostEqual(a["category_pv"][key], expected)
        for key, expected in {
            "benefit": 95, "resource_cost": 50, "transfer": 0,
            "externality": -10, "fiscal": 60,
        }.items():
            self.assertAlmostEqual(b["category_pv"][key], expected)
        for plan, wtp, fiscal, net, rank in [(a, 120, 90, 30, 2), (b, 95, 60, 35, 1)]:
            self.assertAlmostEqual(plan["wtp"], wtp)
            self.assertAlmostEqual(plan["fiscal_net_cost"], fiscal)
            self.assertAlmostEqual(plan["net_benefit"], net)
            self.assertAlmostEqual(plan["mvpf"], wtp / fiscal)
            self.assertEqual(plan["rank"], rank)
            actors = {r["actor"]: r for r in plan["actors"]}
            self.assertAlmostEqual(actors["household"]["net_benefit"], wtp)
            self.assertAlmostEqual(actors["government"]["net_benefit"], -fiscal)
            self.assertAlmostEqual(actors["government"]["category_pv"]["fiscal"], fiscal)
        self.assertAlmostEqual({r["actor"]: r for r in a["actors"]}["household"]["category_pv"]["transfer"], -10)

    def test_distribution_weights_value_the_transfer_on_each_side(self):
        self.spec["options"]["distribution_weights"] = {
            "household": {"weight": 2, "source": "Test appraisal", "page": 2},
            "government": {"weight": 1, "source": "Test appraisal", "page": 2},
        }
        plans = self.alternatives(self.execute())
        self.assertAlmostEqual(plans["A"]["weighted_net_benefit"], 150)
        self.assertAlmostEqual(plans["B"]["weighted_net_benefit"], 130)
        self.assertEqual((plans["A"]["rank"], plans["B"]["rank"]), (1, 2))
        self.assertEqual((plans["A"]["unweighted_rank"], plans["B"]["unweighted_rank"]), (2, 1))

    def test_transfer_mismatch_names_period_and_rows(self):
        self.rows[5] = ("A", "government", 2021, "transfer", 10)
        error = self.execute(success=False)
        for token in ("transfer", "A", "2021", "6", "7"):
            self.assertIn(token, error)

    def test_discount_rate_requires_source(self):
        del self.spec["options"]["discount_rates"][0]["source"]
        error = self.execute(success=False)
        self.assertIn("discount", error)
        self.assertIn("source", error)

    def test_discount_rate_requires_page(self):
        del self.spec["options"]["discount_rates"][0]["page"]
        error = self.execute(success=False)
        self.assertIn("discount", error)
        self.assertIn("page", error)

    def test_discount_rate_is_required(self):
        del self.spec["options"]["discount_rates"]
        self.assertIn("discount", self.execute(success=False))

    def test_discount_scenarios_reverse_the_rank_and_report_bounds(self):
        self.spec["options"]["discount_rates"].append(
            {"rate": 0, "source": "Test appraisal", "page": 3})
        result = self.execute()
        rates = {r["rate"]: i for i, r in enumerate(result["results"])}
        self.assertEqual(set(rates), {0, 0.1})
        zero = self.alternatives(result, rates[0])
        self.assertAlmostEqual(zero["A"]["net_benefit"], 55.1)
        self.assertAlmostEqual(zero["B"]["net_benefit"], 33.9)
        self.assertEqual((zero["A"]["rank"], zero["B"]["rank"]), (1, 2))
        bounds = {r["alternative"]: r for r in result["rank_ranges"]}
        for plan, lo, hi in [("A", 30, 55.1), ("B", 33.9, 35)]:
            self.assertEqual((bounds[plan]["min_rank"], bounds[plan]["max_rank"]), (1, 2))
            self.assertAlmostEqual(bounds[plan]["min_net_benefit"], lo)
            self.assertAlmostEqual(bounds[plan]["max_net_benefit"], hi)

    def test_positive_wtp_and_nonpositive_fiscal_cost(self):
        self.rows[2] = ("A", "government", 2020, "fiscal", 10)
        self.rows[12] = ("B", "government", 2020, "fiscal", -20)
        plans = self.alternatives(self.execute())
        self.assertAlmostEqual(plans["A"]["fiscal_net_cost"], 0)
        self.assertAlmostEqual(plans["B"]["fiscal_net_cost"], -10)
        self.assertEqual(plans["A"]["mvpf"], "infinity")
        self.assertEqual(plans["B"]["mvpf"], "infinity")

    def test_result_provenance_and_analysis_contract(self):
        result = self.execute()
        self.assertEqual(result["method"], "cost_benefit")
        self.assertEqual(result["result_format_version"], 1)
        self.assertEqual(result["options"], self.spec["options"])
        for stem, path in [("data", self.root / "ledger.csv"),
                           ("spec", self.root / "spec.json"), ("producer", RUNNER)]:
            self.assertEqual(Path(result["provenance"][stem + "_path"]).resolve(), path.resolve())
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(result["provenance"][stem + "_sha256"], digest)
        analysis = {
            "id": "welfare", "role": "main", "status": "adopted", "claim_kind": "structural",
            "claim": "Rank alternatives by net benefit",
            "estimand": "Discounted net benefit", "population": "Both actors",
            "unit": "2020 USD", "weights": "none",
            "implementation": {"runner": "research_welfare.py", "method": "cost_benefit"},
            "basis": ["Hendren and Sprung-Keyser (2020), p. 1220"],
            "descriptives": ["ledger.csv"],
            "spec": "spec.json", "result": "result.json",
        }
        pr.save_contract(self.root, {"analyses": [analysis]})
        self.assertEqual(pr.contract_problems(self.root), [])
        # An edit to the adopted specification invalidates the saved result.
        self.spec["options"]["discount_rates"][0]["rate"] = 0.05
        (self.root / "spec.json").write_text(json.dumps(self.spec), encoding="utf-8")
        self.assertIn("another version", "\n".join(pr.contract_problems(self.root)))

    def test_row_lineage_recovers_each_net_benefit(self):
        result = self.execute()
        rows = result["results"][0]["ledger_rows"]
        self.assertEqual(len(rows), len(self.rows))
        self.assertCountEqual([r["row"] for r in rows], range(2, len(self.rows) + 2))
        for row in rows:
            original = self.rows[row["row"] - 2]
            self.assertEqual(tuple(row[key] for key in ("alternative", "actor", "period", "category", "value")), original)
            self.assertEqual(row["source"], f"test entry {row['row'] - 1}")
            self.assertAlmostEqual(row["present_value"], original[4] / 1.1 ** (original[2] - 2020))
        for a in self.alternatives(result).values():
            self.assertAlmostEqual(
                sum(r["net_benefit_contribution"] for r in rows if r["alternative"] == a["alternative"]),
                a["net_benefit"])


if __name__ == "__main__":
    unittest.main()
