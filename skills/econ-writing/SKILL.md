---
name: econ-writing
description: Composes, revises, translates, explains and formats economics papers, slides, memos, replies, referee reports and proposals beside exemplar documents, and creates writing profiles on request. Use when the deliverable is a text a person reads, such as a paper or section, a deck, a policy memo, a translation or a revision (論文, スライド, 資料, メモ, 書き直し).
---

# Economics writing

The stage reader delivers WRITING's Common core to every operation and the full recipes and exemplars (sections 1–5, native Japanese, publication recipes) to operations whose deliverable is a text: this skill's operations and any request that names a document genre. An analysis or a short reply follows the Common core.

1. Recover the requested artifact, audience, language and settled content. Complete new economic work through [ECONOMIST](../../runtime/ECONOMIST.md) steps 1–6, Economic priority and Requested work. Preserve supplied propositions when editing and deliver the strongest derived conclusion.
2. Settle the reader's question and the strongest adopted answer from worksheet sections 2 and 6. [W1](references/paper-workflow.md#w1-argument-sheet) holds the answer, its economic importance, the decisive evidence and the conditions; a short research memo or update holds the same minimum content. Record candidate claims and the package inference option in A4, adopted results, placement and revision rounds in A5, and minimal robustness in A6. Revise the answer when the evidence changes it. Keep one current storyline. Structure, exhibits and wording come from exemplar documents of the same kind that the writer reads through and keeps open while writing ([Imitate exemplar documents](../../runtime/WRITING.md#imitate-exemplar-documents)); profiles and templates supply typesetting only.
3. Compose from the adopted claim and its evidence under [Compose](references/compose.md#compose). Plan each section by its question, answer, evidence and place in the argument with the [paper workflow](references/paper-workflow.md). Write each part beside the corresponding parts of the exemplar documents under [WRITING](../../runtime/WRITING.md#imitate-exemplar-documents), and in Japanese write each sentence as a Japanese economist does under [native Japanese](../../runtime/WRITING.md#native-japanese-composition). Summarize another author's paper through the [claim record](references/explain.md#paper-readings).
   For slides and short text, use [artifact writing](references/artifact-writing.md) with exemplar decks and documents; the [models](references/models/README.md) are typesetting scaffolds. Give each body slide one question and its answer. Use [proposals](references/proposals.md) for firm proposals and pre-analysis plans.
   For tables and figures built from saved results, consult [result artifacts](references/result-artifacts.md). The [district study](../econ-data/references/empirical-study.md#use-saved-results-in-tables-figures-and-manuscripts) shows one saved coefficient used in a regression table, a plot and a manuscript.
4. Lay the completed draft beside its exemplar documents and read it as the intended reader under [W5](references/paper-workflow.md#w5-integrate-and-revise). Recover the answer from the opening, headings and decisive exhibits and compare it with the adopted claim, evidence and conditions. Use the chosen genre to review marked and free-form research documents, keeping the author's requested structure. Repair omitted or stale content first, then complete WRITING's finish review and deliver the answer or the rendered artifact. Execution IDs and the work history stay in the work record or the [work report](../../runtime/REPORT.md).

## Conversion

Converting adopted content into a paper, slides, a research site or another format starts from the purpose and the audience. Settle the argument, claims and numbers in Markdown, with each term defined before its first use, then restructure the material for the target format. When space runs short, split a comparison across units and keep its evidence with each unit. Render slides under [artifact writing](references/artifact-writing.md) and papers and research pages under the [paper workflow](references/paper-workflow.md).

## Long and versioned manuscripts

For a long or explicitly versioned manuscript, select `versioned_manuscript` or the existing `paragraph_execution_requested` condition. [G1a](references/paragraph-workflow.md#g1a-versioned-writing-requirements-w1) and [G5](references/paragraph-workflow.md#g5-explicit-manuscript-identity-and-submission-metadata) bind the author, reader, requirements, section design, result IDs and manuscript revision. For requested sentence-level records, [G2a](references/paragraph-workflow.md#g2a-versioned-sentence-composition-and-import-w2) records each sentence's function and evidence before text is generated, and an imported manuscript marks reported against inferred intent. [G2b](references/paragraph-workflow.md#g2b-sentence-function-and-required-passages) gives the role of each sentence and non-prose block. Short passages follow the ordinary WRITING sequence.

For editorial revision, freeze the diagnosis before accepting a candidate under [G3a](references/paragraph-workflow.md#g3a-diagnose-the-detailed-manuscript-before-proposing-repairs) and [W5](references/paper-workflow.md#w5-integrate-and-revise). Compare the original and edited quantities, scope, confidence intervals, claim strength, attributed claims and source editions through [meaning comparison](references/revise.md#meaning-comparison). An explicitly requested old/new manuscript check activates `manuscript_revision_check` and uses [the integrated review](references/revise.md#explicit-integrated-finish-review-and-replay-r19r20) with `hooks/check.py revise-check`. Record author dispositions, recheck the changed version and release through [W6](references/paper-workflow.md#w6-submission-and-referee-response), keeping private annotations out of the submission.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- [compose](references/compose.md#compose): Compose academic prose and research materials from the adopted sources. For a manuscript with requested requirements, sentence intent and version history use the versioned manuscript procedure.
- [revise](references/revise.md#revise): Revise supplied prose for natural Japanese or spoken explanation. Use for requests to clarify meaning, remove translation artifacts, explain the point aloud or shorten the text. Use this operation also for explicitly requested manuscript revision comparison and its integrated finish check.
- [translate](references/translate.md#translate): Translate supplied prose into natural Japanese or English with source attribution under WRITING.
- [convert](#conversion): Convert adopted content into a paper, slides, research site or requested format.
- [guidance](references/guidance.md#guidance): Explain a concrete writing decision and show the needed revision.
- [explain](references/explain.md#explain): Explain a paper, theory, institution, method or result through its question, mechanism, evidence and answer.
- [profile](references/profile.md#profile): An explicit request activates creation or revision of a reusable writing profile.
<!-- END GENERATED MODES -->
