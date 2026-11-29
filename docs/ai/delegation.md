# Delegation series

The lead uses one series directory for a set of packages. [TEAM](../../runtime/TEAM.md#run-state-ownership-and-acceptance) owns the states, ownership and acceptance of a package. Each worker receives a brief in the [HANDOFF](../../runtime/HANDOFF.md) form and returns a [work report](../../runtime/REPORT.md). This page shows the commands and how to read their output.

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

The reader identifies CRLF, empty test commands, duplicate package IDs, outputs outside the owned paths, dependencies on undeclared packages and circular dependencies. Correct the ticket before dispatch. A task that produces documents can name a command that checks its required files.

Write `DIR/R1.md` with the Inputs and Done when sections of HANDOFF, in English or Japanese. Inputs names the input versions and their dated sources; Done when states the acceptance conditions. Goal, Mode, Issues and hypotheses, Settled and Operation are optional and carry the original request and its source, the adopted decisions and the specific operation. The tool derives Scope, the outputs, the dependencies' reports, the acceptance steps and the report path in Return from the ticket and directory. An optional Return section can state the decision and evidence the lead needs.

For packages sharing a plan, keep the common headings in `DIR/common.md`. Each package specification replaces any corresponding common section. A package plan with ordinary Markdown headings can remain in its specification file when the common sections supply the brief. The generated brief names the specification and common file as inputs.

`brief DIR PKG` renders the nine HANDOFF sections from the ticket and the specification, and saves `DIR/PKG-prompt.md` once the brief renders completely. The Stop check treats a brief with the Inputs and Done when sections as a hand-off, so the return that names a report path in its Return section is checked at completion. The ERS checkout is found by looking for ERS itself or an `ers/` directory among the series' ancestors; use `--repo DIR` to select another checkout. From the series directory, `brief PKG` and `status` also work. Resolve any error in the source specification or ticket and regenerate the brief.

## Run and collect results

`run DIR PKG[:TYPE]... [--max N] [--role TYPE] [--effort LEVEL --hard-reason TEXT] [--timeout-seconds SECONDS] [--stall-seconds SECONDS] [--report-grace SECONDS] [--max-attempts N --restart-reason TEXT] [--dry-run]` reads the generated briefs and launches workers from the current directory. Sequential execution is the default (`--max 1`); raise `--max` for independent packages with a small shared context, as in [TEAM](../../runtime/TEAM.md#parallel-delegation).

The task type of a package is `PKG:TYPE`, or `--role` for the packages listed by bare ID (default `implementer`). Effort, time caps and model selection follow the table in [TEAM](../../runtime/TEAM.md#native-model-roles). `--effort high` needs `--hard-reason`, and `--timeout-seconds` replaces the cap. Set `ERS_DELEGATE_MODEL_<TYPE>` (for example `ERS_DELEGATE_MODEL_RETRIEVER`) or `ERS_DELEGATE_MODEL` to select a model for a type; otherwise the host default applies.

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

In another session, `status DIR` lists the state records the runner has created, and `wait DIR [PKG...]` reports each package as it finishes while the others continue:

```sh
python3 ers/harness/delegate.py status work/R
python3 ers/harness/delegate.py wait work/R R1
```

Omit the package IDs in `wait` to collect every existing state record in the series. Both `run` and `wait` return exit code 0 when every selected package is `done`. The lead can inspect each result as it arrives.

## Results and status

| Path in the series | Content |
|---|---|
| `PKG-prompt.md` | Brief delivered to the worker |
| `PKG.log` | Worker output |
| `PKG-attempt-N.log` | Archived worker output |
| `PKG-progress.md` | Milestone progress |
| `PKG-start.json`, `PKG-end.json` | Start and end snapshots: HEAD, the content ID of every path that changed since HEAD, and the versions of the declared outputs |
| `reports/PKG.md` | Work report |
| `impl/PKG/` | Package design, test output and other artifacts |
| `status/PKG.json` | Execution state |

`status DIR` lists the saved state records with the fields package, state, pid, attempt, exit, started, ended and reason. The `pid` identifies the runner when the package is queued and the worker process when it is running. Times follow the environment time zone; for Japan, set `TZ=Asia/Tokyo`. The states are defined in [TEAM](../../runtime/TEAM.md#run-state-ownership-and-acceptance).

## Accept and integrate

`gate DIR [PKG...] [--repo DIR] [--start | --end] [--reuse]` applies the acceptance of [TEAM](../../runtime/TEAM.md#run-state-ownership-and-acceptance) to a finished package. Omit the package IDs to check every package in the ticket. The checkout is discovered as for `brief`; specify `--repo DIR` to use another checkout.

The runner saves the start snapshot before the first launch of a package and the end snapshot when the package finishes. For work outside the runner, `gate DIR PKG --start` saves the start snapshot before the work and `gate DIR PKG --end` saves the end snapshot after it; the gate takes the working tree at gate time as the end point when the end snapshot is absent. `--reuse` accepts an earlier passing receipt recorded before input keys existed. An older series recorded by the launcher keeps `PKG-git-before.txt` and `PKG-git-after.txt`; these list paths, so the gate records the paths already modified at the start as unverified and counts them as owned when they lie inside the package's paths.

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

The gate returns exit code 0 when every selected package passes. The lead uses the summary and package evidence to merge the accepted changes.
