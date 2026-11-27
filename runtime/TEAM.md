# Delegation and continuation

## Native model roles

The lead, implementer, retriever, specialist and reviewer inherit the client's model and reasoning settings. Explicit assignments can select supported overrides. Run delegations one at a time and reserve the lead's work for design and integration.

The lead owns the question, specification, adoption and integration. Delegate a bounded operation when its benefit exceeds coordination cost. Apply the supported model fields and the user's tighter settings. [Native limits](../docs/ai/config-templates/README.md#native-delegation-limits) govern host capacity.

## Shared work

Give each worker a brief in the form of [HANDOFF](HANDOFF.md): the user's request verbatim, settled decisions, inputs, owned scope, operations and done-when checks. Check it with `python3 hooks/conduct.py brief FILE`. Use one writer per file or owned region. Workers consult the current-stage procedure and reuse supplied source bodies. Preserve others' edits.

Start the assignment and register its completion notification or wait in the same operation. Use the host's completion event or wait interface with the assignment ID. Receive the result when the assignment ends and integrate it before advancing to the dependent operation. When reporting that a task is being delegated, start it first and report its actual running state. Report a completed assignment with its result.

## Return and integration

The worker reports a work report in the form of [REPORT](REPORT.md), with commits, paths and run receipts as evidence and the remaining operations counted. The lead checks it with `python3 hooks/conduct.py report FILE --repo DIR` before integration. The lead reconciles it with the original request and completes the answer using the returned work. Keep bulk artifacts in their owned paths.

## Resumption

Recover the original request, fixed inputs, completed work and next authorized action from the existing worksheet and [saved work](../harness/state.md#find-saved-work). Reuse settled content. User cancellation and pause instructions govern continuation.

Find the existing assignment by task ID in the worksheet, project board or saved task state. Check its owner, status and approved scope against the current request.

Resume an open assignment with its recorded owner and next authorized action. Use the saved result for a completed assignment. Create a new assignment when the approved operation needs a new owner or scope, using the handoff brief to record that change.

## Requested usage accounting

Use actual host usage through the [usage interface](../harness/state.md#observed-execution-usage). Record requested and returned model settings, time and exposed usage fields. Compare work under the same inputs and deliverable.

## Review findings and independence

Independent review follows an explicit assignment in fresh context. Record the reviewer, scope, prior exposure and actual evidence. Economic review follows ECONOMIST Economic priority, Requested work and econ-review: the requested review objective, weakest sufficient premises and strongest derived conclusion; impact over accuracy always applies; upstream problem setting follows explicit user specification. The parent owns adoption.
