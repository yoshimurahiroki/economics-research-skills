# Paragraph procedure

For one paragraph, a section or a long argument whose paragraphs depend on each other. The paper's content comes from the worksheet and the [paper procedure](paper-workflow.md); this file governs how each paragraph is built and connected. Text follows [WRITING](../../../runtime/WRITING.md).

## G1. Paragraph sheet

Fill one line per paragraph before writing it:

```
Para <n>:   reader's question → proposition (one) → evidence (saved result, derivation or source passage)
            → link to the next paragraph
```

Rules:

- **One proposition per paragraph.** A paragraph that needs two propositions becomes two paragraphs.
- **Evidence with the claim.** An estimate travels with its estimand, population, units, interval and comparison; a mechanism with the intermediate evidence or derivation; a magnitude with its baseline or allocation consequence; a group difference with its direct contrast; a joint diagnostic with its tested vector and reference distribution; welfare with its allocation, valuation and population weights.
- **Defined before used.** Work-specific terms, symbols and samples are defined before first use.

## G2. Compose

Select the paragraph move and the Japanese wording under [WRITING](../../../runtime/WRITING.md#the-exemplar-library).
Write from the paragraph sheet. Every sentence carries part of the proposition, its evidence or the link.

## G3. Integrate

1. Read the section through: each paragraph answers the question raised by the one before.
2. Reconcile actors, population, period, estimand, assumptions and numbers with the parent section and the worksheet.
3. Follow [W5 of the paper procedure](paper-workflow.md#w5-integrate-and-revise) to trace claims to the paragraphs that establish them and reopen passages when their evidence changes.

## G4. Delegated paragraphs

A paragraph written by a worker receives its sheet line, the neighboring paragraphs, the sources and saved results, and the fixed definitions ([TEAM](../../../runtime/TEAM.md)); the parent integrates it under G3.

## Command entry points

Use `harness/paragraph.py` and `harness/argument.py` for requested versioned composition and argument operations. Actual final artifacts and authorized destination returns establish delivery.

The default `single-agent-sequential` path writes source-bound paragraphs and assembles and substantively reviews the manuscript once. Its integrator outputs the finished paragraphs, joined text, input paragraph hashes and remaining concrete findings. Authorized wording repairs can be returned in that same operation. Source, specification, rule and dependency changes reopen the affected text through the existing state. The caller can select local review, argument review or assembly by section. Select `independent-subagent` for the existing independent review path; its observed worker identities and certification requirements remain attached to that selection.

To begin from saved results, add `research_results` to the existing writing brief:

```json
"research_results": {
  "root": "/absolute/project/root",
  "registry_path": "analysis/saved-results.json",
  "result_ids": ["specialist-did-r01"],
  "evidence_paths": {
    "specialist-did-r01": [
      ["diagnostics", "pretreatment_test"],
      ["inference", "p_values", "event_m1"]
    ]
  }
}
```

The existing `design` command locates this selection through `research_artifacts.composition_context(root, registry_path, result_ids=..., item_ids=..., gallery_path=..., evidence_paths=...)`. Add `gallery_path` and `item_ids` when the paragraph uses saved displays. Its architecture and specification callbacks receive named quantities, units, adopted definitions, producing references, selected evidence and display rows. The returned `sources` contain `result:<ID>` and selected `display:<ID>` entries with exact text hashes, structured content and original quantity keys or row indices.

`evidence_paths` maps a selected result ID to a nonempty list of distinct key paths relative to that record's `source_result`; each path is a nonempty list of nonempty strings. Each selected value is returned in `research_result.evidence` with its `keys`, original structured `value` and `source_reference`. That reference contains the registry `path`, `keys:["records", RESULT_ID, "source_result", ...]` and the selected value's `content_version`. The example supplies the saved joint test and the event-minus-one p value with their original shapes. The writer recovers their tested contrasts and interval family from the adopted design and selected source definitions, then borrows a corresponding consulted source passage to explain their relation in the manuscript with necessary adjustments. Select additional saved paths when that explanation requires their contents.

Pass the design output's `blueprint`, `specifications`, `sources` and `design_records` into the existing `ParagraphRun.create` input. The writer borrows the evidence-to-claim explanation from corresponding consulted source passages and adapts it to the saved evidence and target claim. Completed paragraphs retain these same sources for later section design and reuse. An initial sources file can contain `{}` when the brief supplies the selected results.

To design a requested section from completed body paragraphs, use the existing `design` entry with the saved run and explicit paragraph IDs:

```bash
python harness/paragraph.py design \
  --brief writing-brief.json --sources sources.json --rules writing-rules.json \
  --host host-adapter.py --author-id author --execution-kind single-agent-sequential \
  --reuse-state writing/paragraph-state.json \
  --reuse-paragraph results-main --reuse-paragraph mechanism \
  --output section-design.json
```

Use the actual paths and paragraph IDs from the project. The current brief retains the request, authority, reader, language, research type and section function. Both architecture and specification callbacks receive that brief and `completed_body`: the selected paragraphs' original text and specifications, supporting argument nodes, prerequisite relations, adopted exhibits, exact source spans, saved-result references and current version bindings. The canonical research question, answer and contribution stay fixed in the returned design. Use the paper guidance's research-type and section operations and corresponding consulted originals to express them in the requested language; use Japanese originals for Japanese.

Selection expands through the argument's supporting claims and incoming prerequisites and through each paragraph's `depends_on`. Reuse checks the current text, specification, sources, rules and dependencies of every selected paragraph and prerequisite. The ordinary path consults completed text through those bindings. The explicitly selected independent path also retains its completed independent review. A changed binding identifies the paragraph whose producing work must finish. Unrelated paragraphs stay outside `completed_body`. The design operation loads the saved run directly and writes its new design to the specified output. Resume events belong to the execution path.

For an existing Python caller, use `ParagraphRun.load(path, resume=False).composition_context(paragraph_ids)` to retrieve the same selected context. Pass the loaded run and `paragraph_ids` to `generate_blueprint` and `generate_specifications`; supply the current `brief` to the specification call. These operations consume the existing state and actual saved evidence.

## G1a. Versioned writing requirements (W1)

Use the current brief for short responses. For a long paper, policy report, referee response, or a requested versioned revision, extend that brief before the architecture callback. Continue to use the selected genre in the existing genre registry. Save the writing requirements with the blueprint; the ParagraphRun remains the owner of the contracts and their history.

Each reader axis records its value and its provenance. Keep the inferred audience separate from user instructions. For example:

```json
{
  "original_request": "Explain the IV estimate to policy staff.",
  "authority": "Use only the saved estimates and definitions.",
  "purpose": "Assess the reform.",
  "reader": "Policy staff",
  "audience_context": {
    "venue": {"value": "policy seminar", "provenance": "explicit", "source_ref": "request"},
    "channels": {"value": ["seminar handout", "working paper"], "provenance": "explicit", "source_ref": "request"},
    "audience_range": {"value": ["economists", "policy staff"], "provenance": "inferred", "source_ref": "seminar"},
    "knowledge_baseline": {"value": "introductory economics", "provenance": "explicit", "source_ref": "request"},
    "author_role": {"value": "researcher", "provenance": "explicit", "source_ref": "request"},
    "relationship": {"value": null, "provenance": "unknown", "source_ref": null}
  },
  "credited_author": "Principal investigator",
  "authorized_voice": "Report the adopted estimates and conclusions.",
  "experience_source_ids": ["author-statement"],
  "writer_id": "research-editor",
  "send_authority": "Draft only",
  "scope_items": [{
    "scope_id": "late",
    "estimand": "LATE",
    "population": "compliers",
    "period": "2018–2020",
    "non_scope": ["all residents"],
    "explanation_needed": true,
    "explanation_reason": "Readers may otherwise interpret LATE as ATE."
  }],
  "evidence_constraints": ["Instrument assignment for 2018–2020 only"],
  "outlet_constraints": ["Maximum 10 pages"],
  "private_notes": ["Robustness estimates await confirmation"],
  "requirements": [{
    "item_id": "effect",
    "text": "Report the identified local effect and its population.",
    "kind": "content",
    "provenance": "source",
    "source_ref": "iv-result",
    "reader_gain": "Understand which population the estimate identifies.",
    "scope_ids": ["late"]
  }, {
    "item_id": "length",
    "text": "Observe the ten-page limit.",
    "kind": "noncontent",
    "provenance": "user",
    "source_ref": "request",
    "reader_gain": "Meet the submission conditions."
  }]
}
```

Use actual admitted source IDs for source-derived requirements and experiences. The credited author is the person named in the manuscript; the existing run author_id and writer_id identify the executing actor. Neither attribution nor permission to write implies permission to submit. Do not add first-person experiences absent from the admitted author sources. Keep work notes out of the manuscript. A page limit does not establish a finding. If a requirement is unknown, use provenance `unknown` and a null source reference; do not invent a scientific conclusion to fill it.

`seal_requirements(brief, sources)` creates the first requirement revision. In the ordinary design command, `generate_blueprint` does this automatically when extended fields are supplied. `audience_review(requirements, explanation_reasons=..., alternatives=..., interactive=..., asked=...)` returns the frozen audience ID, version, allowed explanation operations and one consolidated set of choices if an uncertain audience would change the editing operation. Each choice has a label and operations list. In noninteractive execution or after the question has been asked, leave the uncertain axis unset or inferred and keep the original information and paragraph structure. Inference may protect phrasing and identify an explanation deficiency; it cannot authorize adding definitions or splitting sentences. When an explanation is explicitly requested, use only supplied definitions, keep estimands, terms, evidence and certainty intact, and write for adults. For an introductory model, explain the definition, budget constraint, choice and equilibrium in that order when the adopted logic follows that sequence.

An architecture paragraph adds `requirement_ids`, `scope_ids`, `predecessor_relation`, `audience_fields` (the axes that affect its explanation) and, when useful, `audience_explanation_reason`. An empty audience_fields list asserts that its explanation does not depend on those axes; omission treats all axes as relevant. Place a necessary scope boundary in `blueprint.scope_note_paragraph_ids`, a map from scope_id to the paragraph IDs that explain it. These paragraphs use the same scope IDs, and their specification's existing scope.excluded includes the corresponding non_scope. Record other exclusions in the brief without forcing them into the paper. For the IV example the effect paragraph explains that LATE applies to compliers; the standard-error paragraph retains the estimate and uncertainty without re-explaining the audience-specific boundary.

`requirement_coverage(blueprint)` returns requirement-to-paragraph IDs, unassigned content requirements, orphan paragraphs, unknown requirement IDs and scope conflicts. `seal_blueprint` refuses these structural errors. The existing argument graph and paragraph specifications still establish the claims, predecessor dependencies, source locations and inference. Explain each requirement's reader_gain in economic terms (identification, mechanism, falsifiable implication, quantity or policy choice). Assess the meaning of scope, evidence and uncertainty in the substantive paragraph/integration review; exact IDs and matching values do not establish economic validity. `check_outlet(requirements, satisfied=...)` checks noncontent and outlet requirements independently of claim coverage.

### Revising requirements

Obtain the current run and keep the adopted evidence and original request. Update the brief, then the design with a new version label and its specifications, then affected text. Use:

```python
old_binding = run.contract_binding("results-main")
change = run.update_requirements(
    revised_brief, revised_blueprint, revised_specifications,
    summary="Explain the identified population",
    reason="The policy staff audience was confirmed.",
    unit_bindings={"sentence-1": old_binding},
)
```

The return includes old and new requirement and design hashes, changed requirement IDs, affected paragraph IDs (including dependents), affected unit IDs and research_reassessment. Keep the frozen binding at sentence-intent time; it identifies the audience and its version, design and specification hashes, requirement IDs, scope IDs, proposition IDs, source versions and dependencies. When splitting a conditional sentence, carry the same scope and proposition binding to the resulting units until their own approved intents can be bound. Use `binding_status(paragraph_id, binding)` to distinguish a known historical version from current reuse eligibility, not an ID alone. The update also returns stale_unit_ids for previously bound units that already require review. Unchanged local design and source bindings remain usable with their original requirement/design versions; those versions stay in design_history. If a claim, identification scope or evidence changes, return through the existing research and argument procedures before rewriting from the re-adopted result. A reader or formatting change alone does not require re-estimation.

The matching CLI is `update --state PATH --kind requirements --input JSON`; the JSON contains brief, blueprint, specifications, summary, reason and optionally unit_bindings. The existing `update --kind blueprint` accepts the same summary/reason/unit_bindings for a versioned design. See the schema's WritingBrief, RequirementVersion, WritingBinding and DesignSnapshot definitions.

## G5. Explicit manuscript identity and submission metadata

For an authorized private record, identify the project root and its existing ignored work/ area. Register the manuscript without changing the original or editing Git settings:

```bash
python harness/paragraph.py documents --root PROJECT --action register \
  --state PARAGRAPH_STATE --manuscript paper.md --task-id iv-reform
python harness/paragraph.py documents --root PROJECT --action list
python harness/paragraph.py documents --root PROJECT --action identity --document-id DOCUMENT_ID
```

The index records only document_id, relative_path, run_id, revision and manuscript_sha256. The canonical private run is located at work/writing/DOCUMENT_ID/paragraph-state.json. Continue the existing run from that path after registration. `document_catalog_reference(root, document_id)` returns its registered revision, content hash, and ordinary catalog path/source reference; use the path with the existing `state.bind_paragraph_state(root, task, path)` for a research task. The identity API `run.document_identity(revision)` returns the document, run, task, request, manuscript and revision identities. Both body and raw-byte identities travel with the record; `run.manuscript_snapshot(revision)` retrieves its verified original bytes (base64), source copies and design-version hashes for revision review. A CRLF change can change bytes_sha256 and eol_sha256 while preserving body_sha256; Unicode minus, TeX and scientific whitespace are not normalized.

For an advance or rename, reread the index and pass the exact old entry as --expected ENTRY_JSON (or expected in register_document), document_id, summary and reason. Registration retries independent concurrent index writers; stale index entries and stale state saves are refused. It retains the old version and the admitted original source bytes and hashes in ParagraphRun, even if publishing the new index fails. A repeated initialization at the same path and revision is idempotent. Identical paper text in another task/run has a different document identity. Only use sources authorized for the current private research series. Explicitly unregister using `documents --action unregister --root PROJECT --document-id ID --expected ENTRY_JSON`; it removes only the index entry.

For drafts use `save_draft(root, relative_path, raw_bytes, revision)`, which creates a new filename ending in -draft-rN without replacing the original or a previous draft. To revise an actual original, pass that exact authorized edit_target and the expected original bytes_sha256. Register a new draft or adopted revision with the same document ID and previous entry. `record_manuscript` appends a version in the run using the previous revision_sha256 as parent; each later revision requires a brief summary and reason. Version titles aid navigation; compare the underlying source and manuscript hashes to assess the change.

Keep title, JEL codes, keywords, authors, acknowledgments, preregistration, disclosure, deadline and visibility outside manuscript prose in `run.update_metadata(metadata, summary=..., reason=...)` (CLI `update --kind metadata --input JSON`, keys metadata, summary and reason). The metadata and body hashes are independent. Retrieve only the fields needed by the selected genre or outlet through `run.submission_metadata(fields=..., revision=...)`. The default blind projection omits authors, acknowledgments, preregistration and disclosures that could identify authors. Use blind=False only for an authorized attributable version. This projects metadata; the substantive anonymous manuscript review must also inspect identifying details in the text.

## G2a. Versioned sentence composition and import (W2)

Use the ordinary G2 route for a short answer or an ordinary paragraph task. For a
requested sentence-level record or a long manuscript that benefits from one,
select `composition_mode='detailed'` on `ParagraphRun.create`. Select
`composition_mode='import'` with `original_paragraphs` when reviewing existing
text. The run owns the record, checkpoint, lock and design binding; there is no
second manuscript store. A sentence or non-sentence block has a stable unit ID,
an integer content generation and an independently versioned order. The
historical versions are not interchangeable with the current one.

In the detailed path, use this order for each sentence:

1. Read the current paragraph specification, adopted requirements and source
   spans, preceding units and necessary claim IDs. Decide the gain to the
   reader, such as identifying the LATE population rather than reporting a
   result for all residents. Record the claim, actor, outcome, polarity,
   scope/conditions, certainty, quantities, sources and sentence function as
   applicable. Record the decided purpose and evidence, not private reasoning
   or a chain of thought.
2. Check whether the gain is new and needed by the reader, and whether one
   sentence has several independent purposes. If the problem belongs to the
   paragraph design or an assigned requirement, return the finding to G1a.
   Freeze the selected intent, dependencies and current design/source binding
   before generating the sentence. An unresolved intent remains pending until
   its text is confirmed.
3. Write the sentence, and consume exactly the frozen intent hash on
   acceptance. Do not replace the intent after seeing the sentence. If the
   sentence works differently, record the intended and observed function, the
   exact text span, reason, authority and next intent. A change from LATE to
   ATE or from association to identified causal effect requires reassessment
   of the adopted claim, even if the new sentence reads well.
4. Confirm the next sentence against the updated unit order and paragraph
   binding. Submit the resulting paragraph through the existing assignment and
   acceptance path. G3 uses the confirmed unit order and separators to
   reproduce the manuscript and its unit-to-text spans.

For a Python caller operating on the existing run, the two-phase API is:

```python
import sentence_annotation as units

state = run.state["sentence_annotations"]
run.freeze_sentence_intent(
    "p1", "estimate-1",
    {"reader_gain": "Identify the effect among compliers.",
     "claim_ids": ["n1"], "source_refs": ["s1"], "depends_on": [],
     "intent_version": 1, "estimand": "LATE", "scope": "Compliers"},
    expected_sha256=units.state_hash(state))
state = run.state["sentence_annotations"]
sealed = units.current(state)["pending_intent"]
run.accept_sentence(
    "estimate-1", "The IV estimate for compliers is −0.12.",
    intent_sha256=sealed["sha256"], expected_sha256=units.state_hash(state))
```

Substitute the paragraph, claim and source IDs and the estimate from the adopted
run. The wrapper binds the intent to the current W1 contract. An intent cannot
be consumed by another unit. An abandoned intent is canceled with
`cancel_sentence_intent(intent_sha256=..., expected_sha256=..., reason=..., authority=...)`;
the next sealed intent for that ID has the next intent version. Store any
scientific deviation with its upstream claim-update reference, then adopt the
revised claim and renew the intent before assigning its paragraph. A reported
change is not itself an adoption.

Use `apply_unit_change(change, expected_sha256=...)` for order and lineage
changes. Use `compose_units(paragraph_id, revision=...)` for exact historical
text and spans, and `unit_diagnostics(revision=...)` for structural findings.
The W1 design-update path reads the active placement bindings from
`sentence_unit_bindings()`; the original writing intent keeps its earlier binding.
The omitted revision selects the current state.

When inserting or moving text, specify existing unit IDs and the current order
version. A move does not change the moved sentence's text generation; recheck
its old and new neighbors and both paragraph bindings. When two sentences are
split or merged, identify their predecessors, create new IDs and retain the
retired IDs and reasons. Do not use a merge to hide a deletion. Preserve the
claim and source responsibilities or record the authorized reason for dropping
them; for the only sentence that supplies an identification assumption or
evidence, require an alternative or explicit decision by the author. Resume
interrupted changes using the same prior version and intended change hash,
rather than overwriting a prior generation.

Numbered paragraphs, lists and quotations can contain sentences. Display math,
tables, figures, code, headings, footnotes and raw material have their own block
kinds and attributes: equation label and body, saved-result or exhibit IDs,
artifact hash, or footnote label, references and claim/source bindings, as
applicable. Keep each child in one parent and in current order. Resolve
duplicate and undefined footnote labels and misplaced children; a reference
looking like a footnote inside code is not a prose reference. Reconstruct an
older version from its own order and text; do not combine a current order with
old content. See G3 and the paper workflow for manuscript-level checks.

### Importing an existing manuscript

Keep the supplied Markdown, QMD or TeX manuscript as the original. Retain UTF-8
byte spans (including line endings, markup, separators and non-prose), and
verify exact reassembly before reviewing. Use the shared source view in
`harness/local_checks.py` to resolve displayed spans into the original;
sentence boundaries should not break abbreviations, decimals, equations or
quoted text. A report from an author or another AI does not supply missing
manuscript text.

Keep inferred requirements separate from the user-adopted brief. Preserve the
origin of each intent: prospective (frozen before generation in this run),
reported (external account), inferred (reader's interpretation), author-stated
(author's explanation) or unknown. A matching quoted span establishes only
that the report addresses that text; it neither verifies the intent was
recorded before generation nor establishes the correctness of the claim. If
the quotation differs, retain the mismatch and uncertainty separately rather
than silently align the report to nearby text. A reader's inferred intent does
not establish author responsibility or an intent violation.

Use the following prompt when a user can supply the original discussion of an
external draft. Request only their provided conversation and documents.

> Identify the manuscript by its title, original version or opening sentence.
> Extract the original request, agreed reader and purpose, admitted sources
> (including exact passages or saved-result IDs), explicit constraints,
> adopted claims, estimand, identification assumptions, population, period,
> units and uncertainty. For each relevant requirement, provide its exact
> supporting wording and provenance (explicit, quoted, inferred or unknown).
> For each sentence, quote the exact manuscript text, give its location if
> available, and state the decided communicative purpose, its source or claim
> IDs and the evidence for this account. Include the reporting actor and the
> certainty of each statement, distinguishing a stated purpose from an
> inference. Mark unavailable information as unknown. If the conversation
> concerns a different version, say which. Do not recreate internal
> deliberations, infer an absent result, or rewrite the supplied manuscript.

Pass the account through `import_options={"path": "draft.qmd", "reports": [...],
"requirements": [...]}` in `ParagraphRun.create`. A report row identifies the
original `paragraph_id`, exact `text`, `origin`, `reporter`, `confidence` and
an `intent` containing the communicative purpose and source/claim IDs. A
requirement row records its own `id`, `text`, provenance (`origin`), reporting
actor and confidence; it does not replace the adopted brief. Use `unknown` for
unavailable intent or provenance. The import record retains the original
byte hash, exact-span matches and discrepancies.

Compare the returned account with the actual original's spans, and attach the
reported or inferred intent only to a matching complete sentence with its
provenance. An exact partial span or multi-unit span remains an import finding,
not a single sentence intent.
An unmatched reported quotation remains an import finding; a separately
reported estimate or source is not merged into the manuscript. Use existing
G1a procedures to adopt any proposed requirement change before editing.

## G2b. Sentence function and essential passages

In the explicitly selected detailed or import path, review the finalized unit
against its frozen intent, the preceding sentence, its paragraph's designed
proposition, requirements, argument nodes and source passages. Recover what the
sentence adds to the reader's knowledge. A connective supplies a clue to the
relation, not its interpretation.

The vocabulary in `harness/paragraph.schema.json` (`$defs.AnnotationVocabulary`)
records each term's definition, origin, source reference and reviewed version.
`sentence_annotation.vocabulary_snapshot(state, revision=...)` combines the
built-in ERS definitions with revisions of project terms. The built-in terms
are ERS classifications informed by its argument and review contracts; they
are not claimed as verbatim literary taxonomies. For vocabulary derived from
a published or private source, use the corresponding origin and cited version.

| Field | Record and check |
| --- | --- |
| `relation` | Choose one of paragraph_start, inference, contrast, concession, addition, restatement, explanation, sequence, transition. Compare the actual preceding proposition with the current one; a contrast uses the same comparison basis and an inference requires a supporting premise. At the start of a paragraph, leave the predecessor empty. |
| `roles` | Ordered question, assumption, definition, identification, mechanism, evidence, estimate, interpretation, comparison, implication. Place the primary function first; compare secondary functions against the increment in reader knowledge. Three or more roles prompt consideration of a split. Preserve conditions and conclusions that must be read together. |
| `techniques` | Choose the observed explanatory move, such as explicit_relation, matched_contrast, counterexample, distinction, alternative_mechanism or bound_interpretation. Open terms prompt review of the definition; do not invent a technique to fill the list. |
| `importance` | Core if omission would lose the proposition or a determining condition, otherwise supporting. The core view retains necessary support and reports the reason. |
| References | Name the preceding sentence, current paragraph and design hash, requirement IDs and requirements hash, argument node IDs, source references and unit dependencies. For an estimate include the saved-result ID, target and unit; include the statistic ID and value when needed to distinguish saved entries. |

Use the annotation transaction with the current state hash. An adopted label
has an explicit reason and reviewed version; a proposed label remains a
candidate, and an unknown label records the absence of a defensible
classification rather than forcing an assignment. These labels concern
communicative functions. A wrong label is not evidence of a scientific error.

```python
state = run.state["sentence_annotations"]
binding = run.contract_binding("p1")
unit = units.current(state)["units"]["estimate-1"]
run.apply_unit_change(
    {"op": "annotate", "unit_id": "estimate-1", "annotation": {
        "relation": "paragraph_start", "roles": ["estimate", "interpretation"],
        "importance": "core", "techniques": ["bound_interpretation"],
        "label_status": "proposed",
        "reason": "Reports the saved LATE for compliers in the study sample.",
        "predecessor_id": None,
        "paragraph_ref": {"paragraph_id": "p1",
                          "blueprint_sha256": binding["blueprint_sha256"]},
        "requirements_refs": [{"requirement_id": "req-1",
                               "requirements_sha256": binding["requirement_sha256"]}],
        "argument_node_ids": ["n1"], "source_refs": ["result:iv-1"],
        "depends_on": [], "reviewed_version": unit["generation"] + 1,
        "binding": binding,
        "estimate": {"result_id": "iv-1", "target": "Compliers", "unit": "points"},
        "necessity": ["population"]
    }}, expected_sha256=units.state_hash(state))
```

Use the actual source names, generations and design/requirements hashes from
the run. A classification transaction creates a new unit generation; a
subsequent change to the unit or its context calls for review against the new
version. Use the same transaction with corrected labels; the historical
classification and reason remain recoverable. Use `register-vocabulary`
with `entries` for additions in the `project:` namespace, including each
entry's category, definition, origin_kind, source_ref and reviewed_version.
Do not change built-in claim types or the existing prose-rule dictionary.
An unregistered relation or role and an invalid importance are contract
errors. An unregistered technique is a classification candidate.

For each supporting sentence, ask what the reader could no longer establish
if it were omitted. A local average treatment effect needs its complier
population and identifying conditions; a policy estimate needs its interval
or other precision evidence; a claim about regulatory timing needs the
institutional source; a counterfactual needs its equilibrium restrictions.
Mark these as indispensable with the appropriate necessity and dependency
references. Count core and supporting sentences per paragraph and inspect
paragraphs without a core or with many supporting sentences. Counts guide
review; they are not quality thresholds. Include necessary supporting text
rather than removing evidence to improve the ratio.
Use `run.core_reading_view(paragraph_ids)` to see the retained text, retained
and omitted unit IDs, retention reasons, core/supporting counts and findings.
The view does not change the manuscript; unknown or stale classifications
remain in the view.
For a saved checkpoint, read this view without changing the state:

```sh
python harness/paragraph.py core-view --state writing/paragraph-state.json --paragraph-id p1
```

Repeat `--paragraph-id` to select multiple paragraphs; omit it to view all.

Annotate headings, tables, figures, display equations, code and footnotes
with their block kind, reader_gain, supported claim IDs, source references,
importance, dependencies, classification reason and reviewed version. Bind
a figure or table to the adopted result or exhibit reference supplied by the
existing result-artifact composition context. An equation explains the
derivation it supports, code enables a named reproducibility check, and a
footnote clarifies the comparison, institution or source its parent uses.
A block is not a prose sentence; its purpose and references, rather than a
sentence relation, determine its contribution.

## G3a. Diagnose the detailed manuscript before proposing repairs

Freeze the current original text, unit generations, intent, requirement,
design, source and argument bindings. Review the increment stated by each
intent and compare it with the exact text that realizes it. If another
sentence supplies the intended comparison or premise, identify that unit
and the quotation. If the intent itself repeats prior information or
cannot answer a question, return the finding to the appropriate requirement
or paragraph design.

Inspect the argument's reverse outline against the design. Review each
heading with the core passages beneath it and their roles, including titles
against the central question. For every requirement, identify the sentence,
caption, appendix passage or note that carries it. A passage without a
requirement or argument link merits a question about its function, not an
automatic deletion. Distinguish repetition of the same informational gain
from the necessary restatement of an estimand, assumptions or variable
definition in a new comparison. Record predecessor and successor
propositions when evaluating the connection. For an inference from a
correlation, inspect the identifying evidence rather than substituting a
stronger connective.

Use the existing R1/R2 prose-review report for surface and structural
candidates. Bind each candidate to its current unit generation and original
quotation; retain the original source coordinates, the excluded spans and
the reason a proposed edit is blocked. The source view, lexical dictionary
and structural rules stay with their existing owners. A mechanical candidate
is a prompt for review, not its resolution.

Freeze the diagnostic record first with
`run.freeze_writing_diagnosis(paragraph_ids, assessments=..., project=...,
path=..., genre=..., outline=...)`. The assessment rows name the kind
(e.g. intent-increment, intent-realization, primary-role, role-overload,
requirement-coverage, argument-coverage, repetition, connection or heading),
the target {start, end, quote}, reason and evidence. Record related passages
in evidence.related_targets and a reason for a necessary exception in
evidence.exception_reason. These positions are Unicode offsets in the
joined original paragraphs, not the rendered display. Pass the current
reverse outline when available, or use the existing reverse-outline host
and observer via the host and observe arguments. Do not include repair
wording in the diagnostic assessment. Work from the returned diagnosis IDs
and checksum before
generating repairs. `run.record_writing_proposals(diagnosis_sha256, proposals)`
records one to three options per cited diagnosis (two or three for a
heading), the zero-based recommended_index, recommendation_reason and
options with replacement, reason and preservation (claim_ids, source_refs
and meaning_changed: false) of the affected claims and sources. Use a null
replacement for an inspection or planning option that does not propose new
text. The repair options are separate records and do not modify the
diagnosed text. Check
`run.writing_diagnosis_current(record)` before using the record after an
edit or design change. A changed input requires a new diagnosis rather than
reattributing the prior findings to new text. The existing LocalReview
contract continues to handle ordinary short passages and the substantive
review of established economic claims.
