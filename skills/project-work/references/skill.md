# Create and install ERS content

1. Place new content as an operation of an existing skill first. Create a skill for a new owner domain. For installation, adapt the source content to its ERS owner and research task.
2. Register operations in `registry/operations.json` and resources in `registry/resources.json`; add resource placements in `registry/placements.json`. Reuse existing rule IDs. Define new rules alongside existing rules in the same format.
3. Keep `SKILL.md` within its current size by moving operation detail to references. Write text under [WRITING](../../../runtime/WRITING.md) and apply R3 for direct expression and explicit checks.
4. Preserve generated mode blocks and run `make export`. Repair evident registry errors reported by the generator. Run `make slop-update` to refresh the slop policy and `make status` to see the worktree and latest cached check result.

## Check operation routing

When an ERS instruction changes what an operation handles or how it completes, show that existing
requests reach the intended procedure and still obtain the result they ask for.

### Choose requests and their expected results

Take an example that calls for the changed operation from an existing task card, example prompt or
saved case. Take another example with similar terms that calls for an adjacent operation.
For a change that moves a responsibility between operations, use one example for each affected operation.
Cite the example and retain its wording, the context that sets its meaning and its execution conditions.
Use examples with inputs the current project can supply.

Before running the examples, record the expected operation and the reference sections that supply its
instructions. Name the observable result for each request and give its saved path or result ID when
the procedure produces one. Take the completion condition from the existing example or task card.
For an example whose result is a judgment, state what the answer must decide and what evidence it uses.

When the changed instruction depends on an explicit constraint such as a named estimator or an authorized
data source, state that constraint in the expected result. Keep the corresponding request context with
the example so another reader can make the same comparison.

### Follow the route and its references

Use the normal entry point with each saved request. Carry forward the same role and context in both
versions when a comparison is needed. Record the selected operation, mode and the sections it reads.
Check that each selected section supplies the instruction required at that stage and that its links resolve.
When a request names an operation, compare the route with that explicit selection.
Use the project's generated operation index to locate the registered owner and its references.

Record a wrong route at the first point it diverges. A mode can be selected correctly while its required
reference is absent from the instructions given to the agent. In that case, identify the missing section
and the step that it supplies.

### Complete the existing example

Run the selected procedure with the existing example inputs in a separate working directory.
Follow its specified command when it gives one. Record the outcome and compare it with the condition
stated for that example. For an estimate or exhibit, compare the saved quantity, its definition and
the result that the output cites. For a prompt or report, check the required sections and decision.
An expected route alone establishes what was selected. The resulting artifact establishes what it did.

For example, a request to revise an estimation instruction belongs to the operation that maintains ERS
content. A request to rerun a saved estimate belongs to the operation that reproduces analysis. Check
the first against its updated instruction and the second against the saved estimate specified by its card.
The common wording about estimation must leave both requests with the appropriate owner and result.

### Record the result of the check

For each request, record its source, expected and observed operation, examined sections, expected result
and observed result. Cite the output or run receipt. For a run that stops before producing the result,
record the command and the condition that stopped it.

When the route is wrong, revise the instruction at the point that directs the request. When it selects the
right owner but produces the wrong result, revise the procedure that yields that result. Regenerate the
affected entries and repeat the examples whose selection or outcome the revision can change.
