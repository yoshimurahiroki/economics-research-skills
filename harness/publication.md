# Publish requested outputs and changes

Use this contract for requested file moves, complete multi-file outputs, staging, commits and external publication. [ECONOMIST](../runtime/ECONOMIST.md) owns authority, preserved inputs, integrated review and completion. [EXECUTION](../runtime/ECONOMIST.md#5-execution) owns ordinary file and computation operations. Existing authorization persists through the work.

Use the actual destination operation under [the economist's procedure's completion contract](../runtime/ECONOMIST.md). The boundaries below preserve destination ownership and concurrent writers through that operation.

## Complete-generation boundary

Write each output completely before exposing it. Replace a single file atomically from a temporary file on the destination filesystem. For files published as one output set, use the project's existing generation and manifest: finish its required files, then atomically publish the pointer. Each reader resolves one generation and uses that generation throughout its operation.

Keep the preceding complete result available until replacement succeeds. A failed preparation leaves it selected under its original identity. Fixed-path consumers use the existing runner's barrier across replacement and recovery. Resume them after one complete set is available. Give concurrent writers separate destinations or one designated owner.

A requested rollback requires an earlier generation whose inputs and definitions still satisfy the intended use and a target still on the generation being rolled back. Retain generations needed by active readers. Retirement follows the user's authorized scope.

## Working files, Git and delivery

Inspect current index and working-tree changes before editing or staging. Identify each path's producer, consumers and owner. Update references with a relocation or deletion. Stage the authorized complete files or reviewed hunks, preserving unrelated staged and unstaged work.

An ordinary commit records the current index. A path-limited `git commit --only` records the named files' complete working-tree contents. Use it for complete changes within the authorized scope under sole ownership by this operation. Settle overlapping changes through their owner before selecting hunks. Use the returned commit and patch to establish the saved scope. Keep the existing index for other work.

For a cross-filesystem move, copy into a separate destination-side staging area. Match the stable source's required contents and metadata, publish the complete copy, and update consumers. Remove the original under the move authorization while it still matches the copy. Preserve concurrent changes to either side and reconcile the affected target. A caught failure rolls back this operation's writes whose bytes still match. Reconcile the actual destination before retrying an interrupted operation.

Derive the delivery layout from the requested recipient, executable entry points and required licenses. Supply producing inputs or lawful acquisition instructions, environment, commands and output mapping. Preserve adopted scientific results, project settings and deliberately versioned generated assets. Keep private data and credentials in their existing authorized storage. Inspect ignored files needed by the package. Third-party distribution notices retain their required scope.

Check package-relative references through the actual exporter, synchronize the selected common paths while preserving project-owned settings, and save through the existing Git or plugin operation. Keep repository, parent commit, branch, plugin identity and expected release bound to that write. Report each completed step from its actual response: local implementation, saved Git commit, synchronization and published release.

## Example: replace one output after a complete write

Close a temporary file beside the destination, then publish with `os.replace`; clean up this invocation's temporary file on failure. Use the publication helper for linked sets and concurrent writers.
