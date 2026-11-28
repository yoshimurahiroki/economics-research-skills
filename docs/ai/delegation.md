# Delegation series

The lead uses one series directory for a set of packages. The package ticket fixes the ownership, order and acceptance commands before dispatch. Each worker receives a brief in the [HANDOFF](../../runtime/HANDOFF.md) form and returns a [work report](../../runtime/REPORT.md).

From the project root, select the ERS checkout that the packages will change. For example:

```sh
python3 ers/harness/delegate.py new work/R
python3 ers/harness/delegate.py brief work/R R1
python3 ers/harness/delegate.py status work/R
```

`new` creates the series directories and a ticket that holds the header row. When the name is already in use, the command suggests the next available name. Keep each series in its own directory, even when series reuse package numbers.

## Ticket and specification

Fill `DIR/packages.tsv` with tab-separated columns, using UTF-8 and LF line endings. Four columns are required:

| Column | Value |
|---|---|
| package | Unique package ID within the series |
| files | ERS-relative files or directories the package writes, separated by semicolons; empty for work whose writes go to its series outputs |
| tests | Acceptance command, run from the ERS checkout |
| depends | Predecessor package IDs, separated by semicolons; empty for independent work |

Three columns are optional:

| Column | Value |
|---|---|
| outputs | ERS-relative files or directories the package must produce, inside its `files`; the series report is always declared as well |
| stage | Stage ID for grouping; the default is 1 |
| title | The work assigned to this package; the default is the package ID |

The inputs of a package are listed in the Inputs section of its brief. For example, a package that implements an intake check and a package that uses its result can have the following ticket:

```tsv
package	files	outputs	tests	depends
R1	harness/intake.py;harness/tests/test_intake.py	harness/intake.py	pixi run --locked python harness/tests/test_intake.py	
R2	harness/analysis.py	harness/analysis.py	pixi run --locked python harness/tests/test_analysis.py	R1
```

The reader identifies CRLF, empty test commands, duplicate package IDs, outputs outside the owned paths, dependencies on undeclared packages and circular dependencies. Two packages share a path when one depends, directly or through others, on the other; the `depends` column fixes their order and the stage number is a grouping label. Correct the ticket before dispatch. A task that produces documents can name a command that checks its required files.

To migrate a ticket from the six-column layout, keep `package`, `files`, `tests` and `depends`, and keep `stage` and `title` as optional columns. Put the ticket, common and package specifications, briefs and outputs in the same series directory, using the layout below.

Write `DIR/R1.md` with the Inputs and Done when sections of HANDOFF, in English or Japanese. Inputs names the input versions and their dated sources; Done when states the acceptance conditions. Goal, Mode, Issues and hypotheses, Settled and Operation are optional and carry the original request and its source, the adopted decisions and the specific operation. The tool derives Scope, the outputs, the dependencies' reports, the acceptance steps and the report path in Return from the ticket and directory. An optional Return section can state the decision and evidence the lead needs.

For packages sharing a plan, keep the common headings in `DIR/common.md`. Each package specification replaces any corresponding common section. A package plan with ordinary Markdown headings can remain in its specification file when the common sections supply the brief. The generated brief names the specification and common file as inputs.

`brief DIR PKG` renders the nine HANDOFF sections from the ticket and the specification, and saves `DIR/PKG-prompt.md` once the brief renders completely. The Stop check treats a brief with the Inputs and Done when sections as a hand-off, so the return that names a report path in its Return section is checked at completion. The ERS checkout is found by looking for ERS itself or an `ers/` directory among the series' ancestors; use `--repo DIR` to select another checkout. From the series directory, `brief PKG` and `status` also work. Resolve any error in the source specification or ticket and regenerate the brief.

## Run and collect results

