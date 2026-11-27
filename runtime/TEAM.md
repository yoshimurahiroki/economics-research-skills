# Delegation and continuation

## Native model roles

The lead, implementer, retriever, specialist and reviewer inherit the client's model and reasoning settings. Explicit assignments can select supported overrides. Run delegations one at a time and reserve the lead's work for design and integration.

The lead owns the question, specification, adoption and integration. Assign each operation by the decision it serves and the evidence it must obtain. Give the most consequential open comparison priority. Delegate a bounded operation when its benefit exceeds coordination cost. Apply the supported model fields and the user's tighter settings. [Native limits](../docs/ai/config-templates/README.md#native-delegation-limits) govern host capacity.

## Shared work

Give each worker a brief in the form of [HANDOFF](HANDOFF.md): the user's request verbatim, settled decisions, inputs, owned scope, operations and done-when checks. Check it with `python3 hooks/conduct.py brief FILE`. Use one writer per file or owned region. Workers consult the current-stage procedure and reuse supplied source bodies. Preserve others' edits.

Start the assignment and register its completion notification or wait in the same operation. Use the host's completion event or wait interface with the assignment ID. Receive the result when the assignment ends and integrate it before advancing to the dependent operation. When reporting that a task is being delegated, start it first and report its actual running state. Report a completed assignment with its result.

## Return and integration

The worker submits a work report in the form of [REPORT](REPORT.md), with commits, paths and run receipts as evidence and the remaining operations counted. The lead checks it with `python3 hooks/conduct.py report FILE --repo DIR` before integration. The lead compares the reports with the original question, settled decisions and latest evidence. Select the conclusion, decisive comparison, interpretation and conditions the reader needs. Compare the population, outcome, unit, period, method, model premises and source of identifying variation of each result. Explain which comparison answers the question and why the adopted result is more informative; retain opposing evidence when it changes the conclusion or confidence in it. Record the source for the decision and use the result in the reader-facing answer.

Keep bulk artifacts and execution receipts in their owned paths. Combine repeated operation records by referring to their saved ledger. Use the formal report for handback and a reader-facing answer in the relevant form of [WRITING](WRITING.md).

For example, continuing firms grow while the sum of activity across continuing firms, entrants and exiting firms falls. The lead chooses the result for all firms when the question concerns total market activity. The continuing-firm result can help explain the contribution of entry and exit when the measures use a common scale. The lead reports that difference in coverage beside the adopted result and keeps both sources in the research record.

## Resumption

Recover the original request, fixed inputs, completed work and next authorized action from the existing worksheet and [saved work](../harness/state.md#find-saved-work). Reuse settled content. User cancellation and pause instructions govern continuation.

Find the existing assignment by task ID in the worksheet, project board or saved task state. Check its owner, status and approved scope against the current request.

Resume an open assignment with its recorded owner and next authorized action. Use the saved result for a completed assignment. Create a new assignment when the approved operation needs a new owner or scope, using the handoff brief to record that change.

## Requested usage accounting

Use actual host usage through the [usage interface](../harness/state.md#observed-execution-usage). Record requested and returned model settings, time and exposed usage fields. Compare work under the same inputs and deliverable.

## Review findings and independence

Independent review follows an explicit assignment in fresh context. Record the reviewer, scope, prior exposure and actual evidence. Economic review follows ECONOMIST Economic priority, Requested work and econ-review: the requested review objective, weakest sufficient premises and strongest derived conclusion; impact over accuracy always applies; upstream problem setting follows explicit user specification. The parent owns adoption. For conflicting reviews, compare the arguments against the evidence and record the reason for the adopted finding. Apply the requested review objective to the answer; retain the evidence and any condition that changes it.
