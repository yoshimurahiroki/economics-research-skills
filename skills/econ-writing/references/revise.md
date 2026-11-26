# Revise economics prose

## Revise

Use this procedure for revision of supplied prose, including natural Japanese, concise wording and spoken explanations. A revision preserves the adopted research content. A request to develop a new argument, change the estimand or convert a document to another structure uses the corresponding research, composition or conversion operation.

1. **Select and bind the draft.** Recover the requested passage, the author's purpose, the intended reader, the genre and the authority for speaking or deciding. Use the existing writing brief, paragraph specifications, source and result IDs, scope and version bindings when available. Preserve the original, the article's section order and any specified title, summary or frame. A newly supplied draft can use the import path of [G2a](paragraph-workflow.md#g2a-versioned-sentence-composition-and-import-w2); the author's reported intent, an editor's inference and an unknown intent have different origins. Do not infer a prospective intent after reading the draft.
2. **Revise a reader's difficulty.** Retrieve wording under [WRITING](../../../runtime/WRITING.md#2-borrow-japanese-wording-while-composing-and-revising) at the unit that changed. Identify what a reader cannot identify (actor, comparison, governing verb, reference, quantity, relation to the preceding sentence). Propose one wording that conveys the same claim, using the actual economic names and quantities. Preserve the writer's standpoint and unsettled statements. Split a sentence only when the reason, purpose and conditions retain their scope.
3. **Compare meaning and function.** Compare the original and proposed version with the six-point review below. If a draft has registered sentence ID and intent, use them with the source and claim IDs in the existing paragraph record. Read the previous and following sentence; check where a conditional, causal or concessive clause applies. A split or merge carries the earlier claim and source IDs to the resulting sentence IDs; inclusion of the words alone does not prove the scope was preserved.
4. **Match the evidence and settle edits.** Consult the fixed sources and the adopted results. Distinguish a wording repair from a proposed fact supplement or correction. Account for confirmed evidence matches, unsupported or conflicting statements, intentionally unused values and the author's unresolved questions. Record candidate disposition and the reason separately from the edited text. If the results, definitions or identifying conditions themselves change, re-adopt them using their producing research procedure and reopen dependent passages. Preserve all passages with unresolved facts until a supported and authorized decision is available.
5. **Finish.** Reconcile the section under [G3](paragraph-workflow.md#g3-integrate) and [paper workflow W5](paper-workflow.md#w5-integrate-and-revise), then use [WRITING's finish](../../../runtime/WRITING.md#5-finish). For studies with saved results, use the existing `Revision evidence` original/contract reference in the worksheet. Referee revisions follow [W6](paper-workflow.md#w6-submission-and-referee-response); link each reply to actual revision locations and the reviewed evidence. Honor a request for only the edited text: retain the private editing record separately.

## Meaning comparison

State the initial meaning against each sentence or claim ID in the existing W2 intent and source/claim reference, and compare its counterpart after editing. Use [R3 correspondence](../../../harness/revision_diff.py) to relate old and new sentence or block IDs, including splits, merges, moves and unmatched sentences. For unregistered prose use the original positions; do not treat a position as a stable ID. The author may subsequently record a new intent in the existing state. A candidate for a semantic change does not revise that state.

| Test | Compare before and after |
| --- | --- |
| 1. Economic actor and roles | Actor, affected party, decision maker and the party reported as acting. Who bears the tax, who charges the price, who decides the study design? Preserve outer and embedded-clause actors, attribution and the relationship between them. |
| 2. Proposition and outcome | Predicate, economic outcome, target quantity, direction, polarity, contrast and mechanism. Distinguish an economic proposition's reversal from a stylistic negative contrast. |
| 3. Population, comparison and conditions | Sample, assignment and analysis unit, treatment and comparator, period, baseline, quantification and scope of necessary or sufficient conditions. Preserve the scope of a parallel-trends assumption, exclusion restriction, equilibrium condition or reason/purpose clause even if the relevant condition moves to another sentence. |
| 4. Quantity and precision | Estimate and result ID, unit, label, specification, denominator, confidence interval or standard error, uncertainty and displayed table row. Separate statistical precision from the strength of language used to describe a finding. |
| 5. Attribution and warrant | Source ID, version and location, exact quotation, author's claim and source's claim, observation/prediction/identified effect/conditional conclusion/policy recommendation. Protect causal identification and uncertainty; distinguish association from an asserted effect, a provisional from a final result, eligibility from practical ability, planned work from completed work. |
| 6. Argument and purpose | The sentence function and relation to previous/next claim IDs: question, assertion, hypothesis, conclusion, reason, condition, contrast, example or request. Retain the role and scope of reasons and purposes even when moving or splitting sentences. |

For each of the six points, retain old and new IDs/positions, the evidence relied on and a judgment of `preserved`, `changed`, or `ambiguous`. Compare the actual text as well as its annotations: unchanged metadata alone is not proof of unchanged meaning. Check whether a point not expressed in either version is inapplicable or unknown, and do not certify it as preserved solely because no rule fired.

At detailed revision, use `claim_record.compare_revision_claims` on the correspondence returned by `revision_diff.compare_revisions`, with the existing old/new sentence annotations, adopted claim records, author and recipient context and decision references when they exist. Include any explicitly adopted aliases, not inferred name substitutions. Compare the following kinds in the same records:

- Polarity, actor/object/topic correspondence, newly introduced subjects, group-specific negation, question-to-assertion, claim kind and source attribution. A wage effect for treated workers does not become a wage effect for all workers. If a sentence can be parsed in more than one way, retain a candidate for author review.
- Certainty, limitations, status, added emotional stance, promises and guarantees, new causal clauses, obligation and permission, `and`/`or`/exclusive choices, whole/part/universal quantification and conditions. A change from “estimated” to “identified” requires the adopted design; an author can describe a test as completed only if the actual task or result supports that description.
- Knowledge and decision authority. An RA's account of a PI's decision, or a referee's statement about editorial acceptance, requires an actual decision or attributable source. A recommendation does not confer authority to decide. Insert a previously implicit actor only when the adopted evidence identifies it.

A candidate's location, rule, confidence and basis are evidence for review, not a settled meaning judgment. Reordering the same clauses or using an explicit alias can preserve the claim; unclear scope, implicit actors or unfamiliar parsing require review. Use `claim_record.review_revision_meaning` to associate source-bound human judgments with the same correspondence and claims. Send only demonstrated contradictions with accepted evidence to the existing checks. Keep mechanical candidates separate from the author judgments ordinarily recorded in the paragraph review.

An example of a scope-preserving split:

> 平行トレンドを仮定すると、処置群の就業率への効果は2.6パーセントポイントと推定される。

One possible revision: “平行トレンドを仮定する。この仮定の下で、処置群の就業率への効果を2.6パーセントポイントと推定する。” The second sentence must still depend on the first sentence's assumption ID. “処置群の就業率は2.6%上がる” changes the identification scope, the unit and potentially the claim kind; it is not a shorter expression of the adopted estimate.

## Evidence and unresolved record

Use the evidence paths in [claims, coverage and requested re-review](result-artifacts.md#claims-coverage-and-requested-re-review). Use `research_evidence.compare_revision_evidence` with the existing research evidence contract and project root, the versioned revised manuscript and the R3 correspondence. Read the original `sources`, corpus, adopted identity and result bindings through their owners. Fix the source set via source ID, source version and hash, acquisition date, origin, source role and location (page/section, table cell, code line or exact span), with the excerpt hash. If a newly available published version differs from the working paper, add its distinct version and source reference; do not overwrite the original recording. The revised manuscript and source set have different roles; identical or highly similar source and manuscript text should be investigated before treating it as outside evidence. AI inferences are not sources.

For data, match a value with its unit and label, result ID, specification, population/period and source location. A bare 2.6, even if the source contains that number, does not confirm an effect of 2.6 percentage points. A LATE for compliers does not support an ATE of the same numerical magnitude. Keep exact occurrences, compatible identity matches and confirmed bound results distinct. For figures or tables, preserve the input result key and display row/cell. Compare names and variable labels with the source metadata or text, and distinguish an unfamiliar name from an ordinary technical term. Record all unused selected values, distinguishing required from optional values; mere omission of an optional robustness result is not an error. A scenario prediction, a provisional value and an estimate from an adopted specification carry different warrants.

A fact-related edit has one of four dispositions in the review record:

| Disposition | Basis and action |
| --- | --- |
| `preserve` | The original statement is supported, or the revision is a wording change with the adopted meaning. Cite the relevant claim and evidence; leave the content unchanged. |
| `supplement` | An identified missing fact has a matching original passage or registered result, and the author has authorized supplying it within the adopted scope. Give that location, excerpt and reason alongside old/new sentence IDs. |
| `correct` | A specific contradiction with the adopted source or result is established and the author has authorized the correction. Record the wrong and corrected text and the source excerpt. A scientific change is re-adopted upstream. |
| `question` | Equivalence, scope, source or authorization is uncertain. Preserve the original, record what would resolve the question, and do not manufacture the missing fact. |

Use `source_metadata` and the supplied target/result context in the evidence comparison when such records exist; use its manifest hash and exact source locations in candidate decisions. A candidate word or numeric match cannot authorize a supplement or correction. Store the manifest, decisions with reasons and reviewer/author authority, and the unresolved questions with the existing evidence and sentence/claim IDs for the revision, outside the public draft. Where a later review refers to those decisions, recover that same recorded version.

Distinguish an original unresolved assertion (e.g., “標準誤差は算出中”) from a new editing uncertainty (e.g., the author says the effect is “large” but its baseline is unclear). Do not remove the former or fabricate a replacement for the latter. For a vague increase, effect or mechanism, seek the outcome, actor, value, comparator/baseline, unit, precision and conditions from the adjacent text or the selected evidence. Connect what is found to the question; where the information is missing, record a specific question with the original and revised locations and the claim or policy choice that could change. Present identification/estimand and inference questions before expository questions; retain every question, without a top-three cutoff.

For a detailed review record, keep one row per relevant comparison, keyed to the old/new sentence and claim IDs and their source references. Use separate columns for methods and judgments. A row may have all methods; a row where a method was not run records that fact. For an ordinary brief wording edit, use the same distinctions on the edited passage without registering unrelated material.

| Aspect | Mechanical candidates | Visual/meaning check | Author judgment | Not executed |
| --- | --- | --- | --- | --- |
| Values, units, precision, and labels | R3 quantity/identity and source matches | Compare result and text/table | Adopted result or explanation | Method and reason |
| Actor, polarity, population, and conditions | Claim comparison and original/revised spans | Read clause and its context | Adopted economic proposition and scope | Method and reason |
| Attribution and quotation | Source versions, locators and protected spans | Verify the original excerpt | Authorized interpretation or correction | Method and reason |
| Sentence function, formula, and structure | Sentence/heading/block correspondence and protections | Inspect the argument, displayed equation or rendered artifact | Approved structural or rhetorical change | Method and reason |

A zero candidate count does not establish preserved meaning, and a review not performed is not a passed review. If the requested finish inspection requires rendered pages, inspect them using the existing media workflow.

## Genre-specific preservation

Use [the existing genre registry](../../../registry/genre_structures.json) and `genre_structures.resolve_template` to select the structure. Apply the explicitly selected or already sealed template and its `check_applicability` result, including protected checks, required checks and exemption reasons. Do not duplicate the genre or speech-function dictionaries. If the genre is unknown, preserve the original structure and use the common checks; an observed document form is not authorization for a conversion. The following table adds before/after invariants to the selected structure; it does not define new genre IDs. Some forms (technical explanation, research diary) use the selected existing reading or narrative genre.

| Artifact (existing genre when applicable) | What must survive a revision |
| --- | --- |
| Paper or abstract (`paper`, `abstract`) | Question, compared groups, estimand, identifying assumptions, estimates, precision, units, claim type, source IDs and section order. An observed association does not become an identified causal effect. A change to a scientific premise reopens the corresponding results and cross-section references. |
| Beamer, Quarto or Marp slides (`seminar`, `short_talk`, `reading_deck`) | Frame and message IDs, required titles and user-selected summary frames, exhibit/table column and row labels, quantities, equations, citation markers and conditions attached to the result. Revise text in the frame; maintain its existing `label_message` structure. An authorized conversion can change structure through its own workflow. |
| Research funding or policy proposal (`proposal`, `memo`) | Who decides, the proposed and alternative actions, benefit, incidence, cost, duration, affected population, expected versus observed evidence and authorization status. Do not add approval, expand the intended beneficiaries or imply a binding guarantee. |
| Meeting and minutes (`research_meeting`, `research_update`) | Speaker, statement as proposal or adopted decision, decision-maker, task owner, deadline, and original chronological order for minutes. Reorder a new synthesis only if requested; do not edit a proposal into an assigned task. |
| Replication procedure (`replication_readme`) | Seed, software versions, sample/estimand, prerequisite dependencies, command and execution order, step numbers, inputs and outputs. Use the actual reproduction manifest and README instructions. A condition governing a step remains attached to that step. |
| Technical or econometric explanation (e.g. `reading_notes`) | Parameter and variable names, package names, definitions of assumptions, equations, command arguments and code. In an explanation of the IV first stage, a changed instrument or cut-off is not a stylistic correction. |
| Execution incident (`incident_report`) | Observation and event time (distinguish them), observed vs expected output/error, execution stage, order and suspected versus demonstrated cause. An interim guess about memory or convergence is not an established failure mechanism. |
| Formal institutional or permission document (`institution_note`) | Primary legal or institutional source and clause, promulgation versus effective date, eligibility, exceptions, required versus discretionary actions, defined terms and exact quoted provisions. Preserve the reference period of the applicable edition. |
| Research requests and referee communications (`coauthor_request`, `referee_correspondence`, `referee_report`) | Authorized writer and recipient, target of the request, completion and planned-work status, deadlines, counts, result references and response locations. A referee's recommendation and an editor's decision are distinct. See the correspondence rule below. |
| Research diary or essay (`public_column` or selected narrative form) | Speaker and personal account, sequence of observation, source citation and distinction among observed cases, hypothetical cases and personal interpretation. Do not generalize the author's experience into a claim about the entire population. |

In addition, keep the user-specified heading, section and summary/page unchanged in order and identity. Preserve structured frame labels, required and fixed passages, equations, commands, and references in the R3 comparison. A change to the research artifact's structure (for example, extracting a section for a different audience) is a separate composition or conversion, not an implicit wording edit.

### Correspondence and honorifics

Use the sender, author role, recipient role and authority from the W1 brief, including their provenance. Check a known name and title against the specified addressee and actual decision or assigned task. If these differ, show the old/new salutation and task or actor, link to the authorized record and ask about the discrepancy. Do not replace a person or institution by guessing its name. Respect the exact source or quote when reproducing a third-party statement.

When editing Japanese correspondence with a known recipient, choose the honorific according to the direction of the act: 尊敬語 for the recipient's act (“先生がご覧になる”), 謙譲語 for the sender's act directed to the recipient (“私は先生の結果を拝見する”). Do not apply honorifics to the wrong actor or double them. If the relationship is unknown, retain the original form of address and ask before changing its register. A correction such as “資料を拝見してください” to “資料をご覧ください” preserves the request if the recipient is the actor. Neither a softer deadline nor a new promise, apology, agreement, offer or guarantee follows from such a correction. A change in honorific marking alone is a style candidate; a changed actor, decision or request is separately an authority or meaning candidate. Retain the existing closing, gratitude, concern, request force and deadline rather than inventing them.

## Explicit integrated finish review and replay (R19–R20)

Use the existing finish owner for an explicitly requested manuscript review. Ordinary answers and the existing worksheet `Revision evidence` checks retain their original routes. The review does not rewrite either manuscript, accept a comment or add a term to a dictionary.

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

- `original`, `draft` and each source may be a path or an object with `path` and optional byte `sha256`. The project’s data/work roots and explicitly authorized manuscript `libraries` use the existing read-only review path check. JSON contracts and their referenced results must belong to the project. Hidden files and settings paths are not article inputs. A private writing state is read only via the existing ParagraphRun or explicit R5 registration.
- Supply `evidence_contract` (an existing research-evidence JSON object or path) to use the adopted source, result, claim and corpus bindings. With ordinary source files, supply the original source information as `options.source_metadata`; the comparison then uses the existing evidence owner. A matching value by itself is a candidate, not confirmation of an estimand. Without source metadata the source-only observation uses the R5 transient diagnostic and is partial; without any source reference the evidence check is skipped, not asserted to have passed.
- Use `options.old_units` and `options.new_units` for existing versioned units/claim IDs and raw spans, and the existing R4 `old_annotations`, `new_annotations`, `adopted_claims`, `aliases`, `brief`, `decision_refs` and source `target_context` when available. Do not infer an author-approved annotation from the sentence text. The template selection and required headings can be passed under `options`. Both lint calls use the same genre, profile, vocabulary and field.
- A request with `{"original":{"body":"…"},"draft":{"body":"…"},"preserve":false}` uses no persistent manuscript copy or review sidecar. A body can also have a `name` such as `review.tex` to select the parser. Inline source bodies participate in the transient observation; a file-backed evidence contract is required for version-pinned source/result comparison. The returned JSON contains private excerpts; handle it as private research material. Nonretained inputs cannot produce a replayable sidecar.
- `paragraph_state` selects the existing validated and current ParagraphRun checkpoint. Its integrated manuscript or exact W6 rendered output must match the draft for release. The current output spans provide the versioned unit IDs; supply `original_unit_revision` to read an older W6 unit version. Alternatively, `registration: {"task_id":"paper-review","registration_id":"…"}` selects an active R5 registration in the existing task store (optionally `store` under `.agents/state/`). Its fixed original, draft and sources are the input defaults; for an in-place edit or previous-body registration, read the pinned original snapshot rather than the edited path; the registration supplies the deadline and run limit. A separately supplied path must match the registered bytes. For a manuscript outside the default roots, explicitly authorize its containing library. Use the existing R5 `revision check` with actual task receipt keys, not the integrated report as a fabricated verification result.
- Use `--fail-on block` (default) for registered contradictions, `--fail-on review` for all review candidates, or `--fail-on none` for diagnostic-only execution. Use `--format text` for a short human-readable index; the JSON sidecar retains the complete data. Exit 0 means the requested machine execution/threshold was met, 1 indicates a failed threshold, and 2 indicates invalid input, error, partial required coverage or failed replay. Never equate exit 0 with scientific acceptance.

The complete JSON receipt is `ers-revision-review-v1`. It records run, attempt, document/revision, input byte hashes, rule/dependency hashes, detector result and status (`executed`, `partial`, `skipped`, `timeout`, `error`), coverage, indexed candidates and adjudication. The shared time budget includes successive detectors. Partial execution preserves observations already returned by independent detectors and identifies dependent detectors that were not run. The original/draft rule counts use the same conditions; null means the relevant side was not checked. The counts are not a measure of writing quality.

For an already used worksheet finish, add the explicit option:

```sh
python3 hooks/check.py finish work/topic.md --session SESSION \
  --revise-check work/revision-input.json \
  --revision-output work/revision-review.json < work/iv-revised.md
```

The finish body after its existing prose processing must equal the reviewed draft (except terminal line endings). Correct the stored draft and rerun if the finish body differs. A legacy saved result mismatch still blocks finish. When both checks refer to identical bytes and the same legacy contract, use the same comparison result. For reproducible inputs, the ordinary finish receipt references the private review sidecar (by default next to the answer, or the specified `--revision-output`); changing its input or applicable dependency invalidates that finish receipt. A failed explicit finish returns its detailed report without replacing the old answer or sidecar. A finish with no explicit option does not initiate review.

### Use the report and adjudicate

Read `candidate_index` in order: causal/claim relations, quantities, scope/population, and expression/structure. The index names the detector, native candidate ID, report ID, old/new source locations, sentence numbers and available claim IDs. `high_importance_changes` is a short list, while `changes` and the difference detector's full `hunks` and `unified_diff` cover the entire manuscript, including protected blocks. Open the candidate's `detail_path` to inspect the original result and the associated hunk IDs. A numerical change to an adopted result is distinct from a machine suggestion about a conditional phrase. A source match, an inferred meaning risk, a confirmed contradiction and a reviewed author decision have different warrants.

Use the same candidate ID in W19's existing versioned review comment, attached to the appropriate unit, requirement or design generation. A current rejection of a draft expression candidate is projected as `adjudication.kept_candidates` with the native ID, rule, place, reason, evidence and comment decision hash. Identify the specialist meaning when retaining a term (e.g., LATE for compliers rather than ATE for all units). Keep the decision specific to the current review; changing the target generation or reopening its comment removes its current disposition. Use W16/W19 for acceptance, rejection, corrections, cancellation and recheck; there is no additional R6 decision operation or general whitelist insertion. The integrated report indicates scientific approval separately; mechanical completion never supplies it.

In the existing [work report](../../../runtime/REPORT.md), put the compact index, execution coverage, quantity/source findings and remaining author questions in the work/result rows, and cite the private JSON sidecar path and report/version hash in the evidence and saved state rows. Do not put private sentence intent, comment history or the full diff into the public draft. The W6 release workflow can use `hooks/check.py`'s `revision_receipt_provider(root, report)` callable with `ParagraphRun.packet` or `export_record`. It projects the existing four-field receipt only when the report is current, the version digest matches the run's adopted revision input and the actual draft matches the integrated manuscript. It does not replace W6's author checklist.

### Iterate and verify

For each further review, set `previous` to the preceding review sidecar. The run is preserved and attempt advances; repeating the same draft bytes does not consume another revision iteration. A changed origin is a different review series. Only the explicitly supplied expiry or maximum revision count (or the existing registration's terms) applies. The report's `next_operation` is `check`, `revise`, `verify` or `author-review`. An expired or exhausted review is a handoff, not an accepted paper. Reopen a research decision upstream if a changed estimate, scope or identifying assumption requires it.

Replay a file-backed receipt without changing the manuscript or its prior report:

```sh
python3 hooks/check.py revise-check --root . --replay work/revision-review.json
```

The review checks its checksum, input hashes, selected dictionary fingerprints and detector implementation dependencies, and the current ParagraphRun binding if present. It reports stale inputs/dependencies separately from changed detector results. When current, replay uses the same saved inputs and compares deterministic fields, excluding elapsed time. A mismatch names JSON paths; a missing input, stale source, partial execution or differing result does not establish preserved meaning. Keep the previous immutable version and report when the next version is reviewed.
