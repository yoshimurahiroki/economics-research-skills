# Paper procedure

From a filled worksheet and saved results to a paper, a section or a revision. Work through the steps in order; each ends with a block in section 7 of the worksheet `work/<topic>.md`. Text follows [WRITING](../../../runtime/WRITING.md): structure from English originals (`exemplars.py outline`), Japanese expression from Japanese exemplars (`exemplars.py find` and `style`), direct claims and saved precision measures.

Three rules hold throughout:

1. **The worksheet is the content.** Every paragraph carries the question, the model and its predictions, the comparison, an estimate or a decision from the worksheet. Content missing from the worksheet goes back to the step that produces it.
2. **One central object.** Use the same question, estimand, population and units across all sections that refer to them.
3. **Numbers from saved results.** Every number comes from a saved result through the [result artifacts](result-artifacts.md) producers, with its unit, population and period.

## W1. Argument sheet

Fill before writing any prose:

```
Question:                 actors, choice, change, outcome (worksheet 2)
Answer:                   the main result with its magnitude, units, population (worksheet 6)
Economic outcome:         the policy margin and its measured size (worksheet 1)
How we know:              variation or model operation that produces the answer (worksheet 4)
Mechanism:                the incentive or constraint that produces the outcome
Closest existing answer:  author (year): their result and its conditions (econ-literature)
Contribution:             what this paper establishes that the closest answer leaves open: a new quantity,
                          comparison, mechanism, population or derived implication
Decision implication:     changed economic settings, induced responses, different preferred actions and the adopted action
Research type:            causal / theory / structural / descriptive / historical / macro / mixed
```

The research type fixes the chain the paper must make visible:

| Type | Chain |
| --- | --- |
| Causal | variation and its conditions → estimand, population and behavioral margin → estimated response → economic magnitude |
| Theory | conditions → proposition → decisive proof or optimization step → incentives, best responses, equilibrium implication |
| Structural | variation and restrictions → primitives → optimized behavior and baseline equilibrium → changed equilibrium → welfare |
| Descriptive or measurement | records, construction, sample, aggregation → measured object → comparable quantities with denominators |
| Historical | documents, authorship and purpose → institutional sequence → comparison they establish |
| Macro | shock or policy, initial and terminal conditions, horizon → transition and equilibrium → aggregate or distributional path → welfare |
| Mixed | for each component: the observation that disciplines a parameter → its equilibrium response → its valuation |

## W2. Section plan

Consult the structure of two strong papers of the same type:

```sh
python3 skills/econ-writing/scripts/exemplars.py outline --lang en --function introduction --query "<topic words>"
python3 skills/econ-writing/scripts/exemplars.py outline --lang en --function results --query "<topic words>"
```

Use the closest design precedent selected at exploration intake and the [storyline and exhibits table](../../project-work/templates/storyline-exhibits.md). Establish each claim's question, primary specification, data, placement reason and storyline-change condition before running the candidate analyses. Adopt and place the main-text exhibits by claim in A5 of the [analysis sequence](../../econ-data/references/workflow.md#six-stages-of-data-analysis), then select inference and the minimum robustness work needed for those claims in A6.

Fill one line per section and per paragraph:

```
Section:      <name>: the reader's question it answers; its exhibits
  Para <n>:   <move from the exemplar outline> → <worksheet item it carries>
```

Ordering rules: institutions before the comparisons that use them; variable construction before the results that depend on it; dependent results in the order of inference; parallel results by their weight in the answer; symbols defined at or before first use.

## W3. Compose section by section

Write each section from its plan lines and the checklist below.

When the author has registered approved editing examples in the private
project exemplar library, retrieve their forms for the current section's
language, research field and genre before writing. Supply `--field FIELD
--genre GENRE` to `exemplars.py find` or `borrow`; add
`--author-id AUTHOR` to select the current researcher in a library used
by several authors. Use the generalized form
and its reason and exclusions; recover all facts, names, magnitudes and
interpretations from the current worksheet and saved results.

**Title.** Name the economic object and the relationship the paper establishes. A setting, population or design belongs in the title when it defines the claim.

