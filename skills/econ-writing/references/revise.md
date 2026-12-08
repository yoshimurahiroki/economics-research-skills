# Revise economics prose

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-writing/references/revise.md SECTION` (its number or title).

- Revise
- Meaning comparison
- Evidence and review record
- Genre-specific preservation
  - Correspondence and honorifics
- Explicit integrated finish review and replay (R19–R20)
  - Run the review
  - Use the report and adjudicate
  - Iterate and verify
<!-- END GENERATED CONTENTS -->

## Revise

Use this procedure to revise supplied prose: natural Japanese, concise wording and spoken explanations. A revision preserves the adopted research content. A request to develop a new argument, change the estimand or convert a document to another structure goes to the matching research, composition or conversion operation.

1. **Select and bind the draft.** Recover the requested passage, the author's purpose, the intended reader, the genre and the authority for speaking or deciding. Use the available writing briefs and paragraph specifications, and bind each to its source and result IDs, scope and version. Preserve the original, the article's section order and any specified title, summary or frame. The import path of [G2a](paragraph-workflow.md#g2a-versioned-sentence-composition-and-import-w2) accepts newly supplied drafts. Record intent provenance as author report, editor inference or `unknown` according to the evidence. Record prospective intent from a pre-draft source.
2. **Revise a reader's difficulty.** Retrieve wording under [WRITING](../../../runtime/WRITING.md#2-japanese-wording-while-composing-and-revising) at the unit that changed. Identify the reader's difficulty with the actor, comparison, governing verb, reference, quantity or relation to the preceding sentence. Propose one wording that conveys the same claim, using the actual economic names and quantities. Preserve the writer's standpoint and unsettled statements. In a title, abstract, introduction or contribution paragraph, the reader also looks for the question, the answer and what the answer changes; read the passage against the [paper cards](../../econ-review/references/value.md#paper-cards) and carry them in the adopted content. Before splitting a sentence, confirm that the reason, purpose and conditions keep their scope.
3. **Cut.** Bracket each word, phrase and sentence whose deletion leaves the claim, its quantities, conditions, definitions and sources whole ([WRITING section 5](../../../runtime/WRITING.md#5-finish)), and read the passage with the brackets taken out. Delete what that reading shows to be surplus; a part whose deletion removes a quantity, condition, definition or source the reader needs stays in place. A sentence that resists every repair often goes as a whole once its neighbours carry its content (Zinsser 2001, ch. 3 and 10). A request to shorten a text starts with these cuts and compresses sentences after them.
4. **Compare meaning and function.** Compare the original and proposed version with the six-point review below. For drafts with a registered sentence ID and intent, use them with the source and claim IDs in the existing paragraph record. Read the previous and following sentence; check where a conditional, causal or concessive clause applies. Carry the earlier claim and source IDs to the resulting sentence IDs after a split or combination. Examine clause scope in the resulting text as well as the retained words.
5. **Match the evidence and settle edits.** Consult the fixed sources and the adopted results. Classify each edit as a wording repair, proposed fact supplement or correction. Sort confirmed evidence matches, unsupported or conflicting statements, intentionally unused values and questions from the author into their categories. Record candidate disposition and the reason separately from the edited text. Changes in results, definitions or identifying conditions require renewed adoption using their producing research procedure and reopening dependent passages. Preserve passages awaiting factual decisions until the author authorizes a decision supported by evidence.
6. **Finish.** Reconcile the section under [G3](paragraph-workflow.md#g3-integrate) and [paper workflow W5](paper-workflow.md#w5-integrate-and-revise), then use [WRITING's finish](../../../runtime/WRITING.md#5-finish). For studies with saved results, use the existing `Revision evidence` original/contract reference in the worksheet. Referee revisions follow [W6](paper-workflow.md#w6-submission-and-referee-response); cite the actual revision locations and reviewed evidence in each reply. For a request for edited text alone, retain the private editing record separately.

## Meaning comparison

State the initial meaning against each sentence or claim ID in the existing W2 intent and source/claim reference, and compare its counterpart after editing. Use [R3 correspondence](../../../harness/revision_diff.py) to relate old and new sentence or block IDs across splits, combinations, moves and unmatched sentences. For unregistered prose use the original positions as location references. The author can subsequently record a new intent in the existing state; keep the state unchanged while a candidate awaits a semantic decision.

| Test | Compare before and after |
| --- | --- |
| 1. Economic actor and roles | Actor, affected party, decision maker and the party reported as acting. Who bears the tax, who charges the price, who decides the study design? Preserve outer and embedded-clause actors, attribution and the relationship between them. |
| 2. Proposition and outcome | Predicate, economic outcome, target quantity, direction, polarity, contrast and mechanism. Classify a reversal of the economic proposition separately from a stylistic negative contrast. |
| 3. Population, comparison and conditions | Sample, assignment and analysis unit, treatment and comparator, period, baseline, quantification and scope of necessary or sufficient conditions. Preserve the scope of a parallel-trends condition, exclusion restriction, equilibrium condition or reason/purpose clause across sentence boundaries. |
| 4. Quantity and precision | Estimate and result ID, unit, label, specification, denominator, confidence interval or standard error, reported precision and displayed table row. Assess statistical precision and the strength of language used to describe a finding separately. |
| 5. Attribution and warrant | Source ID, version and location, exact quotation, author's claim and source's claim, observation/prediction/identified effect/conditional conclusion/policy recommendation. Protect causal identification and reported precision; record the original and revised claim type (association or asserted effect), result status (pending or final), eligibility or practical ability, and work status (planned or completed). |
| 6. Argument and purpose | The sentence function and relation to previous/next claim IDs: question, assertion, hypothesis, conclusion, reason, condition, contrast, example or request. Retain the role and scope of reasons and purposes even when moving or splitting sentences. |

For each of the six points, retain old and new IDs/positions, the evidence relied on and a judgment of `preserved`, `changed`, or `ambiguous`. Compare the actual text as well as its annotations. For a point absent from both versions, assess applicability and evidence availability. Assign `preserved` from an affirmative comparison of meaning, even for a report with zero mechanical candidates.

At detailed revision, use `claim_record.compare_revision_claims` on the correspondence returned by `revision_diff.compare_revisions`, with the existing annotations of the old and new sentences, the adopted claim records, the author and recipient context, and the decision references when they exist. Use aliases from explicit adoption records. Compare the following kinds in the same records:

- Polarity, actor/object/topic correspondence, newly introduced subjects, group-specific negation, question-to-assertion, claim kind and source attribution. Preserve the population of a wage effect for treated workers. Retain a candidate for author review for sentences with multiple plausible parses.
- Status, added emotional stance, promises and guarantees, new causal clauses, obligation and permission, `and`/`or`/exclusive choices, whole/part/universal quantification and conditions. A change from “estimated” to “identified” requires the adopted design; reporting a test as completed requires the actual task or result as evidence. A revision that deletes a hedge, caveat, limitation or a statement of a self-evident assumption and states the claim by number, object and period preserves the claim; it is the required direction under the regulated-expression definitions and passes.
- Knowledge and decision authority. An RA's account of a PI's decision, or a referee's statement about editorial acceptance, requires an actual decision or attributable source. Preserve the status of a recommendation as advice pending the decision maker's action. Name a previously implicit actor, citing the adopted evidence that identifies that actor.

A candidate's location, rule, confidence and basis supply evidence for review. Reordering the same clauses or using an explicit alias can preserve the claim; a scope that reads two ways, implicit actors or unfamiliar parsing go to review. Use `claim_record.review_revision_meaning` to record source-bound human judgments with the same correspondence and claims. Send demonstrated contradictions with accepted evidence to the existing checks. Record mechanical candidates and the author judgments ordinarily recorded in the paragraph review in separate fields.

An example of a scope-preserving split:

> Under parallel trends, the estimated effect on the treated group's employment rate is 2.6 percentage points.

A scope-preserving revision: “The design assumes parallel trends. Under this condition, we estimate an effect of 2.6 percentage points on the treated group's employment rate.” The second sentence must still depend on the first sentence's assumption ID. “The treated group's employment rate rises by 2.6%” changes the identification scope and the unit and risks changing the claim kind; preserve the original estimate and its conditions.

## Evidence and review record

This section describes the detailed record for a manuscript comparison that the author explicitly requests. An ordinary revision follows steps 1–6 and the meaning comparison above.

Use the evidence paths in [claims, coverage and requested re-review](result-artifacts.md#claims-coverage-and-requested-re-review). Use `research_evidence.compare_revision_evidence` with the existing research evidence contract and project root, the versioned revised manuscript and the R3 correspondence. Read the original `sources` and the corpus, and take the adopted identity and result bindings from their owners. Fix the source set via source ID, source version and hash, acquisition date, origin, source role and location (page/section, table cell, code line or exact span), with the excerpt hash. For a published version with changed content, add its own version and source reference and preserve the working paper record. Investigate identical or highly similar source and manuscript text before validating it as external evidence. Classify AI inferences as analysis and use original evidence as sources.

For data, match a value with its unit and label, result ID, specification, population/period and source location. A bare 2.6 requires unit and outcome evidence to confirm an effect of 2.6 percentage points. A LATE for compliers supports the complier estimand; an ATE of the same numerical magnitude requires evidence for its own population. Keep exact occurrences, compatible identity matches and confirmed bound results distinct. For figures or tables, preserve the input result key and display row/cell. Compare names and variable labels with the source metadata or text; classify unfamiliar names and ordinary technical terms separately. Record all unused selected values with their required or optional status. Optional robustness results can remain unused. Preserve the evidence type for scenario predictions, pending results and estimates from adopted specifications.

A fact-related edit has one of four dispositions in the review record:

| Disposition | Basis and action |
| --- | --- |
| `preserve` | The original statement is supported, or the revision is a wording change with the adopted meaning. Cite the relevant claim and evidence; leave the content unchanged. |
| `supplement` | An identified missing fact has a matching original passage or registered result, and the author has authorized supplying it within the adopted scope. Give that location, excerpt and reason alongside old/new sentence IDs. |
| `correct` | A specific contradiction with the adopted source or result is established and the author has authorized the correction. Record the wrong and corrected text and the source excerpt. A scientific change is re-adopted upstream. |
| `question` | Equivalence, scope, source or authorization requires a decision. Preserve the original, record the evidence or authorization needed and keep the proposed fact awaiting that decision. |

Use `source_metadata` and the supplied target/result context in the evidence comparison when such records exist; use its manifest hash and exact source locations in candidate decisions. Supplement or correction requires evidence of the fact and the author's authorization beyond a candidate word or numeric match. Store the manifest, decisions with reasons and reviewer/author authority, and questions awaiting decisions with the existing evidence and sentence/claim IDs for the revision, outside the public draft. Where a later review refers to those decisions, recover that same recorded version.

Record original statements awaiting results (e.g., “Standard errors are being computed”) separately from editor questions (e.g., what baseline supports the author's term “large”?). Preserve the former and seek evidence for the latter. For a vague increase, effect or mechanism, seek the outcome, actor, value, comparator/baseline, unit, precision and conditions from the adjacent text or the selected evidence. Use the evidence to answer the question; for missing information, record a specific question with the original and revised locations and the claim or policy choice at stake. Present identification/estimand and inference questions before expository questions; retain every question.

For a detailed review record, keep one row per relevant comparison, keyed to the old/new sentence and claim IDs and their source references. Use separate columns for methods and judgments. A row can record every method; mark each skipped method and its reason. For an ordinary brief wording edit, apply the same distinctions to the edited passage.

| Aspect | Mechanical candidates | Visual/meaning check | Author judgment | Skipped methods |
| --- | --- | --- | --- | --- |
| Values, units, precision, and labels | R3 quantity/identity and source matches | Compare result and text/table | Adopted result or explanation | Method and reason |
| Actor, polarity, population, and conditions | Claim comparison and original/revised spans | Read clause and its context | Adopted economic proposition and scope | Method and reason |
| Attribution and quotation | Source versions, locators and protected spans | Verify the original excerpt | Authorized interpretation or correction | Method and reason |
| Sentence function, formula, and structure | Sentence/heading/block correspondence and protections | Inspect the argument, displayed equation or rendered artifact | Approved structural or rhetorical change | Method and reason |

Mark skipped reviews as skipped. For a finish inspection requiring rendered pages, inspect them using the existing media workflow.

## Genre-specific preservation

Take the structure from exemplar documents of the same kind; `genre_structures.resolve_template` selects the typesetting template. Apply the explicitly selected or already sealed template and its `check_applicability` result: protected checks, required checks and exemption reasons. Reuse the genre and speech-function dictionaries. For a genre awaiting classification, preserve the original structure and use the common checks; conversion requires authorization. The following table specifies before/after invariants for existing genre IDs. Some forms (technical explanation, research diary) use the selected existing reading or narrative genre.

| Artifact (existing genre when applicable) | What must survive a revision |
| --- | --- |
| Paper or abstract (`paper`, `abstract`) | Question, compared groups, estimand, identification conditions, estimates, precision, units, claim type, source IDs and section order. Preserve the original observational or causal claim type. A change to a scientific premise reopens the corresponding results and cross-section references. |
| Beamer, Quarto or Marp slides (`seminar`, `short_talk`, `reading_deck`) | Frame and message IDs, required titles and user-selected summary frames, exhibit/table column and row labels, quantities, equations, citation markers and conditions attached to the result. Revise text in the frame; maintain its existing `label_message` structure. An authorized conversion can change structure through its own workflow. |
| Research funding or policy proposal (`proposal`, `memo`) | Who decides, the proposed and alternative actions, benefit, incidence, cost, duration, affected population, expected versus observed evidence and authorization status. Preserve the original approval, beneficiaries and commitment status. |
| Meeting and minutes (`research_meeting`, `research_update`) | Speaker, statement as proposal or adopted decision, decision-maker, task owner, deadline, and original chronological order for minutes. A requested new synthesis permits reordering; preserve the proposal or assigned-task status. |
| Replication procedure (`replication_readme`) | Seed, software versions, sample/estimand, prerequisite dependencies, command and execution order, step numbers, inputs and outputs. Use the actual reproduction manifest and README instructions. A condition governing a step remains attached to that step. |
| Technical or econometric explanation (e.g. `reading_notes`) | Parameter and variable names, package names, definitions of assumptions, equations, command arguments and code. Changing the IV first-stage instrument or cut-off requires a research-content revision. |
| Execution incident (`incident_report`) | Observation time, event time, observed and expected output/error, execution stage, order and suspected versus demonstrated cause. Record the original status of a memory or convergence explanation (hypothesis or demonstrated failure mechanism). |
| Formal institutional or permission document (`institution_note`) | Primary legal or institutional source and clause, promulgation versus effective date, eligibility, exceptions, required versus discretionary actions, defined terms and exact quoted provisions. Preserve the reference period of the applicable edition. |
| Research requests and referee communications (`coauthor_request`, `referee_correspondence`, `referee_report`) | Authorized writer and recipient, target of the request, completion and planned-work status, deadlines, counts, result references and response locations. A referee's recommendation and an editor's decision are distinct. See the correspondence rule below. |
| Research diary or essay (`public_column` or selected narrative form) | Speaker and personal account, sequence of observation, source citation and distinction among observed cases, hypothetical cases and personal interpretation. Preserve the population of the author's experience and the original scope of claims. |

Keep the user-specified heading, section and summary/page unchanged in order and identity. Preserve structured frame labels, required and fixed passages, equations, commands, and references in the R3 comparison. A request to change the research artifact's structure (for example, extracting a section for a different audience) uses the composition or conversion operation.

### Correspondence and honorifics

Use the sender, author role, recipient role and authority from the W1 brief with their provenance. Check a known name and title against the specified addressee and actual decision or assigned task. For a discrepancy, show the old/new salutation and task or actor, cite the authorized record and ask about the discrepancy. Replace a person or institution name from verified evidence. Respect the exact source or quote when reproducing a third-party statement.

When editing Japanese correspondence with a known recipient, choose the honorific according to the direction of the act: respectful forms for the recipient's act (「先生がご覧になる」), humble forms for the sender's act directed to the recipient (「先生の結果を拝見する」). Apply the honorific once, to the correct actor. For a relationship awaiting clarification, retain the original form of address and ask before changing its register. For example, correct a request that mistakenly uses a humble form for the recipient's review of materials by using the respectful imperative for that act (「資料を拝見してください」becomes「資料をご覧ください」). Preserve the deadline and existing promises, apologies, agreements, offers and guarantees. Classify a change confined to honorific marking as a style candidate; a changed actor, decision or request is separately an authority or meaning candidate. Retain the existing closing, gratitude, concern, request force and deadline.

## Explicit integrated finish review and replay (R19–R20)

Use the existing finish owner for an explicitly requested manuscript review. Ordinary answers and the existing worksheet `Revision evidence` checks retain their original routes. The review reads both manuscripts and returns candidates; manuscript rewriting, comment acceptance and dictionary updates remain with their existing operations.

### Run the review

From the project root, invoke the existing hook with a UTF-8 JSON request. With `--request work/revision-input.json`, the same request is read from the named file; otherwise supply JSON on standard input.

```sh
python3 hooks/check.py revise-check --root . --output work/revision-review.json < work/revision-input.json
```

Example request for an IV manuscript, using the original and draft files and an already adopted result contract (the file contains the existing fixed/result bindings used by `revision_matches`):

```json
{
  "original": "work/iv-original.md",
  "draft": "work/iv-revised.md",
  "contract": "work/adopted-results.json",
  "genre": "paper",
  "profile": "specialist",
  "sources": {"estimate": "data/iv-table.md"},
  "options": {
    "source_metadata": {
      "estimate": {
        "version": "table-1-v2",
        "origin": "research-record",
        "role": "evidence",
        "retrieved_at": "2026-11-26",
        "locator": {"kind": "table-cell", "value": "2SLS, employment"}
      }
    }
  },
  "timeout": 90,
  "max_attempts": 2
}
```

- `original`, `draft` and each source accept a path or an object with `path` and optional byte `sha256`. Paths under the project’s data and work roots, and under explicitly authorized manuscript `libraries`, pass the existing read-only review path check. JSON contracts and their referenced results must belong to the project. Use article inputs from permitted manuscript and data locations, excluding hidden files and settings paths. Read private writing state through the existing ParagraphRun or explicit R5 registration.
- Supply `evidence_contract` (an existing research-evidence JSON object or path) to use the adopted source, result, claim and corpus bindings. With ordinary source files, supply the original source information as `options.source_metadata`; the comparison then uses the existing evidence owner. Treat a matching value as a candidate pending estimand confirmation. For a source observation with missing source metadata, the R5 transient diagnostic records partial coverage. For a request with zero source references, the evidence check records skipped status.
- Use `options.old_units` and `options.new_units` for existing versioned units/claim IDs and raw spans, and the existing R4 `old_annotations`, `new_annotations`, `adopted_claims`, `aliases`, `brief`, `decision_refs` and source `target_context` when available. Use actual author-approved annotations from the existing record. The request accepts template selection and required headings under `options`. Both lint calls use the same genre, profile, vocabulary and field.
- A request with `{"original":{"body":"…"},"draft":{"body":"…"},"preserve":false}` runs transiently, leaving the persistent manuscript and sidecar stores unchanged. A body can also have a `name` such as `review.tex` to select the parser. Inline source bodies participate in the transient observation; a file-backed evidence contract is required for version-pinned source/result comparison. The returned JSON contains private excerpts; handle it as private research material. Replay requires retained inputs and a saved sidecar.
- `paragraph_state` selects the existing validated and current ParagraphRun checkpoint. Its compiled manuscript or exact W6 rendered output must match the draft for release. The current output spans provide the versioned unit IDs; supply `original_unit_revision` to read an older W6 unit version. Alternatively, `registration: {"task_id":"paper-review","registration_id":"…"}` selects an active R5 registration in the existing task store (optionally `store` under `.agents/state/`). Its fixed original, draft and sources are the input defaults; for an in-place edit or previous-body registration, read the pinned original snapshot; the registration supplies the deadline and run limit. A separately supplied path must match the registered bytes. For a manuscript outside the default roots, explicitly authorize its containing library. Use the existing R5 `revision check` with actual task receipt keys; store its verification result in the R5 task receipt and the combined review result in the review report.
- Use `--fail-on block` (default) for registered contradictions, `--fail-on review` for all review candidates, or `--fail-on none` for diagnostic execution. Use `--format text` for a short human-readable index; the JSON sidecar retains the complete data. Exit 0 means the requested machine execution/threshold was met, 1 indicates a failed threshold, and 2 indicates invalid input, error, partial required coverage or failed replay. Scientific acceptance requires its own judgment.

The complete JSON receipt is `ers-revision-review-v1`. It records run, attempt, document/revision, input byte hashes, rule/dependency hashes, detector result and status (`executed`, `partial`, `skipped`, `timeout`, `error`), coverage, indexed candidates and adjudication. The time budget is shared across successive detectors. Partial execution preserves observations already returned by independent detectors and identifies skipped dependent detectors. The original/draft rule counts use the same conditions; null marks an unchecked side. Treat the counts as mechanical observations and assess writing quality separately.

For an already used worksheet finish, add the explicit option:

```sh
python3 hooks/check.py finish work/topic.md --session SESSION \
  --revise-check work/revision-input.json \
  --revision-output work/revision-review.json < work/iv-revised.md
