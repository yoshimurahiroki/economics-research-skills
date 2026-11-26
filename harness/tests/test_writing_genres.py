"""Genre, template and structure contracts with economic research examples."""
import copy
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import genre_structures as g
import paragraph as p
import reproduction


def story():
    return dict(
        schema="ers-storyline-v1",
        title="The employment effect of a payroll tax",
        research_question="Does the tax lower employment?",
        answer=dict(text="The IV estimate is −0.12 among compliers.",
                    quantity_ids=["late"], exhibit_ids=[]),
        main_results=[dict(id="iv-result", text="LATE is −0.12 (SE 0.04).",
                           claim_id="iv-claim", quantity_ids=["late"], exhibit_ids=[],
                           source_references=["saved-table-2"])],
        motivation="The tax changes firms' labor costs.",
        mechanism="Payroll taxes raise the marginal cost of labor.",
        contribution="Estimate the local effect of the reform.",
        economic_consequence="The result does not identify the population ATE.",
        identification="The reform date supplies identifying variation.",
    )


def brief():
    return dict(original_request="Explain the local effect of the payroll tax.",
                authority="Use the saved IV estimate.", purpose="Explain the estimate.",
                reader="Economists", authorized_voice="Report only approved results.",
                scope_items=[dict(scope_id="late", estimand="LATE", population="compliers",
                                  period="2018–2020", non_scope=["all residents"],
                                  explanation_needed=False)])


def template(version, **extra):
    return dict(id="payroll-note", version=version, genre="memo",
                research_type="general", **extra)


def write_template(root, value):
    path = Path(root) / (value["id"] + ".json")
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


def erase_slot(body, slot):
    """Remove one marker, keeping every other byte as a negative example."""
    return re.sub(r'^.*ers-slot \{[^\n]*"slot":"' + re.escape(slot) + r'"[^\n]*\}.*\n',
                  '', body, count=1, flags=re.M)


