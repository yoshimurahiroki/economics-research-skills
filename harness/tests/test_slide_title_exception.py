"""Y1: vary slide titles without changing semantic or quantity bindings."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import genre_structures as g


def bilingual(en, ja, **extra):
    return dict(en=en, ja=ja, **extra)


def storyline():
    """Constructed example with a question, an exhibit, and two adopted results."""
    return dict(
        schema="ers-storyline-v1",
        title=bilingual("Training and earnings", "職業訓練と所得"),
        research_question=bilingual("Does training raise earnings?", "職業訓練は所得を増やすか"),
        answer=dict(text=bilingual("Training raises earnings by 20%.", "職業訓練で所得が20%増える"),
                    quantity_ids=["earnings-effect"], exhibit_ids=[],
                    support_result_ids=["earnings", "attendance"]),
        motivation=bilingual("Training costs affect participation.", "訓練費用は参加率に影響する"),
        mechanism=bilingual("Training builds skills.", "訓練は技能を高める"),
        contribution=bilingual("Measure the return to training.", "訓練の収益率を測る"),
        economic_consequence=bilingual("Training can increase income.", "訓練で所得を増やせる"),
        identification=bilingual("A lottery assigns invitations.", "抽選で参加の案内を送る"),
        slots={"data": bilingual("Monthly wage records", "月別賃金記録")},
        main_results=[
            dict(id="earnings", claim_id="earnings-claim", adoption="adopted", result_role="central",
                 revision="v1", placement="body", quantity_ids=["earnings-effect"],
                 exhibit_ids=["earnings-figure"], source_references=["saved-earnings"],
                 text=bilingual("Figure 1 shows earnings rise by 20%.", "図1で所得の20%増を示す")),
            dict(id="attendance", claim_id="attendance-claim", adoption="adopted", result_role="essential",
                 revision="v2", placement="body", quantity_ids=["attendance-effect"],
                 exhibit_ids=[], source_references=["saved-attendance"],
                 text=bilingual("Attendance rises by 30 points.", "参加率が30ポイント上昇する")),
        ],
        exhibit_numbers={"earnings-figure": "Figure 1"},
        frame_messages={"seminar": {
            "question": bilingual("Does training raise earnings?", "職業訓練は所得を増やすか",
                                  title_kind="question"),
            "earnings": bilingual("Earnings by treatment group", "訓練を受けた群と受けなかった群の所得",
                                  title_kind="figure_comparison"),
            "attendance": bilingual("Attendance rises by 30 points.", "参加率が30ポイント上昇する",
                                    title_kind="result"),
        }},
    )


def marker_rows(source):
    return [json.loads(match[2]) for match in g.MARKER.finditer(source) if match[1] == "slot"]


def codes(source):
    return {item["code"] for item in g.inspect_structure(source, draft=True)["errors"]}


def notes(source):
    """Form findings: reported for reading beside the exemplar decks, never blocking."""
    report = g.inspect_structure(source, draft=True)
    return {item["code"] for item in report["information"]} - {item["code"] for item in report["errors"]}


class SlideTitleExceptionTests(unittest.TestCase):
    def setUp(self):
        self.form = g.title_form(g.genre_entry("seminar", "empirical"))

    def test_default_title_form_unchanged(self):
        for lang, message in (("en", "Monthly wage records"), ("ja", "月別賃金記録")):
            with self.subTest(language=lang):
                expected = g.frame_labels("data", lang)[0] + self.form["separator"][lang] + message
                self.assertEqual(g.frame_title("data", message, self.form, lang), expected)
                self.assertEqual(g.frame_title_message(expected, "data", self.form, lang), message)
                self.assertEqual(g.frame_title_message(message, "data", self.form, lang), "")
                # S11 remains available even for a question or a result.
                title = g.frame_title("question", "Why?", self.form, lang)
                self.assertIn(self.form["separator"][lang], title)

    def test_three_functions_in_both_languages(self):
        cases = (
            ("question", "en", "Why?", "question", ()),
            ("question", "en", "Does training raise earnings?", "question", ()),
            ("mechanism", "ja", "なぜ参加率が上がるのか？", "question", ()),
            ("question", "ja", "職業訓練は所得を増やすか", "question", ()),
            ("results", "en", "Wage profiles by treatment group", "figure_comparison", ("figure",)),
            ("results", "ja", "受講群と非受講群の賃金プロファイル", "figure_comparison", ("figure",)),
            ("results", "en", "Attendance rises by 30 points.", "result", ()),
            ("results", "ja", "参加率が30ポイント上昇する", "result", ()),
        )
        for slot, lang, message, kind, exhibits in cases:
            with self.subTest(slot=slot, language=lang, kind=kind, message=message):
                self.assertEqual(g.frame_title(slot, message, self.form, lang,
                                               title_kind=kind, exhibit_ids=exhibits), message)
                self.assertEqual(g.frame_title_message(message, slot, self.form, lang,
                                                       title_kind=kind, exhibit_ids=exhibits), message)

    def test_invalid_exception_is_not_a_title_bypass(self):
        for slot, lang, message, kind, exhibits in (
                ("question", "en", "Research question", "question", ()),
                ("results", "ja", "講義の説明", "question", ()),
                ("results", "en", "Wage profiles by group", "figure_comparison", ()),
                ("results", "en", "Figure 1", "figure_comparison", ("figure",)),
                ("results", "ja", "図1", "figure_comparison", ("figure",)),
                ("results", "en", "Main results", "result", ()),
                ("results", "ja", g.frame_labels("results", "ja")[1], "result", ()),
                ("results", "en", "", "result", ()),
                ("results", "ja", self.form["draft_message"]["ja"], "result", ()),
                ("results", "en", "Attendance increases", "unrestricted", ())):
            with self.subTest(language=lang, kind=kind, message=message):
                with self.assertRaises(ValueError):
                    g.frame_title(slot, message, self.form, lang, title_kind=kind, exhibit_ids=exhibits)
                self.assertEqual(g.frame_title_message(message, slot, self.form, lang,
                                                       title_kind=kind, exhibit_ids=exhibits), "")

    def test_projection_preserves_ids_and_validation(self):
        revised = storyline()
        original = deepcopy(revised)
        for message in original["frame_messages"]["seminar"].values():
            message.pop("title_kind")
        for lang in ("en", "ja"):
            for fmt in ("beamer", "quarto"):
                with self.subTest(language=lang, format=fmt):
                    before = g.skeleton("seminar", "empirical", lang, original, fmt, optional=["preview"])
                    after = g.skeleton("seminar", "empirical", lang, revised, fmt, optional=["preview"])
                    before_report = g.inspect_structure(before, draft=True, storyline=original)
                    after_report = g.inspect_structure(after, draft=True, storyline=revised)
                    self.assertTrue(before_report["pass"], before_report["errors"])
                    self.assertTrue(after_report["pass"], after_report["errors"])
                    self.assertEqual([row["primary_message_id"] for row in before_report["outline"]],
                                     [row["primary_message_id"] for row in after_report["outline"]])

                    markers = marker_rows(after)
                    declared = revised["frame_messages"]["seminar"]
                    for row in markers:
                        message_id = row["primary_message_id"]
                        if message_id in declared:
                            self.assertEqual(row["title_kind"], declared[message_id]["title_kind"])
                            self.assertEqual(declared[message_id][lang], after_report["outline"][
                                next(i for i, item in enumerate(after_report["outline"])
                                     if item["primary_message_id"] == message_id)]["title"])
                        else:
                            self.assertNotIn("title_kind", row)
                    self.assertEqual(
                        marker_rows(before),
                        [{key: val for key, val in row.items() if key != "title_kind"} for row in markers],
                    )

                    # Removing the declared title function restores the labeled-title note.
                    missing_kind = after.replace(',"title_kind":"question"', "", 1)
                    self.assertNotEqual(after, missing_kind)
                    self.assertIn("frame_title_form", notes(missing_kind))
                    invalid_kind = after.replace('"title_kind":"result"', '"title_kind":"unrestricted"', 1)
                    self.assertIn("frame_title_form", notes(invalid_kind))
                    missing_exhibit = after.replace('"exhibit_ids":["earnings-figure"],"quantities"',
                                                    '"exhibit_ids":[],"quantities"', 1)
                    self.assertNotEqual(after, missing_exhibit)
                    self.assertIn("frame_title_form", notes(missing_exhibit))

                    # The quantity check still fails after removing labels; slot order is a note.
                    invalid_quantity = after.replace('"id":"attendance-effect","role":"main"',
                                                     '"id":"attendance-effect","role":"summary"', 1)
                    self.assertNotEqual(after, invalid_quantity)
                    self.assertIn("quantity_main_placement", codes(invalid_quantity))
                    invalid_dependency = after.replace('"slot":"identification"', '"slot":"data"', 1)
                    self.assertIn("slot_dependency", notes(invalid_dependency))

    def test_model_projection_uses_title_function(self):
        for lang in ("en", "ja"):
            document = dict(genre="seminar", language=lang, research_type="empirical",
                            storyline_id="constructed", format="beamer")
            row = dict(slot="results", primary_message_id="earnings", message_role="estimate",
                       exhibit_ids=["earnings-figure"], quantities=[dict(id="earnings-effect", role="main")])
            structure = "% ers-structure " + json.dumps(document) + "\n"
            slot = "% ers-slot " + json.dumps(row)
            template = structure + r"\begin{frame}{@frame-title@}" + "\n" + slot + "\n" + r"\end{frame}"
            projected = g.model_deck_titles(template, {"constructed": storyline()}, lambda title: title)
            self.assertIn(r"\begin{frame}{" + storyline()["frame_messages"]["seminar"]["earnings"][lang] + "}", projected)
            self.assertEqual(marker_rows(projected)[0]["title_kind"], "figure_comparison")
            self.assertEqual({k: v for k, v in marker_rows(projected)[0].items() if k != "title_kind"}, row)

    def test_title_width_remains_checked(self):
        st = storyline()
        st["frame_messages"]["seminar"]["attendance"]["en"] = "Attendance increases " * 30
        source = g.skeleton("seminar", "empirical", "en", st, "quarto")
        report = g.inspect_structure(source, draft=True)
        self.assertTrue(report["pass"], report["errors"])
        self.assertIn("frame_title_width", {item["code"] for item in report["information"]})


if __name__ == "__main__":
    unittest.main()
