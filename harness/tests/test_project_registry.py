import contextlib
import io
import json
import sys
import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()
