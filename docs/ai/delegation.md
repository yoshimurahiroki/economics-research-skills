# Delegation series

The lead uses one series directory for a set of packages. The package ticket fixes the ownership, order and acceptance commands before dispatch. Each worker receives a brief in the [HANDOFF](../../runtime/HANDOFF.md) form and returns a [work report](../../runtime/REPORT.md).

From the project root, select the ERS checkout that the packages will change. For example:

```sh
python3 ers/harness/delegate.py new work/R
python3 ers/harness/delegate.py brief work/R R1
python3 ers/harness/delegate.py status work/R
```

`new` creates the series directories and a header-only ticket. When the name is already in use, the command suggests the next available name. Keep each series in its own directory, including series that reuse package numbers.

## Ticket and specification

Fill `DIR/packages.tsv` with six tab-separated columns, in this order, using UTF-8 and LF line endings:

| Column | Value |
|---|---|
| package | Unique package ID within the series |
| stage | Stage ID; packages in the same stage have disjoint file ownership |
| title | The work assigned to this package |
| files | ERS-relative files or directories, separated by semicolons; empty for work that writes only to its series outputs |
| tests | Acceptance command, run from the ERS checkout |
| depends | Predecessor package IDs, separated by semicolons; empty for independent work |

For example, a package that implements an intake check and a package that uses its result can have the following ticket:

```tsv
package	stage	title	files	tests	depends
R1	1	Intake check	harness/intake.py;harness/tests/test_intake.py	pixi run --locked python harness/tests/test_intake.py	
R2	2	Use the intake result	harness/analysis.py	pixi run --locked python harness/tests/test_analysis.py	R1
```

The reader identifies CRLF, empty test commands, duplicate package IDs, overlapping paths within a stage and unknown or circular dependencies. Correct the ticket before dispatch. A task that produces documents can name a command that checks its required files.

To migrate a five-column ticket, add the `depends` column and record each package's predecessors. Put the ticket, common and package specifications, briefs and outputs in the same series directory, using the layout below.

Write `DIR/R1.md` using the Goal, Mode, Issues and hypotheses, Settled, Inputs, Operation and Done when headings from HANDOFF, in English or Japanese. Preserve the original request and its source in Goal. State the specific operation, adopted decisions and their dated sources, input versions, and acceptance conditions. The tool derives Scope and the report path in Return from the ticket and directory. An optional Return section can state the decision and evidence the lead needs.

For packages sharing a plan, keep the common headings in `DIR/common.md`. Each package specification replaces any corresponding common section. A package plan with ordinary Markdown headings can remain in its specification file when the common sections supply the brief. The generated brief names the specification and common file as inputs.

`brief DIR PKG` saves `DIR/PKG-prompt.md` and returns the result of `hooks/conduct.py brief` from the series' ERS checkout. The checkout is found by looking for ERS itself or an `ers/` directory among the series' ancestors; use `--repo DIR` to select another checkout. From the series directory, `brief PKG` and `status` also work. Resolve any findings in the source specification or ticket and regenerate the brief.

## Run and collect results

`run DIR PKG... [--max N] [--stall-seconds SECONDS] [--max-attempts N]` reads the generated briefs and launches workers from the current directory. Use `--max` to set the number of concurrent workers (default 1). Each package starts when a slot is available and its predecessors are `done`; predecessors outside the selected packages must already be `done`. Set `ERS_DELEGATE_CMD` to select the worker command (default `codex exec`, brief on standard input).

Start the run in one session:

```sh
python3 ers/harness/delegate.py run work/R R1 --max 2
```

In another session, use `status DIR` to see when the runner has created state records for the selected packages in the current run. Then use `wait DIR [PKG...]` to receive a notification as each package finishes, without waiting for the others:

```sh
python3 ers/harness/delegate.py status work/R
python3 ers/harness/delegate.py wait work/R R1
```

Omit the package IDs in `wait` to collect every existing state record in the series. Both `run` and `wait` return exit code 0 when every selected package is `done`. The lead can inspect each result as it arrives.

The runner stops a worker after `--stall-seconds` (default 1,800 seconds) without an update to its log or report. A short execution that exits with code 0 without updating its report is retried with the original brief, up to `--max-attempts` (default 3 attempts per run). The runner treats fewer than 5,000 reported tokens as a short execution, or fewer than 5,000 log bytes when the token count is absent. Each earlier attempt's log is archived as `PKG-attempt-N.log`. An explicit refusal without an updated report ends the run for that package without an automatic retry.

