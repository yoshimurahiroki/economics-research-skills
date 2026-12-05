"""P03/P07: preserve claim identities while composing units of argument."""
from copy import deepcopy
from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import claim_record as c
import genre_structures as g


def result(text, quantity_ids=(), **extra):
    return dict(text=text, quantity_ids=list(quantity_ids), exhibit_ids=[], **extra)


def storyline():
    return dict(
        schema="ers-storyline-v1",
        title="Training subsidies and earnings",
        research_question="Does a training subsidy raise earnings?",
        answer=result("Training raised monthly earnings by 20 dollars.", ["effect"]),
        main_results=[result("Monthly earnings rose by 20 dollars in the treatment group.",
                             ["effect"], id="main", claim_id="main-claim",
                             source_references=["saved-table-1"])],
        motivation="Training can increase labor productivity.",
        mechanism="A subsidy reduces the private cost of training.",
        contribution="Estimate the returns to publicly funded training.",
        economic_consequence="The program raises worker income.",
        identification="A lottery assigns invitations to workers.",
        slots={"decision_requested": "Fund the training program.",
               "recommendation": result("Fund the training program. Monthly earnings rose by 20 dollars.",
                                        ["effect"], supporting_slots=["decision_requested"]),
               "incidence": "The increase accrues to workers who enroll."},
    )


def reading_record(genre="reading_notes"):
    # Constructed example: no claims about an actual study.
    rows = [
        ("question", "q", "question", "Does a training subsidy increase earnings?"),
        ("economic_importance", "econ", "mechanism", "A subsidy reduces the private cost of training."),
        ("policy_importance", "policy", "implication", "The regulator allocates funds to programs that raise earnings."),
        ("case_selection", "case", "data", "Participating firms offer the same course."),
        ("model", "model", "mechanism", "Training increases worker productivity."),
        ("data_type", "data", "data", "The study uses wage records."),
        ("observation_unit", "unit", "data", "Each worker is observed monthly."),
        ("data_collection", "collection", "data", "Researchers match course rosters to payroll files."),
        ("estimation", "equation", "equation", "$$y=b$$"),
        ("estimation", "definition", "definition", "$y$ denotes earnings and $b$ denotes the mean."),
        ("variables", "var", "data", "Course attendance is recorded at enrollment."),
        ("identification", "ident", "identification", "The lottery randomly assigns invitations to workers."),
        ("summary", "summary", "estimate", "Monthly earnings rose by 20 dollars."),
        ("results", "result", "estimate", "The effect reached 30 dollars for older employees."),
        ("interpretation", "interp", "mechanism", "The authors attribute the gain to improved skills."),
        ("policy_implication", "imp", "implication", "Offering training can increase income."),
        ("publication_verdict", "verdict", "verdict", "The paper measures returns using the random allocation of training invitations."),
    ]
    record = dict(schema="ers-claim-record-v1", genre=genre, research_type="empirical", language="en",
                  title="Training subsidies and earnings",
                  bibliography=dict(authors=["Example Author"], year=2020, venue="Example Journal"), slots={})
    for slot, key, kind, wording in rows:
        claim = dict(id=key, type=kind, text=wording, numbers=c.numbers(wording), source="Section 3")
        if key == "ident":
            claim["design"] = dict(kind="rct", variation="lottery", assignment="invitations", unit="workers")
        if key == "result":
            claim["source"] = "Table 2"
        record["slots"].setdefault(slot, []).append(claim)
    return record


def marked_text(record):
    ordered, _ = c.display_projection(record, c.validate(record))
    return "\n".join(f"{claim['text']} <!-- c:{claim['id']} -->"
                     for _, claim in ordered if claim["type"] not in c.EXHIBITS)


