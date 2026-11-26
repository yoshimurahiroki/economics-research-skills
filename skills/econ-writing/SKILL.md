---
name: econ-writing
description: Compose, revise, translate, explain or format economics answers, papers, slides and proposals; create writing profiles when requested.
---

# Economics writing

1. Recover the requested artifact, audience, language and settled content. Complete new economic work through [ECONOMIST](../../runtime/ECONOMIST.md) steps 1–6, Economic priority and Requested work; preserve supplied propositions when editing and deliver the strongest derived conclusion.
2. Follow the selected mode and [WRITING](../../runtime/WRITING.md). Use one storyline and the [genre registry](../../registry/genre_structures.json) for structural defaults. Use its `label_message` title form for body frames. Profiles and templates supply language and typesetting.
3. Compose from the adopted claim and its evidence. Use [paper workflow](references/paper-workflow.md) to plan each section and [WRITING](../../runtime/WRITING.md#the-exemplar-library) to select wording from original passages. Use the [claim record](references/explain.md#paper-readings) for paper summaries.
   In Japanese, settle the content first and compose each sentence as a Japanese economist does under [native Japanese](../../runtime/WRITING.md#native-japanese-composition).
   For slides and short text, use the selected profile, [artifact writing](references/artifact-writing.md) and the matching [model](references/models/README.md). Give each body slide one result, show it with one figure or table, and state it in the title. Use [proposals](references/proposals.md) for firm proposals and pre-analysis plans.
   To build tables or figures from saved results, consult [result artifacts](references/result-artifacts.md). The [district study](../econ-data/references/empirical-study.md#use-saved-results-in-tables-figures-and-manuscripts) shows how to use one saved coefficient in a regression table, plot and manuscript.
   For conversions, agree on the purpose and audience. Settle the adopted argument, claims and numbers in Markdown with definitions before their first use, then restructure the material for the target format. Follow [artifact writing](references/artifact-writing.md) to render slides and [paper workflow](references/paper-workflow.md) for papers and research pages.
4. Complete WRITING's finish review and deliver the answer or rendered artifact.


For long or explicitly versioned manuscripts, select `versioned_manuscript` or the existing `paragraph_execution_requested` condition. Follow [G1a](references/paragraph-workflow.md#g1a-versioned-writing-requirements-w1) and [G5](references/paragraph-workflow.md#g5-explicit-manuscript-identity-and-submission-metadata) to bind the author, reader, requirements, section design, result IDs and manuscript revision. For requested sentence-level records, use [G2a](references/paragraph-workflow.md#g2a-versioned-sentence-composition-and-import-w2): record intended function and evidence before generating text; imported manuscripts identify reported versus inferred intent. Use [G2b](references/paragraph-workflow.md#g2b-sentence-function-and-essential-passages) for the role of each sentence and non-prose block. Short passages retain the ordinary WRITING sequence.

For editorial revision, freeze the diagnosis before accepting a candidate under [G3a](references/paragraph-workflow.md#g3a-diagnose-the-detailed-manuscript-before-proposing-repairs) and [W5](references/paper-workflow.md#w5-integrate-and-revise). Compare the original and edited quantities, scope, confidence intervals and claim strength, attributed claims and source editions through [meaning comparison](references/revise.md#meaning-comparison). Explicitly requested old/new manuscript checks activate `manuscript_revision_check` and use [the integrated review](references/revise.md#explicit-integrated-finish-review-and-replay-r19r20) with `hooks/check.py revise-check`. Record author dispositions, recheck the changed version and use [W6](references/paper-workflow.md#w6-submission-and-referee-response) for release, keeping private annotations out of the submission.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- [compose](references/compose.md#compose): Compose academic prose and research materials from the adopted sources. For a manuscript with requested requirements, sentence intent and version history use the versioned manuscript procedure.
- [revise](references/revise.md#revise): Revise supplied prose for natural Japanese or spoken explanation. Use for requests to clarify meaning, remove translation artifacts, explain the point aloud or shorten the text. Use this operation also for explicitly requested manuscript revision comparison and its integrated finish check.
- [translate](references/translate.md#translate): Translate supplied prose into natural Japanese or English with source attribution under WRITING.
- [convert](references/convert.md#convert): Convert adopted content into a paper, slides, research site or requested format.
- [guidance](references/guidance.md#guidance): Explain a concrete writing decision and show the needed revision.
- [explain](references/explain.md#explain): Explain a paper, theory, institution, method or result through its question, mechanism, evidence and answer.
- [profile](references/profile.md#profile): An explicit request activates creation or revision of a reusable writing profile.
<!-- END GENERATED MODES -->
