# Project procedure

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/project-work/references/practice.md SECTION` (its number or title).

- P1. Mode
- P2. Project decision
- P3. Clarify
- P4. Prompt
- P5. Contribute
- P6. Manage: work and allocation
- P7. Manage: changes, dates and recovery
- P8. Manage: discussion, contact, artifacts and handover
- P9. Consult: engagement from intake to acceptance
- Sections read on condition
- Review staged research files
- Write and run one research task card
- Take an Issue through review and merge
- Maintain the project boards
- Run the weekly research meeting
- Curate research materials
<!-- END GENERATED CONTENTS -->

Project work treats the project as an economic decision: who decides, what each allocation of work and resources produces, and which allocation the objective selects. Every mode runs the [economist's procedure](../../../runtime/ECONOMIST.md) first; this file adds the steps for each mode. Fill each block in the worksheet.

## P1. Mode

| Request | Mode | Steps |
| --- | --- | --- |
| Clarify requirements, scope or approach | `clarify` | P2, P3 |
| Write or improve an executable prompt | `prompt` | P2, P4 |
| Complete an assigned contribution in a case | `contribute` | P2, P5 |
| Run a project: work, people, resources, dates, handover | `manage` | P2, P6, P7, P8 |
| Carry a client engagement from intake to acceptance | `consult` | P9 |

## P2. Project decision

```
Decision maker and decision:      who chooses what, by when
Objective:                        the outcome the project serves, in its units
Feasible actions:                 the options, with their resource use and dates
Information and incentives:       who knows what; what each participant is rewarded for
Fixed requirements and authority: what cannot change, and who may change what
Completion condition:             the observable state that ends the work
```

When the division of work matters, model it before assigning: effort and measurement (CONTRACT-01, CONTRACT-07), decision rights (CONTRACT-08), team production and coordination (CONTRACT-05, CONTRACT-09); capacity and queues (MATH-04, MATH-07, MATH-09); waiting and information (INFO-02, DYN-07). Search the knowledge library with the project's words before choosing.

## P3. Clarify

1. List the consequential alternatives under the same fixed requirements and recommend one with its reason and switching condition.
2. Ask one focused question at a time to settle information or judgment that changes the result. Continue independent work meanwhile. Proceed directly on a clear request.
3. For a complex change, write in this order: observable requirements, the adopted design, the implementation steps ordered by dependency, and the interface, ownership and failure cases that matter.

## P4. Prompt

The prompt carries: objective, actual targets and inputs (bodies or accessible paths), adopted criteria, constraints, authority, the necessary order, outputs and completion conditions. Keep the quantities, prohibitions and decisions of a supplied draft. Then read the prompt as its executor would: can the executor find each input, take the first action and recognize completion? Repair what fails. Deliver the prompt first.

## P5. Contribute

```
Assignment and parent premise:   the proposition or artifact it completes
Inputs and versions:
Acceptance condition:
Result and its implication for the parent:
```

Complete the calculation, source comparison or artifact through the specialist skill and output the result with its version; when new evidence changes it, update the consumers.

## P6. Manage: work and allocation

1. State which propositions support the final judgment, and for each proposition to the evidence and work that settles it, and each piece of work to its owner, capacity and consumers.
2. Rank work by its effect on the final judgment and the feasible action, relative to its time and cost; Retain work that changes a decision.
3. Compare complete feasible allocations under the objective, decision rights and deadlines, counting displaced use of shared capacity and delay; choose with the [action selection](../../../runtime/ECONOMIST.md#selecting-an-action) rule.
4. Persistent projects use the state tools: `project-bind` registers the definitions, argument and sources; `project-view --view forecast` computes feasibility, waits, finish dates and costs under an order (repeat with `--priority TASK` and `--capacity JSON` to compare proposals); the adopted comparison is saved as `project_judgment` ([state](../../../harness/state.md#project-work)).

## P7. Manage: changes, dates and recovery

1. Keep target, approved, forecast and actual dates apart.
2. On new evidence or a delay, name the changed premise and its consumers; `project-impact` separates schedule effects from invalidated results and reports the affected and reusable tasks.
3. Compare recovery actions, adopt one under the authority that holds, register the amendment against its previous version, and restrict the rebuild to the affected results.

## P8. Manage: discussion, contact, artifacts and handover

- **Discussion and interviews:** use discussion to settle a concrete premise or decision; ask for concrete choices, dates and contrasting cases the model can evaluate; record decisions with actor, date and changed condition, and keep proposals as proposals.
- **Contact drafts:** output the complete message with recipient, purpose, timing, the information requested and the supporting material. Messages stay drafts until the user instructs sending through the actual service.
- **Artifacts:** reports, proposals, figures and slides come from econ-writing and cite their saved results.
- **Outcomes and handover:** define adoption and outcome measures with population, period, units and denominator; deliver usable artifacts and instructions to the receiving owner, with the remaining obligations and who measures the outcome.

All text follows [WRITING](../../../runtime/WRITING.md).

## P9. Consult: engagement from intake to acceptance

Keep the engagement records in `work/<engagement-id>/` under the project root. Link existing records in place. Proceed through the six stages in order and record the evidence for each transition.

1. **Intake.** In `intake.md`, record the original request, client and authorized decision maker, decision and deadline, scope, budget, deliverables and acceptance criteria. Record the analyst's independence, interests, conflicts and their resolution, and the client's agreement to the engagement terms. For each input, record the rights holder, authorized uses and recipients, access controls, storage location, retention period and disposal obligation. Use [P3](#p3-clarify) to settle terms and [release control](#review-staged-research-files) for restricted outputs. Begin decision definition when the authorized parties agree to the terms, resolve conflicts and establish the permitted data uses and storage.
2. **Decision and quantities.** In `decision.md`, apply [P2](#p2-project-decision). Define the current course of action, every feasible alternative, every affected actor and each period. In `comparison.md`, register one row per alternative × actor × period with the economic quantity, population, unit, comparison baseline, source or result ID, effect, resource cost and valuation basis. Define the aggregation across actors and periods, the decision criterion and the quantity that changes the ranking. Prepare the accounts of benefits, resource costs, transfers, externalities and fiscal costs for `skills/econ-data/scripts/research_welfare.py run`, with the price year, discount rates and distributional weights and their sources. Begin the work plan when the comparisons, required quantities and criterion determine how to select an action.
3. **Assign and execute.** In `plan.md`, name the operations, input versions, output paths, result IDs, dependencies and acceptance criteria. Use [P6](#p6-manage-work-and-allocation) and [P7](#p7-manage-changes-dates-and-recovery). Route the economic model and identification to `econ-design:design`, source needs to `econ-literature:investigate` or `econ-knowledge:lookup`, calculations to `econ-data:execute`, and assessment of the decision claims to `econ-review:assess`. Order the assignments by input dependencies: adopt the model and source definitions, produce the saved quantities, populate the comparison, then assess the recommendation. Run `skills/econ-data/scripts/research_welfare.py run` on the comparison ledger and record the present values, net fiscal costs, distributional accounts and ranks in `comparison.md`. Use [P5](#p5-contribute) and the [task card](#write-and-run-one-research-task-card) for assigned work. Begin composition when the saved quantities populate the required comparison and support the selected action.
4. **Deliverables.** Send the adopted comparison and result IDs to `econ-writing:compose` and use `econ-writing:convert` for agreed formats. In the client-facing report, present the recommendation first, then the comparison of alternatives, effects and costs, implementation steps and the technical appendix with definitions, sources and regeneration commands. Record the actual deliverable paths, versions, recipients and saved result IDs in `deliverables.md`. Begin client review when the agreed artifacts meet their recorded criteria and are ready for authorized delivery.
5. **Client review.** Use [P8](#p8-manage-discussion-contact-artifacts-and-handover) to conduct the discussion. In `review.md`, record each question, answer and cited result, the agreed decision, amendments, responsible actor, date and approved artifact version. Route changed premises through [P7](#p7-manage-changes-dates-and-recovery) and update their dependent outputs. Begin acceptance when the client's questions have recorded answers and the authorized decision maker has agreed to the final deliverable versions and acceptance criteria.
6. **Acceptance and handover.** In `handover.md`, record the client's acceptance decision and date against the criteria in `intake.md`, the accepted deliverables and the receiving owner. Record the implementation owners, delivery receipts, access instructions, data disposition record, monitoring indicators with units, population and frequency, and the source and owner of each future update. Use [P8](#p8-manage-discussion-contact-artifacts-and-handover) for the transfer. Close the engagement when the authorized client has accepted the listed versions, the receiving owners have the usable files and instructions, and monitoring and update responsibilities are assigned.

## Sections read on condition

The sections below serve long collaborations and release control. Read one when its condition holds.

| Section | Read when |
| --- | --- |
| Review staged research files | files are staged for a destination that limits who can receive the data or derived results |
| Write and run one research task card | an analysis, exhibit or manuscript task is assigned |
| Take an Issue through review and merge | the work runs on an Issue and a branch |
| Maintain the project boards, Run the weekly research meeting | the project keeps boards and meets on a schedule |
| Curate research materials | the project keeps curated sources and a materials index |
| Audit literature exploration across studies | `curation.json` registers research inquiries for comparison |

## Review staged research files

Use this procedure before committing research files when the destination limits who can receive the
underlying data or derived results. Apply the terms for the intended recipients and distribution channel.

### Fix the set of files under review

Fix the staged set as in [Fix the comparison](../../econ-review/references/code.md#fix-the-comparison): `git diff --cached --name-status` lists the additions, changes, renames and deletions, and `git ls-files -s` records the staged blob hashes. Inspect the index contents: `git show :path/to/file` retrieves the staged bytes, and a renamed path is inspected at its destination. For a transfer of earlier commits or attachments, identify those materials before assessing the transfer. Record the destination and the version of each body of material the assessment covers.

### Check the terms for each input

For each staged source file, identify who supplied the data and which agreement governs its use.
Read the clauses on raw records, redistribution, derived statistics, attribution and recipient access.
Use the approved terms for the named data vintage and destination. Cite the applicable clause by number
in a record that will circulate more widely than the agreement.

Consider the permissions attached to a file as well as its contents. Check whether the intended
recipients could open a restricted source referenced by a link and whether they are permitted to do so.
For a file that awaits permission, hold it for a later commit and record who can resolve its release.

Treat geographic or time identifiers according to the provider's terms, since joining them to other
released data can change what recipients can infer. For a result derived from several sources, check
the conditions attached to each source that contributes to it. Record any restriction that carries
through the join, even when the names of the source columns have changed.
Consult the release approvals for that combination when the licenses set different conditions.

### Inspect what the analysis produces

Follow the prepared data into each staged table, figure, notebook, report and execution log.
Inspect embedded data, model outputs, hidden sheets, notebook cell outputs, asset metadata and
archive members when the staged format can carry them. Use a read-only viewer for the resulting content.
Check whether examples, error messages or paths disclose records, identifiers or credentials.
Inspect a staged report's attachments and linked files against the terms that govern their source.

For a derived statistic, compare its population, unit, cell count and grouping with the provider's
release conditions. Check whether published totals and subtotals can disclose a suppressed cell.
Apply the provider's rules to outputs that disclose more when read together.
Read the generated figures and tables that recipients would actually receive.

In one example, an agreement allows regional averages for groups of at least ten firms. A table
can meet that threshold in its displayed rows while an execution log lists individual firms. Review
the table and log under their respective clauses. Review any total that would reveal a suppressed
group alongside the table's other rows and record the release decision for that total.

### Record what can be committed

For each reviewed path, record the source, controlling clause, destination and decision. Identify
the group or statistic cleared for release and the criterion it satisfies. Record each path to withhold
or regenerate and refer to the restricted field by name.
Keep the review record where its intended readers have access to the evidence cited in it.

For an authorized change, regenerate an approved aggregate from the adopted calculation and stage that
version. Reinspect the index after staging. When authorized to unstage restricted files, keep the
permitted local copies in the location designated for those data.
For a restricted file in an earlier commit, refer that commit and its destination to the
repository owner before any transfer. The owner decides how to handle the earlier copy.

Report the index tree reviewed and the paths ready for the named destination. When a file awaits
permission, identify the clause or provider decision needed to settle its release.

## Write and run one research task card

Start with [the research task card](../templates/research-task.md) for an assigned analysis, exhibit, or manuscript task. Give the card one task title and five sections named Inputs, Outputs, Adopted result, Acceptance condition and Regeneration command. Fix the input paths and versions, output paths or IDs, result ID and its economic definition, and the observations that establish completion. Give the command's cwd and put the exact command in a code fence. For a new estimate, name the adopted specification and the result ID to produce. Validate the card with [the local validator](../../../harness/research_task.py) using `pixi run --locked python harness/research_task.py path/to/card.md`.

Use one producer for each saved result. Give a dependent task the producer's chosen output and definition versions. In the example, the drawing task loads the existing state means and changes the article palette. Run the declared command and report the actual exit code, produced paths, result ID and definitions that the next reader uses. Record a failed stage and its command when execution stops there. The public task card and validator above implement this procedure.

## Take an Issue through review and merge

For Issue `#42`, use the research task card as the Issue body or link to it. Assign the researcher and record the acceptance condition on the Issue. Start `42-employment-palette` from the adopted integration branch. On that branch edit `paper-theme.json`, inspect the scoped diff, run the card's regeneration command and run the repository checks locally with `make check`. Stage the named changed files and commit with `Refs #42`.

