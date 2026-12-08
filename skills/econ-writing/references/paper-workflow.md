# Paper procedure

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-writing/references/paper-workflow.md SECTION` (its number or title).

- W0. Exemplar papers
- W1. Argument sheet
- W2. Section plan
- W3. Compose section by section
- W4. Exhibits
- W5. Integrate and revise
- W6. Submission and referee response
- W7. Render and report
<!-- END GENERATED CONTENTS -->

From a filled worksheet and saved results to a paper, a section or a revision. Work through the steps in order; each ends with a block in section 7 of the worksheet `work/<topic>.md`. Text follows [WRITING](../../../runtime/WRITING.md). The paper is written beside published papers under [W0](#w0-exemplar-papers): the writer reads them through and writes each part with their corresponding parts open. The expression database (`skills/econ-writing/scripts/exemplars.py`) serves phrase lookups.

Five rules hold throughout:

1. **The worksheet is the content.** Every paragraph carries the question, the model and its predictions, the comparison, an estimate or a decision from the worksheet. Content missing from the worksheet goes back to the step that produces it.
2. **One central answer.** Decide which proposition matters most to the reader and build the argument from the evidence that establishes it. Use the same question, estimand, population and units across all sections that refer to them. When the request contains independent questions, select the central answer for each.
3. **Numbers from saved results.** Every number comes from a saved result through the [result artifacts](result-artifacts.md) producers, with its unit, population and period.
4. **Every specified design is estimated.** A design the paper writes down (an estimating equation, an event study, an instrument) is run on the data in hand through the runner, and the paper reports its estimate. A design whose dataset is missing from the project is named as a collection task in the worksheet, and the paper leaves it out; the text leaves later analyses to the worksheet. The question in the title and abstract is the one the main design answers: a causal question has a causal main design found by [Find the identifying variation](../../econ-design/references/designs.md#find-the-identifying-variation).

5. **Exemplar papers open while writing.** Each part is written beside the corresponding parts of several published papers that the writer has read through (W0). The exemplars take the place of measured norms and ERS-written templates, and the quality of the paper is judged by reading it beside them.

## W0. Exemplar papers

Follow [Imitate exemplar documents](../../../runtime/WRITING.md#imitate-exemplar-documents) with papers.

1. Collect five to ten papers from the top general-interest and field journals with a question and design of the same kind on any topic. A delegate searches and saves the PDFs with their source; the writer does the reading.
2. Print and read each paper through with `harness/exemplar_pages.py read FILE --record work/<topic>/imitation.tsv` before W2, every page from the abstract to the conclusion. Note in worksheet section 7 the papers and pages read.
3. In W2–W4 write the paper section by section, paragraph by paragraph and sentence by sentence with the corresponding units of at least three of these papers open (`python3 harness/exemplar_pages.py open PART PDF...`, with `--paragraphs` or `--sentences`; `map` lists their parts; `--render DIR` writes their exhibit pages). At each unit compare the papers and trace content selection, argument structure, expression, phrasing and vocabulary, as [WRITING](../../../runtime/WRITING.md#imitate-exemplar-documents) step 3 sets out. Print the exemplar units with `open` in the step that writes the paragraph and build each sentence from an exemplar sentence doing the same job.
4. Add each title, paragraph and sentence to `work/<topic>/imitation.tsv` with `harness/exemplar_pages.py trace` as it is written, naming the exemplar units it was built from.
5. At W5, read every row with `harness/exemplar_pages.py beside`, rewrite each unit that departs from its exemplars, then read the assembled paper beside the same papers.

## W1. Argument sheet

Establish the following before drafting, using the adopted question in worksheet 2 and result and decision in worksheet 6. W1–W2 and [G1](paragraph-workflow.md#g1-paragraph-sheet) are the body-design procedure for papers, sections, research memos and other answers in both languages. For a short research memo or reply, use the existing brief and worksheet to settle the question, answer, importance, strongest evidence and conditions. A separate argument sheet serves a paper or a section.

```
Question:                 the reader's decision; actors, choice, change, outcome (worksheet 2)
Answer:                   one sentence giving the object, comparison, result (magnitude, units, population) and economic meaning (worksheet 6)
Economic outcome:         size of the relevant economic stake; why the answer changes the research or policy decision (worksheet 1)
How we know:              strongest saved evidence or derivation; comparison and necessary conditions (worksheet 4)
Mechanism:                incentive, constraint or choice; prediction and the evidence that distinguishes explanations
Closest existing answer:  author (year): their result and its conditions (econ-literature)
Contribution:             what this paper establishes that the closest answer leaves open: a new quantity,
                          comparison, mechanism, population or derived implication
