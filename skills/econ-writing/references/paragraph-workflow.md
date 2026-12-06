# Paragraph procedure

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-writing/references/paragraph-workflow.md SECTION` (its number or title).

- G1. Paragraph sheet
- G2. Compose
- G3. Integrate
- G4. Delegated paragraphs
- Command entry points
- G1a. Versioned writing requirements (W1)
- G5. Explicit manuscript identity and submission metadata
- G2a. Versioned sentence composition and import (W2)
- G2b. Sentence function and required passages
- G3a. Diagnose the detailed manuscript before proposing repairs
<!-- END GENERATED CONTENTS -->

This file covers one paragraph, a section, or a long argument whose paragraphs depend on each other. The paper's content comes from the worksheet and the [paper procedure](paper-workflow.md). This file governs how each paragraph is built and connected. The text follows [WRITING](../../../runtime/WRITING.md).

## G1. Paragraph sheet

Fill one line per paragraph before writing it:

```
Para <n>:   reader's question → proposition → evidence (saved result, derivation or source passage)
            → link to the next paragraph
```

Rules:

- **One question per paragraph.** Propositions that answer the same question and support one another share the paragraph. A second question starts a new paragraph.
- **Evidence with the claim.** An estimate is stated with its estimand, population, units, interval and comparison. A mechanism is stated with its intermediate evidence or derivation, a magnitude with its baseline or allocation consequence, a group difference with its direct contrast, a joint diagnostic with its tested vector and reference distribution, and welfare with its allocation, valuation and population weights.
- **Defined before use.** Work-specific terms, symbols and samples are defined before their first use.

## G2. Compose

Take the paragraph move from the exemplar documents open beside the draft and look up Japanese wording under [WRITING](../../../runtime/WRITING.md#imitate-exemplar-documents).
Write from the paragraph sheet. Each sentence states part of the proposition, its evidence or the link to the next paragraph.

## G3. Integrate

1. Read the section through: each paragraph answers the question raised by the one before.
2. Reconcile actors, population, period, estimand, assumptions and numbers with the parent section and the worksheet.
3. Follow [W5 of the paper procedure](paper-workflow.md#w5-integrate-and-revise) to trace each claim back to the paragraphs that establish it, and reopen passages whenever their evidence changes.

## G4. Delegated paragraphs

A worker who writes a paragraph receives its sheet line, the neighboring paragraphs, the sources and saved results, the fixed definitions ([TEAM](../../../runtime/TEAM.md)) and the exemplar paragraphs of the same function, printed with `harness/exemplar_pages.py open PART FILE... --sentences --record RECORD` in its own session; it builds each sentence from their sentences and adds its rows to the imitation record with `trace`. The parent then integrates it under G3.

## Command entry points

Use `harness/paragraph.py` and `harness/argument.py` for requested versioned composition and argument operations. Delivery is established by the final artifacts and their returns to the authorized destination.

The default `single-agent-sequential` path writes source-bound paragraphs, then assembles and substantively reviews the manuscript once. Its integrator outputs the finished paragraphs, the joined text, the input paragraph hashes and the remaining concrete findings. The same operation can return authorized wording repairs. Changes to sources, specifications, rules and dependencies reopen the affected text through the existing state. The caller can select local review, argument review or assembly by section. To use the existing independent review path, select `independent-subagent`; the observed worker identities and certification requirements stay attached to that selection.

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

`evidence_paths` maps a selected result ID to a nonempty list of distinct key paths relative to that record's `source_result`; each path is a nonempty list of nonempty strings. Each selected value is returned in `research_result.evidence` with its `keys`, original structured `value` and `source_reference`. That reference contains the registry `path`, `keys:["records", RESULT_ID, "source_result", ...]` and the selected value's `content_version`. The example supplies the saved `joint_test` and the `p_value` for the event-minus-one term with their original shapes. The writer reconstructs their contrasts and interval family from the adopted design and the selected source definitions. The writer then borrows the explanation of their relation from a corresponding consulted source passage and makes the necessary adjustments for the manuscript. Select additional saved paths when that explanation requires their contents. The `joint_test` and `p_value` values stay in the exhibits and the saved result, while the paragraph states estimates and magnitudes.

Pass the `blueprint`, `specifications`, `sources` and `design_records` from the design output into the existing `ParagraphRun.create` input. The writer borrows the evidence-to-claim explanation from corresponding consulted source passages and adapts it to the saved evidence and target claim. Completed paragraphs retain these same sources for later section design and reuse. An initial sources file can contain `{}` when the brief supplies the selected results.

To design a requested section from completed body paragraphs, use the existing `design` entry with the saved run and explicit paragraph IDs:

```bash
python harness/paragraph.py design \
  --brief writing-brief.json --sources sources.json --rules writing-rules.json \
  --host host-adapter.py --author-id author --execution-kind single-agent-sequential \
  --reuse-state writing/paragraph-state.json \
  --reuse-paragraph results-main --reuse-paragraph mechanism \
  --output section-design.json
