---
name: project-work
description: Clarify economics project requirements, write prompts, complete contributions and manage delivery. Create, revise or install ERS content; initialize research projects.
---

# Project work

1. `clarify` settles requirements, `prompt` writes executable prompts, `contribute` delivers assigned work and `manage` runs resources and handover through [case connection](references/practice.md).
2. Research uses [ECONOMIST](../../runtime/ECONOMIST.md): record the decision maker, stakes, adopted economic structure and source tags in the worksheet. Reuse saved results and complete the deliverable through [WRITING](../../runtime/WRITING.md).
3. `skill` follows [ERS content](references/skill.md); `init` follows [project setup](references/init.md). Code, development and file operations run directly as coordinator.

## Classify and explore a task

Classify each task at intake using [the exploration procedure](references/exploration.md). Use the same procedure for problem setting, planning and review when the best question or approach is still open. Keep the exploration record beside the assigned task card or worksheet, and run `python3 harness/research_task.py explore FILE` before closing the task. Advance the issue tree with each finding and register the record on the project board.

## Write and run one research task card

Start with [the research task card](templates/research-task.md) for an assigned analysis, exhibit, or manuscript task. Give the card one task title and five sections named Inputs, Outputs, Adopted result, Acceptance condition and Regeneration command. Fix the input paths and versions, output paths or IDs, result ID and its economic definition, and the observations that establish completion. Give the command's cwd and put the exact command in a code fence. For a new estimate, name the adopted specification and the result ID to produce. Validate the card with [the local validator](../../harness/research_task.py) using `pixi run --locked python harness/research_task.py path/to/card.md`.

Use one producer for each saved result. Give a dependent task the producer's chosen output and definition versions. In the example, the drawing task loads the existing state means and changes the article palette. Run the declared command and report the actual exit code, produced paths, result ID and definitions that the next reader uses. Record a failed stage and its command when execution stops there. Sources H §§32.1–32.4. E `docs/workflow/ai_coding.md:118–147`, revision `6b3ea9b`.

## Take an Issue through review and merge

For Issue `#42`, use the research task card as the Issue body or link to it. Assign the researcher and record the acceptance condition on the Issue. Start `42-employment-palette` from the adopted integration branch. On that branch edit `paper-theme.json`, inspect the scoped diff, run the card's regeneration command and run the repository checks locally with `make check`. Stage the named changed files and commit with `Refs #42`.

Send the branch and its local check output for review. When the project uses a remote, link the authorized PR to the Issue with `Closes #42`. The reviewer compares the diff with the card and reviews the selected result, regenerated figure and local checks at the proposed commit. Apply review changes on the same branch, rerun the local checks and obtain approval for the resulting commit. Merge that reviewed commit into the integration branch. In a local repository, record the review approval, merge SHA and accepted outputs on the Issue record and close it. Sources H §16.2. E `docs/workflow/version_control.md:117–167`, revision `6b3ea9b`.

## Maintain the project boards

Copy the [project board records](templates/project-board.md) to `PROJECT/project-board.md`. To run the synthetic example, copy its [exploration record](templates/exploration-record.md) beside the board records. For a new project, start with an empty exploration records table and register its records as work proceeds. Give each purpose its own bullet. Assign each work-plan row to a perspective and use its ID for the task card. Write perspective purposes with `<br>` between items and list issue IDs with commas. Record each idea's task and source, and score impact and solvability from 1 to 5.

For hypotheses from exploration, use the hypothesis ID and finding ID columns. Link each F-ID to its saved result relative to the board, for example `[F-001](analysis/exploration/result.json)`. Use a comma between links. Record the issue, competing prediction, decision criterion, verification state and next work-plan ID. Use one row per hypothesis. Board generation retrieves the saved exhibits and ranks the linked verification by `impact × uncertainty`.

Run `python3 harness/project_board.py update --root . --finding-stub FINDING --finding-gallery PROJECT_RELATIVE_GALLERY --hypothesis H-001a` to import a dashboard observation. The board assigns an F-ID, checks the evidence rows against the saved Gallery and adds the link to the hypothesis. Import the same observation again to recover its F-ID and refresh the board.

In the exploration records section of the source board, register the project-relative record path and the perspective ID in their respective columns. List records in the order the work ran. The update loads those records and shows their issues, revised scores and change history. Use new issue IDs within the project and reuse an existing ID when updating its issue.

Run `pixi run --locked python harness/project_board.py update --root PROJECT` at project setup and after editing records, changing work status or saving a report. The command writes `board.md` and `board/<perspective-id>.md`. Inspect the overall progress, running work and ranked ideas first. Follow a perspective link for its issues, evidence and work plan. The progress meter counts completed tasks. Ideas awaiting action appear first, in descending order of impact × solvability. Verification follows `impact × uncertainty`.

