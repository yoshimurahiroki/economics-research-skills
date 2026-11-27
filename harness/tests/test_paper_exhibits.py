"""Paper exhibits from illustrative event-study results."""
import csv
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import matplotlib.pyplot as plt

TEMPLATES = Path(__file__).resolve().parents[2] / "skills/econ-writing/templates"
sys.path.insert(0, str(TEMPLATES))
import paper_figure
import paper_table


TABLE_COLUMNS = ["term", "model", "estimate", "se", "ci_low", "ci_high", "n", "baseline_mean"]
FIGURE_COLUMNS = ["scale", "x", "series", "estimate", "ci_low", "ci_high"]

# Fictional values with the display grain of a quarterly event study.
DID = [
    ["Post x Treated", "Level", "-0.640", "0.460", "-1.540", "0.260", "1200", "54.200"],
    ["Post x Treated", "Log", "-0.0126", "0.0104", "-0.0330", "0.0077", "1200", "3.990"],
    ["Post x Medicaid", "Log", "0.0101", "0.005", "-0.001", "0.021", "1200", "3.990"],
    ["Post x Medicaid", "Level", "0.31", "", "", "", "1200", "54.200"],
]
EVENT = [
    ["log", "0", "ATT", "-0.01", "-0.03", "0.01"],
    ["level", "0", "ATT", "-0.6", "-1.5", "0.3"],
    ["level", "-1", "ATT", "0", "", ""],
    ["log", "-1", "ATT", "0", "", ""],
    ["level", "1", "ATT", "0.2", "-0.1", "0.9"],
    ["log", "1", "ATT", "0.02", "0.01", "0.05"],
]
TRENDS = [
    ["level", "2021", "Treated", "53", "", ""],
    ["log", "2021", "Treated", "3.97", "", ""],
    ["level", "2021", "Comparison", "54", "", ""],
    ["log", "2021", "Comparison", "3.99", "", ""],
    ["level", "2023", "Treated", "51", "", ""],
    ["log", "2023", "Treated", "3.93", "", ""],
    ["level", "2023", "Comparison", "53", "", ""],
    ["log", "2023", "Comparison", "3.97", "", ""],
]


class PaperExhibitsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(plt.close, "all")
        self.root = Path(self.temp.name)

    def input_file(self, filename, columns, rows):
        path = self.root / filename
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream, delimiter="\t" if path.suffix == ".tsv" else ",")
            writer.writerow(columns)
            writer.writerows(rows)
        return path

    def table(self, rows=DID, filename="att.csv", **kwargs):
        source = self.input_file(filename, TABLE_COLUMNS, rows)
        paths = paper_table.render_table(source, self.root / "att", **kwargs)
        return tuple(path.read_text(encoding="utf-8") for path in paths)

    def figure(self, rows=EVENT, filename="event.csv", **kwargs):
        source = self.input_file(filename, FIGURE_COLUMNS, rows)
        return paper_figure.build_figure(source, **kwargs)

    def test_did_table_both_formats_share_values_and_order(self):
        markdown, latex = self.table(
            caption="Effects on opioid prescribing", digits=4,
            notes=["County-year observations; SEs clustered by state."],
            interval_label="95% CI",
        )
        for output in (markdown, latex):
            for value in ("-0.6400", "(0.4600)", "-1.5400", "0.2600",
                          "-0.0126", "(0.0104)", "-0.0330", "0.0077",
                          "0.0101", "0.3100", "54.2000", "3.9900"):
                self.assertIn(value, output)
            positions = [output.index(text) for text in
                         ("Post x Treated", "(0.4600)", "-1.5400",
                          "Post x Medicaid", "Observations", "Baseline mean",
                          "County-year observations; SEs clustered by state.")]
            self.assertEqual(positions, sorted(positions))
            self.assertLess(output.index("Level"), output.index("Log"))
            self.assertRegex(output, r"1,?200")
            self.assertIn("95", output)
        for rule in (r"\toprule", r"\midrule", r"\bottomrule"):
            self.assertIn(rule, latex)
        self.assertIn("|", markdown)
        self.assertNotIn("nan", markdown.lower())

    def test_descriptive_tsv_and_escaping(self):
        rows = [
            ["Mean MME & claims", "Treated | A", "53", "", "", "", "412", ""],
            ["Mean MME & claims", "Comparison", "54", "", "", "", "315", ""],
            ["SD", "Treated | A", "2.6", "", "", "", "412", ""],
        ]
        md, tex = self.table(rows, "means.tsv", digits=2,
                             notes=["Population: 100% of listed providers."])
        self.assertIn(r"Treated \| A", md)
        self.assertIn(r"Mean MME \& claims", tex)
        self.assertIn(r"100\%", tex)
        for output in (md, tex):
            self.assertIn("53.00", output)
            self.assertIn("54.00", output)
            self.assertIn("2.60", output)
            self.assertNotIn("Confidence interval", output)

    def test_table_invalid_inputs(self):
        cases = {
            "duplicate": DID + [DID[0]],
            "inconsistent count": [DID[0], ["Other", "Level", "1", "", "", "", "42", "54.2"]],
            "inconsistent mean": [DID[0], ["Other", "Level", "1", "", "", "", "1200", "21"]],
            "partial interval": [["ATT", "Level", "1", ".1", ".8", "", "1200", "54.2"]],
            "reversed interval": [["ATT", "Level", "1", ".1", "1.2", ".8", "1200", "54.2"]],
            "negative se": [["ATT", "Level", "1", "-.1", "", "", "1200", "54.2"]],
            "noninteger n": [["ATT", "Level", "1", "", "", "", "1.2", "54.2"]],
            "nonfinite": [["ATT", "Level", "nan", "", "", "", "1200", "54.2"]],
            "Japanese label": [["処方数", "Level", "1", "", "", "", "1200", "54.2"]],
        }
        for name, rows in cases.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.table(rows)

    def test_event_study_saved_endpoints_and_scales(self):
        fig = self.figure(xlabel="Quarters since ruling",
                          level_label="Prescriptions per 1,000 residents",
                          log_label="Log prescriptions", interval_label="95% simultaneous CI")
        self.assertEqual(len(fig.axes), 2)
        for ax, estimates, interval in zip(
            fig.axes, [[0, -0.6, 0.2], [0, -0.01, 0.02]], [(-1.5, 0.3), (-0.03, 0.01)]
        ):
            line = next(line for line in ax.lines if line.get_label() == "ATT")
            self.assertEqual(list(line.get_xdata()), [-1, 0, 1])
            self.assertEqual(list(line.get_ydata()), estimates)
            self.assertEqual(len(ax.collections), 1)
            segments = ax.collections[0].get_segments()
            self.assertEqual(len(segments), 2)
            self.assertEqual(list(segments[0][:, 1]), list(interval))
            self.assertEqual(ax.get_xlabel(), "Quarters since ruling")
            self.assertTrue(any(list(item.get_ydata()) == [0, 0] for item in ax.lines))
            self.assertTrue(any(list(item.get_xdata()) == [0, 0] for item in ax.lines))
        self.assertEqual(fig.axes[0].get_ylabel(), "Prescriptions per 1,000 residents")
        self.assertEqual(fig.axes[1].get_ylabel(), "Log prescriptions")
        labels = [text.get_text() for legend in fig.legends for text in legend.get_texts()]
        self.assertTrue(any("95% simultaneous CI" in label for label in labels))

    def test_group_trends_keep_distinct_black_print_styles(self):
        fig = self.figure(TRENDS, "trends.tsv", kind="group-trends")
        styles = []
        for ax in fig.axes:
            self.assertEqual(ax.get_xlabel(), "Year")
            self.assertEqual(len(ax.collections), 0)
            lines = {line.get_label(): line for line in ax.lines}
            self.assertEqual(set(lines), {"Treated", "Comparison"})
            pair = [(lines[name].get_color(), lines[name].get_linestyle(), lines[name].get_marker())
                    for name in ("Treated", "Comparison")]
            self.assertNotEqual(pair[0][1:], pair[1][1:])
            self.assertEqual(pair[0][0], pair[1][0])
            styles.append(pair)
        self.assertEqual(styles[0], styles[1])
        self.assertEqual(list(fig.axes[0].lines[0].get_ydata()), [53, 51])
        self.assertEqual(list(fig.axes[1].lines[0].get_ydata()), [3.97, 3.93])

    def test_figure_preserves_interval_outside_estimate(self):
        rows = [["level", "0", "ATT", "3", "1", "2"],
                ["log", "0", "ATT", "0.2", "0.3", "0.4"]]
        fig = self.figure(rows)
        self.assertEqual(list(fig.axes[0].collections[0].get_segments()[0][:, 1]), [1, 2])

    def test_saved_unestimated_period_creates_gap(self):
        rows = [row for row in EVENT if row[1] != "0"]
        rows.extend([["level", "0", "ATT", "", "", ""],
                     ["log", "0", "ATT", "", "", ""]])
        fig = self.figure(rows)
        for ax in fig.axes:
            line = next(line for line in ax.lines if line.get_label() == "ATT")
            self.assertTrue(math.isnan(line.get_ydata()[1]))
            self.assertEqual(len(ax.collections[0].get_segments()), 1)

    def test_figure_invalid_inputs(self):
        cases = {
            "duplicate": EVENT + [EVENT[0]],
            "missing log": [row for row in EVENT if row[0] == "level"],
            "invalid scale": EVENT + [["sqrt", "0", "ATT", "1", "", ""]],
            "partial interval": EVENT + [["level", "3", "ATT", "1", ".8", ""]],
            "precision without estimate": EVENT + [["level", "3", "ATT", "", ".8", "1.2"]],
            "reversed interval": EVENT + [["level", "3", "ATT", "1", "1.2", ".8"]],
            "nonfinite estimate": EVENT + [["level", "3", "ATT", "inf", "", ""]],
            "nonfinite time": EVENT + [["level", "nan", "ATT", "1", "", ""]],
            "Japanese label": EVENT + [["level", "3", "処方数", "1", "", ""]],
        }
        for name, rows in cases.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.figure(rows)

    def test_cli_outputs(self):
        source = self.input_file("att.tsv", TABLE_COLUMNS, DID)
        subprocess.run([sys.executable, str(TEMPLATES / "paper_table.py"), str(source),
                        "--output", str(self.root / "table"), "--note", "County-year data."],
                       check=True, capture_output=True)
        self.assertIn("County-year data.", (self.root / "table.md").read_text())
        self.assertTrue((self.root / "table.tex").is_file())
        source = self.input_file("event.csv", FIGURE_COLUMNS, EVENT)
        subprocess.run([sys.executable, str(TEMPLATES / "paper_figure.py"), str(source),
                        "--output", str(self.root / "figure"), "--kind", "event-study",
                        "--event-time", "1"], check=True, capture_output=True)
        self.assertEqual((self.root / "figure.pdf").read_bytes()[:4], b"%PDF")
        self.assertEqual((self.root / "figure.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