class DisplayUnitsTests(unittest.TestCase):
    def test_policy_decision_and_recommendation_share_display(self):
        st = storyline()
        rows = g.slot_rows("memo", "general", "en", st)
        combined = next(row for row in rows if row["slot"] == "recommendation")
        self.assertIn("decision_requested", combined["supporting_slots"])
        self.assertNotIn("decision_requested", [row["slot"] for row in rows])
        self.assertEqual(combined["body"].count("Fund the training program."), 1)
        self.assertIn("20 dollars", combined["body"])
        memo = g.skeleton("memo", "general", "en", st, "markdown")
        report = g.inspect_structure(memo, draft=True)
        self.assertTrue(report["pass"], report["errors"])
        self.assertEqual(memo.count("Fund the training program."), 1)
        missing = memo.replace('"supporting_slots":["decision_requested"]', '"supporting_slots":[]')
        self.assertNotEqual(memo, missing)
        self.assertIn("missing_slots", {row["code"] for row in g.inspect_structure(missing, draft=True)["information"]})
        unknown = memo.replace('"supporting_slots":["decision_requested"]', '"supporting_slots":["unknown_role"]')
        self.assertFalse(g.inspect_structure(unknown, draft=True)["pass"])

    def test_introduction_keeps_distinct_findings_and_checks_dependencies(self):
        st = storyline()
        st["slots"].update(intro_findings=[
            result("Monthly earnings rise by 20 dollars.", ["effect"], id="first-finding", redisplay_role="summary"),
            result("The increase concentrates among older workers.", id="second-finding", redisplay_role="summary"),
        ])
        st["display_order"] = {"introduction_moves": ["intro_motivation", "intro_findings", "intro_method", "contribution"]}
        rows = g.slot_rows("paper", "empirical", "en", st)
        moves = next(row["moves"] for row in rows if row["slot"] == "introduction")
        findings = [row for row in moves if row["slot"] == "intro_findings"]
        self.assertEqual([row["primary_message_id"] for row in findings], ["first-finding", "second-finding"])
        self.assertEqual(findings[0]["quantities"], [{"id": "effect", "role": "summary"}])
        paper = g.skeleton("paper", "empirical", "en", st, "quarto")
        self.assertEqual([row["slot"] for row in moves],
                         ["intro_motivation", "intro_findings", "intro_findings", "intro_method", "contribution"])
        self.assertLess(paper.index("Monthly earnings rise"), paper.index("The increase concentrates"))
        self.assertTrue(g.inspect_structure(paper, draft=True)["pass"])
        bad = deepcopy(st)
        bad["display_order"]["paper"] = ["abstract", "introduction", "results", "data", "identification", "conclusion"]
        with self.assertRaises(ValueError):
            g.slot_rows("paper", "empirical", "en", bad)

        del st["display_order"]
        st["slots"]["intro_method"] = result(
            "The lottery measures earnings gains from training that increases worker productivity.",
            supporting_slots=["intro_motivation"])
        shared = g.skeleton("paper", "empirical", "en", st, "quarto")
        self.assertIn('"supporting_slots":["intro_motivation"]', shared)
        self.assertTrue(g.inspect_structure(shared, draft=True)["pass"])

    def test_reading_prose_and_slides_keep_the_complete_trace(self):
        for genre, formats in (("reading_notes", ["markdown"]), ("reading_deck", ["beamer", "quarto"])):
            record = reading_record(genre)
            if genre == "reading_deck":
                record["frame_messages"] = {"econ": "Subsidies reduce training cost"}
                invalid = deepcopy(record)
                invalid["frame_messages"]["econ"] = "Subsidies reduce training cost by 50 dollars"
                with self.assertRaises(ValueError):
                    c.validate(invalid)
            draft = marked_text(record)
            expected = [(claim["id"], slot, claim["source"]) for slot, claim in c.validate(record)]
            for fmt in formats:
                with self.subTest(format=fmt):
                    body, trace = c.check(record, draft, fmt)
                    self.assertTrue(trace["pass"], trace)
                    self.assertCountEqual([(r["id"], r["slot"], r["source"]) for r in trace["trace"]], expected)
                    self.assertIn("$$y=b$$", body)
                    self.assertIn("$y$ denotes earnings and $b$ denotes the mean.", body)
                    self.assertIn("The lottery randomly assigns invitations to workers.", body)
                    self.assertIn("The authors attribute the gain to improved skills.", body)
                    self.assertIn("20 dollars", body)
                    self.assertIn("30 dollars", body)
                    if genre == "reading_deck":
                        self.assertIn("Economic mechanism: Subsidies reduce training cost", body)
                    if fmt == "beamer":
                        units = re.findall(r"\\begin\{frame\}[^\n]*\n(.*?)\\end\{frame\}", body, flags=re.S)
                    else:
                        units = re.split(r"\n\s*\n", body)
                    self.assertTrue(any("private cost of training" in unit and "Training increases worker productivity" in unit
                                        for unit in units), body)

    def test_adopted_reading_order_and_combined_marker(self):
        record = reading_record()
        record["display_units"] = [[claim["id"] for _, claim in rows]
                                   for _, rows in c.reading_display_units(record, c.validate(record))]
        unit = next(unit for unit in record["display_units"] if "econ" in unit)
        self.assertIn("model", unit)
        unit.remove("model")
        unit.insert(unit.index("econ") + 1, "model")
        draft = marked_text(record)
        with self.assertRaisesRegex(ValueError, "exemplar_documents"):
            c.writer_prompt(record, c.validate(record))
        with tempfile.TemporaryDirectory() as tmp:
            record["exemplar_documents"] = []
            for name in ("survey.txt", "discussion.txt"):
                (Path(tmp) / name).write_text("The paper asks whether subsidies raise training.", encoding="utf-8")
                record["exemplar_documents"].append(str(Path(tmp) / name))
            prompt = c.writer_prompt(record, c.validate(record))
        self.assertIn("<!-- c:ID1,ID2 -->", prompt)
        self.assertIn("EXEMPLAR DOCUMENTS", prompt)
        self.assertIn("subsidies raise training", prompt)
        del record["exemplar_documents"]
        old = ("A subsidy reduces the private cost of training. <!-- c:econ -->\n"
               "Training increases worker productivity. <!-- c:model -->")
        combined = "A subsidy reduces the private cost of training, and training increases worker productivity."
        self.assertIn(old, draft)
        body, trace = c.check(record, draft.replace(old, combined + " <!-- c:econ,model -->"))
        self.assertTrue(trace["pass"], trace)
        self.assertEqual(body.count(combined), 1)
        self.assertEqual({row["id"] for row in trace["trace"]},
                         {claim["id"] for _, claim in c.validate(record)})
        _, failure = c.check(record, draft.replace(old, combined + " <!-- c:econ -->"))
        self.assertFalse(failure["pass"], failure)
        invalid = deepcopy(record)
        next(unit for unit in invalid["display_units"] if "econ" in unit).remove("model")
        with self.assertRaises(ValueError):
            c.validate(invalid)

    def test_framework_reading_keeps_exhibits_and_attribution(self):
        record = c.read(Path(__file__).resolve().parent / "fixtures/fr1-reading-ja.json")["record"]
        draft = marked_text(record)
        effect = record["slots"]["results"][0]["text"]
        interpretation = record["slots"]["results"][1]["text"]
        old = effect + " <!-- c:effect -->\n" + interpretation + " <!-- c:mechanism -->"
        combined = c.read(Path(__file__).resolve().parent / "fixtures/fw1-round1-ja.json")["combined_results"]
        self.assertIn(old, draft)
        draft = draft.replace(old, combined + " <!-- c:effect,mechanism -->")
        body, trace = c.check(record, draft)
        self.assertTrue(trace["pass"], trace)
        self.assertEqual(len(trace["trace"]), len(c.validate(record)))
        self.assertIn(combined, body)
        self.assertIn("+10ポイント", body)
        self.assertIn("dispatch.png", body)
        self.assertIn(record["slots"]["estimation"][0]["text"], body)
        self.assertIn(record["slots"]["identification"][0]["text"], body)
        _, failure = c.check(record, draft.replace(combined,
            "配車の遅れは予約の取消しを増やし、夕方の増加は帰宅手段の乗り換えで説明できる。"))
        self.assertFalse(failure["pass"], failure)
        # A combined marker cannot count a completely omitted claim as covered.
        units = [[claim["id"] for _, claim in rows]
                 for _, rows in c.reading_display_units(record, c.validate(record))]
        first = next(unit for unit in units if "value" in unit)
        setting = next(unit for unit in units if "setting" in unit)
        if first is not setting:
            first.extend(setting)
            units.remove(setting)
        record["display_units"] = units
        marked = marked_text(record)
        value_text = record["slots"]["economic_value"][0]["text"]
        setting_text = record["slots"]["case_selection"][0]["text"]
        pair = value_text + " <!-- c:value -->\n" + setting_text + " <!-- c:setting -->"
        self.assertIn(pair, marked)
        _, failure = c.check(record, marked.replace(pair, value_text + " <!-- c:value,setting -->"))
        self.assertFalse(failure["pass"], failure)

    def test_reading_checks_reject_loss_of_contents(self):
        record = reading_record()
        draft = marked_text(record)
        for old, new in (
            ("20 dollars", "25 dollars"),
            ("$y$ denotes earnings", "$y$ denotes attendance"),
            ("The lottery randomly assigns invitations", "The lottery selects invitations"),
            ("<!-- c:result -->", "<!-- c:summary -->"),
            ("The authors attribute the gain to improved skills.", "The gain comes from improved skills."),
        ):
            with self.subTest(mutation=new):
                self.assertNotEqual(draft, draft.replace(old, new))
                _, trace = c.check(record, draft.replace(old, new))
                self.assertFalse(trace["pass"], trace)


if __name__ == "__main__":
    unittest.main()