Decision implication:     changed economic settings, induced responses, different preferred actions and the adopted action
Research type:            causal / theory / structural / descriptive / historical / macro / mixed
```

Select the strongest answer established by the adopted evidence. A bound can be the strongest answer. State the contribution through a specific comparison with the closest existing answer: what the existing study establishes under its conditions and what different economic object or implication the new result establishes. Prefer the evidence that changes the reader's decision over an inventory of results.

The research type identifies the inferential relations the paper must make visible. W2 places them in the order the reader needs:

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

Open the introductions and section sequences of the W0 papers side by side:

```sh
python3 harness/exemplar_pages.py map data/literatures/PAPER1.pdf data/literatures/PAPER2.pdf data/literatures/PAPER3.pdf
python3 harness/exemplar_pages.py open introduction data/literatures/PAPER1.pdf data/literatures/PAPER2.pdf data/literatures/PAPER3.pdf
```

Read how each moves from the problem to the setting, the data, the result and the channel, paragraph by paragraph, and take the order of moves that suits the reader's question and the evidence in W1. Record the papers, pages and moves taken in the imitation record. For each adopted proposition, ask what question the reader needs answered next and what evidence answers it; parallel results answer a shared question. For example, a finding that the outcome fell after treatment relative to the comparison group leads to a comparison of the margins that contributed to the decline, then to the implication of that comparison. Let the actual signs, magnitudes and scope determine the next question.

Use the closest design precedent selected at exploration intake and the [storyline and exhibits table](../../project-work/templates/storyline-exhibits.md). For each A4 claim, record its question, primary specification, data, placement reason and storyline-change condition before running the candidate analyses. In the placement reason state the question raised by the preceding adopted claim (the research question for the opening claim), the proposition the exhibit establishes, its role (central answer, evidence required by the answer, supplementary result that changes the interpretation, or work record) and what the reader would lose by omitting the item. For competing measures of the same object, compare the population covered, measurement, denominator and identifying conditions before choosing which result establishes the claim. Let the evidence revise the anticipated argument.

Adopt and place the main-text exhibits by claim in A5 of the [analysis sequence](../../econ-data/references/workflow.md#six-stages-of-data-analysis), then select the minimal robustness work that could change those claims in A6; the inference comes from the A5 package output. Record the actual adoption or rejection, its reason and placement in the existing A5/A6 rows. When evidence changes the answer or its interpretation, the claims and exhibits built on it are revised with the affected A3–A5 decisions before A6 is completed. Use the same dependency relations to update the questions and topic sentences of dependent paragraphs, the exhibits that establish them and the implications they yield. For example, when the treated group's aggregate outcome stays at the comparison group's level, examine whether changes in the underlying margins offset one another. The question of which margin drove an increase belongs to the earlier plan. The current claim sequence carries the latest adopted results and their IDs; earlier claims, specifications and unadopted results remain in the run history and the revision history.

For a new structured document, use the existing storyline's answer and its supporting result IDs (`answer.support_result_ids`). In the current `main_results` records identify the adopted result's claim ID, `revision`, `adoption`, `result_role` and `placement`; record the appendix `placement_reason`. Use the role names `central`, `essential` and `interpretation`; reserve work-record results for the analysis record. Reuse the current brief and worksheet for ordinary short or unmarked text.

Use the existing W2 section and [G1 paragraph](paragraph-workflow.md#g1-paragraph-sheet) lines to express the selected topic-sentence sequence:

```
Section:      <name>: reader's question; answer; evidence/exhibit IDs; premise from preceding section; why next section follows
  Para <n>:   <exemplar's move>; <question>; <answer as topic sentence>; <supporting worksheet item>; <premise carried forward>; <next question>