class WritingGenresTests(unittest.TestCase):
    def test_genre_inference_and_independent_axes(self):
        inferred = g.resolve_template(request="Revise this policy memo about payroll taxes.")
        self.assertEqual((inferred["genre"], inferred["provenance"]), ("memo", "inferred"))
        self.assertTrue(inferred["reason"])
        unknown = g.resolve_template(request="Explain the estimate.")
        self.assertIsNone(unknown["genre"])
        self.assertEqual(unknown["provenance"], "unknown")
        deck = r"""\documentclass{beamer}
\begin{frame}{Payroll taxes}
The tax raises the marginal cost of labor.
\end{frame}"""
        conflict = g.resolve_template(request="Revise this policy memo about payroll taxes.",
                                      manuscript=deck, research_type="empirical")
        self.assertEqual(conflict["provenance"], "unknown")
        self.assertIsNone(conflict["genre"])
        selected = g.resolve_template("paper", "empirical", request="Convert the policy memo.",
                                      manuscript=deck, stance="recommendation", outlet="Conference proceedings",
                                      profile="Lab academic English", reader="policy staff")
        self.assertEqual((selected["genre"], selected["provenance"]), ("paper", "explicit"))
        fields = selected["brief_fields"]
        self.assertEqual(fields["outlet"], "Conference proceedings")
        self.assertEqual(fields["profile"], "Lab academic English")
        self.assertEqual(fields["reader_selection"], "policy staff")
        self.assertNotIn("reader", fields)
        description = g.resolve_template("paper", "empirical", stance="description")
        self.assertNotEqual(fields["stance"], description["brief_fields"]["stance"])
        self.assertEqual(selected["entry"], description["entry"])
        marked_paper = g.skeleton("paper", "empirical", "en", story(), "quarto")
        detected = g.resolve_template(manuscript=marked_paper, research_type="empirical")
        self.assertEqual((detected["genre"], detected["provenance"]), ("paper", "inferred"))
        self.assertIn("structure marker", detected["reason"])

    def test_stance_and_authority(self):
        description = g.resolve_stance("description", text="LATE is −0.12 for compliers.")
        recommendation = g.resolve_stance("recommendation", text="I recommend revising the IV interpretation.",
                                          speaker_role="referee")
        self.assertEqual(description["stance"], "description")
        self.assertEqual(recommendation["stance"], "recommendation")
        self.assertEqual(recommendation["speaker_role"], "referee")
        self.assertEqual(description["provenance"], "explicit")
        with self.assertRaises(ValueError):
            g.resolve_stance("decision", text="The manuscript is accepted.", speaker_role="referee")
        editor = g.resolve_stance("decision", text="The manuscript is accepted.", speaker_role="editor")
        self.assertEqual(editor["stance"], "decision")
        inferred = g.resolve_stance(text="I recommend revising the IV interpretation.", speaker_role="referee")
        self.assertEqual((inferred["stance"], inferred["provenance"]), ("recommendation", "inferred"))
        empirical = g.resolve_stance(text="The estimate is −0.12 for compliers.")
        self.assertEqual((empirical["stance"], empirical["provenance"]), ("description", "inferred"))
        mixed = g.resolve_stance(text="The estimate is −0.12 for compliers. I recommend a pilot program.")
        self.assertEqual(mixed["provenance"], "unknown")

    def test_rule_applicability_and_protected_checks(self):
        checks = ["ja-list-length", "ja-list-lead", "quantity_preservation",
                  "scientific_conditions", "result_trace", "source_references"]
        counts = dict.fromkeys(checks, 2)
        slide = g.check_applicability("seminar", checks, counts)
        self.assertIn("ja-list-length", slide["exemptions"])
        self.assertEqual(slide["exemptions"]["ja-list-length"]["count"], 2)
        self.assertTrue(slide["exemptions"]["ja-list-length"]["reason"])
        self.assertTrue(set(checks[2:]) <= set(slide["applicable"]))
        self.assertTrue(set(checks[2:]) <= set(slide["required_checks"]))
        self.assertIn("one_primary_message", slide["required_checks"])
        paper = g.check_applicability("paper", checks, counts)
        self.assertIn("ja-list-length", paper["applicable"])
        self.assertIn("frame_title_form", g.check_applicability("paper", ["frame_title_form"])["exemptions"])
        self.assertIn("frame_title_form", g.check_applicability("seminar", ["frame_title_form"])["applicable"])
        for genre in ("memo", "coauthor_request", "referee_correspondence", "public_column"):
            with self.subTest(genre=genre):
                self.assertTrue(set(checks[2:]) <= set(g.check_applicability(genre, checks)["applicable"]))
        unknown = g.check_applicability(None, checks, counts)
        self.assertEqual(set(unknown["applicable"]), set(checks))

    def test_template_precedence_version_and_w1_binding(self):
        with tempfile.TemporaryDirectory() as location:
            user, project = Path(location) / "user", Path(location) / "project"
            user.mkdir()
            project.mkdir()
            write_template(project, template("project-v1", headings={"evidence": "Evaluation evidence"}))
            path = write_template(user, template("user-v2", headings={"evidence": "Approved regression evidence"}))
            args = dict(template="payroll-note", user_root=user, project_root=project)
            selected = g.resolve_template("memo", **args)
            ref = selected["template_ref"]
            self.assertEqual(set(ref), {"id", "version", "digest", "source"})
            self.assertEqual((ref["id"], ref["version"], ref["source"]),
                             ("payroll-note", "user-v2", "user"))
            self.assertRegex(ref["digest"], r"^[0-9a-f]{64}$")
            listed = g.list_templates("memo", user_root=user, project_root=project)
            self.assertEqual([item for item in listed if item["id"] == "payroll-note"], [ref])
            sealed = p.seal_requirements({**brief(), **selected["brief_fields"]})
            self.assertEqual(sealed["value"]["template_ref"], ref)
            self.assertEqual(p._verify_version(sealed)["template_ref"], ref)
            minimal = {key: value for key, value in brief().items()
                       if key in {"original_request", "authority", "purpose", "reader"}}
            bound = g.bind_template(minimal, selected)
            self.assertEqual(bound["reader"], minimal["reader"])
            self.assertIn("outlet_constraints", bound)
            self.assertEqual(p.seal_requirements(bound)["value"]["template_ref"], ref)
            body = g.skeleton("memo", "general", "en", story(), "markdown", selection=selected)
            self.assertIn("## Approved regression evidence", body)
            self.assertTrue(g.inspect_structure(body, selection=selected, draft=True)["pass"])
            write_template(user, template("user-v3", headings={"evidence": "Payroll tax evidence"}))
            revised = g.resolve_template("memo", **args)
            self.assertNotEqual(revised["template_ref"]["digest"], ref["digest"])
            revised_brief = p.seal_requirements({**brief(), **revised["brief_fields"]}, revision=2,
                                                summary="Select the revised template.", reason="User layout update.")
            self.assertNotEqual(revised_brief["sha256"], sealed["sha256"])
            self.assertEqual(p._verify_version(sealed)["template_ref"], ref)
            self.assertTrue(g.inspect_structure(body, selection=selected, draft=True)["pass"])
            self.assertFalse(g.inspect_structure(body, selection=revised, draft=True)["pass"])
            self.assertFalse(g.inspect_structure(body, draft=True)["pass"])
            tampered = copy.deepcopy(selected)
            tampered["entry"]["required_slots"].remove("evidence")
            with self.assertRaises(ValueError):
                g.skeleton("memo", "general", "en", story(), "markdown", selection=tampered)
            path.unlink()
            self.assertEqual(g.resolve_template("memo", **args)["template_ref"]["source"], "project")
            # A user template with the builtin name overrides the builtin but not its required roles.
            write_template(user, dict(id="memo", version="personal-v1", genre="memo",
                                      research_type="general", headings={"evidence": "Author evidence"}))
            personal = g.resolve_template("memo", user_root=user, project_root=project)
            self.assertEqual(personal["template_ref"]["source"], "user")
            self.assertEqual(personal["entry"]["required_slots"], g.genre_entry("memo", "general")["required_slots"])
            builtin = g.resolve_template("memo")
            self.assertEqual(builtin["template_ref"]["source"], "builtin")
            with self.assertRaises(ValueError):
                g.resolve_template("memo", template="not-an-admitted-template", user_root=user)

    def test_invalid_paths_fields_and_required_structure(self):
        with tempfile.TemporaryDirectory() as location:
            root = Path(location) / "templates"
            root.mkdir()
            outside = write_template(location, template("outside-v1"))
            (root / "escape.json").symlink_to(outside)
            for name in ("../payroll-note", str(outside), "escape"):
                with self.subTest(path=name), self.assertRaises(ValueError):
                    g.resolve_template("memo", template=name, user_root=root)
            bad_fields = [
                {"required_slots": ["decision_requested"]},
                {"default_order": ["decision_requested", "recommendation"]},
                {"projection_slots": {"recommendation": "conclusion"}},
                {"body": "The private draft reports an unconfirmed effect."},
                {"role_overrides": {"results": "decorative"}},
            ]
            for extra in bad_fields:
                with self.subTest(extra=extra):
                    write_template(root, template("bad", **extra))
                    with self.assertRaises(ValueError):
                        g.resolve_template("memo", template="payroll-note", user_root=root)
            write_template(root, template("v1", headings={"evidence": "Evidence\nPrivate draft text"}))
            with self.assertRaises(ValueError):
                g.resolve_template("memo", template="payroll-note", user_root=root)

    def test_custom_summary_order_and_dependencies(self):
        with tempfile.TemporaryDirectory() as temp:
            base = g.genre_entry("seminar", "empirical")
            order = list(base["default_order"])
            order.remove("summary")
            order.insert(order.index("conclusion"), "summary")
            record = dict(id="lab-seminar", version="2026-v1", genre="seminar",
                          research_type="empirical", default_order=order,
                          headings={"summary": "Main messages"})
            write_template(temp, record)
            selection = g.resolve_template("seminar", "empirical", template="lab-seminar",
                                           user_root=temp)
            rows = g.slot_rows("seminar", "empirical", "en", story(), ["summary"], selection=selection)
            self.assertLess([r["slot"] for r in rows].index("summary"),
                            [r["slot"] for r in rows].index("conclusion"))
            self.assertIn("Main messages", next(r["title"] for r in rows if r["slot"] == "summary"))
            # A malformed layout must not remove the dependencies of a retained slot.
            meeting = g.genre_entry("research_meeting", "empirical")
            order = list(meeting["default_order"])
            order.remove("decisions")
            order.append("decisions")
            write_template(temp, dict(id="bad-meeting", version="v1", genre="research_meeting",
                                      research_type="empirical", default_order=order))
            with self.assertRaises(ValueError):
                g.resolve_template("research_meeting", "empirical", template="bad-meeting", user_root=temp)
            optional = [s for s in meeting["optional_slots"] if s != "main_estimate"]
            write_template(temp, dict(id="missing-result", version="v1", genre="research_meeting",
                                      research_type="empirical", optional_slots=optional,
                                      default_order=[s for s in meeting["default_order"] if s != "main_estimate"]))
            with self.assertRaises(ValueError):
                g.resolve_template("research_meeting", "empirical", template="missing-result", user_root=temp)

    def test_extract_authorized_structure_without_original_prose(self):
        base = g.genre_entry("memo", "general")
        headings = {"Policy decision": "decision_requested", "Recommended response": "recommendation",
                    "Counterfactual comparison": "comparison", "IV evidence": "evidence",
                    "Incidence": "incidence", "Fiscal effects": "fiscal"}
        secret = "Confidential firm-level estimates before disclosure: do not reproduce."
        one = "\n\n".join(f"## {heading}\n\n{secret}" for heading in headings)
        two = "\n\n".join(f"## {heading}\n\nThe estimate applies to compliers."
                          for heading in headings if heading != "Fiscal effects")
        documents = [{"text": one, "source_ref": "paper-a"}, {"text": two, "source_ref": "paper-b"}]
        options = dict(template_id="payroll-note", version="v1", genre="memo", headings=headings)
        with self.assertRaises(ValueError):
            g.extract_template(documents, **options)
        extracted = g.extract_template(documents, authorized=True, **options)
        self.assertTrue(set(base["required_slots"]) <= set(extracted["required_slots"]))
        self.assertIn("fiscal", extracted["optional_slots"])
        self.assertIn("IV evidence", json.dumps(extracted["headings"], ensure_ascii=False))
        self.assertNotIn(secret, json.dumps(extracted, ensure_ascii=False))
        self.assertNotIn("The estimate applies to compliers.", json.dumps(extracted, ensure_ascii=False))
        self.assertEqual(set(extracted["source_refs"]), {"paper-a", "paper-b"})
        self.assertTrue(extracted["length"])
        with tempfile.TemporaryDirectory() as temp:
            write_template(temp, extracted)
            selected = g.resolve_template("memo", template="payroll-note", user_root=temp)
            body = g.skeleton("memo", "general", "en", story(), "markdown", selection=selected)
            self.assertIn("## IV evidence", body)
            self.assertNotIn(secret, body)
            self.assertTrue(g.inspect_structure(body, draft=True, selection=selected)["pass"])

    def test_extract_native_paper_abstract_and_custom_checks(self):
        headings = {"Abstract": "abstract", "Introduction": "introduction", "Data": "data",
                    "Identification": "identification", "Results": "results", "Conclusion": "conclusion"}
        qmd = "---\ntitle: Payroll taxes\nabstract: Confidential draft.\n---\n"
        qmd += "\n\n".join("## " + heading + "\n\nDraft estimate." for heading in list(headings)[1:])
        tex = r"\begin{abstract}Original unpublished estimates.\end{abstract}" + "\n"
        tex += "\n".join(r"\section{" + heading + "}\nOriginal prose." for heading in list(headings)[1:])
        extracted = g.extract_template([{"text": qmd, "source_ref": "qmd"},
                                        {"text": tex, "source_ref": "tex"}],
                                       template_id="paper-note", version="1", genre="paper",
                                       research_type="empirical", headings=headings,
                                       checks=["outlet_length"], style="numbered sections", authorized=True)
        self.assertNotIn("Confidential draft", json.dumps(extracted))
        self.assertIn("abstract", extracted["required_slots"])
        with tempfile.TemporaryDirectory() as root:
            write_template(root, extracted)
            selected = g.resolve_template("paper", "empirical", template="paper-note", user_root=root)
            self.assertIn("outlet_length", selected["checks"]["required_checks"])
            body = g.skeleton("paper", "empirical", "en", story(), "quarto", selection=selected)
            self.assertTrue(g.inspect_structure(body, draft=True, selection=selected)["pass"])

    def test_legacy_paper_deck_meeting_and_policy_memo(self):
        cases = [
            ("paper", "empirical", "quarto",
             ["abstract", "introduction", "data", "identification", "results", "conclusion"]),
            ("seminar", "empirical", "beamer",
             ["motivation", "question", "data", "identification", "results", "conclusion"]),
            ("research_meeting", "empirical", "quarto",
             ["agenda", "active", "hypotheses", "question", "discussion", "decisions", "next"]),
            ("memo", "general", "markdown",
             ["decision_requested", "recommendation", "comparison", "evidence", "incidence"]),
        ]
        for genre, research_type, output_format, expected in cases:
            with self.subTest(genre=genre, format=output_format):
                entry = g.genre_entry(genre, research_type)
                self.assertEqual(g.selected_slots(entry, ()), expected)
                body = g.skeleton(genre, research_type, "en", story(), output_format)
                report = g.inspect_structure(body, draft=True)
                self.assertTrue(report["pass"], report["errors"])
                invalid = erase_slot(body, expected[-1])
                self.assertFalse(g.inspect_structure(invalid, draft=True)["pass"])

    def test_economic_new_genre_structures(self):
        cases = {
            "research_update": ["subject", "question", "results", "active", "decisions", "next"],
            "coauthor_request": ["addressee", "subject", "decision_requested", "setting",
                                 "evidence", "correspondence_authority", "next", "signature"],
            "referee_correspondence": ["addressee", "subject", "review_comment", "reply_change",
                                         "evidence", "correspondence_authority", "signature"],
            "public_column": ["phenomenon", "mechanism", "comparison", "results", "consequence"],
            "abstract": ["question", "intro_method", "results", "consequence"],
            "proposal": ["decision_requested", "recommendation", "comparison", "evidence", "alternatives", "next"],
            "institution_note": ["setting", "effective_date", "eligibility", "regulatory_change", "sources"],
            "incident_report": ["subject", "active", "reproduction_steps", "observed_expected", "evidence", "next"],
            "referee_report": ["question", "design_evaluation", "review_comment", "editorial_recommendation",
                               "correspondence_authority"],
        }
        records = dict(addressee="Coauthor A (responsible for identification checks)",
                       subject="Payroll-tax IV result",
                       decision_requested="Confirm the identifying comparison by Thursday.",
                       setting="The rule changed for small firms in 2020.",
                       evidence="The estimate is −0.12 for compliers, with SE 0.04.",
                       correspondence_authority="Draft for the authors; no submission authorized.",
                       next="Coauthor A checks instrument strength by Thursday.",
                       signature="Authoring team",
                       review_comment="The referee asks which population the instrument identifies.",
                       reply_change="We revised the text to identify compliers explicitly.",
                       phenomenon="Hypothetical example: a firm chooses employment after a tax change.",
                       effective_date="The amended rule took effect on 1 January 2020.",
                       eligibility="The threshold applies to firms with fewer than 50 employees.",
                       regulatory_change="Eligible firms pay three percentage points less in payroll tax.",
                       sources="Cite the statute version and its commencement provision.",
                       reproduction_steps="Run the IV estimation against the saved sample after restoring the environment.",
                       observed_expected="The rerun estimate is −0.08 rather than the saved −0.12.",
                       editorial_recommendation="I recommend revision, subject to clarifying first-stage variation.")
        for genre, required in cases.items():
            with self.subTest(genre=genre):
                st = story()
                st["slots"] = {slot: content for slot, content in records.items() if slot in required}
                for row in ("observed_expected", "evidence"):
                    if row in st["slots"] and g.registry()["roles"][row].get("main_results"):
                        st["slots"][row] = dict(text=st["slots"][row], quantity_ids=["late"], exhibit_ids=[],
                                                 source_references=["saved-table-2"])
                        break
                rows = g.slot_rows(genre, "general", "en", st)
                self.assertTrue(set(required) <= {row["slot"] for row in rows})
                body = g.skeleton(genre, "general", "en", st, "markdown")
                report = g.inspect_structure(body, draft=True)
                self.assertTrue(report["pass"], report["errors"])
                bad = g.inspect_structure(erase_slot(body, required[0]), draft=True)
                self.assertFalse(bad["pass"])

    def test_result_trace_and_public_column_sequence(self):
        rows = g.slot_rows("public_column", "general", "en", story())
        order = [row["slot"] for row in rows]
        self.assertLess(order.index("phenomenon"), order.index("mechanism"))
        self.assertLess(order.index("mechanism"), order.index("results"))
        self.assertLess(order.index("results"), order.index("consequence"))
        result = next(row for row in rows if row["slot"] == "results")
        self.assertEqual(result["claim_id"], "iv-claim")
        self.assertEqual(result["source_references"], ["saved-table-2"])
        self.assertEqual(result["quantities"], [{"id": "late", "role": "main"}])
        body = g.skeleton("public_column", "general", "en", story(), "markdown")
        # Erasing a main placement must not silently allow a redisplay-only number.
        bad = body.replace('"role":"main"', '"role":"summary"')
        report = g.inspect_structure(bad, draft=True)
        self.assertIn("quantity_main_placement", {row["code"] for row in report["errors"]})

    def test_public_column_case_provenance(self):
        selected = g.resolve_template("public_column")
        st = story()
        st["slots"] = {"phenomenon": "A firm changes employment after a payroll tax change."}
        body = g.skeleton("public_column", "general", "en", st, "markdown", selection=selected)
        self.assertFalse(g.inspect_structure(body, selection=selected)["pass"])
        st["case_kind"] = "hypothetical"
        body = g.skeleton("public_column", "general", "en", st, "markdown", selection=selected)
        self.assertTrue(g.inspect_structure(body, selection=selected)["pass"])
        self.assertIn('"case_kind":"hypothetical"', body)
        self.assertFalse(g.inspect_structure(body.replace("Hypothetical example: ", "", 1),
                                             selection=selected)["pass"])
        st["case_kind"] = "actual"
        body = g.skeleton("public_column", "general", "en", st, "markdown", selection=selected)
        self.assertFalse(g.inspect_structure(body, selection=selected)["pass"])
        st["experience_source_ids"] = ["author-approved-case"]
        body = g.skeleton("public_column", "general", "en", st, "markdown", selection=selected)
        self.assertTrue(g.inspect_structure(body, selection=selected)["pass"])
        self.assertIn("author-approved-case", body)

    def test_replication_readme_existing_producer(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = {"allow_inputs": ["data/approved.csv"],
                      "documentation": {"title": "Payroll tax replication",
                                        "data_availability": "Access is controlled.",
                                        "rights": "Request access from the data provider.",
                                        "data_sources": [{"name": "Administrative panel", "access": "Apply for access",
                                                          "files": ["data/approved.csv"]}],
                                        "references": ["Payroll tax study working paper"]}}
            stages = [{"id": "iv", "depends": []}]
            records = {"iv": {"task": "iv-2020", "execution": {"argv": ["python", "estimate.py"]},
                              "signature": {"stage": {"inputs": ["data/approved.csv"]}}}}
            metadata = {"source_map": {"data/approved.csv": ["project/data/approved.csv"],
                                       "data/private.csv": ["not-authorized"]},
                        "expected": {"iv": {"late": {"path": "results/iv.json",
                                                     "comparison": {"method": "sha256"}}}}}
            reproduction.write_readme(root, config, stages, records, metadata)
            actual = (root / "README.md").read_text(encoding="utf-8")
            self.assertIn("python estimate.py", actual)
            self.assertIn("results/iv.json", actual)
            self.assertIn("data/approved.csv", actual)
            self.assertNotIn("data/private.csv", actual)
            entry = g.genre_entry("replication_readme", "general")
            required = {"replication_overview", "computational_requirements", "replication_instructions",
                        "programs_saved_results", "included_inputs", "references"}
            self.assertTrue(required <= set(entry["required_slots"]))
            for slot in required:
                self.assertIn("## " + g.registry()["roles"][slot]["names"]["en"], actual)
            check = lambda body: g.inspect_replication_readme(body, config=config, stages=stages,
                                                              records=records, metadata=metadata)
            self.assertTrue(check(actual)["pass"])
            for old, new, code in (
                ("python estimate.py", "python unapproved.py", "readme_execution"),
                ("results/iv.json", "results/altered.json", "readme_expected_result"),
                ("- `data/approved.csv`", "- `data/private.csv`", "readme_included_inputs"),
                ("## Data access and redistribution rights", "## Access", "readme_documentation_missing"),
            ):
                with self.subTest(code=code):
                    edited = actual.replace(old, new)
                    self.assertNotEqual(actual, edited)
                    self.assertIn(code, {row["code"] for row in check(edited)["errors"]})


if __name__ == "__main__":
    unittest.main()
