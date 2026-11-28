"""Contracts for analysis instructions and their empirical research examples."""
import csv
import re
import statistics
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


    def test_exploration_record_inventory_and_stages(self):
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