Send the branch and its local check output for review. When the project uses a remote, link the authorized PR to the Issue with `Closes #42`. The reviewer compares the diff with the card and reviews the selected result, regenerated figure and local checks at the proposed commit. Apply review changes on the same branch, rerun the local checks and obtain approval for the resulting commit. Merge that reviewed commit into the integration branch. In a local repository, record the review approval, merge SHA and accepted outputs on the Issue record and close it. See the [public Issue procedure](../../../harness/state.md#github-issues-and-projects).

## Maintain the project boards

Copy the [project board records](../templates/project-board.md) to `PROJECT/project-board.md`. To run the synthetic example, copy its [exploration record](../templates/exploration-record.md) beside the board records. For a new project, start with an empty exploration records table and register its records as work proceeds. Give each purpose its own bullet. Assign each work-plan row to a perspective and use its ID for the task card. Write perspective purposes with `<br>` between items and list issue IDs with commas. Record each idea's task and source, and score impact and solvability from 1 to 5.

For hypotheses from exploration, use the hypothesis ID and finding ID columns. Link each F-ID to its saved result relative to the board, for example `[F-001](analysis/exploration/result.json)`. Use a comma between links. Record the issue, competing prediction, decision criterion, verification state and next work-plan ID. Use one row per hypothesis. Board generation retrieves the saved exhibits and ranks the linked verification by `impact × uncertainty`.

Run `python3 harness/project_board.py update --root . --finding-stub FINDING --finding-gallery PROJECT_RELATIVE_GALLERY --hypothesis H-001a` to import a dashboard observation. The board assigns an F-ID, checks the evidence rows against the saved Gallery and adds the link to the hypothesis. Import the same observation again to recover its F-ID and refresh the board.

In the exploration records section of the source board, register the project-relative record path and the perspective ID in their respective columns. List records in the order the work ran. The update loads those records and shows their issues, revised scores and change history. Use new issue IDs within the project and reuse an existing ID when updating its issue.

Run `pixi run --locked python harness/project_board.py update --root PROJECT` at project setup and after editing records, changing work status or saving a report. The command writes `board.md` and `board/<perspective-id>.md`. Inspect the overall progress, running work and ranked ideas first. Follow a perspective link for its issues, evidence and work plan. The progress meter counts completed tasks. Ideas awaiting action appear first, in descending order of impact × solvability. Verification follows `impact × uncertainty`.

Use the input section of either board for a redo or correction entry for `W1` using the board template, or a text note. Retrieve open entries in `board/feedback.json` when the turn announces feedback. Act on the specified ID and run the update with `--resolve FEEDBACK_ID` when the instruction is addressed. Save work reports under `reports/<task-id>.md`. The count in `Remaining` or its Japanese equivalent sets the status to completed at zero and running above zero. Its first bullet gives the next finding. For earlier reports written with `→`, use the text after the first arrow. The items in `Findings` or its Japanese equivalent supply evidence for ideas assigned to the task. A sent-back task keeps that status until the work plan changes or the redo feedback is resolved.

## Run the weekly research meeting

Write the summary, story and work plan before analysis. For each issue, give the decision its answer changes, what remains to be resolved and the evidence available by the deadline. For each hypothesis, give the observations that would support, revise or drop it.

- Daily. Use one task card per stage. At each stage boundary and every five minutes during active work, add a progress line with time, work, finding and next expected finding, then run the board update command above to refresh the display in Japan Standard Time. Report through [REPORT](../../../runtime/REPORT.md).
- Weekly. On the meeting day draft the next meeting's issues and answers. Use `impact × uncertainty` to order verification. Start with open questions whose answers change the decision. Confirm consequential answers with settled evidence, weigh the cost of resolving open questions with little effect on the decision, and defer settled checks with little effect. Update the summary, story, decisions and work plan from the findings. Turn the story into claim titles and a deck skeleton, then attach the saved exhibits. Confirm the meeting with the [meeting runner](../../../harness/meetings.md#create-a-bundle) to regenerate the boards.
- Comments. Comment on a member's work in the research-meeting form of [value V5](../../econ-review/references/value.md#v5-comments): the main finding, then the improvement that adds most value, with place, operation, knowledge and value.
- Each round. Review the summary with the project owner and decide the open issues. The decision sets the research question, specification, data request, next estimate or submission.

Validate the board with `pixi run --locked python harness/research_task.py board path/to/board.md`. Give a reason in the work-plan row when work with little effect on the decision runs ahead of an open question that changes the decision. The public board template and meeting runner above implement this procedure.

## Curate research materials

Use the [materials index template](../templates/materials-index.md) for the generated overview. Set up `curation.json` beside `project-board.md`. Give `documents` the directories that hold curated Markdown or Quarto sources. Set `adoption` to the adoption manifest and give it `gallery_registry` and `curation_results`, which maps each R-ID to a Gallery statistic key. Use `state_store` to select a task store when the project uses a store other than `.agents/state/team.json`. Record decisions in the task context. Use `source` for the decision's original record and `supersedes` for the earlier D-ID.

Start each source with a fenced status header. Use one `key: value` per line between `---` delimiters. Set `id` to an identifier such as `A-004`, `kind` to `data`, `analysis`, `results`, `drafts`, `meetings`, `readings` or `decisions`, and `status` to `current`, `draft` or `superseded`. Write `supersedes: []` and `depends_on: {}` as JSON values, listing earlier document IDs in the array and mapping dependency IDs or project paths to versions in the object. Decision dependencies use their declared version. Results use the version displayed in the materials index, and files use SHA-256. Open current sources with `## Purpose` and `## Conclusion` or their Japanese equivalents. Give each opening a paragraph and keep the source within 160 lines.

Set `ERS_CURATION_WRITER` in private operations to the writer command. For Codex, use the existing read-only writer options with `-c 'model_reasoning_effort="low"'` and keep the model choice in private settings. Run `make curate PROJECT=PROJECT_PATH` to refresh the materials index and save the curator's table. Leave corrections under `メモ（ここに書く）` in `MATERIALS.md`. Each `- ID 修正: 指示` joins the next curation task.

Read the curator's proposal and register its claims and sources before rewriting. Use the [claim record](../../econ-writing/references/explain.md) for reading materials and the existing evidence contract for results and drafts. Develop the revision in draft and run `python3 harness/research_curation.py check --root PROJECT_PATH` on the candidate current version before adoption. Keep the passing record beside the document. For a replacement, set the earlier source to superseded and record its ID on the new source. Curation moves the earlier file into `archive/` and leaves a pointer at its original path.

To retire many finished work records at once, write a `src`/`dst` manifest, run `python3 harness/workspace_archive.py refs MANIFEST --scan LIVE_DIR` and repoint or keep every listed reference, then `move MANIFEST --log FILE` (the log's `.undo.tsv` reverses it); `index DIR --output DIR/INDEX.md` lists result packages with their report titles. Name the live directories in `--scan`; a whole large `work/` on a network mount takes minutes.

Keep the project's entry file as the whole reading list of a new session. After each task report and each move, run `python3 harness/workspace_archive.py --root REPO context PROJECT/README.md`: it prints the entry's size, each named path absent from the disk, and each older version named beside a newer one (`draft-v1` beside `draft-v2`). Repair the absent paths in the entry, state in the entry why an older version stays, and move finished records out with `refs` and `move`. `--depth 1 --budget CHARS` adds the Markdown files the entry names to the count. `harness/project_board.py update` runs the same check on `README.md` in the project root and returns it as `entry_context`.

### Audit literature exploration across studies

Add a `literature_audit` array to the existing `curation.json` for the research inquiries to compare. Each entry names one distinct `research_id`, its `exploration` record, and the original-source record paths in `source_records`. For example, add this field to the project's existing configuration (synthetic labor and industrial-organization projects):

```json
{
  "literature_audit": [
    {
      "research_id": "wage-floor",
      "exploration": "work/wage-floor/exploration.md",
      "source_records": ["data/wage-floor/source_record.json"]
    },
    {
      "research_id": "merger-entry",
      "exploration": "work/merger-entry/exploration.md",
      "contract": "work/lit/merger/contract.json",
      "landscape": "work/lit/merger/landscape.json",
      "source_records": ["data/merger/working-papers/source_record.json",
                         "data/merger/journals/source_record.json"],
      "search_events": ["work/lit/merger/search_events.jsonl"],
      "fetch_events": ["work/lit/merger/fetch_events.jsonl"],
      "watch_dir": "work/lit/merger/watch"
    }
  ]
}
```

Resolve configuration paths relative to the project root. When `contract` is omitted, follow the exploration record's `文献探索` link. Omit `landscape`, `search_events`, `fetch_events` and `watch_dir` to use the corresponding ledger locations adjacent to the contract, or adjacent to the exploration record in the absence of a linked contract. Supply the actual path lists when logs are stored in separate locations. Register the original-source records even when the same research has preprint and journal versions. An omitted original-source record list leaves those metrics unobserved. The registered files are the sole source for discovering research projects.

Run `python3 harness/research_curation.py audit --root PROJECT_PATH` to regenerate the audit alone. The curation refresh also regenerates the audit for registered projects, with its progress indication in the project context, while retaining the materials-index procedure. Projects that omit the literature audit keep the existing curation workflow. Read these report tables at the project root:

| File | Unit and interpretation |
|---|---|
| `literature-audit.tsv` | One row per research ID, most recent observed event first. Issue coverage comes from the evidence contract, checked against the existing exploration's leaf IDs when available; a settled issue requires the determining original evidence. Completed rounds begin after round 0; `search_rounds` counts distinct later rounds with actual search attempts. `unique_studies` uses the canonical paper ID of available bodies; `unique_documents` counts those editions by ID and raw hash and drops unavailable and missing bodies. Media/language distribution uses those editions, with unrecorded metadata marked. `read_documents` and `adopted_documents` use corpus reading and adoption states; `read_failures` counts editions with an unavailable body. Source acquisition failures are counted from source-purpose events, while watch failures and watch new/updated counts use distinct L7 states. The `daily_costs` object summarizes each day's recorded and reported costs; the daily table also gives attempts and missing metrics. |
| `manual_vs_record.tsv` | For each reported metric, compare `reported` and `computed`; numeric `difference` is reported minus computed except for unobserved or partial machine metrics. Inspect `reason`. Preserve generic exploration rounds and stopping reasons separately from the literature contract. |
| `invalid_events.tsv` | Invalid log location and explanation, with a line number for JSONL events. When the search ledger is complete, a fetch that specifies an unrecognized search `event_id` is isolated. Valid observations remain available for partial aggregation. A blank metric is unobserved; consult `missing_metrics` even for populated partial metrics. An empty successful search or zero-new watch result is a logged result, and an absent log is a missing record. |
| `literature-daily.tsv` | Day in JST, search and acquisition/other fetch attempt records (planned events are dropped), failures and event `costs` by unit. `reported_costs` holds manually recorded day costs separately, and `missing_costs` counts events with a missing cost. Consult `missing_metrics` for partial streams. Total researcher minutes, monetary costs and each currency by unit. |
| `literature-rules.tsv` | The rule-evidence history and findings on unsupported threshold changes. Retain earlier versions, compare prior trials and adopt a changed rule through recorded decisions. |
| `literature-feedback.tsv` | Optional assessment from the existing exploration record, associated with run, time, cost and stopping reason; retain the text as supplied. |

Use the report in the weekly research meeting to choose the next consequential investigations. An increase from four to six editions of the same four studies leaves four distinct studies; synthesis records overlapping populations, datasets and periods and uses the corresponding dependence structure; a search that returns zero hits is a completed search and a failed request is a missing result; a new official release is a search lead until its evidence is inspected and adopted. Compare the denominator of settled issues and the decision each issue affects before drawing conclusions from coverage or cost. When reconciling a discrepancy, add the evidence or the reason to the existing exploration or task record while leaving earlier search, acquisition or watch events as recorded. The [exploration procedure](exploration.md#evidence-for-changing-an-exploration-rule) governs the feedback and rule-evidence entries.
