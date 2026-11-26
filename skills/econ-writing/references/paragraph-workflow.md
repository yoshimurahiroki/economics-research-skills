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
