# Delegation and continuation

## Native model roles

The lead, implementer, retriever, specialist and reviewer apply the same rules in every host. Usage quota ranks above elapsed time: choose the plan that spends the least quota for the same deliverable.

Assign the model and reasoning effort by task type. The user's tighter settings and the host's supported fields prevail.

| Task type | Work | Effort | Model |
|---|---|---|---|
| retriever | settled search, extraction, comparison, conversion | low | cheapest adequate |
| implementer | bounded change or calculation | low, medium for diagnosis | cheaper tier |
| reviewer | independent review in fresh context | medium | host default |
| specialist | exceptional hard core | medium | host default |
| lead | question, decisions, integration | medium | host default |

High effort needs a declared hard judgment (identification, counterfactual, economic interpretation) written in the assignment. Ultra effort stays outside every default and needs the user's explicit instruction. Mechanical work goes to the cheaper tier. Model names are host-specific and come from the host configuration or `ERS_DELEGATE_MODEL_<TYPE>`.

Cap each worker command in time (retriever 300 s, implementer 600 s, reviewer 600 s, specialist and lead 900 s by default). A worker ends when its report is written. A restart states the reason or the change that sets the second run apart from the first; an unchanged rerun spends quota for the same result.

The lead owns the question, specification, adoption and integration. Assign each operation by the decision it serves and the evidence it must obtain. Give the most consequential open comparison priority. Delegate a bounded operation when its benefit exceeds coordination cost; a single available slot, a single-agent host or a small task gives direct execution by the lead.

## Shared work

Give each worker a brief in the form of [HANDOFF](HANDOFF.md): the user's request in the user's words, settled decisions, inputs, owned scope, operations and done-when checks. `python3 hooks/conduct.py brief FILE` returns a brief missing the request, the deliverable or the owner. Cite fixed specifications and settled sources by path and section, and pass the excerpts and paths the operation needs. A worker whose specified implementation fails stops and reports the command, message and cause; the specified implementation produces the results. Use one writer per file or owned region. Workers consult the current-stage procedure and reuse supplied source bodies. Preserve others' edits. A worker may search for and save exemplar documents; the writer reads them through, and no worker returns summaries, measurement tables or excerpts of exemplars in place of that reading. Paragraph writing through `harness/paragraph_packets.py` gives each select, write and review packet to a new agent with the packet file alone, one at a time in paragraph order. A worker who prepares a paper or slides updates the LaTeX or Quarto source and stops; compilation and page rendering happen once, by the template command, when the user asks for the PDF. Run `python3 harness/slop.py count --hits FILE` on the brief before launch and on the worker's prose deliverables within its owned scope before acceptance; a worker's wording carries into every later brief that reads it, so return each listed hit for a rewrite until the count reaches zero.

## Parallel delegation

