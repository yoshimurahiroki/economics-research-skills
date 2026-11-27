# Delegation series

The lead uses one series directory for a set of packages. The package ticket fixes the ownership, order and acceptance commands before dispatch. Each worker receives a brief in the [HANDOFF](../../runtime/HANDOFF.md) form and returns a [work report](../../runtime/REPORT.md).

From the project root, select the ERS checkout that the packages will change. For example:

```sh
python3 ers/harness/delegate.py new work/R
python3 ers/harness/delegate.py brief work/R R1
python3 ers/harness/delegate.py status work/R
```

`new` creates the series directories and a header-only ticket. When the name is already in use, the command returns the next available name. Keep each series in its own directory, including series that reuse package numbers.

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

Write `DIR/R1.md` using the Goal, Mode, Issues and hypotheses, Settled, Inputs, Operation and Done when headings from HANDOFF, in English or Japanese. Preserve the original request and its source in Goal. State the specific operation, adopted decisions and their dated sources, input versions, and acceptance conditions. The tool derives Scope and the report path in Return from the ticket and directory. An optional Return section can state the decision and evidence the lead needs.

For packages sharing a plan, keep the common headings in `DIR/common.md`. Each package specification replaces any corresponding common section. A package plan with ordinary Markdown headings can remain in its specification file when the common sections supply the brief. The generated brief names the specification and common file as inputs.

`brief DIR PKG` saves `DIR/PKG-prompt.md` and returns the result of `hooks/conduct.py brief` from the series' ERS checkout. The checkout is found by looking for ERS itself or an `ers/` directory among the series' ancestors; use `--repo DIR` to select another checkout. From the series directory, `brief PKG` and `status` also work. Resolve any findings in the source specification or ticket and regenerate the brief.

## Results and status

| Path in the series | Content |
|---|---|
| `PKG-prompt.md` | Brief delivered to the worker |
| `PKG.log` | Worker output |
| `PKG-progress.md` | Milestone progress |
| `reports/PKG.md` | Work report |
| `impl/PKG/` | Package design, test output and other artifacts |
| `status/PKG.json` | Execution state |

`status DIR` lists the saved state records with the fields package, state, pid, attempt, exit, started, ended and reason. The states are queued, running, done, refused, stalled and failed. Times follow the environment time zone; for Japan, set `TZ=Asia/Tokyo`.

The same CLI dispatches `run DIR PKG... --max N`, `wait DIR [PKG...]` and `gate DIR [PKG...]` to the execution and integration modules. Set `ERS_DELEGATE_CMD` to select the worker command (default `codex exec`, brief on standard input). The lead integrates the accepted work and executes any lead-owned repository changes.