## Results and status

| Path in the series | Content |
|---|---|
| `PKG-prompt.md` | Brief delivered to the worker |
| `PKG.log` | Worker output |
| `PKG-attempt-N.log` | Archived worker output |
| `PKG-progress.md` | Milestone progress |
| `PKG-git-before.txt`, `PKG-git-after.txt`, `PKG-git-diff.txt` | Git snapshots and the difference between snapshots |
| `reports/PKG.md` | Work report |
| `impl/PKG/` | Package design, test output and other artifacts |
| `status/PKG.json` | Execution state |

`status DIR` lists the saved state records with the fields package, state, pid, attempt, exit, started, ended and reason. The `pid` identifies the runner when the package is queued and the worker process when it is running. Times follow the environment time zone; for Japan, set `TZ=Asia/Tokyo`.

| State | Meaning |
|---|---|
| `queued` | Waiting for a free slot or predecessor results |
| `running` | Worker has started |
| `done` | Worker exited with code 0 and updated the report; the package can be checked by the gate |
| `refused` | Explicit refusal or short exits without an updated report after the attempt limit |
| `stalled` | Worker stopped after the specified interval without a log or report update |
| `failed` | Launch or execution error, long exit without an updated report, unmet dependency, interrupted run or missing runner |

## Accept and integrate

`gate DIR [PKG...] [--repo DIR] [--base COMMIT]` compares the ERS working tree with the stage's starting commit, checks each package's report using the selected checkout's `hooks/conduct.py` (`lint_report`), and executes the ticket's acceptance commands. Omit the package IDs to check every package in the ticket. The checkout is discovered as for `brief`; specify `--repo DIR` to use another checkout.

The gate selects the baseline in this order:

1. The commit supplied by `--base COMMIT`.
2. The commit in `DIR/impl/stage-base.txt`.
3. A common ERS HEAD recorded in the stage's `PKG-git-before.txt` snapshots.

If the snapshots supply no commit or conflicting commits, select the stage's starting commit with `--base`. Set the baseline for the current stage when a new stage begins. The gate separates changed paths belonging to the package, paths owned by other packages in its stage, and paths outside the stage's ownership.

For the Saved section of each report, the gate captures the branch, tip and uncommitted changes before it writes evidence or runs acceptance commands. It counts changed paths owned by that package: the files and directories listed in the ticket, plus `impl/PKG/`, `PKG-progress.md` and `reports/PKG.md` when these series outputs lie inside the selected checkout. The ownership check uses the stage baseline; the report count uses uncommitted changes. Series outputs outside the checkout remain evidence paths. See [Saved state](../../runtime/REPORT.md#saved-state) for the report format.

Older reports used the total worktree count. When an unqualified count differs from the package count, the gate consults the worker's `PKG-git-after.txt` snapshot. It converts the count for report checking if the successful, unambiguous snapshot confirms the reported total, the current branch and tip, and the same set of uncommitted paths owned by the package. The original report stays unchanged. An unverifiable count or an incorrect count explicitly labeled as a package count fails the report check. The gate records the count and its basis in `report.log` and `gate.json`.

A standalone `python3 hooks/conduct.py report FILE --repo DIR` checks the count against the entire working tree of the selected repository. Use the series gate to check reports expressed in package counts.

Use `&&` to chain acceptance commands in the ticket. The gate executes them in order and stops the chain at the first failure. Each command runs through `pixi run --locked`; a command that already begins with this prefix keeps it. Quoted arguments retain their literal values. The gate rejects unquoted pipes, redirections, semicolons and single `&` operators.

```sh
python3 ers/harness/delegate.py gate work/R R1
```

The gate writes acceptance evidence to the following paths:

| Path in the series | Content |
|---|---|
| `impl/PKG/scope.log` | Baseline and changed paths by ownership |
| `impl/PKG/report.log` | Report check command and output |
| `impl/PKG/gate-tests.log` | Acceptance commands, combined standard output and error, and exit codes |
| `impl/PKG/gate.json` | Baseline, ownership, report and test results, and failure reasons |
| `gate-summary.md` | Accepted and rejected packages, integration paths from accepted packages and outside paths for review |

A package passes when its ownership, report and acceptance checks pass. A test command that runs zero tests is rejected. The gate returns exit code 0 when every selected package passes. The lead uses the summary and package evidence to integrate the accepted changes and perform lead-owned repository operations.