Use the input section of either board for a redo or correction entry for `W1` using the board template, or a text note. Retrieve open entries in `board/feedback.json` when the turn announces feedback. Act on the specified ID and run the update with `--resolve FEEDBACK_ID` when the instruction is addressed. Save work reports under `reports/<task-id>.md`. The count in `Remaining` or its Japanese equivalent sets the status to completed at zero and running above zero. Its first bullet gives the next finding. For earlier reports written with `→`, use the text after the first arrow. The items in `Findings` or its Japanese equivalent supply evidence for ideas assigned to the task. A sent-back task keeps that status until the work plan changes or the redo feedback is resolved.

## Run the weekly research meeting

Write the summary, story and work plan before analysis. For each issue, give the decision its answer changes, what remains to be resolved and the evidence available by the deadline. For each hypothesis, give the observations that would support, revise or reject it.

- Daily. Use one task card per stage. At each stage boundary and every five minutes during active work, add a progress line with time, work, finding and next expected finding, then run the board update command above to refresh the display in Japan Standard Time. Report through [REPORT](../../runtime/REPORT.md).
- Weekly. On the meeting day draft the next meeting's issues and answers. Use `impact × uncertainty` to order verification. Start with open questions whose answers change the decision. Confirm consequential answers with settled evidence, weigh the cost of resolving open questions with little effect on the decision, and defer settled checks with little effect. Update the summary, story, decisions and work plan from the findings. Turn the story into claim titles and a deck skeleton, then attach the saved exhibits. Confirm the meeting with the [meeting runner](../../harness/meetings.md#create-a-bundle) to regenerate the boards.
- Each round. Review the summary with the project owner and decide the open issues. The decision sets the research question, specification, data request, next estimate or submission.

Validate the board with `pixi run --locked python harness/research_task.py board path/to/board.md`. Give a reason in the work-plan row when work with little effect on the decision runs ahead of an open question that changes the decision. Sources `work/inventory4/consulting-reference.md` §§2–7, 8.1 and 13. E `docs/workflow/weekly_iterations.md:18–25,54–65`, revision `6b3ea9b`.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- `contribute`: Complete an assigned project contribution from its adopted economic model through research, calculations, consultation drafts and actual artifacts.
- `manage`: Manage a project or shared portfolio through its economic decision, evidence, work, resources, authorized changes, outcomes and handover.
- `clarify`: Clarify requested task requirements, scope or work approaches; compare consequential alternatives and complete the adopted brief or specification.
- `prompt`: Create, rewrite or improve an explicitly requested execution prompt from the user request or supplied draft. Preserve technical instructions, inputs, outputs and validation examples.
- `skill`: Create, revise or install an ERS skill, operation, reference, profile or template.
- `init`: Start or set up a new research project or repository.
<!-- END GENERATED MODES -->

## Curate research materials

Use the [materials index template](templates/materials-index.md) for the generated overview. Set up `curation.json` beside `project-board.md`. Give `documents` the directories that hold curated Markdown or Quarto sources. Set `adoption` to the adoption manifest and give it `gallery_registry` and `curation_results`, which maps each R-ID to a Gallery statistic key. Use `state_store` to select a task store when the project uses a store other than `.agents/state/team.json`. Record decisions in the task context. Use `source` for the decision's original record and `supersedes` for the earlier D-ID.

Start each source with a fenced status header. Use one `key: value` per line between `---` delimiters. Set `id` to an identifier such as `A-004`, `kind` to `data`, `analysis`, `results`, `drafts`, `meetings`, `readings` or `decisions`, and `status` to `current`, `draft` or `superseded`. Write `supersedes: []` and `depends_on: {}` as JSON values, listing earlier document IDs in the array and mapping dependency IDs or project paths to versions in the object. Decision dependencies use their declared version. Results use the version displayed in the materials index, and files use SHA-256. Open current sources with `## Purpose` and `## Conclusion` or their Japanese equivalents. Give each opening a paragraph and keep the source within 160 lines.

Set `ERS_CURATION_WRITER` in private operations to the writer command. For Codex, use the existing read-only writer options with `-c 'model_reasoning_effort="low"'` and keep the model choice in private settings. Run `make curate PROJECT=PROJECT_PATH` to refresh the materials index and save the curator's table. Leave corrections under `メモ（ここに書く）` in `MATERIALS.md`. Each `- ID 修正: 指示` joins the next curation task.

Read the curator's proposal and register its claims and sources before rewriting. Use the [claim record](../econ-writing/references/explain.md) for reading materials and the existing evidence contract for results and drafts. Develop the revision in draft and run `python3 harness/research_curation.py check --root PROJECT_PATH` on the candidate current version before adoption. Keep the passing record beside the document. For a replacement, set the earlier source to superseded and record its ID on the new source. Curation moves the earlier file into `archive/` and leaves a pointer at its original path.

### Repository growth and reviewed records

For each area in the simplification queue, B records proposals in TSV with columns `id path kind requirement reason tests lines user_request`. B identifies the requirement that each file meets and the existing checks that establish it. C applies the approved rows and records the observed change and the retained checks. Review any proposed removal of a user-requested rule or check before C applies it.

After a stage passes review, transfer each adopted decision to the decision log with its source and each changed requirement to the ledger with its review evidence. Verify that those records preserve the decisions, obligations and evidence needed for resumption. Delete that stage's progress, prompt and execution logs after the transfer.
