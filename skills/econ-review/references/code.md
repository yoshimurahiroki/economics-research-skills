# Research code review

Scope decides the action. A request to evaluate, review or audit returns findings and leaves the code and
saved outputs unchanged. A repair or simplification runs when the researcher requests it or the task card
authorizes it. Start a requested review at the [research change](#review-a-research-change) or the
[research repository](#audit-a-research-repository) according to the scope of the request.

Steps for findings, and for a repair when authorized:

1. Rank established defects by their change to the reported estimate, counterfactual, welfare number or valuation: sample restrictions, merge duplication, units and deflators, variable signs and timing, clustering that flips inference, nonconvergence returning a reported value, and seed-dependent results.
2. For each defect, state the changed number by recomputing it on a copy or in the review's own run.
   An authorized repair edits the code in place and runs the repaired code once with the project python; that run
   establishes the reported number. Finish with the repaired run's actual result.
3. An authorized repair also simplifies the repaired code: delete dead branches, duplicated cleaning steps and unused outputs; merge repeated specifications into one loop.
4. Report each defect, `file:line`, and the reported number before and after the repair. In a review the after number is the recomputed one and the code stays as received.

## Review a research change

Use this procedure when a researcher asks whether a proposed change satisfies a task card or alters a research result.
A branch, commit, staged diff or working tree can be the subject of review.

### Fix the comparison

Record the comparison base and the version proposed for adoption. Resolve branch names and tags to commit IDs.
When the request names an integration branch, compare the proposed version with their merge base.
When the request names a prior release, compare with that exact release.
For staged files, compare the index with `HEAD` (`git diff --cached`) and record the content hashes of the staged blobs from `git ls-files -s`.
For unstaged work, name the paths and record their content hashes when the review begins.
Identify any output files outside Git whose versions the comparison uses.

Retrieve the originating task card, issue or approved specification. Record the acceptance criteria and
the locations that state them. Use the applicable repository rules from the reviewed version and name any
rule changed by the proposal. For an unavailable specification, state the question that needs its terms.

### Compare the change with the request

For each requested deliverable, find the changed code and identify the output that demonstrates completion.
Check each affected part of the economic definition against the adopted specification. Examine the
sample, period, unit, timing and weights. Record any change to a result outside the task's scope.
For a missing deliverable, name the criterion and the first stage that must change to meet it.

### Compare the change with the repository rules

Read the rules that govern each changed path and follow the entry point a researcher uses.
Check that the command still accepts the project's supported inputs and that failures reach the caller.
Check that a revised estimate carries its definition and source version through storage and publication.
Flag a hand-written estimator, variance, bootstrap or clustering procedure where an ERS runner or an official package call (`did`, `fixest`, `HonestDiD`, `rdrobust`, `linearmodels`, `pyfixest` and the like) covers the specification; the finding cites the covering call and the recorded reason for any project implementation.
For each breach, cite the rule and locate the changed line that produces the observed behavior.

### Trace changed inputs to the result

Start with an input, an estimator option or a result ID that changed. Follow it from the data and
specification through transformations, the fitted sample and stored estimates to the tables, figures
and manuscript claims that consume them. Locate consumers that refer to the result by configuration
or load a saved file by path. Compare the saved definitions before interpreting a difference in values.

Check for changes that leave a headline coefficient unchanged while altering its interpretation.
A different reference period can change the meaning of an event-time coefficient. A change in grouping
can move an observation into another series and leave the pooled estimate fixed. In each case, identify
which readers of the saved result rely on the earlier definition.

Use the task's regeneration command for the affected stages when the inputs permit a run.
Hold the data vintage, configuration and seed fixed for a comparison that isolates the code change.
When the proposal changes the data vintage or specification, preserve its declared versions on both sides.
Record the first changed output and the effect on the reported result in the result's units.
For an unavailable input, name the missing file and cite the code or saved output that supports the finding.

### Return the findings

Give the adopted base and reviewed version, then report findings in descending order of their effect on
the research decision. Mark the applicable criterion as a task requirement or a repository rule. For each
finding, give the source of the criterion, the changed location, the observation and the affected result.
Give before and after values when the comparison establishes both. For a run that stops before reaching
the result, describe what the reviewer verified from saved artifacts.

In a table restyling example, the card requires the same fitted sample. When the review finds that
the rendering command also rebuilds the sample using revised filters, give the filter location,
the affected rows and the new estimate. Cite the card's sample requirement and the stored result used by the table.

Return the review on the version examined and leave it unchanged. Repair under the scope rule at the top of this
file, and report the changed result on the repaired version.

## Audit a research repository

Use this procedure for a request about the condition of a research repository as a whole.
Fix the revision, the working directory and the set of research outputs the repository claims to reproduce.
Begin with the published estimates or exhibits whose failure would most affect a research or policy decision.

### Find what produces each result

Read the instructions a new researcher uses to obtain inputs, run the analysis and build the deliverables.
Find each entry point in the project's commands, configurations and scheduled jobs. Record the release
command alongside the development command when they produce different sets of results.
Record which paths belong to released results and which belong to active analyses.

For each consequential exhibit or saved estimate, record the path or result ID and the command that
produces it. Trace the relevant data from its named source and version through the analysis sample, the
adopted specification and the saved result. Locate the manuscript references or exhibit settings that
read it. Give the command's working directory and dependency environment.

| Stage | Evidence to retain |
| --- | --- |
| Intake | Provider, data version and the command that prepares the inputs |
| Estimation | Specification, fitted sample, result ID and producer |
| Display | Table or figure, its source result and its rendering command |
| Reproduction | Entry point, required inputs, expected outputs and actual exit code |

Mark the handoffs where software or storage changes. An estimator can write a result to a state store
while a rendering script reads a CSV left by an earlier run. Use the receipt or metadata that the producer
actually writes to trace the result from one stage to the next.

Record input files and saved output families shared across more than one analysis. A missing producer
for a common price index can affect multiple tables, even when every estimation command has a documented
entry point. Trace one shared input to each result that relies on it.

### Locate missing producers

Start with the output as it appears in the manuscript or report. Follow its path or result ID back to a
command and a versioned input. Search the project settings and build recipes when the filename is computed.
Inspect any task card or execution receipt that records when the artifact was written.

When the task authorizes a run, use the documented entry point in a separate working directory with the
declared inputs and environment. Start the build from the declared inputs alone, then record whether
the command produces the output under study and which inputs it reads. Record the first stage where
the run stops and name its dependent outputs. For a restricted input, record the required access.

Trace a table cell back to its stored source before comparing magnitudes. A table can render from a
checked-in derivative while the project has lost the specification needed to reproduce its estimates.
Locate the stage that first loses the version, definition or command required to recover that derivative.

### Check for repeated calculations

When multiple commands produce the same named measure, compare their source vintage, sample, formula,
weights and output units. Name the economic quantity each specification estimates.
For two commands meant to produce one estimate, locate where they duplicate work and check whether they
give the same result under the same inputs. Identify which outputs read each version.

In an example, a paper table and a project dashboard each calculate the adoption rate. One divides by all
eligible firms and the other divides by respondents. Determine which denominator was adopted for
the published rate. Cite the two formulas and their consumers, then report the resulting discrepancy.

### Rank the work before changing files

Rank lost or divergent results by their consequence for the public claims, the number of dependent
outputs and the work required to restore a reproducible result. Give priority to failures that halt the
normal run or change the estimate on which the project's judgment rests. For equal effects, prefer the
repair that restores the result at the earliest shared stage.

For each finding, give the entry point, the affected result and the source location that establishes
the discrepancy. Describe the smallest repair that would restore that result and name the existing run
that could verify it. Record open questions about inputs or outputs separately from observed failures.

Return the revision examined and name the branches of the analysis that the evidence covers. Give the
first repair and its expected consequence so the project owner can decide how to allocate the work.
