"""Regression tests for the F5 genre-structure findings."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from harness import genre_structures as g
from harness.tests.test_writing_genres import story


class GenreStructuresFixesTests(unittest.TestCase):
    def extract(self, headings):
        return g.extract_template(
            [{"text": "\n".join("# " + h for h in headings), "source_ref": "example"}],
            template_id="paper-example", version="v1", genre="paper",
            research_type="empirical", headings=headings, authorized=True)

    def test_short_exemplar(self):
        result = self.extract({"Introduction": "introduction"})
        base = g.genre_entry("paper", "empirical")
        self.assertEqual(result["required_slots"], base["required_slots"])
        self.assertEqual(result["optional_slots"], [
            slot for slot in base["default_order"] if slot not in base["required_slots"]])
        self.assertEqual(result["default_order"], ["introduction"] + [
            slot for slot in base["default_order"] if slot != "introduction"])

    def test_complete_exemplar(self):
        base = g.genre_entry("paper", "empirical")
        headings = {slot.title(): slot for slot in base["default_order"]}
        result = self.extract(headings)
        self.assertEqual(result["default_order"], base["default_order"])
        self.assertEqual(result["required_slots"], base["required_slots"])
        self.assertEqual(result["optional_slots"], [
            slot for slot in base["default_order"] if slot not in base["required_slots"]])

    def test_research_memo_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "story.json"
            path.write_text(json.dumps(story()), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(Path(g.__file__)), "skeleton", "--genre", "memo",
                 "--research-type", "research", "--language", "en",
                 "--storyline", str(path), "--format", "markdown"],
                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, g.skeleton("memo", "research", "en", story(), "markdown"))

    def test_markdown_file_mentions(self):
        source = r"""
![Visible](figure.png)
<!-- ![Hidden](comment.png) -->
```markdown
![Example](example.png)
\includegraphics{example-tex.png}
```
~~~markdown
{{< include example.qmd >}}
~~~
{{< include real.qmd >}}
"""
        self.assertEqual(g.file_mentions(source, False), ["figure.png", "real.qmd"])

    def test_latex_file_mentions(self):
        source = r"""
\includegraphics{figure.png}
% \includegraphics{comment.png}
\input{table.tex}
"""
        self.assertEqual(g.file_mentions(source, True), ["figure.png", "table.tex"])
