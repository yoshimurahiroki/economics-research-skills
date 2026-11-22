# Project procedure

Project work treats the project as an economic decision: who decides, what each allocation of work and resources produces, and which allocation the objective selects. Every mode runs the [economist's procedure](../../../runtime/ECONOMIST.md) first; this file adds the steps for each mode. Fill each block in the worksheet.

## P1. Mode

| Request | Mode | Steps |
| --- | --- | --- |
| Clarify requirements, scope or approach | `clarify` | P2, P3 |
| Write or improve an executable prompt | `prompt` | P2, P4 |
| Complete an assigned contribution in a case | `contribute` | P2, P5 |
| Run a project: work, people, resources, dates, handover | `manage` | P2, P6, P7, P8 |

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


## Adapted working principles

Write the research specification from the conversation and its settled economic decisions.
State the economic question, intended decision, and requested research artifacts.
Choose the strongest default supported by the stated objective and carry the research forward.
Hand off the research by referencing existing artifacts by path.
Record each settled economic decision in one authoritative artifact.
Delete redundant assumptions, repeated instructions, and unused research tasks before adding work.
Choose the smallest change that delivers the requested economic result.

## Review staged research files

Use this procedure before committing research files when the destination limits who can receive the
underlying data or derived results. Apply the terms for the intended recipients and distribution channel.

### Fix the set of files under review

Use `git diff --cached --name-status` to identify the staged additions, changes, renames and deletions.
Record the index tree with `git write-tree` and inspect the contents stored in the index. For a regular
file, `git show :path/to/file` retrieves the staged bytes independently of the working copy.
Inspect the destination of a renamed path as well as its staged contents.
For a transfer of earlier commits or attachments, identify those materials before assessing the transfer.
Record the destination and the version of each body of material the assessment covers.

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