```

The finish body after its existing prose processing must equal the reviewed draft (except terminal line endings). Correct the stored draft and rerun for a mismatch. A legacy saved result mismatch still blocks finish. When both checks refer to identical bytes and the same legacy contract, use the same comparison result. For reproducible inputs, the ordinary finish receipt references the private review sidecar (by default next to the answer, or the specified `--revision-output`); changing its input or applicable dependency invalidates that finish receipt. A failed explicit finish returns its detailed report and preserves the old answer and sidecar. Review starts on an explicit option; ordinary finish retains its original route.

### Use the report and adjudicate

Read `candidate_index` in order: causal/claim relations, quantities, scope/population, and expression/structure. The index names the detector, native candidate ID, report ID, old/new source locations, sentence numbers and available claim IDs. `high_importance_changes` is a short list, while `changes` and the difference detector's full `hunks` and `unified_diff` cover the entire manuscript and its protected blocks. Open the candidate's `detail_path` to inspect the original result and the associated hunk IDs. Record a numerical change to an adopted result separately from a machine suggestion about a conditional phrase. A source match, an inferred meaning risk, a confirmed contradiction and a reviewed author decision have different warrants.

Use the same candidate ID in the existing versioned review comment of [Versioned editorial revision](paper-workflow.md#versioned-editorial-revision), attached to the appropriate unit, requirement or design generation. A current rejection of a draft expression candidate is projected as `adjudication.kept_candidates` with the native ID, rule, place, reason, evidence and comment decision hash. Identify the specialist meaning when retaining a term (e.g., the complier population of LATE versus the full population of ATE). Keep the decision specific to the current review; changing the target generation or reopening its comment removes its current disposition. Use that section's existing operations for acceptance, rejection, corrections, cancellation and recheck; retain their versioned decisions for the specific candidate. The combined report records scientific approval and machine completion as separate states; scientific approval requires an author decision.

In the existing [work report](../../../runtime/REPORT.md), put the compact index, execution coverage, quantity/source findings and author questions in the work/result rows, and cite the private JSON sidecar path and report/version hash in the evidence and saved state rows. Keep private sentence intent, comment history and the full diff in the private review record. The W6 release workflow can use `hooks/check.py`'s `revision_receipt_provider(root, report)` callable with `ParagraphRun.packet` or `export_record`. It projects the existing four-field receipt for a current report whose version digest matches the adopted revision input of the run and whose actual draft matches the compiled manuscript. Apply W6's author checklist separately.

### Iterate and verify

For each further review, set `previous` to the preceding review sidecar. Retain the run ID and advance its attempt for changed draft bytes; repeating the same draft bytes preserves the attempt. A changed origin starts a new review series. Apply the expiry or maximum revision count from the explicit request or existing registration's terms. The report's `next_operation` is `check`, `revise`, `verify` or `author-review`. An expired or exhausted review returns control to the author for a decision. Changes in estimates, scope or identification conditions that affect an adopted decision require reopening that research decision.

Replay a file-backed receipt and preserve the manuscript and its prior report:

```sh
python3 hooks/check.py revise-check --root . --replay work/revision-review.json
```

The review checks its checksum, input hashes, selected dictionary fingerprints and detector implementation dependencies, and the current ParagraphRun binding when present. It reports stale inputs/dependencies separately from changed detector results. When current, replay uses the same saved inputs and compares deterministic fields, excluding elapsed time. A mismatch names JSON paths; a missing input, stale source, partial execution or changed result requires renewed evidence to confirm preserved meaning. Keep the previous immutable version and report when the next version is reviewed.
