"""Contracts for analysis instructions and their empirical research examples."""
import csv
import re
import statistics
import json
import tempfile
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness"))
import research_task


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def section(body, heading):
    """Extract a Markdown heading with its descendants."""
    lines = body.splitlines()
    start = next(i for i, line in enumerate(lines) if line == heading)
    level = len(heading.split()[0])
    end = next(
        (i for i in range(start + 1, len(lines))
         if re.match(r"^#{1,%d} " % level, lines[i])),
        len(lines),
    )
    return "\n".join(lines[start + 1:end])


def first_table(body):
    lines = [line for line in body.splitlines() if line.startswith("|")]
    headers = research_task.board_cells(lines[0])
    return headers, research_task.markdown_table(lines, headers, "analysis")


WORKFLOW = "skills/econ-data/references/workflow.md"
EMPIRICAL = "skills/econ-data/references/empirical.md"
DATA_EXPLORATION = "skills/econ-data/references/exploration.md"
PROJECT_EXPLORATION = "skills/project-work/references/exploration.md"
RECORD = "skills/project-work/templates/exploration-record.md"
EXHIBITS = "skills/project-work/templates/storyline-exhibits.md"
PAPER = "skills/econ-writing/references/paper-workflow.md"


class AnalysisSequence(unittest.TestCase):
    def test_six_stages_and_worksheet_entry(self):
        workflow = read(WORKFLOW)
        headings = re.findall(r"^### A([1-6])\. (.+)$", workflow, re.M)
        self.assertEqual(headings, [
            ("1", "Issues, hypotheses and storyline"),
            ("2", "Systematic descriptive comparisons"),
            ("3", "Reconsider issues, hypotheses and storyline"),
            ("4", "Specify analyses for the storyline"),
            ("5", "Run candidates and place exhibits"),
            ("6", "Inference and minimum robustness"),
        ])
        economist = section(read("runtime/ECONOMIST.md"), "## Data analysis sequence")
        stages = re.findall(r"^([1-6])\. (.+)$", economist, re.M)
        self.assertEqual([n for n, _ in stages], list("123456"))
        for (_, wording), required in zip(stages, (
            ("issues", "hypotheses", "storyline"),
            ("systematic conditional descriptive statistics", "update"),
            ("reconsider", "storyline"),
            ("before running candidates", "claim-to-exhibit"),
            ("record every run", "place the main-text exhibits"),
            ("inference", "minimum robustness", "sensitivity", "placebo"),
        )):
            for term in required:
                self.assertIn(term, wording.lower())
        self.assertIn("routine request", economist)
        self.assertIn("workflow.md#six-stages-of-data-analysis", economist)

    def test_empirical_methods_defer_inference(self):
        empirical = read(EMPIRICAL)
        order = re.findall(r"^## Step (E\d+b?)\.", empirical, re.M)
        self.assertEqual(order, ["E1", "E2", "E3", "E4", "E5", "E6b", "E6", "E7"])
        specification = section(empirical, "## Step E4. Design and method: decision rules")
        selection = section(empirical, "## Step E5. Specification ladder")
        revision = section(empirical, "## Step E6b. Specification changes after the first result")
        final = section(empirical, "## Step E6. Diagnostics")
        self.assertIn("before running candidates", specification)
        self.assertIn("choose inference for the adopted results in E6", specification)
        self.assertIn("single saved result file", selection)
        self.assertIn("failed runs", selection)
        self.assertIn("storyline-change condition", revision)
        self.assertIn("main-text exhibit placement", final)
        for method in ("Choose clustering", "wild_cluster_bootstrap", "romano_wolf",
                       "shift_share_inference", "minimum robustness checks", "placebo comparisons",
                       "Evaluate sensitivity"):
            self.assertIn(method, final)
            self.assertNotIn(method, specification + selection + revision)
        search = section(read(WORKFLOW), "## X7. Specification search")
        self.assertIn("Select inference and diagnostic branches in A6", search)
        self.assertNotIn("evaluator, inference", search)

    def test_design_information_and_estimation_precede_selected_inference(self):
        workflow = read(WORKFLOW)
        a2 = section(workflow, "### A2. Systematic descriptive comparisons")
        a4 = section(workflow, "### A4. Specify analyses for the storyline")
        a5 = section(workflow, "### A5. Run candidates and place exhibits")
        a6 = section(workflow, "### A6. Inference and minimum robustness")
        for term in ("assignment histories", "missing observations", "comparison support",
                     "observed first stage"):
            self.assertIn(term, a2)
        self.assertIn("formal tests of identifying restrictions belong to A6", a2)
        for term in ("sampling, assignment and shock dependence structure",
                     "training, validation or cross-fitting design",
                     "substantive adoption criteria"):
            self.assertIn(term, a4)
        for term in ("retain failures", "covariance or intervals returned by the estimator",
                     "held-out prediction error"):
            self.assertIn(term, a5)
        for term in ("estimands, estimation samples and dependence structure",
                     "minimum robustness checks", "question, comparison, result and implication",
                     "reference distribution", "A3–A5", "complete A6 for the revised analyses"):
            self.assertIn(term, a6)
        self.assertNotIn("held-out prediction error", a6)
        economist = section(read("runtime/ECONOMIST.md"), "## Data analysis sequence")
        self.assertIn("retain prior results and decisions", economist)

    def test_prescribing_panel_records_treatment_history_and_support(self):
        # Synthetic county prescribing rates; missing cells differ from a zero
        # treatment. A fixed dose is a unit attribute; switching and changing
        # dose require a path-based comparison.
        panel = {
            "control": (0, 0, 0),
            "absorbing": (0, 1, 1),
            "fixed-dose": (0, 2, 2),
            "switching": (0, 2, 1),
            "missing": (0, None, 0),
        }
        outcome = {
            "control": (10, 9, 8), "absorbing": (10, 9, 6),
            "fixed-dose": (10, 9, 5), "switching": (10, 7, 8),
            "missing": (10, None, 8),
        }
        counts = [(sum(path[t] == 0 for path in panel.values()),
                   sum(path[t] is not None and path[t] > 0 for path in panel.values()),
                   sum(path[t] is None for path in panel.values())) for t in range(3)]
        self.assertEqual(counts, [(5, 0, 0), (1, 3, 1), (2, 3, 0)])
        self.assertEqual([statistics.mean(row[t] for row in outcome.values() if row[t] is not None)
                          for t in range(3)], [10, 8.5, 7])
        self.assertEqual(len({v for v in panel["fixed-dose"] if v}), 1)
        self.assertEqual(len({v for v in panel["switching"] if v}), 2)
        # A6: a selected held-out comparison uses untreated cells; A5
        # estimator training and its validation criterion have different roles.
        untreated = {(unit, t) for unit, path in panel.items()
                     for t, dose in enumerate(path) if dose == 0}
        held_out = {("absorbing", 0), ("fixed-dose", 0)}
        training = untreated - held_out
        self.assertTrue(held_out <= untreated)
        self.assertTrue(training.isdisjoint(held_out))
        self.assertNotIn(("missing", 1), training)
        self.assertTrue(all(panel[unit][t] == 0 for unit, t in training))
        ci = [(-.1, .2), (-.3, .1)]
        self.assertAlmostEqual(max(abs(bound) for interval in ci for bound in interval), .3)
        self.assertFalse(all(-.25 < lo and hi < .25 for lo, hi in ci))

        empirical = read(EMPIRICAL)
        e2 = section(empirical, "## Step E2. Data audit")
        e3 = section(empirical, "## Step E3. Raw facts")
        self.assertIn("unit-by-period treatment and missing cells", e2)
        self.assertIn("threshold assignment and actual receipt separately", e2)
        self.assertIn("formal assignment, balance, density and instrument-strength tests belong to E6", e3)
        e4 = section(empirical, "## Step E4. Design and method: decision rules")
        _, routes = first_table(e4)
        by_design = {r["Design"]: r["Estimator references"] for r in routes}
        self.assertIn("contdid", by_design["fixed-dose continuous DiD"])
        self.assertIn("DIDmultiplegtDYN", by_design["treatment paths"])
        self.assertNotIn("contdid", by_design["treatment paths"])
        self.assertIn("FEct", by_design["panel counterfactual imputation"])
        local = next(r for r in routes if r["Design"] == "local-randomization RD")
        self.assertIn("finite window", local["Variation"])
        self.assertIn("supported random assignment mechanism", local["Variation"])
        self.assertIn("rdd_localrand", local["Estimator references"])
        e5 = section(empirical, "## Step E5. Specification ladder")
        e6 = section(empirical, "## Step E6. Diagnostics")
        self.assertIn("held-out untreated cells belongs to estimation in E5", e5)
        self.assertIn("leave-one-relative-period-out", e6)
        self.assertIn("carryover", e6)
        self.assertIn("A3–A5", e6)
        self.assertIn("Fuzzy placebo comparisons group by threshold assignment", e6)
        # Under the two-comparison-group bounding assumption, the untreated
        # trend of treated counties lies between 1 and 3.
        treated_change, comparison_changes = 5, (1, 3)
        self.assertEqual((treated_change - max(comparison_changes),
                          treated_change - min(comparison_changes)), (2, 4))
        self.assertIn("ATT set", e6)

    def test_iv_assignment_and_shock_dependence_contract(self):
        empirical = read(EMPIRICAL)
        e2 = section(empirical, "## Step E2. Data audit")
        e3 = section(empirical, "## Step E3. Raw facts")
        e4 = section(empirical, "## Step E4. Design and method: decision rules")
        e5 = section(empirical, "## Step E5. Specification ladder")
        e6 = section(empirical, "## Step E6. Diagnostics")
        self.assertIn("outcome missingness and the first-stage sample", e2)
        self.assertIn("exposure-weighted distribution of shifts", e3)
        self.assertIn("first-stage differences", e3)
        _, routes = first_table(e4)
        for variation, expected in (
            ("One excluded IV for one endogenous coefficient", "2SLS"),
            ("Overidentified linear IV", "LIML"),
            ("Conditional binary IV and treatment", "standardized Wald ratio"),
            ("Externally assigned decision-maker propensity", "UJIVE"),
            ("Exposure built from shares and shocks as excluded IV", "2SLS"),
            ("Exposure built from shares and shocks as the treatment", "OLS"),
        ):
            with self.subTest(variation=variation):
                row = next(r for r in routes if r["Variation"] == variation)
                self.assertIn(expected, row["Estimator references"])
        self.assertIn("leave out the independent assignment group", e4)
        self.assertIn("common estimation sample", e5)
        self.assertIn("regardless of the observed F or conventional Wald p value", e6)
        self.assertIn("independent shifts", e6)
        self.assertIn("group or time-series level", e6)
        self.assertIn("same UJIVE specification", e6)

        # Two patients in one assignment group share their prescriber's
        # assignment. Changes within that group leave its leave-group-out
        # receipt propensity unchanged; individual leave-out would not.
        receipt = {"group-a": [1, 1], "group-b": [0, 1], "group-c": [0, 0]}
        def other_groups_rate(group):
            return statistics.mean(value for g, values in receipt.items()
                                   if g != group for value in values)
        self.assertEqual(other_groups_rate("group-a"), .25)
        individual_leave_out = statistics.mean([receipt["group-a"][1]]
                                                + receipt["group-b"] + receipt["group-c"])
        receipt["group-a"][1] = 0
        self.assertEqual(other_groups_rate("group-a"), .25)
        self.assertNotEqual(individual_leave_out,
                            statistics.mean([receipt["group-a"][1]]
                                            + receipt["group-b"] + receipt["group-c"]))
        # Four shifts can represent four independent shocks or two shared
        # sector shocks. Their exposure vectors are unchanged; the independent
        # information for the A6 inference differs.
        exposures = (.4, .3, .2, .1)
        self.assertAlmostEqual(sum(exposures), 1)
        self.assertEqual(len(set(range(len(exposures)))), 4)
        self.assertEqual(len(set(("sector-1", "sector-1", "sector-2", "sector-2"))), 2)

    def test_cluster_selection_follows_adopted_claim_and_dependence(self):
        empirical = read(EMPIRICAL)
        e4 = section(empirical, "## Step E4. Design and method: decision rules")
        e6 = section(empirical, "## Step E6. Diagnostics")
        self.assertIn("Record the assignment, sampling and common-shock structure", e4)
        for term in ("CV3 with t(G−1)", "null-restricted wild cluster bootstrap",
                     "CR2 with coefficient-specific Satterthwaite df",
                     "Conley–Taber", "actual strata, counts and probabilities",
                     "cluster estimates", "rank of their covariance"):
            self.assertIn(term, e6)
            self.assertNotIn(term, e4)

        analysis = read("skills/econ-data/references/empirical-analysis.md")
        example = section(analysis, "## BK-24, OT-23, OT-26 Inference units and intervals")
        # Distinct dependence structures for repeated district observations.
        for term in ("district-by-month cells", "Crossed district and month clustering",
                     "G/(G−1)", "t(G−1)", "negative eigenvalues", "G*_j(0)",
                     "rank h", "bootstrap cluster ID"):
            self.assertIn(term, example)

    def test_exploration_and_available_literature(self):
        project = section(read(PROJECT_EXPLORATION),
                          "### Available literature and closest precedent")
        self.assertIn("all papers", project)
        self.assertIn("one row", project)
        self.assertIn("one precedent closest in research design", project)
        self.assertIn("page locators", project)
        self.assertIn("before choosing the paper's storyline", project)
        data = read(DATA_EXPLORATION)
        self.assertIn("comparison plan by issue and hypothesis before calculating", data)
        self.assertIn("reconsider the issue tree, competing hypotheses and storyline", data)
        self.assertIn("before their execution in A5", data)
        self.assertIn("in A6 after the main analyses and exhibits have been adopted", data)
        record = read(RECORD)
        inventory = section(record, "## 手元の文献と最も近い設計")
        self.assertIn("一覧2/2件", inventory)
        self.assertIn("L1 | v1 pp. 4–6", inventory)
        _, milestones = first_table(section(record, "## データ分析の6段の記録")
                                    .split("### 条件を付けた記述統計", 1)[0])
        self.assertEqual([row["段"] for row in milestones], [f"A{i}" for i in range(1, 7)])

    def test_exhibit_adoption_contract(self):
        template = read(EXHIBITS)
        headings, rows = first_table(section(template, "## Storyline and exhibit plan (A4)"))
        self.assertEqual(headings, [
            "Claim", "Exhibit", "Question", "Primary specification", "Data",
            "Placement reason", "Condition for changing the storyline",
        ])
        self.assertTrue(all(rows[0].values()))
        headings, runs = first_table(section(template, "## Analysis runs and adoption (A5)"))
        self.assertEqual(headings, ["Run ID", "Exhibit", "Candidate specification and comparison",
                                    "Data", "Saved result or failure", "Adoption decision and reason",
                                    "Placement"])
        self.assertEqual({r["Exhibit"] for r in runs}, {"Figure 1"})
        self.assertEqual(len({r["Run ID"] for r in runs}), len(runs))
        self.assertEqual([r["Saved result or failure"] for r in runs
                          if r["Adoption decision and reason"].startswith("Adopt:")],
                         ["`employment-change-v1` (saved two-state summary)"])
        self.assertTrue(any(r["Placement"] == "Work record" for r in runs))
        self.assertIn("Add one row for every analysis run", template)
        self.assertIn("one saved result file", template)

    def test_paper_places_exhibits_before_robustness_and_selects_appendix(self):
        paper = read(PAPER)
        plan = section(paper, "## W2. Section plan")
        self.assertIn("closest design precedent", plan)
        self.assertLess(plan.index("place the main-text exhibits"),
                        plan.index("select inference and the minimum robustness"))
        appendix = next(line for line in paper.splitlines() if line.startswith("**Appendix.**"))
        self.assertIn("claim it supports", appendix)
        self.assertIn("placement reason", appendix)
        self.assertIn("after the main-text storyline and exhibits are settled", appendix)
        self.assertIn("Present result tables and figures in English in the paper's format",
                      section(paper, "## W4. Exhibits"))

    def test_new_instruction_links(self):
        for file in (WORKFLOW, EMPIRICAL, DATA_EXPLORATION, PROJECT_EXPLORATION,
                     RECORD, EXHIBITS, PAPER, "runtime/ECONOMIST.md"):
            text = read(file)
            for link in re.findall(r"\]\(([^)]+)\)", text):
                target, _, anchor = link.partition("#")
                if ("storyline-exhibits.md" not in target
                        and anchor not in ("six-stages-of-data-analysis",
                                           "available-literature-and-closest-precedent")):
                    continue
                with self.subTest(source=file, link=link):
                    linked = ROOT / Path(file).parent / target
                    self.assertTrue(linked.is_file(), link)
                    if anchor:
                        headings = re.findall(r"^#+ (.+)$", linked.read_text(), re.M)
                        slugs = [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings]
                        self.assertIn(anchor, slugs)

    def test_prescribing_study_conditional_comparisons_and_did_candidates(self):
        # Synthetic prescribing rates per 100 people, inspired by the
        # Distinct county and individual samples.
        # The full-population contrast and selected-provider contrast
        # answer different questions and must retain separate result IDs.
        panel = [
            ("treated", "continuing", (12, 10, 9)),
            ("treated", "other", (10, 8, 1)),
            ("comparison", "continuing", (12, 10, 6)),
            ("comparison", "other", (10, 8, 7)),
        ]

        def path(group, provider_type=None):
            series = [values for g, t, values in panel
                      if g == group and (provider_type is None or t == provider_type)]
            return tuple(statistics.mean(time) for time in zip(*series))

        def did(treated, control):
            return (treated[2] - treated[1]) - (control[2] - control[1])

        treated, control = path("treated"), path("comparison")
        self.assertEqual(treated, (11, 9, 5))
        self.assertEqual(control, (11, 9, 6.5))
        self.assertEqual(did(treated, control), -1.5)
        self.assertEqual(did(path("treated", "continuing"),
                             path("comparison", "continuing")), 3)
        self.assertEqual(did(path("treated", "other"), path("comparison", "other")), -6)
        # A2 describes both patterns; A3 revises the positive population
        # claim. A4 fixes the full-population estimand and comparison.
        a3 = section(read(WORKFLOW), "### A3. Reconsider issues, hypotheses and storyline")
        self.assertIn("full set of descriptive comparisons", a3)
        a4 = section(read(WORKFLOW), "### A4. Specify analyses for the storyline")
        self.assertIn("primary specification", a4)
        self.assertIn("condition for changing the storyline", a4)
        a5 = section(read(WORKFLOW), "### A5. Run candidates and place exhibits")
        self.assertIn("condition for changing the storyline", a5)
        self.assertIn("one saved result file per exhibit", a5)
        # A5 records both candidate results; the adopted figure's source
        # represents the specified full population with a negative DiD.
        with tempfile.TemporaryDirectory() as directory:
            records = []
            for name, kind in (("full", None), ("continuing", "continuing")):
                result = Path(directory) / f"{name}.json"
                t, c = path("treated", kind), path("comparison", kind)
                result.write_text(json.dumps({"treated": t, "comparison": c,
                                              "did": did(t, c)}), encoding="utf-8")
                records.append((name, result))
            self.assertEqual(len(records), 2)
            source = records[0][1]
            self.assertEqual(json.loads(source.read_text())["did"], -1.5)
            self.assertEqual(json.loads(records[1][1].read_text())["did"], 3)
        # A6 chooses inference after the figure's comparison is set.
        a6 = section(read(WORKFLOW), "### A6. Inference and minimum robustness")
        self.assertIn("main-text exhibit placements settled", a6)
        self.assertIn("minimum robustness checks", a6)

    def test_existing_exploration_contract_and_descriptive_example(self):
        tree, scores, rounds, updates = research_task.validate_exploration(read(RECORD))
        self.assertEqual(len(tree), len(scores))
        # Preserve the legacy fixture's round structure and criteria for widening.
        self.assertEqual([r["木への影響件数"] for r in rounds], ["2", "0", "0", "5"])
        self.assertEqual(sum(r["影響"] == "追加" for r in updates), 2)
        with (ROOT / "skills/econ-writing/references/models/research-publication/employment-v1.csv").open() as f:
            stores = list(csv.DictReader(f))
        def changes(state, condition=lambda row: True):
            return [int(r["after"]) - int(r["before"]) for r in stores
                    if r["state"] == state and condition(r)]
        nj, pa = changes("NJ"), changes("PA")
        self.assertEqual(statistics.mean(nj) - statistics.mean(pa), 2)
        self.assertEqual((min(nj) / 4, max(nj) / 4), (0.25, 0.75))
        self.assertEqual((min(pa) / 4, max(pa) / 4), (-0.25, 0.25))
        for cutoff, diff in ((lambda r: int(r["before"]) < 20, 1),
                             (lambda r: int(r["before"]) >= 20, 7 / 3)):
            self.assertAlmostEqual(statistics.mean(changes("NJ", cutoff)) -
                                   statistics.mean(changes("PA", cutoff)), diff)
        self.assertEqual((statistics.median(nj), statistics.median(pa)), (2, 0))
        self.assertIn("＋7/3 FTE/店舗", rounds[1]["観察"])
        self.assertIn("中央値", rounds[2]["観察"])
        self.assertIn("A6", rounds[2]["次の一手"])


if __name__ == "__main__":
    unittest.main()
