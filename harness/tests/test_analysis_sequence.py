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
