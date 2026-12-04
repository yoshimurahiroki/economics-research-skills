"""A result frame keeps its data identity and numerical title together."""
import json
from pathlib import Path
import tempfile
import unittest

from test_writing_genres import story
import genre_structures as g
from research_artifacts import scalar_projection
from state import digest


class DeckResultSourcesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.write("one.json", {"estimate": -0.1234, "data_sha256": "a" * 64})
        self.write("two.json", {"estimate": 0.85, "data_sha256": "a" * 64})
        self.write("mixed.json", {"estimate": -0.1234, "first": {"data_sha256": "a" * 64},
                                  "second": {"data_sha256": "b" * 64}})

    def write(self, path, value):
        (self.root / path).write_text(json.dumps(value), encoding="utf-8")

    def deck(self, fmt, title, refs=(), exhibits=(), content="The estimate is reported below."):
        st = story()
        st["main_results"][0].update(primary_message=title, text=content,
                                     source_references=list(refs), exhibit_ids=list(exhibits))
        body = g.skeleton("seminar", "empirical", "en", st, fmt)
        # Insert native exhibit commands in the generated source.
        return body.replace(g.tex_text(content), content, 1) if fmt == "beamer" else body

    def lint(self, fmt, title, refs=(), exhibits=(), content="The estimate is reported below.", **kwargs):
        return g.inspect_structure(self.deck(fmt, title, refs, exhibits, content),
                                   root=self.root, **kwargs)

    def check_error(self, result, code, files, title):
        self.assertFalse(result["pass"])
        error = next(row for row in result["errors"] if row["code"] == code)
        self.assertEqual(error["frame"], 5)
        self.assertIn(title, error["title"])
        self.assertEqual(set(error["files"]), set(files))
        self.assertIn("split the slide", error["message"].lower())
        self.assertIn("title", error["message"])
        return error

    def gallery(self, second="one.json"):
        def item(key, path, name):
            return {"id": key, "result_ids": [key], "files": [name],
                    "metadata": {"producers": {key: {"references": {
                        "result": {"path": path, "sha256": digest(self.root / path)}}}}},
                    "rows": [], "columns": []}
        return {"figure": item("figure", "one.json", "chart.pdf"),
                "table": item("table", second, "table.tex")}

    def test_two_result_json_files_even_with_the_same_data_hash(self):
        for fmt in ("beamer", "quarto"):
            with self.subTest(fmt=fmt):
                result = self.lint(fmt, "The estimate is -0.12", [
                    {"path": "one.json"}, {"path": "two.json"}])
                self.check_error(result, "frame_multiple_results",
                                 ["one.json", "two.json"], "-0.12")

    def test_distinct_data_hashes_in_one_result(self):
        for fmt in ("beamer", "quarto"):
            with self.subTest(fmt=fmt):
                result = self.lint(fmt, "The estimate is -0.12", ["mixed.json"])
                error = self.check_error(result, "frame_multiple_results", ["mixed.json"], "-0.12")
                self.assertEqual(error["data_sha256"], ["a" * 64, "b" * 64])

    def test_numbers_match_only_this_frames_result(self):
        for fmt in ("beamer", "quarto"):
            with self.subTest(fmt=fmt):
                # 0.85 exists in a different result in the same project.
                report = self.lint(fmt, "The estimate is 0.85", ["one.json"])
                error = self.check_error(report, "frame_title_result_number", ["one.json"], "0.85")
                self.assertEqual(error["numbers"], ["0.85"])
                report = self.lint(fmt, "The estimate is 0.12", ["one.json"])
                self.check_error(report, "frame_title_result_number", ["one.json"], "0.12")
                report = self.lint(fmt, "The estimate is −0.12", ["one.json", "./one.json"])
                self.assertTrue(report["pass"], report["errors"])

    def test_gallery_exhibits_from_one_result_or_two_results(self):
        for fmt in ("beamer", "quarto"):
            with self.subTest(fmt=fmt):
                args = (fmt, "The estimate is -0.12", [], ["figure", "table"])
                report = self.lint(*args, gallery=self.gallery())
                self.assertTrue(report["pass"], report["errors"])
                report = self.lint(*args, gallery=self.gallery("two.json"))
                self.check_error(report, "frame_multiple_results", ["one.json", "two.json"], "-0.12")

    def test_literal_display_paths_follow_gallery_producers(self):
        for fmt, content in (("beamer", r"\includegraphics[width=5cm]{chart.pdf}" + "\n" + r"\input{table.tex}"),
                             ("quarto", "![](chart.pdf)\n\n{{< include table.tex >}}")):
            with self.subTest(fmt=fmt):
                report = self.lint(fmt, "The estimate is -0.12", content=content, gallery=self.gallery())
                self.assertTrue(report["pass"], report["errors"])
                report = self.lint(fmt, "The estimate is -0.12", content=content, gallery=self.gallery("two.json"))
                self.check_error(report, "frame_multiple_results",
                                 ["one.json", "two.json", "chart.pdf", "table.tex"], "-0.12")

    def test_literal_json_paths(self):
        for fmt, content in (("beamer", r"\input{one.json}" + "\n" + r"\input{two.json}"),
                             ("quarto", "[First](one.json) and [Second](two.json)")):
            with self.subTest(fmt=fmt):
                report = self.lint(fmt, "Results vary", content=content)
                self.check_error(report, "frame_multiple_results", ["one.json", "two.json"], "Results vary")

    def test_numeric_title_needs_saved_result(self):
        for fmt in ("beamer", "quarto"):
            with self.subTest(fmt=fmt):
                report = self.lint(fmt, "The estimate is 0.85")
                self.check_error(report, "frame_title_result_number", [], "0.85")
                report = self.lint(fmt, "The estimate is 0.85", draft=True)
                self.assertTrue(report["pass"], report["errors"])

    def test_replayed_scalar_trace_reuses_display_scale(self):
        for fmt in ("beamer", "quarto"):
            with self.subTest(fmt=fmt):
                self.write("projection.json", {
                    "schema": "ers-scalar-projection-v1",
                    "quantities": {"late": {"label": "Estimate", "unit": "rate",
                        "saved": {"path": "one.json", "keys": ["estimate"],
                                  "sha256": digest(self.root / "one.json")}}},
                    "bindings": {"effect": {"quantity": "late", "format": ".1f", "scale": "100"}}})
                body = self.deck(fmt, "The estimate is {{stat:effect}}", ["one.json"])
                projected, trace = scalar_projection(self.root, "projection.json", body)
                result = g.inspect_structure(projected, root=self.root, trace=trace)
                self.assertTrue(result["pass"], result["errors"])
                body = self.deck(fmt, "The estimate is {{stat:effect}}", ["two.json"])
                projected, trace = scalar_projection(self.root, "projection.json", body)
                result = g.inspect_structure(projected, root=self.root, trace=trace)
                self.check_error(result, "frame_multiple_results", ["one.json", "two.json"], "-12.3")

    def test_registry_statistics_follow_result_references(self):
        registry = {"schema": "research-artifact-registry-v1", "records": {
            key: {"references": {"result": {"path": key + ".json",
                    "sha256": digest(self.root / (key + ".json"))}}}
            for key in ("one", "two")}, "statistics": {
                "one.estimate": {"value": -0.1234}, "two.estimate": {"value": 0.85}}}
        self.write("registry.json", registry)
        ref = lambda key: {"path": "registry.json", "keys": ["statistics", key + ".estimate", "value"],
                           "sha256": digest(self.root / "registry.json")}
        report = self.lint("quarto", "The estimate is -0.12", [ref("one")])
        self.assertTrue(report["pass"], report["errors"])
        report = self.lint("quarto", "The estimate is -0.12", [ref("one"), ref("two")])
        self.check_error(report, "frame_multiple_results", ["one.json", "two.json"], "-0.12")

    def test_raw_data_paths_use_file_hashes(self):
        (self.root / "one.csv").write_text("x\n1\n")
        (self.root / "two.csv").write_text("x\n2\n")
        (self.root / "copy.csv").write_text("x\n1\n")
        report = self.lint("beamer", "Results vary", ["one.csv", "two.csv"])
        self.check_error(report, "frame_multiple_results", ["one.csv", "two.csv"], "Results vary")
        report = self.lint("beamer", "Results vary", ["one.csv", "copy.csv"])
        self.assertTrue(report["pass"], report["errors"])

    def test_distinct_results_on_separate_frames(self):
        for fmt in ("beamer", "quarto"):
            with self.subTest(fmt=fmt):
                st = story()
                st["main_results"][0].update(primary_message="The estimate is -0.12",
                                             source_references=["one.json"])
                st["main_results"].append({
                    "id": "other-result", "claim_id": "other-claim", "text": "The other estimate is 0.85.",
                    "primary_message": "The other estimate is 0.85", "quantity_ids": ["other"],
                    "exhibit_ids": [], "source_references": ["two.json"]})
                body = g.skeleton("seminar", "empirical", "en", st, fmt)
                report = g.inspect_structure(body, root=self.root)
                self.assertTrue(report["pass"], report["errors"])
                wrong = body.replace("The estimate is -0.12", "The estimate is 0.85", 1)
                report = g.inspect_structure(wrong, root=self.root)
                self.check_error(report, "frame_title_result_number", ["one.json"], "0.85")