```

Ordering rules: institutions before the comparisons that use them; variable construction before the results that depend on it; dependent results in the order of inference; parallel results by their weight in the answer; symbols defined at or before first use.

Choose headings after establishing the sequence of substantive answers. Take the section sequence from the exemplar papers open beside the draft. Combine sections when they serve the same substantive proposition; preserve separate comparisons that establish distinct propositions. Keep the outlet's or author's specified headings and supply their substantive answers in the opening passages. The introduction previews the motivation, contribution and main result; the body establishes them in the order of their dependencies. In the versioned design, record a prerequisite relation from the established claim to the dependent claim and the corresponding paragraph's `depends_on` IDs. Compare the actual heading and paragraph sequence against W2 and G1 at W5.

What goes in the main text, an exhibit note, the appendix or nowhere, and at what length, follows the corresponding parts of the exemplar papers; a fact or a step of the method enters the paper where the exemplars give it a place. Keep the full execution record, alternative specifications and superseded drafts in the work record.

## W3. Compose section by section

Write each section from its plan lines and the checklist below.

When the author has registered approved editing examples in the exemplar
library of the private project, retrieve their forms for the current section's
language, research field and genre before writing. Supply `--field FIELD
--genre GENRE` to `skills/econ-writing/scripts/exemplars.py find` or `borrow`; add
`--author-id AUTHOR` to select the current researcher in a library used
by several authors. Use the generalized form
and its reason and exclusions; recover all facts, names, magnitudes and
interpretations from the current worksheet and saved results.

**Title.** Name the economic object and the relationship the paper establishes. A setting, population or design belongs in the title when it defines the claim.

Write every part below section by section, paragraph by paragraph and sentence by sentence with the corresponding units of the W0 papers open (`harness/exemplar_pages.py open PART ... --paragraphs` or `--sentences`). The checklists name the content a part must carry; which content to select, how to order and argue it, and the expressions, phrasing and vocabulary come from the papers open beside it.

Once the content and order of a part are settled, write it paragraph by paragraph through fresh agents. Put the paper's question and answer, the tree of claims under the answer, and each paragraph's claim, job and facts in a plan file (format in `harness/paragraph_packets.py`), then for each paragraph in order:

1. `harness/paragraph_packets.py select PLAN ID` prints the exemplars' counterpart sentences; a new agent reads that packet alone, chooses three or more exemplar paragraphs from two or more papers, and takes from them the number of sentences, the facts each carries and the exemplar sentences each follows.
2. `write PLAN ID` packs the chosen paragraphs whole, the chosen sentences, facts and previous paragraph; a second new agent writes the paragraph sentence by sentence.
3. `ingest PLAN ID` scans the sentences and enters them in the imitation record; a hit returns to step 2 with the hits in the packet.
4. `review PLAN ID` puts the draft paragraph beside the chosen paragraphs and each draft sentence beside its exemplar sentences; a fact line is marked where the draft keeps its wording; a third new agent writes a verdict on the paragraph's moves and hand-on, then, for every sentence, the clause order of exemplars and draft and a verdict, and `accept PLAN ID` takes the paragraph once every verdict reads `same`. Departures return to step 2, or to step 1 where they drop, add or move a sentence or a fact.

`assemble PLAN` joins the accepted paragraphs; each agent starts fresh on its packet. Finish takes a paper whose every paragraph carries an accepted mark, so the text put into the paper is the accepted text.

**Abstract.** Open the abstracts of the W0 papers. Say what happened in one sentence, as they do: the actor, the change and its size in the population studied. Open with the question, setting or method as they do.

**Introduction.** For a three-part Japanese empirical introduction with a policy decision, use the [introduction recipe](../../../runtime/WRITING.md#three-paragraph-japanese-empirical-policy-introductions). Write each paragraph beside the corresponding paragraphs of the W0 introductions; `harness/genre_structures.py skeleton --genre paper --format ecta` or `--format quarto` supplies the typesetting scaffold. Preview why the economic question matters, what this paper establishes beyond the closest answer, and what result the paper establishes and why. Use paragraphs for the argument and lists for genuinely parallel items. Use Markdown bullets in Quarto and the native `itemize` environment when editing the generated ECTA source.

**Literature review or survey.** Organize studies by the question and the object compared, explain which differences in population and design account for the findings, and end with the synthesis the paper uses.

**Institutional background and data.** The rule, timing, eligibility, information or incentive that changes choices or creates the comparison; who assigns, delivers and receives. Then state the source records, observation unit, measurement, sample, geography and period, the denominator of each rate, and the descriptive exhibits that show the population and the variation.

**Identification and empirical method.** The source of variation, the comparison and the estimand in its population, then the estimating equation, sample, weights and fixed effects, and the coefficient or aggregation that gives the estimand; state the adopted structure and determining comparison under WRITING. Name the observation, assignment, analysis and inference units. Group candidate methods by the conditions that determine their respective implications and explain the choice that determines the main result. By design:

| Design | What the section establishes |
| --- | --- |
| RCT or encouragement | assigned offer, assignment unit, eligibility; delivered treatment; assignment effect; receipt effect through the first stage |
| DiD and event study | intervention, comparison group; parallel trends in untreated potential outcomes and timing of anticipation; group-time effects, reference period, aggregation; the population each aggregate describes |
| IV | instrument's institutional source, the choice it moves, independence, exclusion and relevance; first stage and reduced form; monotonicity and the complier population for LATE |
| RD | running variable, cutoff, rule, local population; continuity of potential outcome means or the adopted local randomization conditions; for fuzzy RD, continuity of potential treatment and augmented potential outcome means or local randomization, nonzero first stage, exclusion and monotonicity for local complier effects, and the ratio of outcome and treatment jumps |
| Synthetic control | treated units, donor pool, fitting period, weights |
| Shift-share | shares and their reference period, shocks, exposure |
| Bunching | choice, incentive change, threshold; excess mass and the counterfactual density; the elasticity under the optimization model |
| Orthogonal scores, heterogeneity | target and score; heterogeneity through direct group contrasts; policy value on held-out data |

**Theory, model and proof.** Actors, objectives, feasible choices, information, timing; the equilibrium concept. Each proposition: its economic content, its formal statement, and the decisive step explained as the payoff, deviation or market response that makes it hold. Comparative statics through every affected choice, price and quantity, with changes in binding constraints. Welfare: objective, population, weights, transfers, costs and horizon, with the reference level named before the change.

**Structural estimation and counterfactuals.** Why the question needs the model's choice and interaction structure; each parameter with the variation, moment or likelihood that informs it; estimated, calibrated and fixed quantities with sources; fit in the data's units. The chain: primitives θ → equilibrium F(y; θ, z) = 0 → observation equation → estimate θ̂ → counterfactual y(θ̂, z′) → welfare from the same θ̂ and each scenario's equilibrium. Elasticities, markups and costs through the demand derivatives, ownership and conduct.

**Results.** Organize the results around the questions they answer and order the decisive comparisons by their role in W1. Use worksheet 6's Result against the predictions, Magnitude, Objections and answers, and Decision (and the existing `result_interpretation` record when used) to derive the interpretation of each decisive result. Follow the order below as a reasoning procedure; develop the relevant relations in connected prose next to their evidence.

1. Name the compared objects, the population, outcome, unit and period, and the actual estimate, observation or proposition. When comparing estimates, match the estimand, population, weights, scale and period. For contrasts across these definitions, explain which question each result answers.
2. Interpret its economic magnitude against a baseline, counterfactual or decision threshold, and compare the endpoints of any saved interval with that benchmark ([WRITING section 3](../../../runtime/WRITING.md#3-expression-rules) works an example). An interval can reach effects large enough to alter the decision; state those sizes in the text and put the interval values in the exhibit. Report an identified set with its own restrictions and interpret each set according to its statistical definition.
3. Explain whose constraint, information or choice produces the result under the model. Link a mechanism to the derivation or directly identifying evidence when available; otherwise name it as a model prediction or an explanation of the observed result. A subgroup difference in point estimates calls for a direct contrast before adopting a claim about differential effects.
4. Select the strongest competing explanation and the different observation it predicts. Compare those predictions with the existing evidence. Evidence against the model's predicted sign or ordering calls for a revised explanation and dependent claims. For competing explanations, state the additional observation that would favor each.
5. Derive the answer to the research question and its implication for the next research or economic decision. Return to the producing research step when the evidence needed to make that judgment is missing.

For theory, interpret the decisive inequality, equilibrium comparison and boundary values. For measurement, interpret the changes with sample, denominator, aggregation and alternative measures. For structural work, trace the response from primitives through choices and equilibrium to welfare and its distribution. Use the quantities and conditions defined by the research question; a theoretical proposition calls for its economic comparison and proof conditions.

**Discussion and conclusion.** Explain what the evidence establishes about the competing mechanisms, which part of the proposed explanation the observed comparison supports, and how the result changes the research or policy decision. Write it beside the W0 conclusions. Keep the comparison and the conditions that make the conclusion hold next to the claim; describe its magnitude and scope from the actual evidence. Record each quantity shown again in the conclusion, with its role there. A descriptive comparison tests predictions; an identified causal contribution requires a design that recovers that mechanism. Give the model's predictions, the observed comparison and the effects identified by the design as distinct propositions.

**Appendix.** Select each proof, measurement detail, extra exhibit and computational definition by the claim it supports and why the storyline needs it. Give each appendix item a placement reason and link to its main-text use, with the same symbols and labels. Keep other executed analyses in the work record. Select the robustness exhibits for the appendix after the main-text storyline and exhibits are settled.

## W4. Exhibits

Rebuild Figure 1 and the main table after the W0 papers' Figure 1 and main tables with the project's data. Render their pages (`harness/exemplar_pages.py open "figure 1" PDF... --render DIR`, likewise `"table 1"`) and trace the kind of figure (the raw outcome series, a map of treated and comparison units), the axes, the number of columns, the rows shown and the length of the notes. A main table puts one coefficient row across outcome or specification columns with the outcome mean and the number of observations, as the papers do. Package output from the runner goes to the appendix.

Record each figure or table in the storyline and exhibits table as [W2](#w2-section-plan) describes. Name the preceding claim's question and the next proposition the exhibit establishes in the same placement reason. Draw each exhibit's numbers from one saved result file and give its result ID. Present result tables and figures in English in the paper's format. Select figures under [data preparation P8](../../econ-data/references/data-preparation.md#p8-figures) and apply the outlet’s table settings for orientation, column count and placement.

Order rows, columns and panels by the comparison that establishes the claim, with the primary result receiving the most salient placement and decisive alternative assumptions or scales nearby. Keep the saved estimates, intervals, denominators, weights, units and periods unchanged when adapting the display. A title in the paper's usual noun-phrase style can name the object and comparison; the adjacent text or note explains the economic reading. Put definitions and the comparative and inferential conditions required by the claim in the notes; give a reference for the reproduction details.

Bind each stable exhibit ID to its adopted result ID and version, and use the current storyline's exhibit-number mapping (`exhibit_numbers`, e.g. `{"employment-table": "Table 2"}`) when numbering the text, titles, notes and cross-references. For a passage referring to another exhibit, give its current ID and number in the result record's `exhibit_references`. Inspect the document against the current storyline with `inspect_structure(body, selection=selection, storyline=storyline)`. For a re-estimation in A5 or a robustness result in A6 that changes a result, associate the exhibit with the current result and revise the dependent text. Record the previous mapping with the previous version of the work plan.

## W5. Integrate and revise

1. Lay the completed paper beside the W0 papers and read it as their reader would: the abstract, Figure 1, the main table, a results paragraph and the introduction against theirs. A part that reads below its counterparts is written again beside them. Then read the completed document as a reader. Recover the central answer from its title, opening, the sequence of topic sentences in its paragraphs and its decisive exhibits. Compare the propositions of the actual paragraphs with the W1 answer and W2/G1 plan; check what each result establishes and what question it raises for the next paragraph. Check the evidence behind each claim, where the reader learns its magnitude and conditions, which observations favor each explanation and what the reader should conclude.
2. Trace the answer from the results to the discussion and back to title, abstract, introduction and conclusion. They state the same object and numbers. Compare result IDs, roles and versions against the adopted A5/A6 records; compare the mapping from exhibit IDs to the actual number in each title, note and cross-reference. Material from an earlier version belongs in the current argument as an explicitly defined historical comparison or in the history.
3. Record each consequential mismatch in the existing review with the actual passage or frame, the supporting evidence, the effect on a reader's judgment and the proposed repair. Reuse the existing `review.assessment`, rationale and source-span bindings where available. Select the review by its effect on the answer; run a coverage audit at explicit user direction or to repair an evident local omission or unsupported claim. ID and version checks establish reference integrity; decide importance, sufficient evidence and economic interpretation by reading the argument.
4. A changed estimate, source or definition reopens every passage and exhibit that uses it and the downstream claims whose prerequisites change. In the versioned design use the existing argument dependencies and `ParagraphRun` dependency updates to locate those units. Revise their questions, propositions, evidence, placement and implications in the other current memos, slides and plans that use them. Revise the adopted result and its linked interpretations, numbers and references and archive the superseded text with its earlier evidence. Reopen the producing research step where a revised conclusion requires evidence.
5. Complete WRITING’s shared finish pass beside the exemplar documents. Resolve the argument before expression repair. Recheck the repaired passages and their dependents. For an ordinary or unmarked memo, use the known genre and its worksheet or brief for the same reader's review; the generated structure markers and the detailed manuscript record follow their existing selected paths. Which magnitudes a paragraph carries and which go to the table, note or appendix follows the corresponding paragraphs of the exemplar papers open beside it.
6. Before submission, give the rendered paper and its data folder to a fresh agent (a new Claude subagent or Codex session whose context holds these files alone) as a referee for a top general-interest journal. The brief carries the fixed principles of AGENTS.md R1–R7 and WRITING, together with the W0 papers, and asks four questions: which question does the title ask and does the main design answer it; which feasible design in public data identifies the effect more credibly than the adopted one; which exhibit or number comes from outside the saved results; which part reads below the corresponding part of the exemplar papers, and how those papers do it. The referee proposes analyses and repairs; caveats, limitation sections and alternative explanations are outside its brief. Run every proposed analysis whose data exist and revise from step 2. Save the report beside the worksheet and name it on the worksheet line `Referee report: PATH`; `hooks/check.py finish` refuses a deliverable with an abstract until that file exists.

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
   Write expression beside the exemplar sentences of the same function.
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
3. **Apply, decline or restore.** Record the author decision for each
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
   Consult `run.revision_status` for the state of re-review. The initial budget for
   automated wording repair allows one repair and one further repair after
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
target version at each action and update the record through the run's existing save, which
performs atomic writes and version checks.

### Reader trial

Use the trial after the first revision of wording and argument, when the author requests an independent reading for
the intended audience. In an ordinary local review the writer can apply the
same eight questions. Scientific review still uses the research specification as
adopted, together with its evidence.

1. Freeze the public version after the initial wording review. The reader
   packet contains the audience's prior knowledge and purpose, the body in
   publication order with unit IDs and versions, with headings, figure
   and table captions, and public notes. Generate it with
   `run.reader_packet`, selecting public units explicitly wherever the
   publication status of a unit must be confirmed. Omit private notes,
   comments, source records, research design, sentence intentions, previous
   versions, and diagnoses or suggested repairs.
2. Ask a designated fresh reviewer to read the packet alone. Keep the conversation and the private working
   record out of the reviewer's reach. The reviewer uses the knowledge stipulated for that audience
   (e.g. a structural IO specialist, an economist from another field, or a
   policy official). Keep the worker ID fixed and retrieve the return through
   `run.read_independently`, with independent execution explicitly selected
   (`independent=True`). A reading by the current writer
   (`run.record_reader_review`) is a sequential self-review.
3. Ask for the eight types below. For each, return one observation with
   `unit_id`, version, exact short `quote`, integer `type` (1–8),
   `reader_problem`, and `suggested_edit`. A finding spanning
   paragraphs names the first unit and explains the
   relation to other passages. The quote must occur in the fixed version
   identified in the row. Describe absent facts as facts for the author to
   supply and verify. Return an empty list when the text satisfies the
   questions. Wording preferences, spelling, and mechanical style belong to
   the prose review.

#### Eight questions for the reader

These are examples of editorial problems and of evidence that justifies
retaining the cited passage. The research claims are illustrative and stand apart from
any particular study.

| Type | Reader's problem and proposed edit | Evidence for retaining the passage |
| --- | --- | --- |
| 1. Ambiguous referent | “This group received the subsidy” follows descriptions of both treatment and comparison groups. Name the eligible or assigned group established by the institution. | Quote the preceding sentence that uniquely identifies the referent. A pronoun with one determinate antecedent in the same paragraph is sufficient. |
| 2. Renaming or coined term | A model defines a demand shock, then introduces “demand pressure” and leaves open whether it denotes the same primitive or another variable. Keep the defined term or state the distinction. | Cite the reader's prior knowledge of the term or the passage defining both terms and their relation. |
| 3. Undefined borrowed term | The text borrows “exposure” from another paper and leaves open which initial industry shares and shocks define exposure here. Supply the measurement definition. | Cite the earlier definition or the stated audience's knowledge of the concept when its use here follows that definition. |
| 4. Denial of an unstated claim | “The subsidy does not raise all firms' productivity” appears before any claim of a uniform effect. Lead with the estimated effect and its actual population. | Identify the theory, competing prediction, null hypothesis or source that asserts the negated proposition, with its location. |
| 5. Paragraph repeats earlier information | Two consecutive results paragraphs restate the direction of the estimated price effect while leaving out any comparison, magnitude or interpretation. Merge the repeated material. | Quote a new result, condition, economic implication or necessary summary function (e.g. a conclusion that states the estimate's bearing on the policy choice). |
| 6. Changed claim scope | An IV result for borrowers induced to refinance by a change in eligibility is summarized as the effect on all borrowers. State the complier population and setting. | Cite the text stating the population, conditions and period, or an already adopted result establishing the wider claim. |
| 7. Example mismatched with the proposition | A proposition about market-clearing prices is illustrated with one firm's optimal output holding price fixed. Give a market equilibrium example or narrow the proposition. The writer also checks the actors, choices, constraints and equilibrium conditions in the example. | Quote the passages showing that the actors, choices, constraints and outcome in the example instantiate the proposition. |
| 8. Superfluous information | A policy brief on transport subsidies describes the author's choice of plotting colors. Remove it from the reader's text. | Name the reader's task the passage enables, such as interpreting a standard error, checking a sample restriction needed for identification or reproducing an estimate. Keep information needed for those tasks, using an appendix when appropriate. |

Apply questions 4–8 to the economic content of the result as well as its
wording. The following constructed comparisons illustrate findings from
the same observations and conditions; use the existing finding types.

| Type | Finding from a shallow answer | Result that serves the reader's judgment |
| --- | --- | --- |
| 4 | Transactions rise from 10 to 12. The answer rejects additional contacts in favor of higher conversion, while both explanations predict more transactions. | The count rises by 20%. Contacts and conversion share that prediction; a comparison of contacts and of conditional conversion rates determines which explanation is supported. |
| 5 | Group A contains 13 establishments and group B contains 10 in the same period. The next sentence repeats that A has more establishments. | A has three more establishments, or 30% more than B. Give the baseline and the consequence of the comparison for the question. |
| 6 | Transactions increase from 40 to 48 among continuing sellers; an adopted comparison of all sellers gives 100 to 95. The answer claims that market transactions increased. | Continuing sellers account for an increase of eight transactions. Market transactions fell by five; the remaining sellers account for a decline of 13. |
| 7 | An extra service earns 8 and costs 10. The answer recommends operating it because revenue increases. | The extra service reduces profit by 2. With the same cost, revenue of 12 makes operating it profitable; the cost of 10 sets the decision threshold. |
| 8 | An answer about a policy's effect retains the number of executed checks and removes the condition identifying the effect or its estimated interval. | Give the adopted effect of +0.1% with its interval [−1.0%, +1.2%] and the identifying comparison when they determine which economically relevant changes lie outside the estimate. Keep counts in the work record. |

Use the reader packet for the judgment the published body supports. The
author uses the adopted evidence to resolve each scientific or interpretive
finding. A fixed-value request, a descriptive comparison or deduction from
stated premises receives the explanation its question requires; competing
mechanisms and additional calculations serve questions they help answer.

#### Decide and re-read

Process each observation against its original version using
`run.decide_reader_finding`. The author records
adoption, rejection or return for research reassessment, with the reason and
the supporting passage or adopted evidence. In a rejection, name the evidence
of the relevant kind in the last column. Check exact quotes against the frozen body.
For a paired assessment, record the judgment for each anonymous answer,
the quoted evidence for any missing or invalid inference and the comparison
that changes the reader's decision. Resolve the findings before revealing
the version mapping. Use the existing versioned history for the reviewed
passages and retain the shared inputs and answers in the private evaluation
record.
When a suggested edit needs a fact outside that body, the author verifies it
against existing research evidence. A change to the estimand, identifying
condition, quantitative result, or welfare conclusion returns to
[research review](../../econ-review/references/review.md) before rewriting. Preserve every reader finding
and decision through the versioned review history in the
[versioned revision above](#versioned-editorial-revision).

After changes affecting four or more sentences, or a change to paragraph
structure (e.g. removing or moving a paragraph), the initial default is one
further reader trial of the new fixed body. Assign a different fresh worker
for a second independent reading. The new reader receives that packet alone,
with the appropriate public captions and notes. Consult
`run.reader_recheck_status` for the changed sentence IDs, paragraph IDs and
structural change; `run.second_reader_due` returns the default decision. Resolve the new findings
as above; further trials require a new reason. A substantive evidence review follows the two-reading default when scientific claims change.

### Learn from approved editing decisions

Registration of a generalized example requires an author-owned manuscript,
an accepted correction and the author's explicit consent to learning.
The private project exemplar library retains the approved old and new
sentence or deletion, with the versioned approval reference. It also
retains the reason for the generalization and the language, field, genre and
examples outside its application. Use `run.approved_example` to register the accepted,
versioned example with consent through `exemplars.register_approved_example`.
Use `find_approved_examples` to retrieve forms for composition. Obtain
research findings from the current worksheet and saved results. For
example, generalize a change from an abstract noun phrase to a sentence with an
economic actor and choice as placeholders such as `{actor}`, `{choice}`
and `{estimate}`. Abstract study-specific
values, proper names and outcomes from the reused form, its reason and
exclusions. Keep comments from third-party manuscripts and decisions awaiting
or declined by the author in their original review records.

Classify each accepted change as a one-off wording choice or a reusable
terminology rule.
Keep the dictionary version and hash, source rule, meaning, field,
contextual matches, consultation result and exemptions with the
original unit ID, generation and source span. Give each candidate rule its generalized term and preferred wording, and
the sense in which it applies. Cite the accepted comment as its evidence,
and record the contexts of its exemptions.
For example, a rule about the econometric term instrument applies to the
variable used for identification; policy and survey instruments are exempt.
Test the candidate against the current manuscript and its exemption
examples. Obtain explicit author approval and consent before using `run.dictionary_candidate`, which submits the
candidate to `slop.propose_lexicon_entry`; use the existing project dictionary owner
to add the entry and resolve conflicts. Lexicon changes require this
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
  "predecessor_text": "Assume a binary instrument with both values occurring, independent of potential outcomes and potential treatments. It affects outcomes only through treatment, increases the probability of treatment, and weakly increases each unit's treatment status.",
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

- **Submission:** apply the journal's current instructions on length, anonymity, abstract, references, exhibits and supplements; keep the document class; build and inspect the output. Run `python3 skills/econ-writing/scripts/manuscript_check.py submission MANIFEST.json` to check the submission files, references, anonymity, replication checksums, metadata and journal limits. Save the JSON report with the submission.
- **Referee comments:** retrieve all comments together; locate each comment's question and premise in the manuscript, equations, exhibits and results; repair shared premises once, at their source; update dependent passages, then the abstract, introduction and conclusion. For a versioned run, use the comment ledger above to retain the original and identify each resolution's target version. The response states for each comment the answer, the change made, the evidence or reasoning, and the exact location ([claim coverage and re-review](result-artifacts.md#claims-coverage-and-requested-re-review)).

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

The checklist for the English causal paper registers the following checks
for the synthetic IV example. Use the estimate check for the coefficient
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
Boolean `passed`. The packet refuses a stale, failed or ill-formed
receipt. The owner of that provider is responsible for the substantive revision
comparison and its result.

### Regenerate manuscript and record

Run the read-only record check before regenerating a versioned manuscript.
It reports structured findings (path, unit ID, generation, rule ID,
severity and format version). Exit 0 denotes an intact record, 1 denotes
an inconsistency and 2 denotes an input or invocation error. Scientific
review remains a separate operation. The following commands use the
registered synthetic IV manuscript and, as the second input, a historical checkpoint
in schema 0 with the same layout. Write the migrated copy of the old checkpoint to a
new path.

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
references to output spans. It preserves the saved exhibit values, formula
bodies and labels, citations, note markers with their bodies, and raw scholarly
syntax. Populate table cells from the saved results.
Preview writes unmet checks to a separate report (by default,
`<output>.report.json`). On a structural error in the record or output,
preserve the earlier artifact. Use `--mode release`
for the current integrated manuscript once the required final checks and
the packet check that already exists have passed. Complete WRITING's
finish procedure on the resulting public manuscript.

The default public projection displays the public manuscript. Store private
author notes, intentions, editorial evidence and review history in private
work records. When the author requests the researcher record, specify
`--private-output PATH` for the unit-level TSV and keep it in private work
storage. For a referee record, specify
`--reviewer-output PATH` and the accepted comments that the author has explicitly authorized,
each named by a repeated `--reviewer-comment-id ID`. The referee record is JSONL
that carries the accepted target and the approved change reason. The researcher's
record stays in private work storage when submitting the paper. Inspect the
report's output spans before delivery, and the compiled pages when the user
asks for a PDF.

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
Disclosing the draft and the described data requires the author's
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
`path` under `work/` or `data/`, and file `sha256`. Distributing a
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
The record holds the identities of the document and unit revisions, the selected
paragraph and unit IDs, and the approved source hashes. Resuming or replacing the original
run requires its complete checkpoint, which stays in the sender's project.

From the sender's project root, build into an unused target and verify
the files. The last command restores the bundle into a separate
initialized project root (`work/receiver` in the example).

<!-- W7-CLI: bundle -->
```sh
python3 harness/reproduction.py writing-build --root . --config work/shared-config.json work/share
python3 harness/reproduction.py verify work/share
python3 harness/reproduction.py restore work/share --root work/receiver
```

Transfer of the bundle requires verification and the author's approval.
Receiving the bundle verifies the inventory and record again and checks the staged copy before
creating `work/writing-received/synthetic-iv/` in the recipient's
project. It refuses paths or links outside the permitted structure, file counts or sizes
above the limits, and identities that collide with existing manuscripts or received
records. The received directory keeps the unchanged bundle under `bundle/`. It also
holds a local `receipt.json`, which records `source_origin=received`, the original
author, the recorded authority, the reuse permission and the inventory hash. Inspect this receipt alongside the
manuscript before writing review comments that cite its document revision
and unit IDs. A failed check leaves prior manuscripts unchanged.

Choose `review-only` to permit the reader's editorial assessment, or
`cited-reference` to permit additionally cited reuse. In the latter case, record the specific adopted passage or evidence, with its
original author and source version, in the new project, and adopt that evidence
before reuse. Received material keeps its source origin, even where its expressions
are useful. Using a personal correction example requires four steps under the
approved-example procedure: correcting the researcher's own manuscript, the author's
acceptance, a recheck, and explicit consent to learn from it.

## W7. Render and report

Before converting a Markdown draft, run `python3 skills/econ-writing/scripts/manuscript_check.py DRAFT_DIR --bib REFS.bib --exhibits EXHIBIT_DIR`; it exits 1 when a citation is missing from the BibTeX file, a referenced table or figure is missing from the exhibit directory, or an exhibit file goes unreferenced. Deliver a paper as its LaTeX source: the converted body, exhibits, bibliography and preamble from the templates, kept current with each revision. Compile when the user asks for a PDF, once, with the template command (`make build-paper PAPER=...`, `make qmd-pdf QMD=...`); read the compiler log for undefined references, citations and overfull boxes and repair those at the producer. A delegated worker updates the source and stops before compilation and page rendering; page images are inspected on an explicit user request. Record the source path, and the PDF path when one was built, in worksheet section 7. Long manuscripts with versioned paragraph dependencies use the [paragraph procedure](paragraph-workflow.md).