Sequential execution is the default. Run assignments in parallel when they are independent in results and write scope and their shared context is small, so that each brief stays short and the combined usage stays below the sequential plan. Shared fixed inputs are read concurrently. Assign precedence when one operation writes an input of another, when write scopes overlap, or when operations change the same external target. For persistent project work, select eligible tasks through [the existing state and project views](../harness/state.md#dispatch-and-completion); for ordinary work, use the ordered assignments in the worksheet and briefs.

1. Take the eligible assignment of highest priority and start it through the native host; keep its ID and owned scope. When the conditions above hold for further assignments, start them within the available child slots and the user's concurrency instruction. The lead advances its own design or interpretation meanwhile and waits for a result through the host's event or wait interface when it needs one.
2. On each completion event, receive that assignment's report, release its slot and record the result for reuse. Restore an interrupted assignment through Resumption. Reconsider the next operations using the received evidence, and start the operations that the results have made eligible.
3. Repeat until the requested results and their dependent operations are complete. Reuse the received results in later briefs and in the final comparison; repeat an operation when its inputs changed. When reporting that a task is being delegated, start it first and report its actual running state. Report a completed assignment with its result.

## Run state, ownership and acceptance

This section owns the state, ownership and completion rules of an assignment. [The delegation CLI guide](../docs/ai/delegation.md) shows how to launch a series and read its output.

An assignment is in one state:

| State | Meaning |
|---|---|
| `queued` | Waiting for a free slot or for predecessor results |
| `running` | The worker has started |
| `done` | The worker updated the report and exited with code 0, or the runner ended it after the report stayed unchanged for the report grace period; the gate can check the package |
| `refused` | The worker's own final response refuses, or short exits leave the report unchanged after the attempt limit |
| `stalled` | The log, report, progress file and declared outputs stayed unchanged for the stall interval |
| `failed` | Launch or execution error, time cap reached, a long exit that leaves the report unchanged, an unmet dependency, an interrupted run or a missing runner |

Each package runs once by default. A restart needs the attempt limit raised together with its reason, which is recorded in the package state; it applies to a short execution (under 5,000 reported tokens, or under 5,000 log bytes when the count is absent) that exits with code 0 and leaves its report unchanged. A package starts after its predecessors are `done`. A refusal is the worker's own final response; wording quoted in the log stays in the log. When the series directory holds `legitimacy.md`, a refused package reruns once with that statement placed before the brief, and the state records the restart; without the file the refusal ends the package. The report grace defaults to 120 seconds.

The ticket fixes ownership before dispatch: the `files` column lists the paths the package writes, `outputs` lists the paths it must produce inside them, and `depends` fixes the order of packages that share a path. A package passes acceptance when three records agree.

1. **Own changes.** The paths whose content ID changed between the package's start snapshot and its end point are its changes, commits made in between among them. A path already modified at the start counts as the package's own when the package rewrote it. A changed path inside the ticket's `files`, `impl/PKG/`, `PKG-progress.md` or `reports/PKG.md` is owned. A path that a concurrent package also changed inside its own window and owns is a peer path. Every other changed path is outside, and one outside path rejects the package.
2. **Run receipt.** The state is `done` with exit 0.
3. **Declared outputs.** The report and each path in `outputs` exist and are newer than their versions at the start snapshot.

The ticket's acceptance command then runs, exits 0 and runs at least one test; a command with zero tests is rejected. A passing receipt is reused when the command, HEAD and working-tree content match the earlier run. A package that passes all of these is complete, and the lead merges its changes and performs the lead-owned repository operations. The report format and the saved-state claims follow [REPORT](REPORT.md#saved-state).

## Return and integration

The worker submits a work report in the form of [REPORT](REPORT.md), with commits, paths and run receipts as evidence and the remaining operations counted. The lead checks it with `python3 hooks/conduct.py report FILE --repo DIR` before integration. The lead compares the reports with the original question, settled decisions and latest evidence. Select the conclusion, decisive comparison, interpretation and conditions the reader needs. Compare the population, outcome, unit, period, method, model premises and source of identifying variation of each result. Explain which comparison answers the question and why the adopted result is more informative; retain opposing evidence when it changes the conclusion or confidence in it. Record the source for the decision and use the result in the reader-facing answer.

Keep bulk artifacts and execution receipts in their owned paths. Combine repeated operation records by referring to their saved ledger. Use the formal report for handback and a reader-facing answer in the relevant form of [WRITING](WRITING.md).

For example, continuing firms grow while the sum of activity across continuing firms, entrants and exiting firms falls. The lead chooses the result for all firms when the question concerns total market activity. The continuing-firm result can help explain the contribution of entry and exit when the measures use a common scale. The lead reports that difference in coverage beside the adopted result and keeps both sources in the research record.

## Resumption

Recover the original request, fixed inputs, completed work and next authorized action from the existing worksheet and [saved work](../harness/state.md#find-saved-work). Reuse settled content. User cancellation and pause instructions govern continuation.

Find the existing assignment by task ID in the worksheet, project board or saved task state. Check its owner, status and approved scope against the current request.

Resume an open assignment with its recorded owner and next authorized action. Use the saved result for a completed assignment. Create a new assignment when the approved operation needs a new owner or scope, using the handoff brief to record that change.

For concurrent assignments, restore their running IDs from the host and existing task records, receive available completed results and refill the freed slots through Parallel delegation.

## Requested usage accounting

Use actual host usage through the [usage interface](../harness/state.md#observed-execution-usage). Record requested and returned model settings, effort, time and exposed usage fields. Compare work under the same inputs and deliverable, and move a task type to a cheaper setting when the cheaper result meets the done-when checks.

## Review findings and independence

Independent review follows an explicit assignment in fresh context. Record the reviewer, scope, prior exposure and actual evidence. Economic review follows ECONOMIST Economic priority, Requested work and econ-review: the requested review objective, weakest sufficient premises and strongest derived conclusion; impact over accuracy always applies; upstream problem setting follows explicit user specification. The parent owns adoption. For conflicting reviews, compare the arguments against the evidence and record the reason for the adopted finding. Apply the requested review objective to the answer; retain the evidence and any condition that changes it.