`run DIR PKG[:TYPE]... [--max N] [--role TYPE] [--effort LEVEL --hard-reason TEXT] [--timeout-seconds SECONDS] [--stall-seconds SECONDS] [--report-grace SECONDS] [--max-attempts N --restart-reason TEXT] [--dry-run]` reads the generated briefs and launches workers from the current directory. Sequential execution is the default (`--max 1`); raise `--max` for independent packages with a small shared context, as in [TEAM](../../runtime/TEAM.md#parallel-delegation). Each package starts when a slot is available and its predecessors are `done`; predecessors outside the selected packages must already be `done`.

The task type of a package is `PKG:TYPE`, or `--role` for the packages listed by bare ID (default `implementer`). The type sets the effort and the time cap of each worker command:

| Type | Effort | Time cap |
|---|---|---|
| retriever | low | 300 s |
| implementer | low | 600 s |
| reviewer | medium | 600 s |
| specialist | medium | 900 s |
| lead | medium | 900 s |

`--effort medium` raises an implementer for diagnosis. `--effort high` needs `--hard-reason` with the declared hard judgment, and the runner offers low, medium and high (ultra stays with the user's explicit instruction). `--timeout-seconds` replaces the cap. Model names belong to the host: set `ERS_DELEGATE_MODEL_<TYPE>` (for example `ERS_DELEGATE_MODEL_RETRIEVER`) or `ERS_DELEGATE_MODEL` to select a cheaper model for mechanical types; otherwise the host default applies.

Check the plan before launching:

```sh
python3 ers/harness/delegate.py run work/R R1:retriever R2:specialist --dry-run
```

The dry run prints the task type, effort, model, time cap, report grace and attempt limit for each package and leaves the series state unchanged.

The default worker command is `codex exec -c model_reasoning_effort="LEVEL"` (plus `-m MODEL` when set), with the brief on standard input. Set `ERS_DELEGATE_CMD` to select another worker command; it receives the brief on standard input and the settings in `ERS_DELEGATE_ROLE`, `ERS_DELEGATE_EFFORT`, `ERS_DELEGATE_MODEL_NAME` and `ERS_DELEGATE_TIMEOUT`.

Start the run in one session:

```sh
python3 ers/harness/delegate.py run work/R R1 --max 2
```

In another session, use `status DIR` to see when the runner has created state records for the selected packages in the current run. Then use `wait DIR [PKG...]` to receive a notification as each package finishes while the others continue:

```sh
python3 ers/harness/delegate.py status work/R
python3 ers/harness/delegate.py wait work/R R1
```

Omit the package IDs in `wait` to collect every existing state record in the series. Both `run` and `wait` return exit code 0 when every selected package is `done`. The lead can inspect each result as it arrives.

The runner ends a worker when its report has been written and left unchanged for `--report-grace` seconds (default 10) and records the package as `done`. A worker that reaches its time cap is stopped and recorded as `failed`; a worker whose log and report stay unchanged for `--stall-seconds` (default 600) is stopped as `stalled`. Each package runs once by default (`--max-attempts 1`). A restart needs `--max-attempts N` with `--restart-reason` stating the reason or the change that sets the new run apart from the previous one; the runner records the reason in the package state. The restart applies to a short execution that exits with code 0 and leaves its report unchanged, with the original brief. The runner treats fewer than 5,000 reported tokens as a short execution, or fewer than 5,000 log bytes when the token count is absent. Each earlier attempt's log is archived as `PKG-attempt-N.log`. An explicit refusal with an unchanged report ends the run for that package at once.

## Results and status

| Path in the series | Content |
|---|---|
| `PKG-prompt.md` | Brief delivered to the worker |
| `PKG.log` | Worker output |
| `PKG-attempt-N.log` | Archived worker output |
| `PKG-progress.md` | Milestone progress |
| `PKG-start.json`, `PKG-end.json` | Start and end snapshots: HEAD, the content ID of every path that changed since HEAD, and the versions of the declared outputs |
| `PKG-git-before.txt`, `PKG-git-after.txt`, `PKG-git-diff.txt` | Launcher git snapshots and the difference between them |
| `reports/PKG.md` | Work report |
| `impl/PKG/` | Package design, test output and other artifacts |
| `status/PKG.json` | Execution state |

`status DIR` lists the saved state records with the fields package, state, pid, attempt, exit, started, ended and reason. The `pid` identifies the runner when the package is queued and the worker process when it is running. Times follow the environment time zone; for Japan, set `TZ=Asia/Tokyo`.

| State | Meaning |
|---|---|
| `queued` | Waiting for a free slot or predecessor results |
| `running` | Worker has started |
| `done` | Worker updated the report and exited with code 0, or was ended after the report stayed unchanged for the grace period; the package can be checked by the gate |
| `refused` | Explicit refusal or short exits that leave the report unchanged after the attempt limit |
| `stalled` | Worker stopped after the specified interval with its log and report unchanged |
| `failed` | Launch or execution error, time cap reached, long exit that leaves the report unchanged, unmet dependency, interrupted run or missing runner |

## Accept and integrate

`gate DIR [PKG...] [--repo DIR] [--start | --end] [--reuse]` accepts a finished package by three records. Omit the package IDs to check every package in the ticket. The checkout is discovered as for `brief`; specify `--repo DIR` to use another checkout.

1. **Own changes since the snapshot.** The gate compares the package's start snapshot with its end point and keeps the paths whose content ID changed. A path that was already modified at the start belongs to the earlier state while its content is unchanged; a package that rewrites it is credited with the change. When HEAD moved, the paths of the commits between the snapshots join the set. A changed path inside the ticket's `files`, `impl/PKG/`, `PKG-progress.md` and `reports/PKG.md` is owned. A path owned by a concurrent package that also changed it in its own window is a peer path. Every other path is outside, and one outside path rejects the package.
2. **Run receipts.** When `status/PKG.json` exists, its state is `done` and its exit is 0.
3. **Declared outputs.** The report `reports/PKG.md` and each path in the ticket's `outputs` exist, and their version is newer than the one in the start snapshot.

The acceptance command of the ticket then runs; it must exit 0 and run at least one test.

The runner saves the start snapshot before the first launch of a package and the end snapshot when the package finishes. For work outside the runner, `gate DIR PKG --start` saves the start snapshot before the work and `gate DIR PKG --end` saves the end snapshot after it; the gate takes the working tree at gate time as the end point when the end snapshot is absent. An older series recorded by the launcher reads `PKG-git-before.txt` and `PKG-git-after.txt`; these list paths, so the gate records the paths already modified at the start as unverified and counts them as owned when they lie inside the package's paths.

The gate reuses the receipt of a passing acceptance command when the command, HEAD and working-tree content match the earlier run. `--reuse` accepts an earlier passing receipt recorded before input keys existed. See [Saved state](../../runtime/REPORT.md#saved-state) for the report format.

Use `&&` to chain acceptance commands in the ticket. The gate executes them in order and stops the chain at the first failure. Each command runs through `pixi run --locked`; a command that already begins with this prefix keeps it. Quoted arguments retain their literal values. The gate rejects unquoted pipes, redirections, semicolons and single `&` operators.

```sh
python3 ers/harness/delegate.py gate work/R R1
```

The gate writes acceptance evidence to the following paths:

| Path in the series | Content |
|---|---|
| `impl/PKG/scope.log` | Start HEAD and changed paths by ownership |
| `impl/PKG/gate-tests.log` | Acceptance commands, combined standard output and error, and exit codes |
| `impl/PKG/gate.json` | Scope (mode, owned, peers, outside, unverified), run receipt, outputs with versions, test results with their key, and failure reasons |
| `gate-summary.md` | Accepted and rejected packages, integration paths from accepted packages and outside paths for review |

A package passes when its scope, run receipt, declared outputs and acceptance command pass. A test command that runs zero tests is rejected. The gate returns exit code 0 when every selected package passes. The lead uses the summary and package evidence to merge the accepted changes and perform lead-owned repository operations.