```

Use the actual paths and paragraph IDs from the project. The current brief retains the request, authority, reader, language, research type and section function. Both architecture and specification callbacks receive that brief and `completed_body`: the selected paragraphs' original text and specifications, supporting argument nodes, prerequisite relations, adopted exhibits, exact source spans, saved-result references and current version bindings. The canonical research question, answer and contribution stay fixed in the returned design. Express them in the requested language with the research-type and section operations in the paper guidance and with the corresponding consulted originals; for Japanese, use Japanese originals.

Selection expands through the argument's supporting claims and incoming prerequisites and through each paragraph's `depends_on`. Reuse checks the current text, specification, sources, rules and dependencies of every selected paragraph and prerequisite. The ordinary path consults completed text through those bindings. The independent path, when explicitly selected, also keeps its completed independent review. A changed binding identifies the paragraph that must finish its work. Unrelated paragraphs stay outside `completed_body`. The design operation loads the saved run directly and writes its new design to the specified output. Resume events belong to the execution path.

For an existing Python caller, use `ParagraphRun.load(path, resume=False).composition_context(paragraph_ids)` to retrieve the same selected context. Pass the loaded run and `paragraph_ids` to `generate_blueprint` and `generate_specifications`; supply the current `brief` to the specification call. These operations use the existing state and the actual saved evidence.

## G1a. Versioned writing requirements (W1)

Use the current brief for short responses. For a long paper, policy report, referee response, or a requested versioned revision, extend that brief before the architecture callback. Continue to write beside the exemplar documents selected for the genre. Save the writing requirements with the blueprint; the ParagraphRun remains the owner of the contracts and their history.

Each reader axis records its value and its provenance. Mark inferred audience values as inferred and user instructions as explicit. For example:

```json
{
  "original_request": "Explain the IV estimate to policy staff.",
  "authority": "Draw every estimate and definition from the saved record.",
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
  "evidence_constraints": ["Instrument assignment applies to 2018–2020"],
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

Use actual admitted source IDs for source-derived requirements and experiences. The credited author is the person named in the manuscript; the existing run author_id and writer_id identify the executing actor. Submission requires its own authorization. First-person experiences require admitted author sources. Store work notes in the private record. A page limit is a submission requirement. For unavailable requirements, use provenance `unknown` and a null source reference and retain the adopted scientific claims.

`seal_requirements(brief, sources)` creates the first requirement revision. In the ordinary design command, `generate_blueprint` does this automatically when extended fields are supplied. `audience_review(requirements, explanation_reasons=..., alternatives=..., interactive=..., asked=...)` returns the frozen audience ID, version and allowed explanation operations. When the editing operation depends on an unset or inferred audience axis, it returns one consolidated set of choices. Each choice has a label and a list of operations. In noninteractive execution, or after the question has been asked, leave the axis unset or inferred and keep the original information and paragraph structure. Use the audience inferences to preserve phrasing and to identify explanation gaps. Adding definitions or splitting sentences requires an explicit request. When an explanation is explicitly requested, work from the supplied definitions, keep estimands, terms, evidence and certainty intact, and write for adults. For an introductory model, explain the definition, budget constraint, choice and equilibrium in that order when the adopted logic follows that sequence.

An architecture paragraph adds `requirement_ids`, `scope_ids`, `predecessor_relation`, `audience_fields` (the axes that affect its explanation) and, when useful, `audience_explanation_reason`. An empty audience_fields list declares the explanation independent of the audience axes; omission treats all axes as relevant. Record each necessary scope boundary in `blueprint.scope_note_paragraph_ids`, which maps each scope_id to the paragraph IDs that explain it. Those paragraphs use the same scope IDs and record the corresponding non_scope in their specification's existing scope.excluded. Record other exclusions in the brief; the paragraph design determines their presentation in the manuscript. For the IV example the effect paragraph explains that LATE applies to compliers; the standard-error paragraph reports the estimate and precision and draws on the scope definition in the effect paragraph.

`requirement_coverage(blueprint)` returns the mapping from requirements to paragraph IDs, the unassigned content requirements, the orphan paragraphs, the unrecognized requirement IDs and the scope conflicts. `seal_blueprint` refuses these structural errors. The existing argument graph and paragraph specifications still establish the claims, predecessor dependencies, source locations and inference. Explain each requirement's reader_gain in economic terms (identification, mechanism, falsifiable implication, quantity or policy choice). Matching IDs and values establish the structural correspondence. The substantive paragraph and integration review assesses economic validity, using scope, evidence and precision. `check_outlet(requirements, satisfied=...)` checks noncontent and outlet requirements independently of claim coverage.

### Revising requirements

Obtain the current run and keep the adopted evidence and the original request. Update the brief, then the design with a new version label and its specifications, and then the affected text. Use:

```python
old_binding = run.contract_binding("results-main")
change = run.update_requirements(
    revised_brief, revised_blueprint, revised_specifications,
    summary="Explain the identified population",
    reason="The policy staff audience was confirmed.",
    unit_bindings={"sentence-1": old_binding},
)
```

The return contains the old and new requirement and design hashes, the changed requirement IDs, the affected paragraph IDs and their dependents, the affected unit IDs and research_reassessment. Keep the frozen binding recorded at the sentence-intent stage; it identifies the audience and its version, design and specification hashes, requirement IDs, scope IDs, proposition IDs, source versions and dependencies. When splitting a conditional sentence, carry the same scope and proposition binding to the resulting units until their own approved intents can be bound. Use `binding_status(paragraph_id, binding)` to check both historical existence and current reuse eligibility from the binding. The update also returns stale_unit_ids for previously bound units that already require review. Unchanged local design and source bindings remain usable with their original requirement/design versions; those versions stay in design_history. A change to the claim, the identification scope or the evidence requires the existing research and argument procedures to run first; the text is then rewritten from the re-adopted result. A reader or formatting change alone reuses the adopted estimates.

The matching CLI is `update --state PATH --kind requirements --input JSON`; the JSON contains brief, blueprint, specifications, summary, reason and optionally unit_bindings. The existing `update --kind blueprint` accepts the same summary/reason/unit_bindings for a versioned design. See the schema's WritingBrief, RequirementVersion, WritingBinding and DesignSnapshot definitions.

## G5. Explicit manuscript identity and submission metadata

For an authorized private record, give the project root and its existing ignored work/ area. Registration preserves the original manuscript and the Git settings:

```bash
python harness/paragraph.py documents --root PROJECT --action register \
  --state PARAGRAPH_STATE --manuscript paper.md --task-id iv-reform
python harness/paragraph.py documents --root PROJECT --action list
python harness/paragraph.py documents --root PROJECT --action identity --document-id DOCUMENT_ID
```

The index fields are document_id, relative_path, run_id, revision and manuscript_sha256. The canonical private run is located at work/writing/DOCUMENT_ID/paragraph-state.json. Continue the existing run from that path after registration. `document_catalog_reference(root, document_id)` returns its registered revision, content hash, and ordinary catalog path/source reference; pass the path to the existing `state.bind_paragraph_state(root, task, path)` for a research task. The identity API `run.document_identity(revision)` returns the document, run, task, request, manuscript and revision identities. The record carries both the body identity and the raw-byte identity; `run.manuscript_snapshot(revision)` retrieves its verified original bytes (base64), source copies and design-version hashes for revision review. A CRLF change can change bytes_sha256 and eol_sha256 while preserving body_sha256; preserve Unicode minus, TeX and scientific whitespace exactly.

For an advance or a rename, reread the index, then pass the exact old entry as --expected ENTRY_JSON (or as expected in register_document) together with document_id, summary and reason. Registration retries when independent index writers run concurrently; stale index entries and stale state saves are refused. ParagraphRun retains the old version and the admitted original source bytes and hashes even when an index publication fails. A repeated initialization at the same path and revision is idempotent. Identical paper text in another task/run has a different document identity. Use the source set authorized for the current private research series. Explicitly unregister using `documents --action unregister --root PROJECT --document-id ID --expected ENTRY_JSON`; this operation deletes the index entry and preserves the registered files.

For drafts, call `save_draft(root, relative_path, raw_bytes, revision)`, which creates a new filename ending in -draft-rN and preserves the original and previous drafts. To revise an actual original, pass that exact authorized edit_target and the expected original bytes_sha256. Register a new draft or adopted revision with the same document ID and previous entry. `record_manuscript` appends a version in the run using the previous revision_sha256 as parent; each later revision requires a brief summary and reason. Version titles aid navigation; compare the underlying source and manuscript hashes to assess the change.

Record title, JEL codes, keywords, authors, acknowledgments, preregistration, disclosure, deadline and visibility in `run.update_metadata(metadata, summary=..., reason=...)`, separately from the manuscript prose (CLI `update --kind metadata --input JSON`, keys metadata, summary and reason). The metadata and body hashes are independent. Retrieve the fields required by the selected genre or outlet through `run.submission_metadata(fields=..., revision=...)`. The default blind projection omits authors, acknowledgments, preregistration and disclosures that could identify the author. For an authorized attributable version, pass `blind=False`. This step projects the metadata. The substantive anonymous manuscript review must also inspect the identifying details in the text.

## G2a. Versioned sentence composition and import (W2)

Use the ordinary G2 route for a short answer or an ordinary paragraph task. When
a sentence-level record is requested, or when a long manuscript benefits from
one, select `composition_mode='detailed'` on `ParagraphRun.create`. When
existing text is under review, select `composition_mode='import'` with
`original_paragraphs`. The run owns the record, checkpoint, lock, design binding
and manuscript storage. Each sentence or non-sentence block has a stable unit
ID, an integer content generation and an order with its own version. For each
operation, use the content generation and order of the requested revision.

In the detailed path, use this order for each sentence:

1. Read the current paragraph specification, the adopted requirements, the
   source spans, the preceding units and the necessary claim IDs. Decide the
   gain to the reader, such as identifying the compliers to whom the LATE
   estimate refers. Record the claim, actor, outcome, polarity,
   scope/conditions, certainty, quantities, sources and sentence function as
   applicable. Save the decided purpose and its evidence as the intent record;
   private deliberation stays outside the record.
2. Check whether the gain is new and needed by the reader, and whether one
   sentence has several independent purposes. Route findings about the design or
   an assigned requirement to G1a. Freeze the selected intent and its
   dependencies, and bind them to the current design and sources before
   generating the sentence. The intent remains pending until the text is
   confirmed.
3. Write the sentence and, on acceptance, consume the frozen intent hash
   exactly. Keep the frozen intent after reading the generated sentence. When
   its function changes, record the intended and observed function, the exact
   text span, reason, authority and next intent. A change from LATE to ATE, or
   from association to identified causal effect, requires reassessment of the
   adopted claim, regardless of prose quality.
4. Confirm the next sentence against the updated unit order and paragraph
   binding. Submit the resulting paragraph through the existing assignment and
   acceptance path. G3 uses the confirmed unit order and separators to
   reproduce the manuscript and its unit-to-text spans.

For a Python caller working with the existing run, the two-phase API is:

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
run. The wrapper binds the intent to the current W1 contract. The intent is
consumed by its own unit. An abandoned intent is canceled with
`cancel_sentence_intent(intent_sha256=..., expected_sha256=..., reason=...,
authority=...)`; the next sealed intent for that ID has the next intent version.
Store any scientific deviation with a reference to its upstream claim update,
then adopt the revised claim and renew the intent before assigning its
paragraph. Adoption requires a decision on the reported change.

Use `apply_unit_change(change, expected_sha256=...)` for order and lineage
changes. Use `compose_units(paragraph_id, revision=...)` to rebuild exact
historical text and spans, and `unit_diagnostics(revision=...)` to list
structural findings. The W1 design-update path reads the active placement
bindings from `sentence_unit_bindings()`; the original writing intent keeps its
earlier binding. The omitted revision selects the current state.

For text insertions and moves, specify existing unit IDs and the current order
version. Preserve the moved sentence's text generation; recheck its old and new
neighbors and both paragraph bindings. When two sentences are split or merged,
identify their predecessors, create new IDs and retain the retired IDs and
reasons. Record each deletion in the merge lineage. Preserve the
responsibilities for claims and sources, or record the authorized reason for
dropping them. For an identification assumption or evidence supported by a
single sentence, require another supporting passage or an explicit decision by
the author. Resume an interrupted change from the same prior version, with the
hash of the intended change unchanged; earlier generations are kept.

Numbered paragraphs, lists and quotations can contain sentences. Display math,
tables, figures, code, headings, `footnote` blocks and raw material each have
their own block kinds and attributes: equation label and body, saved-result or
exhibit IDs, artifact hash, or `footnote` label, references and claim/source
bindings, as applicable. Keep each child in one parent and in current order.
Resolve duplicate or undefined labels for `footnote` blocks and misplaced
children; treat a marker within code as code content. Reconstruct an older
version from its own order and text. See G3 and the paper workflow for
manuscript-level checks.

### Importing an existing manuscript

Keep the supplied Markdown, QMD or TeX manuscript as the original. Retain UTF-8
byte spans for text, line endings, markup, separators and non-prose, and verify
exact reassembly before reviewing. Use the shared source view in
`harness/local_checks.py` to map displayed spans back to the original; keep
abbreviations, decimals, equations and quoted text intact when setting sentence
boundaries. Recover manuscript text directly from the supplied original.

Record inferred requirements with their own provenance alongside the
user-adopted brief. Preserve the origin of each intent: prospective (frozen
before generation in this run), reported (external account), inferred (reader's
interpretation), author-stated (author's explanation) or `unknown`. A matching
quotation maps the report to that text. The time of intent creation and the
correctness of the claim require their own evidence. Keep mismatched quotations,
with the confidence of each attribution, in the import findings. Establishing
author responsibility or an intent violation requires evidence beyond a reader's
inferred intent.

Use the following prompt when a user can supply the original discussion of an
external draft. Request the conversation and documents the user supplies.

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
> concerns a different version, say which. Report the deliberations and
> results the supplied material records, mark everything else as unknown,
> and quote the supplied manuscript as written.

Pass the account through `import_options={"path": "draft.qmd", "reports": [...],
"requirements": [...]}` in `ParagraphRun.create`. A report row identifies the
original `paragraph_id`, exact `text`, `origin`, `reporter`, `confidence` and
an `intent` containing the communicative purpose and source/claim IDs. A
requirement row records its own `id`, `text`, provenance (`origin`), reporting
actor and confidence; the adopted brief remains in force. Use `unknown` for
unavailable intent or provenance. The import record retains the original byte
hash, exact-span matches and discrepancies.

Compare the returned account with the spans in the actual original, and attach
the reported or inferred intent with its provenance to a matching complete
sentence. Classify partial-span, multi-unit or unmatched reported quotations as
import findings. Keep separately reported estimates or sources in the import
record, and preserve the manuscript. Apply the existing G1a procedures to adopt
any proposed requirement change before editing.

## G2b. Sentence function and required passages

In the explicitly selected detailed or import path, review the finalized unit
against its frozen intent, the preceding sentence, its paragraph's designed
proposition, requirements, argument nodes and source passages. Identify what the
sentence adds to the reader's knowledge. A connective supplies a clue to the
relation; determine its interpretation from the propositions.

The vocabulary in `harness/paragraph.schema.json` (`$defs.AnnotationVocabulary`)
records each term's definition, origin, source reference and reviewed version.
`sentence_annotation.vocabulary_snapshot(state, revision=...)` combines the
built-in ERS definitions with revisions of project terms. The built-in terms
are ERS classifications informed by its argument and review contracts. For
vocabulary derived from a published or private source, use the corresponding
origin and cited version.

| Field | Record and check |
| --- | --- |
| `relation` | Choose one of paragraph_start, inference, contrast, concession, addition, restatement, explanation, sequence, transition. Compare the actual preceding proposition with the current one; a contrast uses the same comparison basis and an inference requires a supporting premise. At the start of a paragraph, leave the predecessor empty. |
| `roles` | Ordered question, assumption, definition, identification, mechanism, evidence, estimate, interpretation, comparison, implication. Place the primary function first; compare secondary functions against the increment in reader knowledge. Three or more roles call for considering a split. Preserve conditions and conclusions that must be read together. |
| `techniques` | Choose the observed explanatory move, such as explicit_relation, matched_contrast, counterexample, distinction, alternative_mechanism or bound_interpretation. Review the definitions of open terms, and assign the techniques that the text evidences. |
| `importance` | Assign `core` to a sentence required to preserve the proposition or a determining condition; assign `supporting` to the other sentences. The core view retains necessary support and reports the reason. |
| References | Name the preceding sentence, current paragraph and design hash, requirement IDs and requirements hash, IDs of argument nodes, source references and unit dependencies. Report the saved-result ID, target and unit for each estimate; use the statistic ID and value to identify the matching saved entry when necessary. |

Use the annotation transaction with the current state hash. An adopted label has
an explicit reason and reviewed version; a proposed label remains a candidate,
and `unknown` records an unavailable classification. These labels concern
communicative functions. Send scientific errors to the substantive research
review.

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

Use the actual source names, generations and design/requirements hashes from the
run. A classification transaction creates a new unit generation; a subsequent
change to the unit or its context calls for review against the new version.
Record corrected labels with the same transaction; the historical classification
and reason remain recoverable. Use `register-vocabulary` with `entries` for
additions in the `project:` namespace; each entry has a category, definition,
origin_kind, source_ref and reviewed_version. Keep built-in claim types and the
existing prose-rule dictionary intact. An unregistered relation or role and an
invalid importance are contract errors. An unregistered technique is a
classification candidate.

For each supporting sentence, identify the reader's inference that depends on
that sentence, judged against the exemplar paragraphs doing the same job; a
fact earns a sentence only where those paragraphs give it one. Record these
dependencies and the corresponding necessity references. Count core and
supporting sentences per paragraph and inspect paragraphs with zero core
sentences or many supporting sentences. Counts guide review; keep necessary
supporting text, and leave quality judgments to the substantive review. Use
`run.core_reading_view(paragraph_ids)` to see the retained text, retained and
omitted unit IDs, retention reasons, core/supporting counts and findings. The
view keeps the manuscript intact and retains units whose classifications are
`unknown` or stale. For a saved checkpoint, retrieve this read-only view:

```sh
python harness/paragraph.py core-view --state writing/paragraph-state.json --paragraph-id p1
```

Repeat `--paragraph-id` to select multiple paragraphs; omit it to view all.

Annotate headings, tables, figures, display equations, code and `footnote`
blocks with their block kind, reader_gain, supported claim IDs, source
references, importance, dependencies, classification reason and reviewed
version. Bind a figure or table to the adopted result or exhibit reference that
the existing composition context supplies for result artifacts. An equation
explains the derivation it supports, code enables a named reproducibility check,
and a `footnote` clarifies the comparison, institution or source its parent
uses. Assess each block's contribution by its purpose and references; sentence
relations apply to prose sentences.

## G3a. Diagnose the detailed manuscript before proposing repairs

Freeze the current original text, unit generations, intent, requirement, design,
source and argument bindings. Review the increment stated by each intent and
compare it with the exact text that realizes it. When another sentence supplies
the intended comparison or premise, identify that unit and the quotation. Route
intents that repeat prior information, or that leave the reader's question open,
to the appropriate requirement or paragraph design.

Inspect the argument's reverse outline against the design. Review each heading
with the core passages beneath it and their roles, and compare titles with the
research question. For every requirement, identify the sentence, caption,
appendix passage or note carrying it. For a passage with zero requirement or
argument references, assess its function before considering deletion. Identify
redundant informational gains and retain necessary restatements of an estimand,
assumptions or variable definition in a new comparison. When evaluating the
connection, record the predecessor and successor propositions. For an inference
from a correlation, inspect the identifying evidence and base the connective on
that evidence.

Use the existing R1/R2 prose-review report for surface and structural
candidates. Bind each candidate to its current unit generation and original
quotation; retain the coordinates of the original source, the spans omitted from
inspection, and the reason a proposed edit is blocked. The source view, lexical
dictionary and structural rules stay with their existing owners. Mechanical
candidates go to the substantive review, which resolves them.

Freeze the diagnostic record first with
`run.freeze_writing_diagnosis(paragraph_ids, assessments=..., project=...,
path=..., genre=..., outline=...)`. The assessment rows name the kind (e.g.
intent-increment, intent-realization, primary-role, role-overload,
requirement-coverage, argument-coverage, repetition, connection or heading), the
target {start, end, quote}, reason and evidence. Record related passages in
evidence.related_targets and a reason for a necessary exception in
evidence.exception_reason. These positions are Unicode offsets in the joined
original paragraphs (source offsets). Pass the current reverse outline when
available, or use the existing reverse-outline host and observer via the host
and observe arguments. Freeze the assessment before writing repair wording. Work
from the returned diagnosis IDs and checksum before generating repairs.
`run.record_writing_proposals(diagnosis_sha256, proposals)` records one to three
options per cited diagnosis (two or three for a heading), the zero-based
recommended_index, recommendation_reason and options with replacement, reason
and preservation (claim_ids, source_refs and meaning_changed: false) of the
affected claims and sources. Set the replacement to null for options that
consist of inspection or planning. The repair records preserve the diagnosed
text. Check `run.writing_diagnosis_current(record)` before using the record
after an edit or design change. A changed input requires a new diagnosis bound
to the revised text. The existing LocalReview contract continues to handle
ordinary short passages and the substantive review of established economic
claims.