**Abstract.** Use the abstract projection in the [genre registry](../../../registry/genre_structures.json). Open with the method, model or motivation as the study calls for. State the answer and its magnitude from the storyline.

**Introduction.** For a three-part Japanese empirical introduction with a policy decision, use the [introduction recipe](../../../runtime/WRITING.md#three-paragraph-japanese-empirical-policy-introductions). For a paper manuscript, use `harness/genre_structures.py skeleton --genre paper` with the research type and either `--format ecta` or `--format quarto`. Take the moves and default order from the registry. Use paragraphs for the argument and give parallel short statements a lead sentence and a bullet list. Use Markdown bullets in Quarto and the native `itemize` environment when editing the generated ECTA source.

**Literature review or survey.** Organize studies by the question and the object compared, explain which differences in population and design account for the findings, and end with the synthesis the paper uses.

**Institutional background and data.** The rule, timing, eligibility, information or incentive that changes choices or creates the comparison; who assigns, delivers and receives. Then source records, observation unit, measurement, sample, geography and period; the denominator of each rate; descriptive exhibits that show the population and the variation.

**Identification and empirical method.** The source of variation, the comparison and the estimand in its population, then the estimating equation, sample, weights and fixed effects, and the coefficient or aggregation that gives the estimand; state the adopted structure and determining comparison under WRITING. Name the observation, assignment, analysis and inference units. By design:

| Design | What the section establishes |
| --- | --- |
| RCT or encouragement | assigned offer, assignment unit, eligibility; delivered treatment; assignment effect; receipt effect through the first stage |
| DiD and event study | intervention, comparison group; group-time effects, reference period, aggregation; the population each aggregate describes |
| IV | instrument's institutional source, the choice it moves, first stage and reduced form, complier population |
| RD | running variable, cutoff, rule, local population; fuzzy jumps |
| Synthetic control | treated units, donor pool, fitting period, weights |
| Shift-share | shares and their reference period, shocks, exposure |
| Bunching | choice, incentive change, threshold; excess mass and the counterfactual density; the elasticity under the optimization model |
| Orthogonal scores, heterogeneity | target and score; heterogeneity through direct group contrasts; policy value on held-out data |

**Theory, model and proof.** Actors, objectives, feasible choices, information, timing; the equilibrium concept. Each proposition: its economic content, its formal statement, and the decisive step explained as the payoff, deviation or market response that makes it hold. Comparative statics through every affected choice, price and quantity, with changes in binding constraints. Welfare: objective, population, weights, transfers, costs and horizon, with the reference level named before the change.

**Structural estimation and counterfactuals.** Why the question needs the model's choice and interaction structure; each parameter with the variation, moment or likelihood that informs it; estimated, calibrated and fixed quantities with sources; fit in the data's units. The chain: primitives θ → equilibrium F(y; θ, z) = 0 → observation equation → estimate θ̂ → counterfactual y(θ̂, z′) → welfare from the same θ̂ and each scenario's equilibrium. Elasticities, markups and costs through the demand derivatives, ownership and conduct.

**Results.** Organize the results around the questions they answer. Give each estimate with its interval, comparison and benchmark. Use the text, exhibit or caption to explain a contrast that needs interpretation. Support mechanisms with intermediate evidence or derivation and subgroup claims with direct contrasts.

**Discussion and conclusion.** Use the registry’s conclusion projection for the answer and its economic consequence. Record quantities displayed again with their conclusion role.

**Appendix.** Select each proof, measurement detail, extra exhibit and computational definition by the claim it supports and why the storyline needs it. Give each appendix item a placement reason and link to its main-text use, with the same symbols and labels. Keep other executed analyses in the work record. Select appendix robustness exhibits after the main-text storyline and exhibits are settled.

## W4. Exhibits

Use the storyline and exhibits table to record the claim, question, primary specification, data, placement and adoption reason for each figure or table. Draw each exhibit's numbers from one saved result file and give its result ID. Present result tables and figures in English in the paper's format. Select figures under [data preparation P8](../../econ-data/references/data-preparation.md#p8-figures) and apply the outlet’s table settings for orientation, column count and placement.

## W5. Integrate and revise

1. Read the whole paper as one argument: each paragraph's proposition and its role in the answer.
2. Trace the answer from the results to the discussion and back to title, abstract, introduction and conclusion; they state the same object and numbers.
3. Run a coverage audit at explicit user direction or to repair an evident local omission or unsupported claim.
4. A changed estimate, source or definition reopens every passage and exhibit that uses it.
5. Complete WRITING’s shared finish pass, using the Japanese passages already selected.

For a manuscript with versioned sentences, use [G2b and G3a of the paragraph
procedure](paragraph-workflow.md#g2b-sentence-function-and-required-passages)
to inspect the current unit annotations and the argument's reverse outline.
Compare each title or heading with the designed proposition, core passages
and necessary supporting evidence beneath it. Compare the title with the
paper's research question and answer. An inference result stated in the
heading carries the same direction, population and scope as the result
passage. For example, a title reporting an effect for compliers names
compliers as the population.

Freeze the diagnosis of a mismatch before considering wording. For headings,
present two or three distinct options when the passage supports them: the
specific result, the matched comparison or the question the section answers.
State which information each alternative foregrounds and why the recommended
one suits the selected genre, outlet and reader. The diagnosis and its
alternative formulations have separate hashes. A title or heading with a
new scientific conclusion requires a review of the claim and its evidence
before the proposal. Preserve the identifying evidence and conditions of
each causal or welfare claim.

### Versioned editorial revision

In the detailed writing and revision path, use the same `ParagraphRun`
that owns the sentence, requirement and design versions. The local review
of an ordinary short passage continues through the paragraph procedure.
Use the versioned path for a registered manuscript and requested editorial
decisions, particularly when several reviewers or revision rounds share it.

1. **Freeze the editor's inputs.** After term consultation and the diagnosis
   in [G3a](paragraph-workflow.md#g3a-diagnose-the-detailed-manuscript-before-proposing-repairs),
   call `run.editing_packet` for the current body and unit IDs and
   generations. Give the editor the reader, purpose, genre, authority,
   requirement and paragraph-design versions, original manuscript hash,
   adopted claim and evidence references, sentence intentions and tags.
   The editor returns candidates for author decisions. Keep the original
   diagnosis ID and source span with each proposal. Use `slop.review_report`
   for the current lexical candidates, consulted terms and exempted matches.
   Use the existing exemplar retrieval for expression.
2. **Compare the candidate with the original and adopted content.** Use
   `revision_diff.compare_revisions` and the existing semantic and
   evidence checks for the whole revision. Check sentences moved between
   paragraphs and edits within captions as part of that review. Relate old
   and new positions to unit IDs. Present the changes in estimates, signs,
   denominators, units, treatment and comparison groups, periods,
   quantifiers, causal and certainty language, negation, citations and
   actors. For example, changing "the effect in the treated districts is
   2.6 percentage points" to "the outcome rises 2.6 percent in all
   districts" requires a scientific check; changing a comma to a
   semicolon while preserving the meaning is editorial. Report the
   difference, its reason and the affected claim before adoption.
3. **Apply, reject or restore.** Record the author decision for each
   candidate, with its diagnostic ID, target version, reason, authority
   and supporting evidence. Apply the accepted comment and fixed packet
   through `run.apply_revision`, preserving the intention,
   tags, claim and source bindings for an editorial correction. Recompose
   and review the affected passages and invalidate their dependent
   outputs. For a change to the research design, estimand, evidence or intended
   proposition, first conduct the
   [research review](../../econ-review/references/review.md) and adopt
   the revised specification. For restoration, specify the historical
   version with `restore_generation`; the operation copies the designated
   historical content into a new version and records which difference
   it reverses and why. The original target, diagnostics, decisions and
   every subsequent generation remain in the history. A retained
   candidate also has a recorded reason.
4. **Recheck the new version.** Compare with the adopted baseline after
   application or restoration and re-review the claim, unit, requirement
   and design bindings. Use `run.record_recheck` to record the checked
   diagnosis IDs and the continuing findings at the resulting version.
   Consult `run.revision_status` for the state of re-review. The initial automated
   wording-repair budget is one repair and one further repair following
   re-review. At its end record the remaining candidates, their reasons,
   and the author decisions. A demonstrated quantitative or scientific
   error requires economic review even after the wording-repair budget
   has been reached.

The diagnosis, option, adoption and re-review are separate events in the
run's history. Resolution of a finding requires the recorded decision and
re-review of the edit or regenerated draft. Use the paragraph checkpoint
for these transitions and restoration. A competing generation requires a
new decision against the current target.

### Comments on sentences, requirements and design

Use `run.record_comment` to record comments against the actual historical
target with `comment_id`, `reviewer_id`, target kind, ID, generation and hash,
original comment, aspect and diagnostic ID. A comment about an
identification restriction names the corresponding requirement or
design paragraph: respond at the named requirement or design version
when resolving that comment. For a scientific finding cite the review
round from `research_evidence.review_round`; keep the substantive evidence
assessment there.

Preserve the original comment and its posted version. Use
`run.review_comment` to append the author response (`respond`), proposed
edit (`propose`), readiness for review (`review-ready`), decisions
(`accept`, `reject`), and subsequent review or migration
(`reopen`, `migrate`) with their reasons and authority to the same ledger.
The original stays unchanged. The author makes acceptance, rejection and
migration decisions; a reviewer records the new review.
`run.comment_status` derives the state from the events and the target versions:

| Status | Interpretation |
| --- | --- |
| open | A recorded finding awaits a response or a confirmed resolution. |
| review-ready | The response or revised target is ready for the requested review. |
| accepted | The author accepts the version-bound resolution. |
| rejected | The author declines the change with a recorded reason. |
| reopened | A prior resolution needs review against the changed target, or the reviewer explicitly reopens it. |
| orphan | The target was retired or replaced; select its successor and review the response against that version. |

Acceptance requires the author's recorded decision for the relevant version.
When a unit splits or a requirement or design item is renumbered, record
the successor explicitly and re-review it. Preserve the old target, the
original comment and comments whose targets were retired. Validate the
target version at each action and update the record through the existing
run's atomic save and version checks.

### Reader trial

After the first word and argument revision, use the optional [reader
trial](../../econ-review/references/oversight.md#reader-trial-of-a-fixed-manuscript)
for an explicitly requested independent editorial reading. Generate
the fixed public packet separately from the editor's private editing
packet. Read the returned observations against the fixed quotations,
record their adoption or rejection and evidence, and revise through
the versioned path above. A second fresh reader is the initial default
after changes to four or more sentences or to the paragraph structure.

### Learn from approved editing decisions

Registration of a generalized example requires an author-owned manuscript,
an accepted correction and the author's explicit consent to learning.
The private project exemplar library retains the approved old and new
sentence or deletion, the reason for the generalization, language, field,
genre and examples outside its application, with the versioned approval
reference. Use `run.approved_example` to register the accepted,
versioned example with consent through `exemplars.register_approved_example`.
Use `find_approved_examples` to retrieve forms for composition. Obtain
research findings from the current worksheet and saved results. For
example, generalize a change from an abstract noun phrase to a sentence with an
economic actor and choice as placeholders such as `{actor}`, `{choice}`
and `{estimate}`. Abstract study-specific
values, proper names and outcomes from the reused form, its reason and
exclusions. Keep comments from third-party manuscripts and decisions awaiting
or rejected by the author in their original review records.

Classify each accepted change as a one-off wording choice or a reusable
terminology rule.
Keep the dictionary version and hash, source rule, meaning, field,
contextual matches, consultation result and exemptions with the
original unit ID, generation and source span. Give each candidate rule
the generalized term and preferred wording, the sense in which it
applies, the accepted comment as evidence and the contexts of its exemptions.
For example, a rule about the econometric term instrument applies to the
variable used for identification; policy and survey instruments are exempt.
Test the candidate against the current manuscript and its exemption
examples. Obtain explicit author approval and consent before using `run.dictionary_candidate`, which submits the
candidate to `slop.propose_lexicon_entry`; use the existing project dictionary owner
for addition and conflict resolution. Lexicon changes require this
procedure, even for accepted comments.

### Example of a sentence function and its evidence binding

In an IV paper, record the identifying conditions and the estimate they
support as separate sentence functions. In this synthetic example, the
estimate sentence follows the identifying conditions and reports the local
treatment effect for compliers. Its function is `estimate`, its relation
to the preceding sentence is `inference`, and its technique is
`bound_interpretation`.
The sentence is core because the stated population is part of the result.
The saved statistic measures the difference between two probabilities.

<!-- W7-EXAMPLE: annotation -->
```json
{
  "paragraph_id": "p1",
  "text": "The IV estimate is −0.12 for compliers in 2018–2020.",
  "predecessor_text": "Assume the instrument is independent of potential outcomes and monotone in treatment.",
  "relation": "inference",
  "roles": ["estimate"],
  "importance": "core",
  "requirements": ["estimate"],
  "claims": ["n1"],
  "sources": ["s1"],
  "techniques": ["bound_interpretation"],
  "estimate": {
    "result_id": "synthetic-iv",
    "target": "compliers",
    "unit": "probability",
    "statistic_id": "iv.coef",
    "value": -0.12
  }
}
```

These are the labels and bindings to establish against the actual units.
Resolve the sentence and its predecessor to their unit IDs; add the current
paragraph design hash, requirement revision hash and reviewed unit generation.
Submit the classification through the existing `annotate` unit change
operation with the current annotation state hash. The record validator
checks the closed relation and role vocabularies, placement, version,
requirement and claim IDs, source version and saved statistic together.
Use the same requirements and evidence for all subsequent wording changes.

## W6. Submission and referee response

- **Submission:** apply the journal's current instructions on length, anonymity, abstract, references, exhibits and supplements; keep the document class; build and inspect the output.
- **Referee comments:** retrieve all comments together; locate each comment's question and premise in the manuscript, equations, exhibits and results; repair shared premises once, at their source; update dependent passages, then abstract, introduction and conclusion. For a versioned run, use the comment ledger above to retain the original and identify each resolution's target version. The response states for each comment the answer, the change made, the evidence or reasoning, and the exact location ([claim coverage and re-review](result-artifacts.md#claims-coverage-and-requested-re-review)).

### Final checks of a versioned manuscript

Use the adopted genre, research type, language, outlet and task to generate
the final checklist from the same run that owns the manuscript. For example,
an IV paper requires the connection between its instrument, identifying
conditions and complier estimand; a structural paper requires the connection
between moments, primitives and the baseline and counterfactual equilibria.
Assess the economic argument directly by tracing the steps from the
instrument or moment to the estimate or equilibrium.

```python
checklist = run.final_checklist(genre="paper", research_type="causal",
                                language="en")
```

The English causal-paper checklist for the synthetic IV example has
the following registered checks. Use the estimate check for the coefficient
and its clustered standard error, the citation check for the underlying
evidence, the argument check for the paper's answer and the identification
check for the local population and restrictions. The English prose check
requires the English writing profile. For a Japanese policy memo, choose
the memo genre and Japanese language; review the policy comparison,
incidence and Japanese prose using that memo's profile.

<!-- W7-EXAMPLE: checklist -->
```json
{
  "genre": "paper",
  "research_type": "causal",
  "language": "en",
  "check_ids": [
    "common:estimates",
    "common:citations",
    "genre:paper:argument",
    "research:causal:identification",
    "language:en:prose"
  ]
}
```

Pass the chosen template as `selection` where the brief binds one. The
`outlet` and `task` arguments accept a name, a list of textual constraints,
or an object with an `id` and `checks`. Each additional check has an
`id`, `description` and optional `required`, `dependencies` and
`selector`. For example, a journal's anonymity check can select metadata
and depend on it. A change in author order preserves the checks of saved
estimates. Additional checks are human assessments; the machine predicates
retain their own criteria. Supply the outlet's actual instructions when
those instructions determine the check.

Inspect each item by its stable `check_id` and source, required or conditional
status, mode and current candidates. Machine items use the structural
diagnostics and require a passing machine result.
For each human item, read every reported candidate at its current unit
generation. Record one disposition with `candidate_id`, `decision` and
`reason` for each candidate; record the reason for every false positive. Call
`run.confirm_final_check(check_id, checklist=checklist, dispositions=..., evidence=...)`
with the observed checklist and the evidence of the review. For example,
compare the coefficient and standard error with the saved IV estimate
and its unit and population. An empty candidate set uses an empty
disposition list and explicit evidence of the zero count. Save through
the run's checkpoint. A changed body, dependent design or source, or
outlet-relevant metadata calls for a new confirmation of the affected
items; confirm them against the recalculated checklist. The prior
confirmation stays in the history. The check
retains the checked unit generations and text hashes; it remains failed if
a disposition says `fail` or `unresolved`.

The integrated publication packet retains its existing content and
argument checks. Final check confirmations add version-bound evidence to
that packet; scientific validity of an estimate requires the research
review. A revision review provider supplied to
`run.packet(revision_receipt_provider=provider)` receives
`run.revision_input_sha256()` and returns a receipt with
`kind="revision-review"`, `format_version=1`, `input_sha256` and the
Boolean `passed`. The packet rejects a stale, failed or ill-formed
receipt. The substantive revision comparison remains the owner of that
provider's result.

### Regenerate manuscript and record

Run the read-only record check before regenerating a versioned manuscript.
It reports structured findings (path, unit ID, generation, rule ID,
severity and format version). Exit 0 denotes an intact record, 1 denotes
an inconsistency and 2 denotes an input or invocation error. Scientific
review remains a separate operation. The following commands use the
registered synthetic IV manuscript and a separate historical same-layout schema-0
checkpoint as inputs. Save the transformed old checkpoint to a new path.

<!-- W7-CLI: records -->
```sh
python3 harness/paragraph.py record check --state work/writing/synthetic-iv/paragraph-state.json
python3 harness/paragraph.py record export --state work/writing/synthetic-iv/paragraph-state.json \
  --format quarto --mode preview --output work/paper.qmd --report work/paper-checks.json
python3 harness/paragraph.py record check --state work/legacy.json
python3 harness/paragraph.py record migrate --state work/legacy.json --output work/migrated.json
python3 harness/paragraph.py record check --state work/migrated.json
```

Select `markdown`, `quarto`, `latex` or ordered `jsonl`. The default
projection uses the current version; `--revision N` selects a recorded
unit revision for inspection; repeat `--paragraph-id ID` for a subset.
The export binds the displayed units and
references to output spans and preserves saved exhibit values, formula
bodies and labels, citations, note markers and their bodies, and raw scholarly
syntax. Populate table cells from the saved results.
Preview leaves unmet checks in a separate report (by default,
`<output>.report.json`). On a structural error in the record or output,
preserve the earlier artifact. Use `--mode release`
for the current integrated manuscript after the required final checks and
the existing publication packet check have passed. Complete WRITING's
finish procedure on the resulting public manuscript.

The default public projection displays the public manuscript. Store private
author notes, intentions, editorial evidence and review history in private
work records. When the author requests the researcher record, specify
`--private-output PATH` for the unit-level TSV and keep it in private work
storage. For a referee record, specify
`--reviewer-output PATH` and the explicitly authorized accepted comments
with repeated `--reviewer-comment-id ID`; the referee record is JSONL
with the accepted target and approved change reason. The researcher's
record stays in private work storage when submitting the paper. Inspect the
report's output spans and the rendered pages before delivery.

For a supported schema-0 writing record, use `record migrate --state OLD
--output NEW` to create a validated copy in the current format. Preserve
the original record and its raw manuscript hash. The migration output
reports `original_sha256` and `output_sha256`; retain those hashes
with the migration evidence. Keep incompatible or damaged records intact;
perform repairs through documented record operations.

### Share a selected manuscript for coauthor or referee review

Obtain the original author's authority to share the selected body,
writing-record projection and evidence references with the intended
reader. Select the registered `document_id` and manuscript `revision`
as well as the matching `unit_revision`: manuscript registrations and
unit history have separate revision sequences. List the authorized
paragraph IDs and source IDs. Review the displayed manuscript for
confidential facts before selecting it. The sharing procedure checks the
selected revision and generates a public projection with approved source
metadata, leaving private editorial attributes in private work storage.
Disclosure of the draft and described data requires the author's
specific authority.

For the synthetic IV manuscript with document ID `synthetic-iv` and
credited author Researcher A, save the following configuration to
`work/shared-config.json`. The example selects both paragraphs and permits
references to the saved estimate and standard error. Source originals
and other files stay in the sender's project.

<!-- W7-EXAMPLE: bundle-config -->
```json
{
  "document_id": "synthetic-iv",
  "revision": 1,
  "unit_revision": 1,
  "paragraph_ids": ["p1", "p2"],
  "allow_sources": ["s1", "s2"],
  "author_id": "Researcher A",
  "authority": "Author approved these paragraphs and source references for joint review.",
  "reuse": "review-only",
  "attachments": []
}
```

For an additional approved table, figure, appendix or source original,
use an attachment entry with `id`, `kind` (`table`, `figure`,
`appendix` or `source`), its permitted `source_id`, repository-relative
`path` under `work/` or `data/`, and file `sha256`. Distribution of a
source original requires specific authorization for that exact file.
Inspect each attachment for underlying confidential data and confirm the
selected hash. Private referee comments and nonpublic data stay in
private storage; unpublished source texts require distribution permission.
Keep the checkpoint, internal review history, requirements text and private
notes in private project storage.
With the author's authorization for specific accepted referee responses,
add the optional `reviewer_comment_ids` list. Each selected comment must
have a current accepted response and target a public unit in the bundle.
The shared fields are the approved response's ID, unit generation and
accepted reason. The original private referee message and internal
decision ledger stay in private storage.

The writing bundle contains the selected public manuscript
(`manuscript.md`, `.qmd` or `.tex`), the limited unit record in
`writing.json`, the attachment manifest `attachments.json`, and
`inventory.json` with file paths and SHA-256 hashes. The attachment files
use bundle-relative names.
The record has document and unit revision identities, selected paragraph
and unit IDs and approved source hashes. Resuming or replacing the original
run requires its complete checkpoint, which stays in the sender's project.

From the sender's project root, build into an unused target and verify
the files. The last command demonstrates receipt into a separate
initialized project root (`work/receiver` in the example).

<!-- W7-CLI: bundle -->
```sh
python3 harness/reproduction.py writing-build --root . --config work/shared-config.json work/share
python3 harness/reproduction.py verify work/share
python3 harness/reproduction.py restore work/share --root work/receiver
```

Transfer of the bundle requires verification and the author's approval.
Receipt verifies the inventory and record again and checks the staged copy before
creating `work/writing-received/synthetic-iv/` in the recipient's
project. It refuses paths or links outside the permitted structure,
excess file counts or sizes, and collisions with existing manuscript
identities or received records. The received directory retains the
unchanged bundle under `bundle/` and a local `receipt.json` with
`source_origin=received`, original author, recorded authority, reuse
permission and the inventory hash. Inspect this receipt alongside the
manuscript before writing review comments that cite its document revision
and unit IDs. A failed check leaves prior manuscripts unchanged.

Choose `review-only` to permit the reader's editorial assessment, or
`cited-reference` to permit additionally cited reuse. In the latter case,
record the specific adopted passage or evidence, its original author and
source version in the new project and adopt the specific evidence before
reuse. Received material retains its source origin even when it has useful
expressions. Personal correction examples require correction of the
researcher's own manuscript, author acceptance, recheck and explicit
learning consent under the approved-example procedure.

## W7. Render and report

Build with the templates (`make build-paper`, `make qmd-pdf QMD=...`), inspect the rendered pages, repair at the producer, and record the output path in worksheet section 7. Long manuscripts with versioned paragraph dependencies use the [paragraph procedure](paragraph-workflow.md).
